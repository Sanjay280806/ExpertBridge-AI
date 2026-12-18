"""Slice 4.7: reviewers check reported AI answers, without access to the conversation (D15)."""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from app.models import (
    AIAnswerReview,
    AnswerReport,
    AuditLog,
    Message,
    Notification,
    NotificationPreference,
)
from app.services.ai.evaluation import load_questions
from tests.conftest import ask, escalate
from tests.test_article_editor import _approved, _draft, _submit
from tests.test_articles import _count, _error
from tests.test_follow_ups import _ask, _start

API = "/api/v1"
QUESTION = "How do I undo the last commit and keep the changes?"
PRIVATE = "My private earlier question about git?"
REVIEW = {
    "verdict": "partially_correct",
    "corrected_answer": "Run `git reset --soft HEAD~1`, and only before you push.",
    "explanation": "It must say that this is only for commits that are not pushed.",
    "suitable_for_reuse": True,
}


# --- Helpers -----------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _guide(add_document) -> None:
    add_document()


def _report(client, message_id: str, reason: str = "inaccurate") -> None:
    response = client.post(f"{API}/messages/{message_id}/report", json={"reason": reason})
    assert response.status_code == 201, response.text


def _reported(client, question: str = QUESTION) -> dict:
    """A question whose answer the employee reports."""
    asked = ask(client, question)
    _report(client, asked["reply"]["id"])
    return asked


def _reports(client, status: str = "open") -> list[dict]:
    response = client.get(f"{API}/reports", params={"status": status})
    assert response.status_code == 200, response.text
    return response.json()["items"]


def _review(client, report: dict, **fields):
    """As the interface sends it: with the latest review that the reviewer saw."""
    seen = {"seen_review_id": report["review"]["id"] if report["review"] else None}
    return client.post(f"{API}/reports/{report['id']}/review", json=REVIEW | seen | fields)


def _answer(client, asked: dict) -> dict:
    """The answer as the person who asked sees it in the chat."""
    page = client.get(f"{API}/conversations/{asked['conversation_id']}/messages").json()
    return next(item for item in page["items"] if item["id"] == asked["reply"]["id"])


# --- The Done-when line ------------------------------------------------------------------------


def test_a_reported_answer_is_reviewed_and_labelled_without_the_conversation(sign_in, users):
    """Done when: a reported answer is reviewed and labelled without giving the reviewer access to
    the conversation."""
    junior, reviewer = sign_in("junior1"), sign_in("reviewer")
    conversation = _start(junior)
    _ask(junior, conversation, PRIVATE)
    asked = {"conversation_id": conversation, **_ask(junior, conversation, QUESTION)}
    _report(junior, asked["reply"]["id"])
    assert _answer(junior, asked)["review_label"] == "ai_generated"

    (report,) = _reports(reviewer)
    assert (report["question"], report["review"]) == (QUESTION, None)
    saved = _review(reviewer, report)
    assert saved.status_code == 200, saved.text
    closed = saved.json()
    assert (closed["id"], closed["status"]) == (report["id"], "closed")
    assert closed["review"]["reviewer"]["name"] == users["reviewer"].name
    assert closed["review"]["label"] == "human_corrected"
    assert {name: closed["review"][name] for name in REVIEW} == REVIEW
    assert _reports(reviewer) == []
    assert _reports(reviewer, "closed") == [closed]

    # The reviewer still knows nothing about the conversation or who reported the answer.
    secrets = (
        PRIVATE,
        conversation,
        asked["reply"]["id"],
        "conversation",
        "reporter",
        "message_id",
    )
    for secret in (*secrets, users["junior1"].name, str(users["junior1"].id)):
        assert secret not in saved.text
    for path in (conversation, f"{conversation}/messages"):
        assert reviewer.get(f"{API}/conversations/{path}").status_code == 404

    # The employee sees the review under the answer, which the AI wrote and nobody changed.
    answer = _answer(junior, asked)
    assert answer["review_label"] == "human_corrected"
    assert answer["human_review"] == {
        "verdict": REVIEW["verdict"],
        "corrected_answer": REVIEW["corrected_answer"],
        "explanation": REVIEW["explanation"],
        "reviewer_name": users["reviewer"].name,
        "created_at": closed["review"]["created_at"],
        "ticket_id": None,
        "ticket_number": None,
        "label": "human_corrected",
    }
    assert answer["content"] == asked["reply"]["content"]
    others = junior.get(f"{API}/conversations/{conversation}/messages").json()["items"]
    assert [item["review_label"] for item in others] == [
        None,
        "ai_generated",
        None,
        "human_corrected",
    ]


