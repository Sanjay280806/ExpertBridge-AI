import json

import httpx
import pytest

from app.services.ai.local_provider import LocalProvider, strip_reasoning
from app.services.ai.provider import AIUnavailable

SCHEMA = {"type": "object"}


def _provider(handler, **options) -> LocalProvider:
    return LocalProvider(
        "http://model.test/v1", "qwen4", transport=httpx.MockTransport(handler), **options
    )


def _ok(content: str | None, **message) -> httpx.Response:
    choice = {"message": {"content": content, **message}, "finish_reason": "stop"}
    return httpx.Response(200, json={"choices": [choice]})


def test_request_matches_the_openai_format():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(url=str(request.url), auth=request.headers.get("authorization"))
        seen["body"] = json.loads(request.content)
        return _ok("hello")

    provider = _provider(handler, api_key="key-1", reasoning_effort="off")
    result = provider.generate("system", "user", SCHEMA)
    assert result.text == "hello"
    assert seen["url"] == "http://model.test/v1/chat/completions"
    assert seen["auth"] == "Bearer key-1"
    assert seen["body"]["model"] == "qwen4"
    assert seen["body"]["chat_template_kwargs"] == {"reasoning_effort": "off"}
    assert seen["body"]["response_format"]["type"] == "json_schema"


def test_reasoning_is_never_returned():
    provider = _provider(lambda _: _ok("answer", reasoning_content="private thoughts"))
    assert provider.generate("s", "u").text == "answer"


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("<think>hidden</think>\nanswer", "answer"),
        ("hidden</think>answer", "answer"),
        ("<think>never finished", ""),
        ("plain answer", "plain answer"),
    ],
)
def test_inline_reasoning_is_removed(raw, clean):
    assert strip_reasoning(raw) == clean


def test_server_without_optional_features_still_works():
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if "response_format" in body or "chat_template_kwargs" in body:
            return httpx.Response(400, json={"error": "unknown parameter"})
        return _ok("answer")

    assert _provider(handler).generate("s", "u", SCHEMA).text == "answer"
    assert len(bodies) == 4


def _raise(error: Exception):
    def handler(_: httpx.Request) -> httpx.Response:
        raise error

    return handler


@pytest.mark.parametrize(
    "handler",
    [
        _raise(httpx.ConnectError("refused")),
        _raise(httpx.ReadTimeout("slow")),
        lambda _: httpx.Response(500, text="internal details"),
        lambda _: httpx.Response(400, text="bad"),
        lambda _: httpx.Response(200, text="not json"),
        lambda _: httpx.Response(200, json={"choices": []}),
        lambda _: _ok(None, reasoning_content="only thoughts"),
        lambda _: _ok("<think>ran out of tokens"),
    ],
)
def test_every_failure_becomes_a_safe_message(handler):
    with pytest.raises(AIUnavailable) as caught:
        _provider(handler).generate("s", "u", SCHEMA)
    assert "internal details" not in caught.value.message
    assert "model.test" not in caught.value.message


def test_reachability_check():
    assert _provider(lambda _: httpx.Response(200, json={"data": []})).is_reachable()
    assert not _provider(_raise(httpx.ConnectError("refused"))).is_reachable()
