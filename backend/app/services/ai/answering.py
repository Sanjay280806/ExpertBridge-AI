"""Turns a question and retrieved passages into a checked answer.

The model's output is never trusted: its format, its sources and its claim of having evidence
are all checked here before anything reaches the user.
"""

import json
import logging
import re
from collections.abc import Generator, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal, get_args

from pydantic import BaseModel, ValidationError

from app.models.knowledge import DEFAULT_CATEGORIES
from app.services.ai import languages, safety
from app.services.ai.provider import AIUnavailable, LLMProvider
from app.services.rag.retrieval import RetrievedChunk

logger = logging.getLogger("app.ai.answering")

PROMPT_VERSION = "assistant_v5"
_SYSTEM_PROMPT = (Path(__file__).parents[2] / "prompts" / f"{PROMPT_VERSION}.md").read_text("utf-8")

INSUFFICIENT_EVIDENCE = (
    "I could not find enough approved company information to answer this reliably, so I will "
    "not guess.\n\nA senior employee can help with this, or you can try asking in a different way."
)
NEEDS_DETAIL = "I need a little more detail before I can answer this reliably."

EvidenceStatus = Literal[
    "supported", "partially_supported", "insufficient", "conflicting", "general_knowledge_only"
]
RiskLevel = Literal["low", "medium", "high"]
EVIDENCE_STATUSES: tuple[str, ...] = get_args(EvidenceStatus)
# These statuses state company facts, so they need at least one valid source.
_CITED = {"supported", "partially_supported", "conflicting"}
_MAX_STEPS = 4

# Matches [S1], [S1, S2], [1, S2] and the escaped form \[S1\].
_S_LABELS = r"(?=[^\[\]]*S)\s*S?\d+(?:\s*[,;]\s*S?\d+)*\s*"
_S_MARK = re.compile(rf"\\\[{_S_LABELS}\\\]|\[{_S_LABELS}\]", re.IGNORECASE)
# Matches [1], [1, 2] and [1][2], but not items[1], docs/a[1], \[1] or [1](https://...).
_PLAIN_MARK = re.compile(r"(?<![\w)\]/\\])(?:\[\s*\d{1,2}(?:\s*[,;]\s*\d{1,2})*\s*\])+(?!\()")
_OUR_TAGS = re.compile(
    r"<(\s{0,5}/?\s{0,5})(company_documents|document|question|program_note|conversation_history)\b",
    re.IGNORECASE,
)
# Some model servers read markers such as <|im_start|> as the start of a new message.
_CHAT_MARKERS = re.compile(r"<\|(\w{1,40})\|>")
# Code blocks, and `code` in a sentence. Both end with as many marks as they start with. The second
# kind can continue on the next line, but not after an empty line or in the next list item.
_NEW_BLOCK = r"\n[ \t]*(?:\n|[-*+][ \t]|\d+[.)][ \t]|[|>#]|```)"
_CODE = re.compile(
    r"(?<![`~])(?P<fence>`{3,}+|~{3,}+).*?(?P=fence)"
    rf"|(?<![\\`])(?P<ticks>`{{1,2}})(?!`)(?:(?!{_NEW_BLOCK}).)+?(?<!`)(?P=ticks)(?!`)",
    re.DOTALL,
)
_BLOCK_END = re.compile(r"\n([ \t]*)(?:`{3,}|~{3,})$")


def _clean(text: str | None) -> str:
    # PostgreSQL cannot store a NUL character, which the real model sometimes writes as \u0000.
    return (text or "").replace("\x00", "").strip()


class ModelAnswer(BaseModel):
    """What the model must return (§13.2). Only "answer" and "evidence_status" are required, so
    a small slip in an optional field does not throw away an otherwise good answer."""

    answer: str = ""
    evidence_status: EvidenceStatus
    source_ids: list[str] = []
    summary: str = ""
    general_explanation: str = ""
    needs_clarification: bool = False
    clarifying_question: str | None = ""
    recommend_escalation: bool = False
    escalation_reason: str | None = ""
    risk_level: RiskLevel = "low"
    category: str = ""
    suggested_next_steps: list[str] = []


