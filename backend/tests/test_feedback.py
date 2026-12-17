"""Slice 2.9: rating and reporting AI answers, and the reviewers' list of reported answers."""

from app.services import registry
from tests.conftest import ask
from tests.test_follow_ups import Recording, Unsure, _ask, _start

API = "/api/v1"
QUESTION = "How do I undo the last commit and keep the changes?"


def _answer(junior, question: str = QUESTION) -> dict:
    return ask(junior, question)


def _messages(client, conversation_id: str) -> list[dict]:
    return client.get(f"{API}/conversations/{conversation_id}/messages").json()["items"]


def test_the_asker_can_rate_an_answer_and_change_the_rating(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    asked = _answer(junior)
    url = f"{API}/messages/{asked['reply']['id']}/feedback"

    helpful = junior.post(url, json={"rating": "helpful", "reason": "kept only when not helpful"})
    assert helpful.status_code == 200
    assert helpful.json() == {"rating": "helpful", "reason": None}

    changed = junior.post(url, json={"rating": "not_helpful", "reason": "  It did not work.  "})
    assert changed.json() == {"rating": "not_helpful", "reason": "It did not work."}

    reply = _messages(junior, asked["conversation_id"])[-1]
    assert reply["feedback"] == {"rating": "not_helpful", "reason": "It did not work."}
    assert reply["report"] is None


def test_only_the_asker_can_rate_or_report_and_only_ai_answers(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    asked = _answer(junior)
    reply_id, question_id = asked["reply"]["id"], asked["question"]["id"]

    for name in ("junior2", "mentor1", "reviewer", "admin"):
        other = sign_in(name)
        rated = other.post(f"{API}/messages/{reply_id}/feedback", json={"rating": "helpful"})
        reported = other.post(f"{API}/messages/{reply_id}/report", json={"reason": "unsafe"})
        assert rated.status_code == reported.status_code == 404, name

    question = junior.post(f"{API}/messages/{question_id}/feedback", json={"rating": "helpful"})
    assert question.status_code == 409
    assert question.json()["error"]["code"] == "NOT_AN_ANSWER"
    invalid = junior.post(f"{API}/messages/{reply_id}/report", json={"reason": "boring"})
    assert invalid.status_code == 422


def test_a_report_shares_only_that_question_and_answer_with_reviewers(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    conversation = _start(junior)
    _ask(junior, conversation, "My private earlier question about git?")
    second = _ask(junior, conversation, QUESTION)
    url = f"{API}/messages/{second['reply']['id']}/report"

    reported = junior.post(url, json={"reason": "outdated", "details": "We use main now."})
    assert reported.status_code == 201
    assert reported.json()["reason"] == "outdated"
    again = junior.post(url, json={"reason": "unsafe"})
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "ALREADY_REPORTED"
    assert _messages(junior, conversation)[-1]["report"]["details"] == "We use main now."

    page = sign_in("reviewer").get(f"{API}/reports")
    assert page.status_code == 200
    body = page.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert item["question"] == QUESTION
    assert item["answer"]["content"] == second["reply"]["content"]
    assert item["answer"]["sources"][0]["source_title"]
    assert (item["reason"], item["details"], item["status"]) == (
        "outdated",
        "We use main now.",
        "open",
    )
    # Nothing else from the conversation, and nothing about who reported it (D15).
    text = page.text
    assert "My private earlier question" not in text
    for secret in ("junior1", "conversation", "Junior", "reporter"):
        assert secret not in text


def test_the_reported_copy_stays_when_the_conversation_changes(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    asked = _answer(junior)
    junior.post(f"{API}/messages/{asked['reply']['id']}/report", json={"reason": "inaccurate"})
    junior.patch(f"{API}/conversations/{asked['conversation_id']}", json={"status": "archived"})
    item = sign_in("reviewer").get(f"{API}/reports").json()["items"][0]
    assert item["question"] == QUESTION


def test_reporting_is_audited_without_message_text(add_document, sign_in, db):
    from sqlalchemy import select

    from app.models import AuditLog

    add_document()
    junior = sign_in("junior1")
    asked = _answer(junior)
    junior.post(f"{API}/messages/{asked['reply']['id']}/report", json={"reason": "unsafe"})
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "answer.reported"))
    assert entry is not None
    assert QUESTION not in str(entry.__dict__)


def test_not_helpful_answers_count_towards_the_mentor_recommendation(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    conversation = _start(junior)
    for question in (QUESTION, "And how do I undo it if I already pushed?"):
        reply = _ask(junior, conversation, question)["reply"]
        assert reply["evidence_status"] == "supported"
        junior.post(f"{API}/messages/{reply['id']}/feedback", json={"rating": "not_helpful"})
    with registry.override(llm=Unsure()):
        reply = _ask(junior, conversation, "Question three?")["reply"]
    assert "You have asked 3 times in a row without a clear answer." in reply["escalation_reasons"]


def test_a_helpful_rating_does_not_count(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    conversation = _start(junior)
    reply = _ask(junior, conversation, QUESTION)["reply"]
    junior.post(f"{API}/messages/{reply['id']}/feedback", json={"rating": "helpful"})
    with registry.override(llm=Unsure()):
        _ask(junior, conversation, "Question two?")
        reply = _ask(junior, conversation, "Question three?")["reply"]
    assert not any("times in a row" in r for r in reply["escalation_reasons"])


def test_the_model_is_told_which_answer_did_not_help(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    conversation = _start(junior)
    reply = _ask(junior, conversation, QUESTION)["reply"]
    junior.post(f"{API}/messages/{reply['id']}/report", json={"reason": "inaccurate"})
    model = Recording()
    with registry.override(llm=model):
        _ask(junior, conversation, "Is there another way?")
    assert "(The user said this answer did not help.)" in model.prompts[-1]
