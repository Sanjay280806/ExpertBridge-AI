"""Slice 2.5: every evidence status, the §13.2 fields, and the Gemini provider."""

import json
import uuid
from pathlib import Path

import httpx
import pytest

from app.core.config import get_settings
from app.services import registry
from app.services.ai.answering import (
    ANSWER_SCHEMA,
    INSUFFICIENT_EVIDENCE,
    NEEDS_DETAIL,
    ModelAnswer,
    answer_question,
)
from app.services.ai.evaluation import Question, QuestionResult, _ask, load_questions
from app.services.ai.gemini_provider import GeminiProvider
from app.services.ai.provider import AIUnavailable, LLMResult, UnconfiguredProvider
from app.services.rag.retrieval import RetrievedChunk
from tests.conftest import ask, escalate

DEPLOY_A = uuid.uuid4()
DEPLOY_B = uuid.uuid4()


def _chunk(text: str = "Deploy from Monday to Thursday.", source_id: uuid.UUID | None = None):
    return RetrievedChunk(uuid.uuid4(), source_id or uuid.uuid4(), "Policy", "Days", text, 0.8)


class Scripted:
    name, model, mode = "scripted", "test", "live"

    def __init__(self, answer: dict) -> None:
        self.text = json.dumps(answer)

    def generate(self, system, user, json_schema=None) -> LLMResult:
        return LLMResult(self.text, self.name, self.model)

    def is_reachable(self) -> bool:
        return True


def _model(**fields) -> Scripted:
    answer = {"answer": "", "evidence_status": "insufficient", "source_ids": []}
    return Scripted(answer | fields)


# --- The five statuses -------------------------------------------------------------------------


def test_supported_answer_keeps_its_summary_and_next_steps():
    model = _model(
        answer="Deploy from Monday to Thursday [S1].",
        evidence_status="supported",
        source_ids=["S1"],
        summary="Deployments run Monday to Thursday [S1].",
        suggested_next_steps=["Check the calendar [S1]", "", "Ask the on-call developer"],
        risk_level="medium",
    )
    result = answer_question("When can I deploy?", [_chunk()], model)
    assert result.evidence_status == "supported"
    assert result.summary == "Deployments run Monday to Thursday."
    assert result.suggested_next_steps == ("Check the calendar", "Ask the on-call developer")
    assert result.risk_level == "medium"
    assert result.needs_clarification is False


def test_partially_supported_answer_keeps_company_facts_and_general_text_apart():
    model = _model(
        answer="Deploy from Monday to Thursday [S1]. The documents do not cover holidays.",
        general_explanation="A deployment window lowers risk [S1].",
        evidence_status="partially_supported",
        source_ids=["S1"],
    )
    result = answer_question("q", [_chunk()], model)
    assert result.evidence_status == "partially_supported"
    assert "[S1]" in result.text
    # General text never carries a company source.
    assert result.general_explanation == "A deployment window lowers risk."


def test_conflicting_answer_needs_two_different_documents():
    chunks = [_chunk("No Friday.", DEPLOY_A), _chunk("Friday until 14:00.", DEPLOY_B)]
    model = _model(
        answer="One says no [S1], the other says until 14:00 [S2].",
        evidence_status="conflicting",
        source_ids=["S1", "S2"],
    )
    result = answer_question("Friday?", chunks, model)
    assert result.evidence_status == "conflicting"
    assert {c.chunk.source_id for c in result.citations} == {DEPLOY_A, DEPLOY_B}

    one_document = [_chunk("No Friday.", DEPLOY_A), _chunk("Friday until 14:00.", DEPLOY_A)]
    assert answer_question("Friday?", one_document, model).evidence_status == (
        "partially_supported"
    )


def test_general_knowledge_is_shown_as_such_without_company_sources():
    model = _model(
        answer="",
        general_explanation="A thread runs inside a process [S1].",
        evidence_status="general_knowledge_only",
        source_ids=["S1"],
    )
    result = answer_question("What is a thread?", [_chunk()], model)
    assert result.evidence_status == "general_knowledge_only"
    assert result.text == "A thread runs inside a process."
    assert (result.citations, result.general_explanation) == ([], "")


def test_empty_general_knowledge_becomes_insufficient():
    model = _model(evidence_status="general_knowledge_only")
    result = answer_question("q", [_chunk()], model)
    assert (result.evidence_status, result.text) == ("insufficient", INSUFFICIENT_EVIDENCE)


def test_insufficient_answer_uses_the_fixed_text_even_if_the_model_wrote_one():
    model = _model(answer="Probably Fridays are fine.", summary="Fridays are fine.")
    result = answer_question("q", [_chunk()], model)
    assert (result.text, result.summary) == (INSUFFICIENT_EVIDENCE, "")


# --- Checks against the model ------------------------------------------------------------------