_TEXT = {"type": "string"}
ANSWER_SCHEMA = {
    "type": "object",
    # The status comes first, so that a streamed answer can be shown before the model finishes.
    "properties": {
        "evidence_status": {"type": "string", "enum": list(EVIDENCE_STATUSES)},
        "answer": _TEXT,
        "general_explanation": _TEXT,
        "source_ids": {"type": "array", "items": _TEXT},
        "summary": _TEXT,
        "needs_clarification": {"type": "boolean"},
        "clarifying_question": _TEXT,
        "recommend_escalation": {"type": "boolean"},
        "escalation_reason": _TEXT,
        "risk_level": {"type": "string", "enum": list(get_args(RiskLevel))},
        # The built-in categories. answer_schema puts in the organisation's active ones.
        "category": {"type": "string", "enum": [*DEFAULT_CATEGORIES, ""]},
        "suggested_next_steps": {"type": "array", "items": _TEXT, "maxItems": _MAX_STEPS},
    },
    "required": [
        "evidence_status",
        "answer",
        "general_explanation",
        "source_ids",
        "summary",
        "needs_clarification",
        "clarifying_question",
        "recommend_escalation",
        "escalation_reason",
        "risk_level",
        "category",
        "suggested_next_steps",
    ],
    "additionalProperties": False,
}


def answer_schema(categories: tuple[str, ...]) -> dict:
    """The answer format, with the organisation's active categories to choose from (slice 6.4)."""
    properties = {
        **ANSWER_SCHEMA["properties"],
        "category": {"type": "string", "enum": [*categories, ""]},
    }
    return {**ANSWER_SCHEMA, "properties": properties}


@dataclass(frozen=True)
class Citation:
    number: int
    chunk: RetrievedChunk


@dataclass(frozen=True)
class Answer:
    """A checked answer. "text" holds only company facts with valid sources, or a fixed text."""

    text: str
    evidence_status: EvidenceStatus
    citations: list[Citation] = field(default_factory=list)
    provider: str | None = None
    model: str | None = None
    summary: str = ""
    # General background that is not from company documents. It never carries a source.
    general_explanation: str = ""
    clarifying_question: str | None = None
    recommend_escalation: bool = False
    escalation_reason: str | None = None
    risk_level: RiskLevel = "low"
    suggested_next_steps: tuple[str, ...] = ()
    # Why a mentor is recommended, from the fixed rules and the model (spec §13.3).
    escalation_reasons: tuple[str, ...] = ()
    category: str | None = None

    @property
    def needs_clarification(self) -> bool:
        return self.clarifying_question is not None

    def facts(self) -> dict:
        """The §13.2 fields other than the answer and its sources, as they are stored."""
        return {
            "summary": self.summary,
            "general_explanation": self.general_explanation,
            "needs_clarification": self.needs_clarification,
            "clarifying_question": self.clarifying_question,
            "recommend_escalation": self.recommend_escalation,
            "escalation_reason": self.escalation_reason,
            "escalation_reasons": list(self.escalation_reasons),
            "risk_level": self.risk_level,
            "category": self.category,
            "suggested_next_steps": list(self.suggested_next_steps),
        }


def _as_data(text: str) -> str:
    """Stop text from closing or imitating the tags and messages that surround it."""
    return _CHAT_MARKERS.sub(r"‹|\1|›", _OUR_TAGS.sub(r"‹\1\2", text))


def build_prompt(
    question: str, chunks: list[RetrievedChunk], note: str = "", history: str = ""
) -> str:
    documents = []
    for number, chunk in enumerate(chunks, start=1):
        title = _as_data(chunk.title).replace('"', "'")
        section = _as_data(chunk.location or "").replace('"', "'")
        documents.append(
            f'<document id="S{number}" title="{title}" section="{section}">\n'
            f"{_as_data(chunk.text)}\n</document>"
        )
    # Said in words, so the model does not mistake an empty list for a formatting error.
    joined = "\n".join(documents) or "No approved company document matched this question."
    earlier = f"<conversation_history>\n{_as_data(history)}\n</conversation_history>\n\n"
    prompt = (earlier if history else "") + (
        f"<company_documents>\n{joined}\n</company_documents>\n\n"
        f"<question>\n{_as_data(question)}\n</question>"
    )
    # Written by the application, after the question, in a tag that no document can imitate.
    return f"{prompt}\n\n<program_note>\n{note}\n</program_note>" if note else prompt


