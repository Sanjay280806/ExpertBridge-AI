"""Slice 3.7: mentors review AI answers, and the employee sees the original and the correction."""

import uuid

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.permissions import permissions_for
from app.models import AIAnswerReview, AuditLog, Message, User
from app.schemas import AnswerReviewIn
from app.services import registry
from app.services.ai.fake_provider import FakeProvider
from app.services.ai.provider import LLMResult
from app.services.auth import CurrentUser
from app.services.tickets import service as tickets
from tests.conftest import ask, escalate

URL = "/api/v1/tickets"
CHAT = "/api/v1/conversations"
QUESTION = "How do I undo the last commit and keep the changes?"
CORRECTION = (
    "On your own branch, use `git reset --soft HEAD~1`. On a shared branch, use "
    "`git revert HEAD` instead, so nobody loses work."
)
WHY = "The answer did not say that a shared branch needs git revert."


def _review(client, message: str, ticket: str, **fields):
    body = {
        "ticket_id": ticket,
        "verdict": "partially_correct",
        "corrected_answer": CORRECTION,
        "explanation": WHY,
    }
    return client.post(f"/api/v1/messages/{message}/review", json=body | fields)


def _claimed(add_document, sign_in, mentor_name: str = "mentor1"):
    """A covered question with an AI answer, escalated and claimed by the mentor."""
    add_document()
    junior, mentor = sign_in("junior1"), sign_in(mentor_name)
    asked = ask(junior, QUESTION)
    ticket = escalate(junior, asked["reply"]["id"])["id"]
    assert mentor.post(f"{URL}/{ticket}/claim").status_code == 200
    return junior, mentor, asked, ticket


def _chat(client, conversation: str) -> list[dict]:
    response = client.get(f"{CHAT}/{conversation}/messages", params={"limit": 100})
    assert response.status_code == 200, response.text
    return response.json()["items"]


def _answer_row(db: Session, message_id: str) -> tuple:
    db.expire_all()
    message = db.get(Message, uuid.UUID(message_id))
    sources = [(s.citation_number, s.source_title, s.excerpt) for s in message.sources]
    return message.content, message.content_format, dict(message.metadata_json), sources


def _count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(AIAnswerReview)) or 0


# --- The Done-when line ------------------------------------------------------------------------


