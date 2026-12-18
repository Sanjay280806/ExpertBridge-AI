import json
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select

from app.core.errors import AppError
from app.models import AuditLog, Message, Ticket, TicketMessage
from app.models.ticket import TICKET_STATUSES
from app.services import registry
from app.services.ai.provider import AIUnavailable
from app.services.tickets.state_machine import TRANSITIONS, can_move, move
from tests.conftest import ask, escalate

URL = "/api/v1/tickets"
QUESTION = "How do I undo the last commit and keep the changes?"


# --- State machine -----------------------------------------------------------------------------


def test_only_listed_status_changes_are_possible():
    """Spec section 7.6, as listed in slice 3.1 of the implementation plan."""
    allowed = {
        ("draft", "submitted"),
        ("submitted", "assigned"),
        ("submitted", "open"),
        ("open", "assigned"),
        ("assigned", "in_progress"),
        ("assigned", "open"),
        ("assigned", "assigned"),
        ("in_progress", "assigned"),
        ("in_progress", "waiting_for_employee"),
        ("waiting_for_employee", "in_progress"),
        ("in_progress", "resolved"),
        ("waiting_for_employee", "resolved"),
        ("resolved", "closed"),
        ("resolved", "reopened"),
        ("closed", "reopened"),
        ("reopened", "in_progress"),
        ("reopened", "open"),
        *(
            (current, "cancelled")
            for current in (
                "draft",
                "submitted",
                "open",
                "assigned",
                "in_progress",
                "waiting_for_employee",
            )
        ),
        *((current, "rejected") for current in ("submitted", "open", "assigned")),
    }
    for current in TICKET_STATUSES:
        for target in TICKET_STATUSES:
            assert can_move(current, target) == ((current, target) in allowed)
            if (current, target) not in allowed:
                with pytest.raises(AppError):
                    move(Ticket(status=current), target)
    assert set(TRANSITIONS) <= set(TICKET_STATUSES)


# --- The complete workflow ---------------------------------------------------------------------


def test_full_workflow_from_document_to_resolution(add_document, sign_in, db):
    """Spec exit condition: escalate an AI answer and complete a full mentor interaction."""
    add_document()
    junior, mentor = sign_in("junior1"), sign_in("mentor1")

    assert ask(junior, QUESTION)["reply"]["evidence_status"] == "supported"
    asked = ask(junior, "When does the cafeteria open?")
    assert asked["reply"]["evidence_status"] == "insufficient"

    ticket = escalate(junior, asked["reply"]["id"], title="Cafeteria hours", priority="high")
    assert ticket["ticket_number"].startswith("EB-")
    assert ticket["status"] == "open"
    assert ticket["allowed_actions"] == ["reply", "attach", "cancel"]

    queue = mentor.get(URL, params={"view": "unassigned"}).json()
    assert [t["ticket_number"] for t in queue["items"]] == [ticket["ticket_number"]]
    seen = mentor.get(f"{URL}/{ticket['id']}").json()
    question, answer = seen["shared_context"]["messages"]
    assert question == {
        "id": asked["question"]["id"],
        "sender_type": "user",
        "content": "When does the cafeteria open?",
        "created_at": question["created_at"],
        "answer": None,
        # Questions get no review label; only AI answers do (slice 3.7).
        "review_label": None,
    }
    assert answer["answer"]["no_internal_source"] is True
    assert seen["allowed_actions"] == ["claim", "assign", "reject", "note"]

    claimed = mentor.post(f"{URL}/{ticket['id']}/claim").json()
    assert claimed["status"] == "in_progress"
    assert claimed["assigned_to"]["name"] == "Meera Iyer"
    # The shared AI answer can be reviewed now (slice 3.7).
    assert claimed["allowed_actions"] == [
        "reply",
        "attach",
        "assign",
        "request_information",
        "resolve",
        "review_answer",
        "note",
    ]

    mentor.post(f"{URL}/{ticket['id']}/messages", json={"body": "It opens at 8."})
    junior.post(f"{URL}/{ticket['id']}/messages", json={"body": "Thank you!"})
    resolved = mentor.post(f"{URL}/{ticket['id']}/resolve", json={"summary": "Opens at 8."}).json()
    assert resolved["status"] == "resolved"

    final = junior.get(f"{URL}/{ticket['id']}").json()
    assert final["resolution_summary"] == "Opens at 8."
    assert final["resolved_at"]
    assert final["allowed_actions"] == ["close", "reopen"]
    messages = junior.get(f"{URL}/{ticket['id']}/messages").json()["items"]
    assert [(m["sender"]["name"], m["body"]) for m in messages] == [
        ("Meera Iyer", "It opens at 8."),
        ("Arun Kumar", "Thank you!"),
    ]

    actions = db.scalars(
        select(AuditLog.action)
        .where(AuditLog.entity_id == uuid.UUID(ticket["id"]))
        .order_by(AuditLog.created_at)
    ).all()
    steps = [action for action in actions if action != "ticket.status_changed"]
    assert steps == ["ticket.created", "ticket.assigned", "ticket.accepted", "ticket.resolved"]
    # draft -> submitted -> open -> assigned -> in progress -> resolved
    assert actions.count("ticket.status_changed") == 5