def parse_model_answer(text: str) -> ModelAnswer | None:
    """Accept a JSON object, also when the model wraps it in a code block or extra words."""
    start = text.find("{")
    while start != -1:
        try:
            data, _ = json.JSONDecoder(strict=False).raw_decode(text, start)
            return ModelAnswer.model_validate(data)
        except (json.JSONDecodeError, ValidationError):
            start = text.find("{", start + 1)
    return None


def check_citations(
    answer: ModelAnswer, chunks: list[RetrievedChunk]
) -> tuple[str, list[Citation]]:
    """Keep only citations of passages that were really supplied, and number them S1, S2, S3.

    In the checked text, only [S1] is a source. All other text in brackets stays as it is, because
    "choose [1] Repair" must not become a source or lose its number.
    """
    known = {f"S{number}": chunk for number, chunk in enumerate(chunks, start=1)}
    listed = [f"S{source_id.strip().upper().removeprefix('S')}" for source_id in answer.source_ids]
    numbers: dict[str, int] = {}

    def cite(match: re.Match[str]) -> str:
        labels = [f"S{number}" for number in re.findall(r"\d+", match.group(0))]
        used = [label for label in dict.fromkeys(labels) if label in known]
        marks = "".join(f"[S{numbers.setdefault(label, len(numbers) + 1)}]" for label in used)
        # Without a space, the mark would become a part of the web address before it.
        word = re.split(r"\s", match.string[max(0, match.start() - 2000) : match.start()])[-1]
        in_address = "://" in word or "www." in word.lower()
        return f" {marks}" if marks and in_address else marks

    # Code is left untouched: "[S1]" inside a code block is code, not a citation.
    parts = _split_code(answer.answer)
    mark = _S_MARK
    if not any(_S_MARK.search(part) for part in parts[::2]):
        # Models sometimes write [1] instead of [S1]. This is believed only when every such number
        # is also in the model's own list of sources.
        plain = [
            number
            for part in parts[::2]
            for run in _PLAIN_MARK.findall(part)
            for number in re.findall(r"\d+", run)
        ]
        if all(f"S{number}" in listed for number in plain):
            mark = _PLAIN_MARK
    for i in range(0, len(parts), 2):
        parts[i] = mark.sub(cite, parts[i])
        # A mark behind the closing ``` would turn everything below it into code, so it moves to
        # the next line, with the same indentation, because the block can be inside a list.
        block_end = _BLOCK_END.search(parts[i - 1]) if i else None
        if block_end and re.match(r"[ \t]*\[S\d", parts[i]):
            parts[i] = f"\n{block_end[1]}{parts[i].lstrip()}"
    for label in listed:
        if label in known:
            numbers.setdefault(label, len(numbers) + 1)
    citations = [Citation(number, known[label]) for label, number in numbers.items()]
    return "".join(parts).strip(), citations


def _split_code(text: str) -> list[str]:
    """Text and code in turn, starting with text."""
    parts, end = [], 0
    for code in _CODE.finditer(text):
        parts += [text[end : code.start()], code.group(0)]
        end = code.end()
    return [*parts, text[end:]]


class Restart:
    """Everything shown of the answer so far is withdrawn, because a new attempt starts."""


RESTART = Restart()
# What stream_answer yields: a piece of the answer text, "" while the model is still working, or
# RESTART. None of it carries sources: those come only with the checked Answer at the end (D2).
Preview = str | Restart


def answer_question(
    question: str,
    chunks: list[RetrievedChunk],
    llm: LLMProvider,
    assessment: safety.Assessment | None = None,
    *,
    history: str = "",
    unresolved_before: int = 0,
    rules: safety.Rules | None = None,
    language: str = "auto",
) -> Answer:
    """Raises AIUnavailable when the model gives no usable answer.

    The model is asked even when no document matched: it may then give general knowledge, clearly
    labelled, or say that it cannot answer. Without documents it cannot cite a company fact.
    """
    steps = stream_answer(
        question,
        chunks,
        llm,
        assessment,
        history=history,
        unresolved_before=unresolved_before,
        rules=rules,
        language=language,
        live=False,
    )
    while True:
        try:
            next(steps)
        except StopIteration as finished:
            return finished.value