def test_the_employee_sees_the_original_answer_and_the_human_correction(add_document, sign_in, db):
    """Done when: a mentor marks an answer partially correct with a correction, and the junior sees
    both the original and the human correction."""
    junior, mentor, asked, ticket = _claimed(add_document, sign_in)
    answer_id, conversation = asked["reply"]["id"], asked["conversation_id"]
    original = asked["reply"]["content"]
    before = _answer_row(db, answer_id)
    notices_before = [m for m in _chat(junior, conversation) if m["ticket_id"]]

    seen = mentor.get(f"{URL}/{ticket}").json()
    assert "review_answer" in seen["allowed_actions"]
    assert seen["answer_reviews"] == []
    assert seen["shared_context"]["messages"][1]["review_label"] == "ai_generated"

    response = _review(mentor, answer_id, ticket)
    assert response.status_code == 201, response.text
    review = response.json()
    assert review["message_id"] == answer_id
    assert review["ticket_id"] == ticket
    assert review["verdict"] == "partially_correct"
    assert review["corrected_answer"] == CORRECTION
    assert review["explanation"] == WHY
    assert review["suitable_for_reuse"] is False
    assert review["reviewer"]["name"] == "Meera Iyer"
    assert review["label"] == "human_corrected"

    # The junior's ticket: the untouched original beside the review.
    mine = junior.get(f"{URL}/{ticket}").json()
    question, shared = mine["shared_context"]["messages"]
    assert question["review_label"] is None
    assert shared["content"] == original
    assert shared["answer"]["content"] == original
    assert shared["review_label"] == "human_corrected"
    assert mine["answer_reviews"] == [review]
    assert "review_answer" not in mine["allowed_actions"]

    # The junior's own chat: the original answer, and the correction under it.
    items = {m["id"]: m for m in _chat(junior, conversation)}
    in_chat = items[answer_id]
    assert in_chat["content"] == original
    assert in_chat["review_label"] == "human_corrected"
    assert in_chat["human_review"] == {
        "verdict": "partially_correct",
        "corrected_answer": CORRECTION,
        "explanation": WHY,
        "reviewer_name": "Meera Iyer",
        "created_at": review["created_at"],
        "ticket_id": ticket,
        "ticket_number": mine["ticket_number"],
        "label": "human_corrected",
    }
    assert items[asked["question"]["id"]]["review_label"] is None
    assert items[asked["question"]["id"]]["human_review"] is None

    # The AI message itself is never changed: text, format, metadata and sources.
    assert _answer_row(db, answer_id) == before
    # The status did not change, so the chat gets no new ticket line.
    assert [m for m in _chat(junior, conversation) if m["ticket_id"]] == notices_before

    # The timeline and the audit log hold the verdict and IDs, never the text.
    events = junior.get(f"{URL}/{ticket}/events").json()
    assert events[-1]["kind"] == "answer_reviewed"
    assert events[-1]["verdict"] == "partially_correct"
    assert events[-1]["actor"]["name"] == "Meera Iyer"
    assert events[-1]["reason"] is None
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "answer.reviewed"))
    assert entry.entity_id == uuid.UUID(review["id"])
    assert entry.metadata_json == {
        "ticket": ticket,
        "message": answer_id,
        "verdict": "partially_correct",
    }