@pytest.mark.parametrize("status", ["supported", "partially_supported", "conflicting"])
def test_invented_sources_never_reach_the_user(status):
    model = _model(
        answer="Our policy says Friday [S7].",
        evidence_status=status,
        source_ids=["S7"],
        summary="Friday is allowed.",
        general_explanation="Deploy anytime.",
        suggested_next_steps=["Deploy now"],
    )
    result = answer_question("q", [_chunk()], model)
    assert (result.evidence_status, result.text) == ("insufficient", INSUFFICIENT_EVIDENCE)
    assert result.citations == []
    # Nothing else the model wrote is kept, because it may repeat the invented claim.
    assert (result.summary, result.general_explanation, result.suggested_next_steps) == ("", "", ())


def test_clarifying_question_replaces_the_refusal_text():
    model = _model(needs_clarification=True, clarifying_question="Which environment do you mean?")
    result = answer_question("How do I connect?", [_chunk()], model)
    assert result.text == NEEDS_DETAIL
    assert result.clarifying_question == "Which environment do you mean?"
    assert result.needs_clarification is True


def test_clarifying_flag_without_a_question_is_ignored():
    result = answer_question("q", [_chunk()], _model(needs_clarification=True))
    assert result.needs_clarification is False
    assert result.text == INSUFFICIENT_EVIDENCE


def test_long_lists_and_texts_are_cut():
    model = _model(
        answer="Fine [S1].",
        evidence_status="supported",
        source_ids=["S1"],
        summary="x" * 1000,
        suggested_next_steps=[f"Step {n}" for n in range(9)],
    )
    result = answer_question("q", [_chunk()], model)
    assert len(result.suggested_next_steps) == 4
    assert len(result.summary) == 300


def test_escalation_reason_is_kept_only_with_a_recommendation():
    supported = {"answer": "x [S1]", "evidence_status": "supported", "source_ids": ["S1"]}
    result = answer_question("q", [_chunk()], _model(**supported, escalation_reason="Risky"))
    assert (result.recommend_escalation, result.escalation_reason) == (False, None)
    model = _model(
        recommend_escalation=True, escalation_reason="Production data", risk_level="high"
    )
    result = answer_question("q", [_chunk()], model)
    assert (result.recommend_escalation, result.escalation_reasons[-1]) == (True, "Production data")
    assert result.risk_level == "high"


def test_an_answer_in_the_old_short_format_is_still_read():
    parsed = ModelAnswer.model_validate(
        {"answer": "x", "evidence_status": "supported", "source_ids": ["S1"]}
    )
    assert (parsed.risk_level, parsed.suggested_next_steps) == ("low", [])


def test_an_unknown_status_or_risk_is_rejected():
    with pytest.raises(AIUnavailable):
        answer_question("q", [_chunk()], _model(evidence_status="verified"))
    with pytest.raises(AIUnavailable):
        answer_question("q", [_chunk()], _model(risk_level="none"))


def test_schema_lists_every_field_the_model_must_return():
    assert set(ANSWER_SCHEMA["required"]) == set(ModelAnswer.model_fields)
    assert ANSWER_SCHEMA["properties"]["evidence_status"]["enum"] == [
        "supported",
        "partially_supported",
        "insufficient",
        "conflicting",
        "general_knowledge_only",
    ]


# --- Through the API ---------------------------------------------------------------------------


def test_answer_fields_are_saved_shown_and_shared_with_a_ticket(add_document, sign_in):
    source = add_document()
    model = _model(
        answer="Use git reset --soft HEAD~1 [S1].",
        evidence_status="supported",
        source_ids=["S1"],
        summary="Undo the commit and keep the changes.",
        general_explanation="A soft reset moves the branch pointer only.",
        suggested_next_steps=["Run git status"],
        # The model cannot change what is shown as the source.
        sources=[{"title": "Invented title", "excerpt": "Invented"}],
    )
    junior = sign_in("junior1")
    with registry.override(llm=model):
        reply = ask(junior, "How do I undo the last commit?")["reply"]
    assert reply["evidence_status"] == "supported"
    assert reply["summary"] == "Undo the commit and keep the changes."
    assert reply["general_explanation"] == "A soft reset moves the branch pointer only."
    assert reply["suggested_next_steps"] == ["Run git status"]
    assert (reply["risk_level"], reply["no_internal_source"]) == ("low", False)
    (citation,) = reply["sources"]
    assert citation["source_title"] == source["title"]
    assert "Invented" not in citation["excerpt"]

    ticket = escalate(junior, reply["id"])
    shared = sign_in("mentor1").get(f"/api/v1/tickets/{ticket['id']}").json()
    answer = shared["shared_context"]["messages"][-1]["answer"]
    assert answer["summary"] == reply["summary"]
    assert answer["suggested_next_steps"] == ["Run git status"]


