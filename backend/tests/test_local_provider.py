import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest

from app.services.ai import local_provider
from app.services.ai.local_provider import LocalProvider, strip_reasoning
from app.services.ai.provider import AIUnavailable

SCHEMA = {"type": "object"}


def _provider(handler, **options) -> LocalProvider:
    return LocalProvider(
        "http://model.test/v1", "qwen4", transport=httpx.MockTransport(handler), **options
    )


def _ok(content: str | None, finish_reason: str = "stop", **message) -> httpx.Response:
    choice = {"message": {"content": content, **message}, "finish_reason": finish_reason}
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
    assert seen["body"]["chat_template_kwargs"] == {"enable_thinking": False}
    assert seen["body"]["response_format"]["type"] == "json_schema"


def test_reasoning_effort_is_passed_on():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return _ok("hello")

    _provider(handler, reasoning_effort="low").generate("system", "user")
    assert seen["chat_template_kwargs"] == {"reasoning_effort": "low"}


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
        # Without any tag this could be unfinished reasoning, so it is not shown.
        lambda _: _ok("maybe the answer is", finish_reason="length"),
    ],
)
def test_every_failure_becomes_a_safe_message(handler):
    with pytest.raises(AIUnavailable) as caught:
        _provider(handler).generate("s", "u", SCHEMA)
    assert "internal details" not in caught.value.message
    assert "model.test" not in caught.value.message


def test_waiting_questions_cannot_use_up_all_request_threads(monkeypatch):
    monkeypatch.setattr(local_provider, "_MAX_PARALLEL", 1)

    def handler(_: httpx.Request) -> httpx.Response:
        with pytest.raises(AIUnavailable, match="many other questions"):
            provider.generate("s", "second")
        return _ok("first answer")

    provider = _provider(handler)
    assert provider.generate("s", "first").text == "first answer"
    with pytest.raises(AIUnavailable):  # a place is given back after an error, too
        _provider(_raise(httpx.ReadTimeout("slow"))).generate("s", "u")
    assert provider.generate("s", "again").text == "first answer"


def test_reachability_check():
    assert _provider(lambda _: httpx.Response(200, json={"data": []})).is_reachable()
    assert not _provider(_raise(httpx.ConnectError("refused"))).is_reachable()


def test_a_short_connection_problem_is_tried_again():
    class Model(BaseHTTPRequestHandler):
        def do_POST(self):
            body = _ok("hello").content
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    # The address exists, but nothing answers there until a moment later.
    server = HTTPServer(("127.0.0.1", 0), Model, bind_and_activate=False)
    server.server_bind()
    start = threading.Timer(0.2, lambda: (server.server_activate(), server.handle_request()))
    start.start()
    try:
        provider = LocalProvider(f"http://127.0.0.1:{server.server_address[1]}/v1", "qwen4")
        assert provider.generate("system", "user").text == "hello"
    finally:
        start.join()
        server.server_close()
