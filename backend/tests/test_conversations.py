import uuid

import pytest
from sqlalchemy import select

from app.models import Message
from app.services import registry
from app.services.ai.provider import AIUnavailable, UnconfiguredProvider
from app.services.rag.vector_store import VectorStoreError
from tests.conftest import MemoryVectorStore, ask

QUESTION = "How do I undo the last commit and keep the changes?"


def test_covered_question_gets_a_cited_answer(add_document, sign_in, db):
    source = add_document()
    result = ask(sign_in("junior1"), QUESTION)
    reply = result["reply"]
    assert reply["sender_type"] == "assistant"
    assert reply["evidence_status"] == "supported"
    assert reply["model_asked"] is True
    assert "git reset --soft" in reply["content"]
    assert "[S1]" in reply["content"]
    assert reply["simulated"] is True
    (citation,) = reply["sources"]
    assert citation["source_title"] == source["title"]
    assert citation["page_or_section"] == "Undoing a commit"
    assert "git reset --soft" in citation["excerpt"]

    facts = db.get(Message, uuid.UUID(reply["id"])).metadata_json
    assert facts["prompt_version"] == "assistant_v5"
    assert facts["provider"] == "fake"
    assert facts["retrieved"][0]["source_id"] == source["id"]


def test_uncovered_question_is_not_answered(add_document, sign_in):
    add_document()
    reply = ask(sign_in("junior1"), "When does the cafeteria open?")["reply"]
    assert reply["evidence_status"] == "insufficient"
    # The model was asked, but the reply is a fixed text, and the page says that no document fits.
    assert reply["no_internal_source"] is True
    assert reply["sources"] == []
    assert "senior employee" in reply["content"]


def test_unapproved_document_is_never_used(add_document, sign_in):
    add_document(approve=False)
    assert ask(sign_in("junior1"), QUESTION)["reply"]["evidence_status"] == "insufficient"


def test_conversation_is_saved_and_listed(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    conversation_id = ask(junior, QUESTION)["conversation_id"]
    listed = junior.get("/api/v1/conversations").json()
    assert listed["total"] == 1
    assert listed["items"][0]["title"] == QUESTION
    messages = junior.get(f"/api/v1/conversations/{conversation_id}/messages").json()
    assert [m["sender_type"] for m in messages["items"]] == ["user", "assistant"]
    assert messages["items"][1]["sources"][0]["citation_number"] == 1


@pytest.mark.parametrize("other", ["junior2", "mentor1", "reviewer", "admin"])
def test_nobody_else_can_reach_a_conversation(sign_in, other):
    conversation_id = ask(sign_in("junior1"), QUESTION)["conversation_id"]
    stranger = sign_in(other)
    url = f"/api/v1/conversations/{conversation_id}"
    assert stranger.get(url).status_code == 404
    assert stranger.get(f"{url}/messages").status_code == 404
    assert stranger.post(f"{url}/messages", json={"content": "hello"}).status_code == 404
    assert stranger.get("/api/v1/conversations").json() == {"items": [], "total": 0}


@pytest.mark.parametrize(
    ("content", "code"),
    [("", "VALIDATION_ERROR"), ("   ", "VALIDATION_ERROR"), ("x" * 4001, "QUESTION_TOO_LONG")],
)
def test_question_length_is_checked(sign_in, content, code):
    junior = sign_in("junior1")
    conversation = junior.post("/api/v1/conversations").json()
    response = junior.post(
        f"/api/v1/conversations/{conversation['id']}/messages", json={"content": content}
    )
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == code
    assert error["details"][0]["field"] == "content"


class _Down:
    name, model, mode = "local", "qwen4", "live"

    def generate(self, *_args):
        raise AIUnavailable("The AI assistant is not available right now.", diagnostic="test")

    def is_reachable(self) -> bool:
        return False


def test_outage_is_admitted_and_the_question_is_kept(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    with registry.override(llm=_Down()):
        result = ask(junior, QUESTION)
    assert result["reply"]["sender_type"] == "system"
    assert result["reply"]["kind"] == "ai_unavailable"
    assert result["reply"]["sources"] == []
    url = f"/api/v1/conversations/{result['conversation_id']}/messages"
    assert junior.get(url).json()["items"][0]["content"] == QUESTION


def test_limited_mode_explains_itself(add_document, sign_in):
    add_document()
    unconfigured = UnconfiguredProvider("local", "The AI assistant has not been set up yet.")
    with registry.override(llm=unconfigured):
        junior = sign_in("junior1")
        assert junior.get("/api/v1/ai/status").json()["mode"] == "not_configured"
        reply = ask(junior, QUESTION)["reply"]
    assert reply["kind"] == "ai_not_configured"
    assert "has not been set up" in reply["content"]


def test_search_outage_is_admitted(add_document, sign_in):
    class Broken(MemoryVectorStore):
        def search(self, *_args):
            raise VectorStoreError("internal")

    add_document()
    with registry.override(vector_store=Broken()):
        reply = ask(sign_in("junior1"), QUESTION)["reply"]
    assert reply["kind"] == "ai_unavailable"
    assert "internal" not in reply["content"]


def test_messages_are_paged_from_the_newest(sign_in, db):
    junior = sign_in("junior1")
    conversation_id = ask(junior, "first question")["conversation_id"]
    url = f"/api/v1/conversations/{conversation_id}/messages"
    junior.post(url, json={"content": "second question"})
    page = junior.get(url, params={"limit": 2}).json()
    assert page["total"] == 4
    assert page["items"][0]["content"] == "second question"
    assert len(db.scalars(select(Message)).all()) == 4