# --- Who may review, and what ------------------------------------------------------------------


def test_only_reviewers_review_reports(sign_in, db):
    _reported(sign_in("junior1"))
    (report,) = _reports(sign_in("reviewer"))
    for name in ("junior1", "junior2", "mentor1", "admin"):
        client = sign_in(name)
        assert _review(client, report).status_code == 403, name
        assert client.get(f"{API}/reports", params={"status": "closed"}).status_code == 403, name
    assert _count(db, AIAnswerReview) == 0


def test_an_unknown_report_is_not_found(sign_in):
    nothing = {"id": str(uuid.uuid4()), "review": None}
    assert _error(_review(sign_in("reviewer"), nothing)) == (404, "NOT_FOUND")


@pytest.mark.parametrize(
    "fields",
    [
        {"corrected_answer": None},
        {"corrected_answer": "  "},
        {"explanation": None},
        {"verdict": "insufficient", "explanation": ""},
        {"verdict": "wrong"},
        {"corrected_answer": "x" * 8001},
        {"explanation": "x" * 4001},
    ],
)
def test_a_review_follows_the_same_rules_as_one_of_a_mentor(sign_in, db, fields):
    reviewer = sign_in("reviewer")
    _reported(sign_in("junior1"))
    (report,) = _reports(reviewer)
    assert _review(reviewer, report, **fields).status_code == 422
    assert [item["status"] for item in _reports(reviewer)] == ["open"]


def test_a_correct_answer_is_confirmed(sign_in):
    junior, reviewer = sign_in("junior1"), sign_in("reviewer")
    asked = _reported(junior)
    (report,) = _reports(reviewer)
    saved = _review(reviewer, report, verdict="correct", explanation=None).json()
    assert (saved["review"]["corrected_answer"], saved["review"]["explanation"]) == (None, None)
    assert _answer(junior, asked)["review_label"] == "human_reviewed"


# --- Reviewing again, and two reviewers --------------------------------------------------------


def test_a_review_can_be_corrected_and_the_latest_one_counts(sign_in, db):
    junior, reviewer = sign_in("junior1"), sign_in("reviewer")
    asked = _reported(junior)
    first = _review(reviewer, _reports(reviewer)[0]).json()
    second = _review(reviewer, first, verdict="correct", explanation="It was right.")
    assert second.status_code == 200, second.text
    assert second.json()["status"] == "closed"
    assert _count(db, AIAnswerReview) == 2, "the first one is kept"
    (listed,) = _reports(reviewer, "closed")
    assert listed["review"] == second.json()["review"]
    assert _answer(junior, asked)["human_review"]["explanation"] == "It was right."


def test_nobody_replaces_a_review_that_they_have_not_seen(sign_in, db):
    reviewer = sign_in("reviewer")
    _reported(sign_in("junior1"))
    (report,) = _reports(reviewer)
    first = _review(reviewer, report).json()
    assert _error(_review(reviewer, report)) == (409, "ALREADY_REVIEWED")
    _review(reviewer, first, explanation="Again.")
    assert _error(_review(reviewer, first)) == (409, "ALREADY_REVIEWED")
    assert _count(db, AIAnswerReview) == 2