def test_replies_are_paged_from_the_newest(sign_in):
    junior = sign_in("junior1")
    url = f"{URL}/{escalate(junior)['id']}/messages"
    for body in ("one", "two", "three"):
        junior.post(url, json={"body": body})
    page = junior.get(url, params={"limit": 2}).json()
    assert [item["body"] for item in page["items"]] == ["two", "three"]
    older = junior.get(url, params={"limit": 2, "offset": 2}).json()
    assert [item["body"] for item in older["items"]] == ["one"]


# --- What is shared ----------------------------------------------------------------------------


def test_only_the_chosen_question_and_answer_are_shared(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    first = ask(junior, "My private question about the cafeteria")
    url = f"/api/v1/conversations/{first['conversation_id']}/messages"
    second = junior.post(url, json={"content": QUESTION}).json()
    ticket = escalate(junior, second["reply"]["id"])

    mentor = sign_in("mentor1")
    seen = mentor.get(f"{URL}/{ticket['id']}").json()
    question, answer = seen["shared_context"]["messages"]
    assert question["content"] == QUESTION
    assert "git reset --soft" in answer["answer"]["content"]
    assert answer["answer"]["sources"][0]["source_title"] == "git-guide"
    assert "private question" not in json.dumps(seen)
    assert first["conversation_id"] not in json.dumps(seen)
    mentor.post(f"{URL}/{ticket['id']}/claim")
    assert mentor.get(url).status_code == 404, "claiming gives no access to the conversation"


def test_shared_copy_and_original_answer_do_not_change(add_document, sign_in, db):
    add_document()
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    reply = ask(junior, QUESTION)["reply"]
    ticket = escalate(junior, reply["id"])
    assert ticket["shared_context"]["messages"][-1]["answer"]["content"] == reply["content"]
    mentor.post(f"{URL}/{ticket['id']}/claim")
    mentor.post(f"{URL}/{ticket['id']}/resolve", json={"summary": "The AI was partly wrong."})
    final = junior.get(f"{URL}/{ticket['id']}").json()
    assert final["resolution_summary"] == "The AI was partly wrong."
    assert final["shared_context"] == ticket["shared_context"]
    assert db.get(Message, uuid.UUID(reply["id"])).content == reply["content"]


def test_ticket_can_be_created_while_the_ai_is_down(add_document, sign_in):
    class Down:
        name, model, mode = "local", "qwen4", "live"

        def generate(self, *_args):
            raise AIUnavailable("The AI assistant is not available right now.")

    add_document()  # without a relevant document, the model would not be asked at all
    junior = sign_in("junior1")
    with registry.override(llm=Down()):
        result = ask(junior, QUESTION)
        ticket = escalate(junior, result["reply"]["id"])
        direct = escalate(junior)
    assert result["reply"]["kind"] == "ai_unavailable"
    # The notice "the AI is not available" is not shared, only the question.
    assert [m["content"] for m in ticket["shared_context"]["messages"]] == [QUESTION]
    assert direct["shared_context"] is None


def test_another_persons_message_cannot_be_shared(sign_in):
    message_id = ask(sign_in("junior1"), QUESTION)["reply"]["id"]
    body = {"title": "Mine?", "description": "Not mine", "message_id": message_id}
    assert sign_in("junior2").post(URL, json=body).status_code == 404


# --- Access ------------------------------------------------------------------------------------


@pytest.mark.parametrize("stranger", ["junior2", "reviewer", "admin"])
def test_ticket_is_hidden_from_everyone_not_involved(sign_in, stranger):
    ticket = escalate(sign_in("junior1"))
    client = sign_in(stranger)
    assert client.get(f"{URL}/{ticket['id']}").status_code == 404
    assert client.get(f"{URL}/{ticket['id']}/messages").status_code == 404
    reply = client.post(f"{URL}/{ticket['id']}/messages", json={"body": "hello"})
    assert reply.status_code == 404
    assert client.get(URL).json()["total"] == 0


def test_juniors_cannot_list_the_mentor_queue(sign_in):
    junior = sign_in("junior1")
    assert junior.get(URL, params={"view": "unassigned"}).status_code == 403
    assert junior.get(URL, params={"view": "assigned"}).status_code == 403


def test_claimed_ticket_disappears_for_other_mentors(sign_in):
    ticket = escalate(sign_in("junior1"))
    first, second = sign_in("mentor1"), sign_in("mentor2")
    first.post(f"{URL}/{ticket['id']}/claim")
    assert second.get(f"{URL}/{ticket['id']}").status_code == 404
    assert second.get(URL, params={"view": "unassigned"}).json()["total"] == 0
    resolve = second.post(f"{URL}/{ticket['id']}/resolve", json={"summary": "Not yours"})
    assert resolve.status_code == 404


def test_internal_notes_are_never_returned(sign_in, db, users):
    """The screen for notes comes in slice 3.6. The protection is already in place."""
    junior = sign_in("junior1")
    ticket = escalate(junior)
    db.add(
        TicketMessage(
            ticket_id=uuid.UUID(ticket["id"]),
            sender_user_id=users["mentor1"].id,
            body="secret note",
            visibility="internal",
        )
    )
    db.commit()
    assert junior.get(f"{URL}/{ticket['id']}/messages").json() == {"items": [], "total": 0}


# --- Claiming and finishing --------------------------------------------------------------------


def test_two_mentors_claiming_at_once(sign_in):
    ticket = escalate(sign_in("junior1"))
    mentors = [sign_in("mentor1"), sign_in("mentor2")]
    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda m: m.post(f"{URL}/{ticket['id']}/claim"), mentors))
    assert sorted(r.status_code for r in responses) == [200, 409]
    loser = next(r for r in responses if r.status_code == 409)
    assert loser.json()["error"]["message"] == "Another mentor has already claimed this ticket."


