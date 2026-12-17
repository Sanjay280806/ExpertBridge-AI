"""A model on our own server, reached through an OpenAI-compatible API.

Works with vLLM, SGLang, Ollama and similar servers. Servers differ in which optional
parameters they accept, so a rejected request is retried with fewer options.
"""

import json
import logging
import re
import threading
import time
from collections.abc import Generator, Iterator
from contextlib import contextmanager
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


class ThinkFilter:
    """Drops a <think> block at the start of streamed text, also when its tags arrive in pieces."""

    _OPEN, _CLOSE = "<think>", "</think>"

    def __init__(self) -> None:
        self._state = "start"
        self._buffer = ""

    def feed(self, piece: str) -> str:
        self._buffer += piece
        if self._state == "start":
            text = self._buffer.lstrip()
            if text.lower().startswith(self._OPEN):
                self._state, self._buffer = "inside", text[len(self._OPEN) :]
            elif self._OPEN.startswith(text.lower()):
                return ""  # it may still become the opening tag
            else:
                self._state = "outside"
        if self._state == "inside":
            end = self._buffer.lower().find(self._CLOSE)
            if end == -1:
                self._buffer = self._buffer[-len(self._CLOSE) :]
                return ""
            self._state, self._buffer = "outside", self._buffer[end + len(self._CLOSE) :]
        text, self._buffer = self._buffer, ""
        return text


def _read_events(response: httpx.Response) -> Iterator[str]:
    """Read an OpenAI-style event stream. Reasoning, in its own field, is never yielded."""
    think = ThinkFilter()
    reason = None
    for line in response.iter_lines():
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            break
        try:
            choice = json.loads(data)["choices"][0]
        except (ValueError, KeyError, IndexError, TypeError):
            continue  # for example a last event with only the token usage
        delta = choice.get("delta") or {}
        yield think.feed(delta.get("content") or "")
        reason = choice.get("finish_reason") or reason
    if reason == "length":
        # The text can be unfinished, so it is never used.
        raise AIUnavailable(
            "The AI assistant could not finish its answer.",
            diagnostic="token limit reached, see LOCAL_LLM_MAX_TOKENS",
        )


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
        attempts = self._attempts(system, user, json_schema)
        for number, attempt in enumerate(attempts, start=1):
            response = self._post(attempt)
            if response.status_code in (400, 422) and number < len(attempts):
                logger.warning("Model server rejected optional parameters; retrying with fewer")
                continue
            return self._read(response)
        raise AssertionError("unreachable")

    def stream(
        self, system: str, user: str, json_schema: dict[str, Any] | None = None
    ) -> Iterator[str]:
        attempts = self._attempts(system, user, json_schema)
        for number, attempt in enumerate(attempts, start=1):
            rejected = yield from self._stream(attempt | {"stream": True}, number == len(attempts))
            if not rejected:
                return
            logger.warning("Model server rejected optional parameters; retrying with fewer")

    def _attempts(
        self, system: str, user: str, json_schema: dict[str, Any] | None
    ) -> list[dict[str, Any]]:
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
        return attempts

    @contextmanager
    def _slot(self) -> Iterator[None]:
        if not self._slots.acquire(blocking=False):
            raise AIUnavailable(
                "The AI assistant is answering many other questions right now.",
                diagnostic="too many questions at once",
            )
        try:
            yield
        finally:
            self._slots.release()

    def _stream(self, body: dict[str, Any], last: bool) -> Generator[str, None, bool]:
        """Yield the answer in pieces. Returns True when the server rejected the options."""
        with self._slot():
            for seconds in (*_WAIT_BEFORE_NEXT_TRY, None):
                try:
                    with self._client.stream("POST", "chat/completions", json=body) as response:
                        if response.status_code in (400, 422) and not last:
                            return True
                        if response.status_code != 200:
                            raise AIUnavailable(
                                _UNAVAILABLE, diagnostic=f"HTTP {response.status_code}"
                            )
                        yield from _read_events(response)
                        return False
                except (httpx.ConnectError, httpx.ConnectTimeout) as exc:
                    if seconds is None:
                        raise AIUnavailable(_UNAVAILABLE, diagnostic=type(exc).__name__) from exc
                    logger.info("The model server did not accept the connection; trying again")
                    time.sleep(seconds)
                except httpx.TimeoutException as exc:
                    raise AIUnavailable(
                        "The AI assistant took too long to answer.", diagnostic=type(exc).__name__
                    ) from exc
                except httpx.HTTPError as exc:
                    raise AIUnavailable(_UNAVAILABLE, diagnostic=type(exc).__name__) from exc
        raise AssertionError("unreachable")

    def _post(self, body: dict[str, Any]) -> httpx.Response:
        with self._slot():
            return self._post_now(body)

    def _post_now(self, body: dict[str, Any]) -> httpx.Response:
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