def test_a_new_answer_is_ai_generated_and_never_claims_a_review(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    asked = ask(junior, QUESTION)
    assert asked["reply"]["review_label"] == "ai_generated"
    assert asked["reply"]["human_review"] is None
    assert asked["question"]["review_label"] is None
    listed = _chat(junior, asked["conversation_id"])
    assert [m["review_label"] for m in listed] == [None, "ai_generated"]
    assert all(m["human_review"] is None for m in listed)


class Recording(FakeProvider):
    """The simulated model, which also keeps every prompt it was given."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def generate(self, system, user, json_schema=None) -> LLMResult:
        self.prompts.append(user)
        return super().generate(system, user, json_schema)


def test_a_review_is_never_sent_to_the_model(add_document, sign_in):
    """The model gets no correction to repeat, so it cannot present one as its own or claim a
    review. The label comes only from the review records."""
    junior, mentor, asked, ticket = _claimed(add_document, sign_in)
    assert _review(mentor, asked["reply"]["id"], ticket).status_code == 201
    model = Recording()
    with registry.override(llm=model):
        response = junior.post(
            f"{CHAT}/{asked['conversation_id']}/messages",
            json={"content": "And for a pushed commit?"},
        )
    assert response.status_code == 201, response.text
    assert QUESTION in model.prompts[0]
    assert CORRECTION not in model.prompts[0]
    assert WHY not in model.prompts[0]
    assert response.json()["reply"]["review_label"] == "ai_generated"


# --- History: each review is kept, the latest counts --------------------------------------------


def test_every_review_is_kept_and_the_latest_counts(add_document, sign_in, db):
    junior, mentor, asked, ticket = _claimed(add_document, sign_in)
    answer_id = asked["reply"]["id"]
    first = _review(mentor, answer_id, ticket).json()
    second = _review(
        mentor, answer_id, ticket, verdict="correct", corrected_answer=None, explanation=None
    ).json()
    assert second["label"] == "human_reviewed"
    assert second["corrected_answer"] is None
    assert second["explanation"] is None

    seen = junior.get(f"{URL}/{ticket}").json()
    assert [r["id"] for r in seen["answer_reviews"]] == [second["id"], first["id"]]
    assert seen["shared_context"]["messages"][1]["review_label"] == "human_reviewed"
    in_chat = next(m for m in _chat(junior, asked["conversation_id"]) if m["id"] == answer_id)
    assert in_chat["review_label"] == "human_reviewed"
    assert in_chat["human_review"]["verdict"] == "correct"
    assert in_chat["human_review"]["corrected_answer"] is None
    assert _count(db) == 2

    third = _review(mentor, answer_id, ticket, verdict="incorrect", suitable_for_reuse=True).json()
    assert third["suitable_for_reuse"] is True
    latest = junior.get(f"{URL}/{ticket}").json()
    assert [r["verdict"] for r in latest["answer_reviews"]] == [
        "incorrect",
        "correct",
        "partially_correct",
    ]
    assert latest["shared_context"]["messages"][1]["review_label"] == "human_corrected"
    kinds = [e["kind"] for e in junior.get(f"{URL}/{ticket}/events").json()]
    assert kinds.count("answer_reviewed") == 3


def test_reviews_count_on_their_own_ticket_and_in_the_owners_chat(add_document, sign_in):
    """The same answer shared on two tickets: each ticket shows only its own reviews, and the chat
    shows the latest review from any of the employee's tickets."""
    add_document()
    junior, meera, tomas = sign_in("junior1"), sign_in("mentor1"), sign_in("mentor2")
    asked = ask(junior, QUESTION)
    answer_id = asked["reply"]["id"]
    first = escalate(junior, answer_id)["id"]
    second = escalate(junior, answer_id, title="Still unsure")["id"]
    assert meera.post(f"{URL}/{first}/claim").status_code == 200
    assert tomas.post(f"{URL}/{second}/claim").status_code == 200

    assert _review(meera, answer_id, first).status_code == 201
    other = tomas.get(f"{URL}/{second}").json()
    assert other["answer_reviews"] == []
    assert other["shared_context"]["messages"][1]["review_label"] == "ai_generated"

    later = _review(tomas, answer_id, second, verdict="not_applicable", corrected_answer=None)
    assert later.status_code == 201, later.text
    in_chat = next(m for m in _chat(junior, asked["conversation_id"]) if m["id"] == answer_id)
    assert in_chat["human_review"]["reviewer_name"] == "Tomas Silva"
    assert in_chat["human_review"]["ticket_id"] == second
    assert in_chat["review_label"] == "human_reviewed"


# --- Who may review, and when ------------------------------------------------------------------


def test_only_the_assigned_mentor_reviews(add_document, sign_in, db):
    junior, meera, asked, ticket = _claimed(add_document, sign_in)
    answer_id = asked["reply"]["id"]
    # No permission to work on tickets at all.
    for name in ("junior1", "junior2", "reviewer", "admin"):
        assert _review(sign_in(name), answer_id, ticket).status_code == 403
    # Another mentor cannot see the claimed ticket.
    assert _review(sign_in("mentor2"), answer_id, ticket).status_code == 404
    # A ticket that does not exist.
    assert _review(meera, answer_id, str(uuid.uuid4())).status_code == 404
    assert _count(db) == 0
    assert "review_answer" not in junior.get(f"{URL}/{ticket}").json()["allowed_actions"]


def test_a_mentor_in_the_queue_must_claim_first(add_document, sign_in):
    add_document()
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    asked = ask(junior, QUESTION)
    ticket = escalate(junior, asked["reply"]["id"])["id"]
    seen = meera.get(f"{URL}/{ticket}").json()
    assert seen["status"] == "open"
    assert "review_answer" not in seen["allowed_actions"]
    # Sees the ticket, but is not its mentor.
    assert _review(meera, asked["reply"]["id"], ticket).status_code == 403


def test_a_mentor_never_reviews_on_their_own_ticket(add_document, sign_in):
    add_document()
    meera, tomas = sign_in("mentor1"), sign_in("mentor2")
    asked = ask(meera, QUESTION)
    ticket = escalate(meera, asked["reply"]["id"])["id"]
    assert tomas.post(f"{URL}/{ticket}/claim").status_code == 200
    assert "review_answer" not in meera.get(f"{URL}/{ticket}").json()["allowed_actions"]
    assert _review(meera, asked["reply"]["id"], ticket).status_code == 403
    assert _review(tomas, asked["reply"]["id"], ticket).status_code == 201


def test_only_an_ai_answer_shared_on_this_ticket_can_be_reviewed(add_document, sign_in, db):
    junior, meera, asked, ticket = _claimed(add_document, sign_in)
    conversation = asked["conversation_id"]
    # A later answer in the same conversation that was not shared.
    later = junior.post(
        f"{CHAT}/{conversation}/messages", json={"content": "How do I name a bug fix branch?"}
    ).json()["reply"]["id"]
    # An answer from another employee's conversation.
    elsewhere = ask(sign_in("junior2"), QUESTION)["reply"]["id"]
    for message in (asked["question"]["id"], later, elsewhere, str(uuid.uuid4())):
        response = _review(meera, message, ticket)
        assert response.status_code == 404, message
        assert response.json()["error"]["code"] == "NOT_FOUND"
    assert _count(db) == 0


def test_a_ticket_without_a_shared_answer_offers_no_review(sign_in):
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)["id"]
    claimed = meera.post(f"{URL}/{ticket}/claim").json()
    assert "review_answer" not in claimed["allowed_actions"]
    assert claimed["answer_reviews"] == []
    assert _review(meera, str(uuid.uuid4()), ticket).status_code == 404