def test_mentor_cannot_claim_their_own_ticket(sign_in):
    mentor = sign_in("mentor1")
    ticket = escalate(mentor)
    assert ticket["allowed_actions"] == ["reply", "attach", "cancel"]
    assert mentor.post(f"{URL}/{ticket['id']}/claim").json()["error"]["code"] == "OWN_TICKET"


def test_mentor_has_to_claim_before_replying_or_resolving(sign_in):
    ticket = escalate(sign_in("junior1"))
    mentor = sign_in("mentor1")
    reply = mentor.post(f"{URL}/{ticket['id']}/messages", json={"body": "hello"})
    assert reply.json()["error"]["code"] == "CLAIM_FIRST"
    assert mentor.post(f"{URL}/{ticket['id']}/resolve", json={"summary": "Done"}).status_code == 403


def test_resolved_ticket_is_closed_for_changes(sign_in):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)
    mentor.post(f"{URL}/{ticket['id']}/claim")
    mentor.post(f"{URL}/{ticket['id']}/resolve", json={"summary": "Done"})
    again = mentor.post(f"{URL}/{ticket['id']}/resolve", json={"summary": "Again"})
    assert again.status_code == 409
    late = junior.post(f"{URL}/{ticket['id']}/messages", json={"body": "One more thing"})
    assert late.json()["error"]["code"] == "TICKET_FINISHED"


def test_queue_shows_high_priority_first(sign_in):
    junior = sign_in("junior1")
    for title, priority in (("slow", "low"), ("usual", "normal"), ("soon", "high")):
        escalate(junior, title=title, priority=priority)
    queue = sign_in("mentor1").get(URL, params={"view": "unassigned"}).json()
    assert [t["title"] for t in queue["items"]] == ["soon", "usual", "slow"]


@pytest.mark.parametrize(
    "fields", [{"title": " "}, {"description": ""}, {"priority": "urgent"}, {"title": "x" * 201}]
)
def test_ticket_form_is_checked(sign_in, fields):
    body = {"title": "Help", "description": "Please help"} | fields
    assert sign_in("junior1").post(URL, json=body).status_code == 422


def test_dashboard_shows_only_permitted_parts(sign_in, add_document):
    add_document(approve=False)
    junior = sign_in("junior1")
    ask(junior, QUESTION)
    escalate(junior)

    own = junior.get("/api/v1/dashboard").json()
    assert len(own["employee"]["recent_conversations"]) == 1
    assert own["employee"]["open_tickets"]["total"] == 1
    assert own["mentor"] is None
    assert own["knowledge"] is None

    other = sign_in("junior2").get("/api/v1/dashboard").json()
    nothing = {"items": [], "total": 0}
    assert other["employee"].pop("my_mentor")["name"] == "Tomas Silva"
    assert other["employee"] == {
        "recent_conversations": [],
        "open_tickets": nothing,
        "recent_mentor_feedback": [],
        "notifications": {"unread": 0, "latest": []},
        "learning_recommendations": [],
        "learning_assignments": [],
        "learning_counts": {
            "in_progress_modules": 0,
            "completed_modules": 0,
            "open_assignments": 0,
        },
        "mentor_request": None,
    }

    mentor = sign_in("mentor1").get("/api/v1/dashboard").json()
    assert mentor["mentor"]["unassigned"]["total"] == 1

    ticket_id = mentor["mentor"]["unassigned"]["items"][0]["id"]
    worker = sign_in("mentor1")
    worker.post(f"{URL}/{ticket_id}/claim")
    assert worker.get("/api/v1/dashboard").json()["mentor"]["assigned"]["total"] == 1
    worker.post(f"{URL}/{ticket_id}/resolve", json={"summary": "Done"})
    assert worker.get("/api/v1/dashboard").json()["mentor"]["assigned"]["total"] == 0
    assert junior.get("/api/v1/dashboard").json()["employee"]["open_tickets"] == nothing

    admin = sign_in("admin").get("/api/v1/dashboard").json()
    assert admin["mentor"] is None
    assert admin["knowledge"]["awaiting_approval"]["total"] == 1