def test_two_reviewers_at_once(sign_in, db):
    tabs = [sign_in("reviewer") for _ in range(4)]
    _reported(sign_in("junior1"))
    (report,) = _reports(tabs[0])
    with ThreadPoolExecutor(4) as pool:
        found = sorted(pool.map(lambda tab: _review(tab, report).status_code, tabs))
    assert found == [200, 409, 409, 409]
    assert _count(db, AIAnswerReview) == 1
    assert _count(db, Notification, Notification.type == "answer_reviewed") == 1


# --- What the person who asked sees ------------------------------------------------------------


def test_the_latest_review_counts_whoever_wrote_it(sign_in):
    """The mentor of a ticket and a reviewer can both look at the same answer."""
    junior, reviewer, meera = sign_in("junior1"), sign_in("reviewer"), sign_in("mentor1")
    asked = _reported(junior)
    _review(reviewer, _reports(reviewer)[0])
    ticket = escalate(junior, asked["reply"]["id"])
    assert meera.post(f"{API}/tickets/{ticket['id']}/claim").status_code == 200
    by_mentor = REVIEW | {"ticket_id": ticket["id"], "explanation": "From the mentor."}
    url = f"{API}/messages/{asked['reply']['id']}/review"
    assert meera.post(url, json=by_mentor).status_code == 201
    review = _answer(junior, asked)["human_review"]
    assert (review["explanation"], review["ticket_id"]) == ("From the mentor.", ticket["id"])

    _review(reviewer, _reports(reviewer, "closed")[0], explanation="From the reviewer.")
    review = _answer(junior, asked)["human_review"]
    assert (review["explanation"], review["ticket_id"]) == ("From the reviewer.", None)
    # The mentor only learns about reviews on the ticket, not about the report.
    seen = meera.get(f"{API}/tickets/{ticket['id']}")
    assert [item["explanation"] for item in seen.json()["answer_reviews"]] == ["From the mentor."]
    assert "From the reviewer." not in seen.text


def test_the_employee_is_told_and_the_notification_opens_the_chat(sign_in, db, users):
    junior, reviewer = sign_in("junior1"), sign_in("reviewer")
    asked = _reported(junior)
    _review(reviewer, _reports(reviewer)[0])
    (item,) = db.scalars(select(Notification).where(Notification.type == "answer_reviewed"))
    assert item.recipient_user_id == users["junior1"].id
    assert (item.target_type, str(item.target_id)) == ("conversation", asked["conversation_id"])
    assert users["reviewer"].name in item.body
    listed = junior.get(f"{API}/notifications").json()["items"][0]
    assert (listed["type"], listed["target_type"]) == ("answer_reviewed", "conversation")
    texts = item.title + item.body
    for secret in (QUESTION, REVIEW["corrected_answer"], REVIEW["explanation"], "artially"):
        assert secret not in texts


def test_who_gets_no_notification(sign_in, db, users):
    """Somebody who switched it off, and a reviewer who reported the answer themselves."""
    junior, reviewer = sign_in("junior1"), sign_in("reviewer")
    db.add(
        NotificationPreference(
            user_id=users["junior1"].id, preference_key="answer_reviewed", enabled=False
        )
    )
    db.commit()
    _reported(junior)
    _reported(reviewer)
    for report in _reports(reviewer):
        assert _review(reviewer, report).status_code == 200
    assert _count(db, Notification) == 0


def test_a_report_outlives_its_answer_and_its_reporter(sign_in, db):
    """For example after a conversation was deleted. The copied question and answer are enough."""
    reviewer = sign_in("reviewer")
    asked = _reported(sign_in("junior1"))
    db.execute(update(AnswerReport).values(reporter_user_id=None))
    db.execute(delete(Message).where(Message.id == uuid.UUID(asked["reply"]["id"])))
    db.commit()
    (report,) = _reports(reviewer)
    assert report["question"] == QUESTION
    assert _review(reviewer, report).status_code == 200
    review = db.scalars(select(AIAnswerReview)).one()
    assert (review.message_id, str(review.report_id)) == (None, report["id"])
    assert _count(db, Notification) == 0


# --- What is left behind -----------------------------------------------------------------------


