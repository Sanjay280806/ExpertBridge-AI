"""The boundary between the application and any language model.

Business code only uses LLMProvider. Changing the model is a configuration change.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Literal, Protocol

AIMode = Literal["live", "simulated", "not_configured"]


class AIUnavailable(Exception):
    """The model could not give an answer. The text is safe to show to the user."""

    def __init__(self, message: str, *, diagnostic: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.diagnostic = diagnostic


class AINotConfigured(AIUnavailable):
    """Limited mode: no model has been set up yet."""


@dataclass(frozen=True)
class LLMResult:
    text: str
    provider: str
    model: str


class LLMProvider(Protocol):
    name: str
    model: str
    mode: AIMode

    def generate(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> LLMResult:
        """Return the final answer text, without any reasoning text.

        Raises AIUnavailable when no answer can be produced.
        """
        ...

    def stream(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> Iterator[str]:
        """Like generate, but yields the answer text in pieces as it is written.

        Reasoning is never yielded. An empty piece means the model is still working (for example
        reasoning), so that the caller can keep a connection alive. Raises AIUnavailable when no
        answer can be produced, also after some pieces were yielded.
        """
        ...

    def is_reachable(self) -> bool: ...


class UnconfiguredProvider:
    """Used when settings are missing, so the rest of the application keeps working."""

    model = ""
    mode: AIMode = "not_configured"

    def __init__(self, name: str, message: str) -> None:
        self.name = name
        self.message = message

    def generate(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> LLMResult:
        raise AINotConfigured(self.message)

    def stream(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> Iterator[str]:
        raise AINotConfigured(self.message)

    def is_reachable(self) -> bool:
        return False
