"""Slice 2.8: answers that appear while the model writes them."""

import json
import uuid

import httpx
import pytest

from app.services import conversations, registry
from app.services.ai.answering import (
    RESTART,
    answer_preview,
    partial_string,
    stream_answer,
)
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.local_provider import LocalProvider, ThinkFilter
from app.services.ai.provider import AIUnavailable, LLMResult
from app.services.rag.retrieval import RetrievedChunk

URL = "/api/v1/conversations"
ANSWER = {
    "evidence_status": "supported",
    "answer": 'Run `git reset --soft HEAD~1` [S1].\nThen "check" \u00e9 \U0001f600.',
    "general_explanation": "",
    "source_ids": ["S1"],
    "summary": "Undo it.",
}


def _chunk(text: str = "Run git reset --soft HEAD~1.") -> RetrievedChunk:
    return RetrievedChunk(uuid.uuid4(), uuid.uuid4(), "Git Guide", "Undo", text, 0.8)


def _drain(steps):
    previews = []
    while True:
        try:
            previews.append(next(steps))
        except StopIteration as finished:
            return previews, finished.value


class Streaming:
    """A model that writes a prepared JSON answer a few characters at a time."""

    name, model, mode = "streaming", "test", "live"

    def __init__(self, *texts: str, size: int = 7) -> None:
        self.texts = list(texts)
        self.size = size
        self.generated = 0

    def stream(self, system, user, json_schema=None):
        text = self.texts.pop(0)
        yield ""  # reasoning
        for start in range(0, len(text), self.size):
            yield text[start : start + self.size]

    def generate(self, system, user, json_schema=None) -> LLMResult:
        self.generated += 1
        return LLMResult(self.texts.pop(0), self.name, self.model)

    def is_reachable(self) -> bool:
        return True


# --- Reading unfinished JSON -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ('{"answer": "Hel', "Hel"),
        ('{"answer": "Line\\', "Line"),
        ('{"answer": "Line\\nTwo', "Line\nTwo"),
        ('{"answer": "caf\\u00e', "caf"),
        ('{"answer": "caf\\u00e9!', "café!"),
        ('{"answer": "a \\ud83d', "a "),
        ('{"answer": "a \\ud83d\\ude00", "summary": "x"}', "a \U0001f600"),
        ('{"answer": "say \\"hi\\"", "x": 1}', 'say "hi"'),
        ('{"summary": "x"}', ""),
    ],
)
def test_an_unfinished_string_is_read_up_to_what_is_complete(text, value):
    assert partial_string(text, "answer") == value


@pytest.mark.parametrize(
    ("text", "preview"),
    [
        ('{"answer": "Guess', ""),  # no status yet
        ('{"evidence_status": "insufficient", "answer": "Guess', ""),
        ('{"evidence_status": "invented", "answer": "Guess', ""),
        ('{"evidence_status": "supported", "answer": "Fact [S1', "Fact [S1"),
        (
            '{"evidence_status": "general_knowledge_only", "answer": "", '
            '"general_explanation": "A thread',
            "A thread",
        ),
    ],
)
def test_the_preview_waits_for_a_status_with_evidence(text, preview):
    assert answer_preview(text) == preview


def test_think_blocks_are_dropped_even_when_split():
    think = ThinkFilter()
    pieces = ["  <th", "ink>secret", " plan</th", 'ink>{"a', '": 1}']
    assert "".join(think.feed(p) for p in pieces) == '{"a": 1}'
    plain = ThinkFilter()
    assert plain.feed("<") == ""
    assert plain.feed("b>bold") == "<b>bold"


# --- Streaming an answer -----------------------------------------------------------------------


def test_a_streamed_answer_shows_its_text_and_ends_checked():
    model = Streaming(json.dumps(ANSWER))
    previews, answer = _drain(stream_answer("q", [_chunk()], model))
    shown = "".join(p for p in previews if isinstance(p, str))
    assert shown == ANSWER["answer"]
    assert len([p for p in previews if p]) > 3
    assert answer.evidence_status == "supported"
    assert [c.number for c in answer.citations] == [1]
    assert model.generated == 0


def test_an_insufficient_answer_shows_nothing_while_written():
    text = json.dumps({"evidence_status": "insufficient", "answer": "", "source_ids": []})
    previews, answer = _drain(stream_answer("q", [_chunk()], Streaming(text)))
    assert all(p == "" for p in previews)
    assert answer.evidence_status == "insufficient"


def test_a_broken_stream_is_withdrawn_and_asked_again_without_streaming():
    broken = '{"evidence_status": "supported", "answer": "Half an ans'
    model = Streaming(broken, json.dumps(ANSWER))
    previews, answer = _drain(stream_answer("q", [_chunk()], model))
    assert RESTART in previews
    assert model.generated == 1
    assert answer.evidence_status == "supported"


def test_invented_sources_shown_in_the_preview_never_reach_the_saved_answer():
    invented = ANSWER | {"answer": "Made up [S9].", "source_ids": ["S9"]}
    previews, answer = _drain(stream_answer("q", [_chunk()], Streaming(json.dumps(invented))))
    assert "Made up" in "".join(p for p in previews if isinstance(p, str))
    assert answer.evidence_status == "insufficient"
    assert answer.citations == []


# --- Providers ---------------------------------------------------------------------------------