def test_reviews_wait_until_the_mentor_works_on_the_ticket(add_document, sign_in, users):
    add_document()
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    asked = ask(junior, QUESTION)
    answer_id = asked["reply"]["id"]

    # A draft is seen only by its author.
    draft = escalate(junior, answer_id, submit=False)["id"]
    assert _review(meera, answer_id, draft).status_code == 404

    # Routed to Meera, but not accepted yet: the right person, but not now.
    routed = escalate(junior, answer_id, preferred_mentor_id=str(users["mentor1"].id))
    assert routed["status"] == "assigned"
    assert "review_answer" not in meera.get(f"{URL}/{routed['id']}").json()["allowed_actions"]
    refused = _review(meera, answer_id, routed["id"])
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "INVALID_TICKET_STATUS"

    accepted = meera.post(f"{URL}/{routed['id']}/accept").json()
    # Before "note", which stays last.
    assert accepted["allowed_actions"][-2:] == ["review_answer", "note"]
    assert _review(meera, answer_id, routed["id"]).status_code == 201

    # Waiting for the employee, resolved and closed: still possible, to compare with the result.
    meera.post(f"{URL}/{routed['id']}/request-information", json={"question": "Which branch?"})
    assert _review(meera, answer_id, routed["id"], verdict="incorrect").status_code == 201
    meera.post(f"{URL}/{routed['id']}/resolve", json={"summary": "Use git revert."})
    assert "review_answer" in meera.get(f"{URL}/{routed['id']}").json()["allowed_actions"]
    assert _review(meera, answer_id, routed["id"]).status_code == 201
    meera.post(f"{URL}/{routed['id']}/close")
    assert _review(meera, answer_id, routed["id"]).status_code == 201