def test_the_audit_log_names_the_report_and_never_the_text(sign_in, db, users):
    reviewer = sign_in("reviewer")
    _reported(sign_in("junior1"))
    (report,) = _reports(reviewer)
    saved = _review(reviewer, report).json()
    entry = db.scalars(select(AuditLog).where(AuditLog.action == "answer.reviewed")).one()
    assert (entry.actor_user_id, str(entry.entity_id)) == (
        users["reviewer"].id,
        saved["review"]["id"],
    )
    assert entry.metadata_json == {"report": report["id"], "verdict": REVIEW["verdict"]}


def test_a_review_belongs_to_a_ticket_or_to_a_report(sign_in, db):
    reviewer = sign_in("reviewer")
    _reported(sign_in("junior1"))
    _review(reviewer, _reports(reviewer)[0])
    ticket = escalate(sign_in("junior1"))["id"]
    for both_or_none in ({"ticket_id": uuid.UUID(ticket)}, {"report_id": None}):
        with pytest.raises(IntegrityError):
            db.execute(update(AIAnswerReview).values(**both_or_none))
        db.rollback()


# --- The reviewer's part of the home page ------------------------------------------------------


def _home(client) -> dict | None:
    response = client.get(f"{API}/dashboard")
    assert response.status_code == 200, response.text
    return response.json()["reviewer"]


def test_the_home_page_shows_what_waits_for_a_reviewer(sign_in):
    reviewer, meera = sign_in("reviewer"), sign_in("mentor1")
    nothing = {"items": [], "total": 0}
    assert _home(reviewer) == {
        "ratings": {"helpful": 0, "not_helpful": 0},
        "awaiting_review": nothing,
        "reported_articles": 0,
    }
    for name, rating in (
        ("junior1", "helpful"),
        ("junior2", "helpful"),
        ("mentor2", "not_helpful"),
    ):
        client = sign_in(name)
        reply = ask(client, QUESTION)["reply"]["id"]
        url = f"{API}/messages/{reply}/feedback"
        body = {"rating": rating, "reason": "A private reason"}
        assert client.post(url, json=body).status_code == 200
    waiting = [_submit(meera, _draft(meera, title=f"Article {n}")) for n in range(6)]
    _submit(reviewer, _draft(reviewer, title="By the reviewer"))
    in_use = _approved(sign_in, title="In use")
    for name in ("junior1", "junior2"):  # two reports of one article
        body = {"reason": "outdated", "comment": "It is old."}
        url = f"{API}/knowledge/articles/{in_use['id']}/flag"
        assert sign_in(name).post(url, json=body).status_code == 201

    panel = _home(reviewer)
    assert panel["ratings"] == {"helpful": 2, "not_helpful": 1}
    assert panel["reported_articles"] == 1
    assert panel["awaiting_review"]["total"] == 7
    listed = [item["id"] for item in panel["awaiting_review"]["items"]]
    assert listed == [article["id"] for article in waiting[:5]], "the longest waiting first"
    assert "private reason" not in json.dumps(panel)


def test_only_reviewers_get_that_part(sign_in):
    for name in ("junior1", "mentor1", "admin"):
        assert _home(sign_in(name)) is None, name


# --- A reported case as a test question --------------------------------------------------------


def test_the_copied_test_question_fits_the_evaluation_set(tmp_path):
    """The text that the interface copies (features/dashboard/evaluation-case.tsx), added by hand to
    data/evaluation/questions.json."""
    copied = """{
      "id": "reported-1a2b3c4d",
      "question": "How do I undo the last commit?",
      "expected": null,
      "must_mention": ["git reset --soft"]
    }"""
    file = tmp_path / "questions.json"
    file.write_text(f'{{"documents": ["git-workflow.md"], "questions": [{copied}]}}', "utf-8")
    (question,) = load_questions(file).questions
    assert question.id == "reported-1a2b3c4d"
    assert question.question == "How do I undo the last commit?"
    assert question.expected is None
    assert question.must_mention == ["git reset --soft"]