def stream_answer(
    question: str,
    chunks: list[RetrievedChunk],
    llm: LLMProvider,
    assessment: safety.Assessment | None = None,
    *,
    history: str = "",
    unresolved_before: int = 0,
    rules: safety.Rules | None = None,
    language: str = "auto",
    live: bool = True,
) -> Generator[Preview, None, Answer]:
    """Like answer_question, but yields the answer text while the model writes it.

    The preview is the model's unchecked text. It is shown only once the model has said that it
    has evidence, and the checked Answer that this generator returns always replaces it.

    `language` is the person's choice, or "auto" for the language of the question (slice 7.6).
    """
    assessment = assessment or safety.assess(question, rules)
    categories = rules.categories if rules else DEFAULT_CATEGORIES
    schema = answer_schema(categories)
    notes = (assessment.program_note(), languages.note(language, question))
    prompt = build_prompt(question, chunks, "\n".join(note for note in notes if note), history)
    stream = getattr(llm, "stream", None) if live else None
    for attempt in range(2):
        if attempt == 0 and stream is not None:
            text = yield from _previewed(stream(_SYSTEM_PROMPT, prompt, schema))
            provider, model = llm.name, llm.model
        else:
            result = llm.generate(_SYSTEM_PROMPT, prompt, schema)
            text, provider, model = result.text, result.provider, result.model
        parsed = parse_model_answer(_clean(text))
        if parsed is not None:
            break
        # Only the size is logged, because the text may repeat private content.
        logger.warning("Model answer had the wrong format", extra={"length": len(text)})
        if attempt == 0 and stream is not None:
            yield RESTART
    else:
        raise AIUnavailable(
            "The AI assistant could not produce a reliable answer.", diagnostic="invalid format"
        )
    checked = check_answer(
        parsed,
        chunks,
        provider=provider,
        model=model,
        categories=categories,
        language=languages.for_answer(language, question),
    )
    return with_recommendation(
        checked,
        assessment,
        no_internal_source=not chunks,
        unresolved_before=unresolved_before,
        attempt_limit=rules.attempt_limit if rules else None,
    )


def _previewed(pieces: Iterator[str]) -> Generator[str, None, str]:
    """Pass on the growing answer text from the model's unfinished JSON. Returns the whole text."""
    text, shown = "", ""
    for piece in pieces:
        text += piece
        preview = answer_preview(text) if piece else shown
        if len(preview) > len(shown) and preview.startswith(shown):
            yield preview[len(shown) :]
            shown = preview
        else:
            yield ""
    return text


_STATUS_FIELD = re.compile(r'"evidence_status"\s*:\s*"([a-z_]+)"')
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f"}


def answer_preview(text: str) -> str:
    """The answer text written so far, or "" while it is not yet known to have evidence."""
    status = _STATUS_FIELD.search(text)
    if status is None or status[1] not in EVIDENCE_STATUSES or status[1] == "insufficient":
        return ""
    key = "general_explanation" if status[1] == "general_knowledge_only" else "answer"
    return partial_string(text, key).replace("\x00", "")


def partial_string(text: str, key: str) -> str:
    """The value of a JSON string field that may not be finished yet."""
    start = re.search(rf'"{key}"\s*:\s*"', text)
    if start is None:
        return ""
    out: list[str] = []
    i = start.end()
    while i < len(text):
        char = text[i]
        if char == '"':
            break
        if char != "\\":
            out.append(char)
            i += 1
            continue
        if i + 1 >= len(text):
            break  # the rest of the escape has not arrived yet
        code = text[i + 1]
        if code == "u":
            digits = text[i + 2 : i + 6]
            if len(digits) < 4 or not re.fullmatch(r"[0-9a-fA-F]{4}", digits):
                break
            out.append(chr(int(digits, 16)))
            i += 6
            continue
        out.append(_ESCAPES.get(code, code))
        i += 2
    # Half of a character pair, such as an emoji, waits for the other half.
    return "".join(out).encode("utf-16", "surrogatepass").decode("utf-16", "ignore")


