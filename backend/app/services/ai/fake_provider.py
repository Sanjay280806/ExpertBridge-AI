"""Simulated answers for automated tests and offline development.

It copies sentences from the supplied documents, so the same question always gets the same
answer. The interface shows a permanent "Simulated AI" banner, and production refuses to use it.
"""

import json
import re
from collections.abc import Iterator
from typing import Any

from app.services.ai.provider import AIMode, LLMResult

_DOCUMENT = re.compile(r'<document id="(S\d+)"[^\n]*>\n(.*?)\n</document>', re.DOTALL)
_QUESTION = re.compile(r"<question>\n(.*?)\n</question>", re.DOTALL)
_STOP_WORDS = set(
    "a an and are can do does for from how i if in is it me my of on or our should tell the to we "  # noqa: SIM905
    "what when where which who why with you your".split()
)

# In the order of the answer schema, so that a streamed answer shows early, as with a real model.
_EMPTY: dict[str, Any] = {
    "evidence_status": "insufficient",
    "answer": "",
    "general_explanation": "",
    "source_ids": [],
    "summary": "",
    "needs_clarification": False,
    "clarifying_question": "",
    "recommend_escalation": False,
    "escalation_reason": "",
    "risk_level": "low",
    "suggested_next_steps": [],
}


def meaningful_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP_WORDS}


class FakeProvider:
    name = "fake"
    model = "simulated"
    mode: AIMode = "simulated"

    def generate(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> LLMResult:
        if json_schema is None:
            text = "This is a simulated reply. No real AI model was used."
        else:
            text = json.dumps(self._answer(user))
        return LLMResult(text=text, provider=self.name, model=self.model)

    @staticmethod
    def _answer(prompt: str) -> dict[str, Any]:
        question = meaningful_words("".join(_QUESTION.findall(prompt)))
        documents = _DOCUMENT.findall(prompt)
        ranked = sorted(
            documents, key=lambda d: len(question & meaningful_words(d[1])), reverse=True
        )
        if not ranked or not question & meaningful_words(ranked[0][1]):
            return _EMPTY | {"recommend_escalation": True, "escalation_reason": "No evidence."}
        label, content = ranked[0]
        return _EMPTY | {
            "answer": f"According to the company documents:\n\n{content.strip()} [{label}]",
            "summary": "A simulated answer copied from one company document.",
            "evidence_status": "supported",
            "source_ids": [label],
        }

    def stream(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> Iterator[str]:
        text = self.generate(system, user, json_schema).text
        for start in range(0, len(text), 40):
            yield text[start : start + 40]

    def is_reachable(self) -> bool:
        return True