def test_no_internal_source_is_reported_with_general_knowledge(add_document, sign_in):
    add_document()
    model = _model(
        general_explanation="A process has its own memory; threads share it.",
        evidence_status="general_knowledge_only",
    )
    with registry.override(llm=model):
        reply = ask(sign_in("junior1"), "What is the difference between a process and a thread?")
    reply = reply["reply"]
    assert reply["evidence_status"] == "general_knowledge_only"
    assert reply["no_internal_source"] is True
    assert reply["content"] == "A process has its own memory; threads share it."
    assert reply["sources"] == []


# --- Evaluation --------------------------------------------------------------------------------


def test_evaluation_file_has_conflicting_and_general_cases():
    questions = load_questions(Path("/srv/data/evaluation/questions.json")).questions
    statuses = {q.expected_status for q in questions if isinstance(q.expected_status, str)}
    assert statuses == {"conflicting", "general_knowledge_only"}
    assert all(q.also_expected for q in questions if q.expected_status == "conflicting")


def test_evaluation_checks_the_expected_status_and_every_document():
    chunks = [_chunk("No Friday.", DEPLOY_A), _chunk("Friday until 14:00.", DEPLOY_B)]
    files = {DEPLOY_A: "a.md", DEPLOY_B: "b.md"}
    question = Question(
        "c", "Friday?", "a.md", expected_status="conflicting", also_expected=["b.md"]
    )
    both = _model(
        answer="No [S1]; yes [S2].", evidence_status="conflicting", source_ids=["S1", "S2"]
    )
    one = _model(answer="No [S1].", evidence_status="supported", source_ids=["S1"])
    for model, ok in ((both, True), (one, False)):
        result = QuestionResult("c", "a.md", None, 0.8, 1, False)
        _ask(result, question, chunks, model, files)
        assert result.ok is ok


# --- Gemini ------------------------------------------------------------------------------------


def _gemini(handler) -> tuple[GeminiProvider, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    provider = GeminiProvider("secret-key", "gemini-test", transport=httpx.MockTransport(record))
    return provider, seen


def _candidate(*parts: dict, reason: str = "STOP") -> httpx.Response:
    return httpx.Response(
        200, json={"candidates": [{"content": {"parts": list(parts)}, "finishReason": reason}]}
    )


def test_gemini_sends_the_key_in_a_header_and_skips_reasoning():
    provider, seen = _gemini(
        lambda r: _candidate({"text": "thinking...", "thought": True}, {"text": '{"a": 1}'})
    )
    result = provider.generate("system", "user", ANSWER_SCHEMA)
    assert (result.text, result.provider, result.model) == ('{"a": 1}', "gemini", "gemini-test")
    (request,) = seen
    assert request.headers["x-goog-api-key"] == "secret-key"
    assert "secret-key" not in str(request.url)
    assert request.url.path.endswith("/models/gemini-test:generateContent")
    body = json.loads(request.content)
    config = body["generationConfig"]
    assert config["responseJsonSchema"] == ANSWER_SCHEMA
    assert config["thinkingConfig"]["includeThoughts"] is False
    assert body["systemInstruction"]["parts"][0]["text"] == "system"


def test_gemini_retries_with_fewer_options_when_they_are_rejected():
    answers = iter([httpx.Response(400), httpx.Response(400), _candidate({"text": "ok"})])
    provider, seen = _gemini(lambda r: next(answers))
    assert provider.generate("s", "u", {"type": "object"}).text == "ok"
    last = json.loads(seen[-1].content)["generationConfig"]
    assert "thinkingConfig" not in last and "responseJsonSchema" not in last


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(429), "many other questions"),
        (httpx.Response(500), "not available"),
        (httpx.Response(200, json={"candidates": []}), "not available"),
        (_candidate({"text": '{"answer'}, reason="MAX_TOKENS"), "could not finish"),
        (_candidate(reason="SAFETY"), "not available"),
    ],
)
def test_gemini_problems_become_safe_messages(response, message):
    provider, _ = _gemini(lambda r: response)
    with pytest.raises(AIUnavailable) as caught:
        provider.generate("s", "u")
    assert message in caught.value.message


def test_gemini_connection_failure_is_reported():
    def fail(request):
        raise httpx.ConnectError("down")

    provider, _ = _gemini(fail)
    with pytest.raises(AIUnavailable):
        provider.generate("s", "u")
    assert provider.is_reachable() is False


def test_registry_builds_gemini_only_with_a_key_and_model(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    get_settings.cache_clear()
    registry._build_llm.cache_clear()
    try:
        assert isinstance(registry._build_llm(), UnconfiguredProvider)
        monkeypatch.setenv("GEMINI_API_KEY", "secret-key")
        get_settings.cache_clear()
        registry._build_llm.cache_clear()
        built = registry._build_llm()
        assert isinstance(built, GeminiProvider)
        assert built.model == "gemini-test"
    finally:
        get_settings.cache_clear()
        registry._build_llm.cache_clear()