def with_recommendation(
    answer: Answer,
    assessment: safety.Assessment,
    *,
    no_internal_source: bool,
    unresolved_before: int = 0,
    attempt_limit: int | None = None,
) -> Answer:
    """Add the fixed rules to the model's own signals. The rules can only add, never remove."""
    decided = safety.recommend(
        assessment,
        evidence_status=answer.evidence_status,
        no_internal_source=no_internal_source,
        asked_back=answer.needs_clarification,
        model_recommends=answer.recommend_escalation,
        model_reason=answer.escalation_reason,
        model_risk=answer.risk_level,
        unresolved_before=unresolved_before,
        attempt_limit=attempt_limit,
    )
    return replace(
        answer,
        recommend_escalation=decided.recommend,
        escalation_reasons=decided.reasons,
        escalation_reason=" ".join(decided.reasons) or None,
        risk_level=decided.risk_level,
        category=assessment.category or answer.category,
    )


def check_answer(
    parsed: ModelAnswer,
    chunks: list[RetrievedChunk],
    *,
    provider: str | None = None,
    model: str | None = None,
    categories: tuple[str, ...] = DEFAULT_CATEGORIES,
    language: str = "en",
) -> Answer:
    """Apply the rules the model was given, because it does not always follow them."""
    status: EvidenceStatus = parsed.evidence_status
    no_evidence = languages.INSUFFICIENT_EVIDENCE.get(language, INSUFFICIENT_EVIDENCE)
    text, citations = check_citations(parsed, chunks)
    text = _clean(text)
    risk = {"risk_level": parsed.risk_level, "provider": provider, "model": model}
    escalation = {
        "recommend_escalation": parsed.recommend_escalation,
        "escalation_reason": _plain(parsed.escalation_reason, 300) or None
        if parsed.recommend_escalation
        else None,
    }

    if status in _CITED and not (text and citations):
        # Company facts without a valid source never reach the user. Nothing else the model wrote
        # is kept either, because it may repeat the same unsupported claims.
        logger.warning(
            "Model claimed evidence without a valid source; answer withheld",
            extra={"evidence_status": status},
        )
        return Answer(no_evidence, "insufficient", **risk, **escalation)
    if status == "conflicting" and len({c.chunk.parent_id for c in citations}) < 2:
        # One document or article cannot disagree with another. The answer still has a valid source.
        status = "partially_supported"

    general = _plain(parsed.general_explanation, 4000)
    if status == "general_knowledge_only":
        # Everything is general knowledge, so it is shown as such and carries no company source.
        text, citations, general = general or _plain(parsed.answer, 4000), [], ""
        if not text:
            status = "insufficient"
    clarifying = _plain(parsed.clarifying_question, 300) if parsed.needs_clarification else ""
    if safety.asks_for_secret(clarifying):
        logger.warning("Model asked for a secret; question removed")
        clarifying = ""
    if status == "insufficient":
        more_detail = languages.NEEDS_DETAIL.get(language, NEEDS_DETAIL)
        text, citations = more_detail if clarifying else no_evidence, []

    steps = (_plain(step, 200) for step in parsed.suggested_next_steps)
    steps = (step for step in steps if not safety.asks_for_secret(step))
    return Answer(
        text,
        status,
        citations,
        summary=_plain(parsed.summary, 300) if status != "insufficient" else "",
        general_explanation=general,
        clarifying_question=clarifying or None,
        suggested_next_steps=tuple(step for step in steps if step)[:_MAX_STEPS],
        category=parsed.category if parsed.category in categories else None,
        **risk,
        **escalation,
    )


# Only [S1] marks: "[1]" in plain text can be a menu choice, as in "choose [1] Repair".
_ANY_MARK = re.compile(rf"[ \t]*(?:{_S_MARK.pattern})", re.IGNORECASE)


def _plain(text: str | None, limit: int) -> str:
    """Text beside the answer carries no sources, so source marks are removed from it."""
    text = _ANY_MARK.sub("", _clean(text)).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