def _sse(*events: dict, done: bool = True) -> bytes:
    lines = [f"data: {json.dumps(e)}\n\n" for e in events]
    return ("".join(lines) + ("data: [DONE]\n\n" if done else "")).encode()


def _local(handler) -> tuple[LocalProvider, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request):
        seen.append(request)
        return handler(request)

    return LocalProvider("http://model/v1", "m", transport=httpx.MockTransport(record)), seen


def _delta(content=None, reasoning=None, finish=None) -> dict:
    delta = {k: v for k, v in (("content", content), ("reasoning_content", reasoning)) if v}
    return {"choices": [{"delta": delta, "finish_reason": finish}]}


def test_local_stream_yields_only_the_answer_text():
    body = _sse(
        _delta(reasoning="secret thoughts"),
        _delta(content='{"a"'),
        _delta(content=": 1}", finish="stop"),
        {"choices": [], "usage": {"total_tokens": 5}},
    )
    provider, seen = _local(lambda r: httpx.Response(200, content=body))
    pieces = list(provider.stream("s", "u", {"type": "object"}))
    assert "".join(pieces) == '{"a": 1}'
    assert "secret" not in "".join(pieces)
    assert json.loads(seen[0].content)["stream"] is True


def test_local_stream_retries_with_fewer_options():
    answers = iter([httpx.Response(422), httpx.Response(200, content=_sse(_delta(content="ok")))])
    provider, seen = _local(lambda r: next(answers))
    assert "".join(provider.stream("s", "u", {"type": "object"})) == "ok"
    assert "response_format" in json.loads(seen[0].content)


def test_local_stream_that_runs_out_of_tokens_is_refused():
    body = _sse(_delta(content='{"answer": "half', finish="length"))
    provider, _ = _local(lambda r: httpx.Response(200, content=body))
    with pytest.raises(AIUnavailable, match="could not finish"):
        list(provider.stream("s", "u"))


def test_local_stream_when_the_server_is_down():
    def fail(request):
        raise httpx.ConnectError("down")

    provider, _ = _local(fail)
    with pytest.raises(AIUnavailable):
        list(provider.stream("s", "u"))


def test_gemini_stream_skips_thoughts():
    def event(*parts, reason=None):
        return {"candidates": [{"content": {"parts": list(parts)}, "finishReason": reason}]}

    body = _sse(event({"text": "hmm", "thought": True}), event({"text": "{}"}, reason="STOP"))
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, content=body)

    provider = GeminiProvider("key", "g", transport=httpx.MockTransport(handler))
    assert "".join(provider.stream("s", "u")) == "{}"
    assert seen[0].url.params["alt"] == "sse"
    assert seen[0].url.path.endswith(":streamGenerateContent")


# --- Through the API ---------------------------------------------------------------------------


def _events(response) -> list[tuple[str, dict]]:
    found = []
    for block in response.text.split("\n\n"):
        lines = [line for line in block.splitlines() if not line.startswith(":")]
        if not lines:
            continue
        name = lines[0].removeprefix("event: ")
        found.append((name, json.loads(lines[1].removeprefix("data: "))))
    return found


def test_the_stream_sends_the_question_text_and_the_checked_reply(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    conversation = junior.post(URL).json()["id"]
    body = {"content": "How do I undo the last commit and keep the changes?"}
    response = junior.post(f"{URL}/{conversation}/messages/stream", json=body)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = _events(response)
    names = [name for name, _ in events]
    assert names[0] == "question" and names[-1] == "reply"
    assert "delta" in names
    reply = events[-1][1]
    assert reply["evidence_status"] == "supported"
    assert reply["sources"][0]["page_or_section"] == "Undoing a commit"
    # The text sent while writing never has clickable sources; the reply is what was saved.
    saved = junior.get(f"{URL}/{conversation}/messages").json()["items"]
    assert [m["id"] for m in saved] == [events[0][1]["id"], reply["id"]]


def test_the_stream_refuses_before_starting(sign_in):
    junior = sign_in("junior1")
    conversation = junior.post(URL).json()["id"]
    junior.patch(f"{URL}/{conversation}", json={"status": "archived"})
    refused = junior.post(f"{URL}/{conversation}/messages/stream", json={"content": "Hi?"})
    assert refused.status_code == 409
    other = sign_in("junior2").post(f"{URL}/{conversation}/messages/stream", json={"content": "x"})
    assert other.status_code == 404


def test_a_failure_while_answering_is_reported_and_the_question_is_kept(sign_in, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(conversations, "answer", broken)
    junior = sign_in("junior1")
    conversation = junior.post(URL).json()["id"]
    response = junior.post(f"{URL}/{conversation}/messages/stream", json={"content": "Hi?"})
    assert [name for name, _ in _events(response)] == ["question", "failed"]
    saved = junior.get(f"{URL}/{conversation}/messages").json()["items"]
    assert [m["content"] for m in saved] == ["Hi?"]


def test_without_a_model_the_stream_ends_with_a_notice(sign_in):
    from app.services.ai.provider import UnconfiguredProvider

    junior = sign_in("junior1")
    conversation = junior.post(URL).json()["id"]
    with registry.override(llm=UnconfiguredProvider("local", "No model.")):
        response = junior.post(f"{URL}/{conversation}/messages/stream", json={"content": "Hi?"})
    name, reply = _events(response)[-1]
    assert (name, reply["kind"]) == ("reply", "ai_not_configured")