def test_a_ticket_passed_on_is_reviewed_by_its_new_mentor(add_document, sign_in, users):
    junior, meera, asked, ticket = _claimed(add_document, sign_in)
    answer_id = asked["reply"]["id"]
    first = _review(meera, answer_id, ticket).json()
    tomas = sign_in("mentor2")
    passed = meera.post(f"{URL}/{ticket}/assign", json={"mentor_id": str(users["mentor2"].id)})
    assert passed.status_code == 200, passed.text
    assert passed.json()["status"] == "assigned"

    # Meera no longer sees the ticket.
    assert _review(meera, answer_id, ticket).status_code == 404
    # Tomas sees Meera's review, but reviews only once he has accepted the ticket.
    seen = tomas.get(f"{URL}/{ticket}").json()
    assert [r["id"] for r in seen["answer_reviews"]] == [first["id"]]
    assert "review_answer" not in seen["allowed_actions"]
    assert _review(tomas, answer_id, ticket).status_code == 409

    accepted = tomas.post(f"{URL}/{ticket}/accept").json()
    assert "review_answer" in accepted["allowed_actions"]
    second = _review(tomas, answer_id, ticket, verdict="correct")
    assert second.status_code == 201, second.text
    mine = junior.get(f"{URL}/{ticket}").json()
    assert [r["reviewer"]["name"] for r in mine["answer_reviews"]] == ["Tomas Silva", "Meera Iyer"]
    # The latest review counts, whoever made it.
    assert mine["shared_context"]["messages"][1]["review_label"] == "human_reviewed"


def test_a_declined_ticket_is_reviewed_by_the_mentor_who_claims_it(add_document, sign_in, users):
    add_document()
    junior, meera, tomas = sign_in("junior1"), sign_in("mentor1"), sign_in("mentor2")
    asked = ask(junior, QUESTION)
    answer_id = asked["reply"]["id"]
    ticket = escalate(junior, answer_id, preferred_mentor_id=str(users["mentor1"].id))["id"]
    declined = meera.post(f"{URL}/{ticket}/decline", json={"reason": "On leave this week."})
    assert declined.status_code == 200, declined.text

    # In the queue: every mentor sees it, but nobody is its mentor yet.
    for mentor in (meera, tomas):
        assert "review_answer" not in mentor.get(f"{URL}/{ticket}").json()["allowed_actions"]
        assert _review(mentor, answer_id, ticket).status_code == 403
    assert tomas.post(f"{URL}/{ticket}/claim").status_code == 200
    assert _review(tomas, answer_id, ticket).status_code == 201
    assert _review(meera, answer_id, ticket).status_code == 404


def test_a_reopened_ticket_in_the_queue_keeps_its_reviews(add_document, sign_in, db):
    junior, meera, asked, ticket = _claimed(add_document, sign_in)
    answer_id = asked["reply"]["id"]
    first = _review(meera, answer_id, ticket).json()
    resolved = meera.post(f"{URL}/{ticket}/resolve", json={"summary": "Use git revert."})
    assert resolved.status_code == 200, resolved.text
    db.execute(update(User).where(User.email.like("mentor1@%")).values(is_active=False))
    db.commit()

    reopened = junior.post(f"{URL}/{ticket}/reopen", json={"reason": "It broke again."}).json()
    assert reopened["status"] == "open" and reopened["assigned_to"] is None
    # A mentor in the queue sees the earlier review, but may review only after claiming.
    tomas = sign_in("mentor2")
    seen = tomas.get(f"{URL}/{ticket}").json()
    assert [r["id"] for r in seen["answer_reviews"]] == [first["id"]]
    assert seen["shared_context"]["messages"][1]["review_label"] == "human_corrected"
    assert "review_answer" not in seen["allowed_actions"]
    assert _review(tomas, answer_id, ticket).status_code == 403
    assert _count(db) == 1

    assert tomas.post(f"{URL}/{ticket}/claim").status_code == 200
    assert _review(tomas, answer_id, ticket, verdict="correct").status_code == 201


def test_a_cancelled_ticket_cannot_be_reviewed(add_document, sign_in):
    junior, meera, asked, ticket = _claimed(add_document, sign_in)
    assert junior.post(f"{URL}/{ticket}/cancel", json={}).status_code == 200
    seen = meera.get(f"{URL}/{ticket}").json()
    assert "review_answer" not in seen["allowed_actions"]
    assert _review(meera, asked["reply"]["id"], ticket).status_code == 409


