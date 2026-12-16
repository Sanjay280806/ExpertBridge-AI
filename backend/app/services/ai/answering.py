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

# Matches [S1], [S1, S2] and [S1][S2]. Models sometimes leave the S out, so [1] is read as [S1].
_LABEL = r"(?:S\d+|\d{1,2})"
_MARKER = re.compile(rf"\[\s*({_LABEL}(?:\s*[,;]\s*{_LABEL})*)\s*\]", re.IGNORECASE)
_OUR_TAGS = re.compile(r"<(\s{0,5}/?\s{0,5})(company_documents|document|question)\b", re.IGNORECASE)
# Some model servers read markers such as <|im_start|> as the start of a new message.
_CHAT_MARKERS = re.compile(r"<\|(\w{1,40})\|>")
_CODE = re.compile(r"(```.*?```|~~~.*?~~~|`[^`\n]+`)", re.DOTALL)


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
    """Keep only citations of passages that were really supplied, and number them 1, 2, 3."""
    known = {f"S{number}": chunk for number, chunk in enumerate(chunks, start=1)}
    numbers: dict[str, int] = {}

    def number_for(label: str) -> int | None:
        label = f"S{label.strip().upper().removeprefix('S')}"
        if label not in known:
            return None
        return numbers.setdefault(label, len(numbers) + 1)

    def replace(match: re.Match[str]) -> str:
        labels = re.split(r"[,;]", match.group(1))
        if "S" not in match.group(1).upper() and any(
            f"S{label.strip()}" not in known for label in labels
        ):
            # Normal text such as "items[0]" or "a value in [0, 10]" stays. An invented [9] goes.
            is_text = len(labels) > 1 or match.string[: match.start()][-1:].isalnum()
            return match.group(0) if is_text else ""
        found = [number_for(label) for label in labels]
        return "".join(f"[{number}]" for number in dict.fromkeys(found) if number)

    # Code is left untouched: "[S1]" inside a code block is code, not a citation.
    parts = _CODE.split(answer.answer)
    text = "".join(part if i % 2 else _MARKER.sub(replace, part) for i, part in enumerate(parts))
    for label in answer.source_ids:
        number_for(label)
    citations = [Citation(number, known[label]) for label, number in numbers.items()]
    return text.strip(), citations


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
