"""Turns a question and retrieved passages into a checked answer.

The model's output is never trusted: its format, its sources and its claim of having evidence
are all checked here before anything reaches the user.
"""

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from app.services.ai.provider import AIUnavailable, LLMProvider
from app.services.rag.retrieval import RetrievedChunk

logger = logging.getLogger("app.ai.answering")

PROMPT_VERSION = "assistant_v1"
_SYSTEM_PROMPT = (Path(__file__).parents[2] / "prompts" / f"{PROMPT_VERSION}.md").read_text("utf-8")

INSUFFICIENT_EVIDENCE = (
    "I could not find enough approved company information to answer this reliably, so I will "
    "not guess.\n\nA senior employee can help with this, or you can try asking in a different way."
)

# Matches [S1], [S1, S2], [1, S2] and the escaped form \[S1\].
_S_LABELS = r"(?=[^\[\]]*S)\s*S?\d+(?:\s*[,;]\s*S?\d+)*\s*"
_S_MARK = re.compile(rf"\\\[{_S_LABELS}\\\]|\[{_S_LABELS}\]", re.IGNORECASE)
# Matches [1], [1, 2] and [1][2], but not items[1], docs/a[1], \[1] or [1](https://...).
_PLAIN_MARK = re.compile(r"(?<![\w)\]/\\])(?:\[\s*\d{1,2}(?:\s*[,;]\s*\d{1,2})*\s*\])+(?!\()")
_OUR_TAGS = re.compile(r"<(\s{0,5}/?\s{0,5})(company_documents|document|question)\b", re.IGNORECASE)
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


class ModelAnswer(BaseModel):
    answer: str
    evidence_status: Literal["supported", "insufficient"]
    source_ids: list[str] = []


ANSWER_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "evidence_status": {"type": "string", "enum": ["supported", "insufficient"]},
        "source_ids": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["answer", "evidence_status", "source_ids"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class Citation:
    number: int
    chunk: RetrievedChunk


@dataclass(frozen=True)
class Answer:
    text: str
    evidence_status: Literal["supported", "insufficient"]
    citations: list[Citation] = field(default_factory=list)
    provider: str | None = None
    model: str | None = None


def _as_data(text: str) -> str:
    """Stop text from closing or imitating the tags and messages that surround it."""
    return _CHAT_MARKERS.sub(r"‹|\1|›", _OUR_TAGS.sub(r"‹\1\2", text))


def build_prompt(question: str, chunks: list[RetrievedChunk]) -> str:
    documents = []
    for number, chunk in enumerate(chunks, start=1):
        title = _as_data(chunk.title).replace('"', "'")
        section = _as_data(chunk.location or "").replace('"', "'")
        documents.append(
            f'<document id="S{number}" title="{title}" section="{section}">\n'
            f"{_as_data(chunk.text)}\n</document>"
        )
    joined = "\n".join(documents)
    return (
        f"<company_documents>\n{joined}\n</company_documents>\n\n"
        f"<question>\n{_as_data(question)}\n</question>"
    )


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


def answer_question(question: str, chunks: list[RetrievedChunk], llm: LLMProvider) -> Answer:
    """Raises AIUnavailable when the model gives no usable answer."""
    if not chunks:
        return Answer(INSUFFICIENT_EVIDENCE, "insufficient")

    prompt = build_prompt(question, chunks)
    for _ in range(2):
        result = llm.generate(_SYSTEM_PROMPT, prompt, ANSWER_SCHEMA)
        parsed = parse_model_answer(result.text)
        if parsed is not None:
            break
        # Only the size is logged, because the text may repeat private content.
        logger.warning("Model answer had the wrong format", extra={"length": len(result.text)})
    else:
        raise AIUnavailable(
            "The AI assistant could not produce a reliable answer.", diagnostic="invalid format"
        )

    text, citations = check_citations(parsed, chunks)
    supported = parsed.evidence_status == "supported" and bool(text) and bool(citations)
    if parsed.evidence_status == "supported" and not supported:
        logger.warning("Model claimed evidence without a valid source; answer withheld")
    if not supported:
        return Answer(
            INSUFFICIENT_EVIDENCE, "insufficient", provider=result.provider, model=result.model
        )
    return Answer(text, "supported", citations, result.provider, result.model)