# --- The form's rules --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fields", "label"),
    [
        ({"verdict": "correct", "corrected_answer": None, "explanation": None}, "human_reviewed"),
        # A correct answer needs no correction, so none is kept.
        ({"verdict": "correct"}, "human_reviewed"),
        ({"verdict": "partially_correct"}, "human_corrected"),
        ({"verdict": "incorrect"}, "human_corrected"),
        ({"verdict": "insufficient", "corrected_answer": None}, "human_reviewed"),
        ({"verdict": "insufficient"}, "human_corrected"),
        ({"verdict": "not_applicable", "corrected_answer": None}, "human_reviewed"),
    ],
)
def test_valid_reviews_for_each_verdict(add_document, sign_in, fields, label):
    _, meera, asked, ticket = _claimed(add_document, sign_in)
    response = _review(meera, asked["reply"]["id"], ticket, **fields)
    assert response.status_code == 201, response.text
    assert response.json()["label"] == label
    if fields["verdict"] == "correct":
        assert response.json()["corrected_answer"] is None


@pytest.mark.parametrize(
    "fields",
    [
        {"verdict": "partially_correct", "corrected_answer": None},
        {"verdict": "partially_correct", "corrected_answer": "   "},
        {"verdict": "incorrect", "corrected_answer": None},
        {"verdict": "partially_correct", "explanation": None},
        {"verdict": "incorrect", "explanation": "  "},
        {"verdict": "insufficient", "explanation": None},
        {"verdict": "not_applicable", "explanation": None},
        {"verdict": "incorrect", "corrected_answer": "x" * 8001},
        {"verdict": "incorrect", "explanation": "x" * 4001},
        {"verdict": "wrong"},
        {"ticket_id": "not-a-ticket"},
    ],
)
def test_invalid_reviews_are_refused(add_document, sign_in, db, fields):
    _, meera, asked, ticket = _claimed(add_document, sign_in)
    response = _review(meera, asked["reply"]["id"], ticket, **fields)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert _count(db) == 0


def test_texts_are_stripped_and_the_longest_texts_fit(add_document, sign_in):
    _, meera, asked, ticket = _claimed(add_document, sign_in)
    response = _review(
        meera,
        asked["reply"]["id"],
        ticket,
        corrected_answer="  " + "c" * 8000 + "  ",
        explanation="\n" + "e" * 4000 + "\n",
    )
    assert response.status_code == 201, response.text
    assert response.json()["corrected_answer"] == "c" * 8000
    assert response.json()["explanation"] == "e" * 4000


@pytest.mark.parametrize(
    ("fields", "field"),
    [
        ({"verdict": "incorrect", "corrected_answer": " "}, "corrected_answer"),
        ({"verdict": "insufficient", "explanation": ""}, "explanation"),
        ({"verdict": "incorrect", "corrected_answer": "x" * 8001}, "corrected_answer"),
        ({"verdict": "not_applicable", "explanation": "x" * 4001}, "explanation"),
    ],
)
def test_the_service_checks_the_rules_again(add_document, sign_in, users, db, fields, field):
    """For callers that do not go through the API's own check."""
    _, _, asked, ticket = _claimed(add_document, sign_in)
    user = db.get(User, users["mentor1"].id)
    meera = CurrentUser(user, uuid.uuid4(), ["mentor"], permissions_for(["mentor"]))
    form = AnswerReviewIn.model_construct(
        **(
            {
                "ticket_id": uuid.UUID(ticket),
                "verdict": "partially_correct",
                "corrected_answer": CORRECTION,
                "explanation": WHY,
                "suitable_for_reuse": False,
            }
            | fields
        )
    )
    with pytest.raises(AppError) as refused:
        tickets.review_answer(db, meera, uuid.UUID(asked["reply"]["id"]), form)
    assert refused.value.status_code == 422
    assert refused.value.details[0]["field"] == field
    assert _count(db) == 0
