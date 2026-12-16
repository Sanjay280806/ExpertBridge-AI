"""A model on our own server, reached through an OpenAI-compatible API.

Works with vLLM, SGLang, Ollama and similar servers. Servers differ in which optional
parameters they accept, so a rejected request is retried with fewer options.
"""

import logging
import re
import threading
import time
from typing import Any

import httpx

from app.services.ai.provider import AIMode, AIUnavailable, LLMResult

logger = logging.getLogger("app.ai.local")

_UNAVAILABLE = "The AI assistant is not available right now."
# Each waiting question holds one of the 40 request threads. The rest stay free for tickets.
_MAX_PARALLEL = 20
# A VPN can need a moment after a pause. Only connecting is repeated, never a question.
_WAIT_BEFORE_NEXT_TRY = (0.5, 1.0)
_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def strip_reasoning(text: str) -> str:
    """Remove reasoning that some servers leave inside the answer."""
    text = _THINK_BLOCK.sub("", text)
    # Some chat templates open the block in the prompt, so only the closing tag is returned.
    if "</think>" in text.lower():
        text = re.split(r"</think>", text, flags=re.IGNORECASE)[-1]
    # A block that never closes means the model ran out of tokens before answering.
    return re.split(r"<think>", text, flags=re.IGNORECASE)[0].strip()


class LocalProvider:
    name = "local"
    mode: AIMode = "live"

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        reasoning_effort: str = "low",
        max_tokens: int = 4096,
        timeout: float = 120,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self._reasoning_effort = reasoning_effort
        self._max_tokens = max_tokens
        self._slots = threading.BoundedSemaphore(_MAX_PARALLEL)
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.Client(
            base_url=base_url,
            headers=headers,
            timeout=httpx.Timeout(timeout, connect=5),
            transport=transport,
        )

    def generate(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> LLMResult:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": self._max_tokens,
            # Sampling values recommended by the Qwen4 model card for each mode.
            **(
                {"temperature": 0.7, "top_p": 0.8}
                if self._reasoning_effort == "off"
                else {"temperature": 1.0, "top_p": 0.95}
            ),
        }
        # The Qwen4 template refuses the effort "off" while thinking is still switched on.
        reasoning = {
            "chat_template_kwargs": {"enable_thinking": False}
            if self._reasoning_effort == "off"
            else {"reasoning_effort": self._reasoning_effort}
        }
        attempts = [body | reasoning, body]
        if json_schema:
            structured = {
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "answer", "schema": json_schema, "strict": True},
                }
            }
            attempts = [
                body | reasoning | structured,
                body | structured,
                body | reasoning,
                body,
            ]

        for number, attempt in enumerate(attempts, start=1):
            response = self._post(attempt)
            if response.status_code in (400, 422) and number < len(attempts):
                logger.warning("Model server rejected optional parameters; retrying with fewer")
                continue
            return self._read(response)
        raise AssertionError("unreachable")

    def _post(self, body: dict[str, Any]) -> httpx.Response:
        if not self._slots.acquire(blocking=False):
            raise AIUnavailable(
                "The AI assistant is answering many other questions right now.",
                diagnostic="too many questions at once",
            )
        try:
            for seconds in _WAIT_BEFORE_NEXT_TRY:
                try:
                    return self._client.post("chat/completions", json=body)
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    logger.info("The model server did not accept the connection; trying again")
                    time.sleep(seconds)
            return self._client.post("chat/completions", json=body)
        except httpx.TimeoutException as exc:
            raise AIUnavailable(
                "The AI assistant took too long to answer.", diagnostic=type(exc).__name__
            ) from exc
        except httpx.HTTPError as exc:
            raise AIUnavailable(_UNAVAILABLE, diagnostic=type(exc).__name__) from exc
        finally:
            self._slots.release()

    def _read(self, response: httpx.Response) -> LLMResult:
        if response.status_code != 200:
            # The response body is not logged: it can repeat the prompt.
            raise AIUnavailable(_UNAVAILABLE, diagnostic=f"HTTP {response.status_code}")
        try:
            # Reasoning arrives in a separate field, which is deliberately ignored.
            choice = response.json()["choices"][0]
            text = strip_reasoning(choice["message"].get("content") or "")
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise AIUnavailable(_UNAVAILABLE, diagnostic="unexpected response format") from exc
        reason = choice.get("finish_reason")
        if reason == "length":
            # The text can be unfinished reasoning, so it is never used.
            raise AIUnavailable(
                "The AI assistant could not finish its answer.",
                diagnostic="token limit reached, see LOCAL_LLM_MAX_TOKENS",
            )
        if not text:
            raise AIUnavailable(_UNAVAILABLE, diagnostic=f"empty answer, finish_reason={reason}")
        return LLMResult(text=text, provider=self.name, model=self.model)

    def list_models(self) -> list[str]:
        response = self._client.get("models", timeout=5)
        response.raise_for_status()
        return [item["id"] for item in response.json().get("data", [])]

    def is_reachable(self) -> bool:
        try:
            return self._client.get("models", timeout=3).status_code == 200
        except httpx.HTTPError:
            return False
