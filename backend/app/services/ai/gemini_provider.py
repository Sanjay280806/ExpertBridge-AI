"""Google Gemini, the alternative when the team's own model server cannot be reached.

The API key travels in a header, never in the address, so it cannot appear in a logged URL.
Questions and company passages are sent to Google, so an administrator chooses this knowingly.
"""

import json
import logging
from collections.abc import Iterator
from typing import Any

import httpx

from app.services.ai.provider import AIMode, AIUnavailable, LLMResult

logger = logging.getLogger("app.ai.gemini")

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
_UNAVAILABLE = "The AI assistant is not available right now."
# Tokens the model may spend on reasoning, which is never shown or stored.
_THINKING_BUDGET = {"off": 0, "low": 1024, "high": 8192, "xhigh": 24576}


def _read_events(response: httpx.Response) -> Iterator[str]:
    """Read Gemini's event stream. Parts marked as thoughts are reasoning and never yielded."""
    reason = None
    for line in response.iter_lines():
        if not line.startswith("data:"):
            continue
        try:
            candidate = json.loads(line[5:])["candidates"][0]
        except (ValueError, KeyError, IndexError, TypeError):
            continue
        parts = candidate.get("content", {}).get("parts", [])
        yield "".join(p.get("text", "") for p in parts if not p.get("thought"))
        reason = candidate.get("finishReason") or reason
    if reason == "MAX_TOKENS":
        raise AIUnavailable(
            "The AI assistant could not finish its answer.",
            diagnostic="token limit reached, see GEMINI_MAX_TOKENS",
        )


class GeminiProvider:
    name = "gemini"
    mode: AIMode = "live"

    def __init__(
        self,
        api_key: str,
        model: str,
        reasoning_effort: str = "low",
        max_tokens: int = 4096,
        timeout: float = 120,
        base_url: str = DEFAULT_BASE_URL,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self._reasoning_effort = reasoning_effort
        self._max_tokens = max_tokens
        self._client = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers={"x-goog-api-key": api_key},
            timeout=httpx.Timeout(timeout, connect=5),
            transport=transport,
        )

    def generate(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> LLMResult:
        attempts = self._attempts(system, user, json_schema)
        for number, attempt in enumerate(attempts, start=1):
            response = self._post(attempt)
            if response.status_code == 400 and number < len(attempts):
                logger.warning("Gemini rejected optional parameters; retrying with fewer")
                continue
            return self._read(response)
        raise AssertionError("unreachable")

    def stream(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> Iterator[str]:
        attempts = self._attempts(system, user, json_schema)
        for number, attempt in enumerate(attempts, start=1):
            path = f"models/{self.model}:streamGenerateContent"
            try:
                with self._client.stream("POST", path, params={"alt": "sse"}, json=attempt) as r:
                    if r.status_code == 400 and number < len(attempts):
                        logger.warning("Gemini rejected optional parameters; retrying with fewer")
                        continue
                    if r.status_code != 200:
                        self._read(r)  # raises with the right message
                    yield from _read_events(r)
                    return
            except httpx.TimeoutException as exc:
                raise AIUnavailable(
                    "The AI assistant took too long to answer.", diagnostic=type(exc).__name__
                ) from exc
            except httpx.HTTPError as exc:
                raise AIUnavailable(_UNAVAILABLE, diagnostic=type(exc).__name__) from exc

    def _attempts(
        self, system: str, user: str, json_schema: dict[str, Any] | None
    ) -> list[dict[str, Any]]:
        config: dict[str, Any] = {"maxOutputTokens": self._max_tokens}
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
        }
        thinking = {
            "thinkingConfig": {
                "thinkingBudget": _THINKING_BUDGET.get(self._reasoning_effort, 1024),
                "includeThoughts": False,
            }
        }
        structured: dict[str, Any] = {}
        if json_schema:
            structured = {"responseMimeType": "application/json", "responseJsonSchema": json_schema}
        # Older models reject some options. The answer is checked afterwards in any case.
        configs = [config | thinking | structured, config | structured, config]
        return [body | {"generationConfig": c} for c in configs]

    def _post(self, body: dict[str, Any]) -> httpx.Response:
        try:
            return self._client.post(f"models/{self.model}:generateContent", json=body)
        except httpx.TimeoutException as exc:
            raise AIUnavailable(
                "The AI assistant took too long to answer.", diagnostic=type(exc).__name__
            ) from exc
        except httpx.HTTPError as exc:
            raise AIUnavailable(_UNAVAILABLE, diagnostic=type(exc).__name__) from exc

    def _read(self, response: httpx.Response) -> LLMResult:
        if response.status_code == 429:
            raise AIUnavailable(
                "The AI assistant is answering many other questions right now.",
                diagnostic="HTTP 429",
            )
        if response.status_code != 200:
            # The body is not logged: it can repeat the prompt.
            raise AIUnavailable(_UNAVAILABLE, diagnostic=f"HTTP {response.status_code}")
        try:
            candidate = response.json()["candidates"][0]
            parts = candidate.get("content", {}).get("parts", [])
            # Parts marked as thoughts are reasoning, which is never used.
            text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise AIUnavailable(_UNAVAILABLE, diagnostic="unexpected response format") from exc
        reason = candidate.get("finishReason")
        if reason == "MAX_TOKENS":
            raise AIUnavailable(
                "The AI assistant could not finish its answer.",
                diagnostic="token limit reached, see GEMINI_MAX_TOKENS",
            )
        if not text:
            raise AIUnavailable(_UNAVAILABLE, diagnostic=f"empty answer, finishReason={reason}")
        return LLMResult(text=text, provider=self.name, model=self.model)

    def is_reachable(self) -> bool:
        try:
            return self._client.get(f"models/{self.model}", timeout=5).status_code == 200
        except httpx.HTTPError:
            return False
