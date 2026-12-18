"""Slice 3.6: internal notes for mentors, and the ticket in the employee's own conversation."""

import json
import uuid
from datetime import datetime

import pytest
from sqlalchemy import delete, select

from app.models import AuditLog, Message
from app.services import registry
from app.services.ai import history
from app.services.ai.fake_provider import FakeProvider
from app.services.ai.provider import LLMResult
from tests.conftest import GIT_GUIDE, ask, escalate

URL = "/api/v1/tickets"
CHAT = "/api/v1/conversations"
NOTE = "Private: Arun may need a pairing session on reset versus revert."
QUESTION = "How do I undo the last commit and keep the changes?"


def _note(client, ticket: str, body: str = NOTE):
    return client.post(f"{URL}/{ticket}/internal-notes", json={"body": body})


def _messages(client, ticket: str) -> dict:
    response = client.get(f"{URL}/{ticket}/messages")
    assert response.status_code == 200, response.text
    return response.json()


def _chat(client, conversation: str) -> list[dict]:
    response = client.get(f"{CHAT}/{conversation}/messages", params={"limit": 100})
    assert response.status_code == 200, response.text
    return response.json()["items"]


def _notices(client, conversation: str) -> list[tuple[str, str | None]]:
    """What the ticket posted in the conversation: (kind, status) for each message."""
    return [(m["kind"], m["ticket_status"]) for m in _chat(client, conversation) if m["ticket_id"]]


def _updated_at(client, conversation: str) -> datetime:
    return datetime.fromisoformat(client.get(f"{CHAT}/{conversation}").json()["updated_at"])


def _escalated(client, **fields) -> tuple[str, dict]:
    """A question without an answer from the documents, sent to a mentor from its conversation."""
    asked = ask(client, "When does the cafeteria open?")
    return asked["conversation_id"], escalate(client, asked["reply"]["id"], **fields)


# --- Internal notes ----------------------------------------------------------------------------


def test_mentors_who_see_the_ticket_read_and_write_notes(sign_in):
    junior, meera, tomas = sign_in("junior1"), sign_in("mentor1"), sign_in("mentor2")
    ticket = escalate(junior)["id"]  # waits in the queue for any mentor

    assert tomas.get(f"{URL}/{ticket}").json()["allowed_actions"][-1] == "note"
    saved = _note(tomas, ticket)
    assert saved.status_code == 201, saved.text
    note = saved.json()
    assert note["visibility"] == "internal"
    assert note["body"] == NOTE
    assert note["sender"]["name"] == "Tomas Silva"
    # Another mentor who sees the queue reads it too.
    listed = _messages(meera, ticket)
    assert [(m["visibility"], m["body"]) for m in listed["items"]] == [("internal", NOTE)]
    assert listed["total"] == 1

    assert meera.post(f"{URL}/{ticket}/claim").status_code == 200
    meera.post(f"{URL}/{ticket}/messages", json={"body": "Which branch is it?"})
    assert _note(meera, ticket, "Second note.").status_code == 201
    listed = _messages(meera, ticket)
    # Notes and replies together, in the order they were written.
    assert [(m["visibility"], m["body"]) for m in listed["items"]] == [
        ("internal", NOTE),
        ("public", "Which branch is it?"),
        ("internal", "Second note."),
    ]
    assert listed["total"] == 3
    # After the claim, Tomas no longer sees the ticket at all.
    assert tomas.get(f"{URL}/{ticket}/messages").status_code == 404
    assert _note(tomas, ticket).status_code == 404


def test_the_employee_gets_no_sign_that_a_note_exists(add_document, sign_in, db):
    """The Done-when line of slice 3.6: the raw API responses do not change at all."""
    add_document()
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    asked = ask(junior, QUESTION)
    conversation = asked["conversation_id"]
    ticket = escalate(junior, asked["reply"]["id"])["id"]
    assert mentor.post(f"{URL}/{ticket}/claim").status_code == 200
    seen_by_junior = [
        f"{URL}/{ticket}",
        f"{URL}/{ticket}/messages",
        f"{URL}/{ticket}/events",
        f"{URL}/{ticket}/attachments",
        URL,
        f"{URL}/summary",
        "/api/v1/dashboard",
        f"{CHAT}/{conversation}",
        f"{CHAT}/{conversation}/messages",
        CHAT,
    ]
    before = {path: junior.get(path).text for path in seen_by_junior}

    note = _note(mentor, ticket).json()
    # Notes are text only: no file can be added to one.
    refused = mentor.post(
        f"{URL}/{ticket}/attachments",
        files={"file": ("log.md", GIT_GUIDE)},
        data={"message_id": note["id"]},
    )
    assert refused.status_code == 404

    after = {path: junior.get(path).text for path in seen_by_junior}
    # No item, no count, no timeline event, no new `updated_at` and no first response time.
    assert after == before
    for text in after.values():
        assert NOTE not in text
        assert '"internal"' not in text
        assert note["id"] not in text
        assert '"note"' not in text
    ticket_seen = json.loads(after[f"{URL}/{ticket}"])
    assert ticket_seen["first_response_at"] is None

    # The mentor's own view has it, and the audit log holds only IDs.
    assert _messages(mentor, ticket)["total"] == 1
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "ticket.note_added"))
    assert entry.entity_id == uuid.UUID(ticket)
    assert entry.metadata_json == {"note": note["id"]}

    # A public reply afterwards is counted as usual, and the note still is not.
    mentor.post(f"{URL}/{ticket}/messages", json={"body": "Try git revert."})
    replies = _messages(junior, ticket)
    assert [m["body"] for m in replies["items"]] == ["Try git revert."]
    assert replies["total"] == 1
    assert [m["visibility"] for m in replies["items"]] == ["public"]


def test_a_mentor_does_not_see_notes_on_their_own_ticket(sign_in):
    meera, tomas = sign_in("mentor1"), sign_in("mentor2")
    ticket = escalate(meera)["id"]
    assert "note" not in meera.get(f"{URL}/{ticket}").json()["allowed_actions"]
    assert tomas.post(f"{URL}/{ticket}/claim").status_code == 200
    assert _note(tomas, ticket).status_code == 201
    tomas.post(f"{URL}/{ticket}/messages", json={"body": "Looking at it."})

    response = meera.get(f"{URL}/{ticket}/messages")
    assert [m["body"] for m in response.json()["items"]] == ["Looking at it."]
    assert response.json()["total"] == 1
    assert '"internal"' not in response.text
    # Allowed to write notes elsewhere, but not on this ticket: 403, as for any wrong person.
    assert _note(meera, ticket).status_code == 403


def test_the_note_action_goes_with_the_ticket_when_a_change_takes_it_away(sign_in, users):
    """After reject or a hand-over the mentor no longer sees the ticket, so the response must not
    offer them a note either."""
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    queued = escalate(junior)["id"]
    rejected = meera.post(f"{URL}/{queued}/reject", json={"reason": "Ask the office desk."})
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["allowed_actions"] == []
    assert meera.get(f"{URL}/{queued}").status_code == 404

    routed = escalate(junior, preferred_mentor_id=str(users["mentor1"].id))["id"]
    assert "note" in meera.get(f"{URL}/{routed}").json()["allowed_actions"]
    passed = meera.post(f"{URL}/{routed}/assign", json={"mentor_id": str(users["mentor2"].id)})
    assert passed.status_code == 200, passed.text
    assert passed.json()["allowed_actions"] == []
    assert _note(meera, routed).status_code == 404
    # The mentor who has it now may write notes.
    assert sign_in("mentor2").get(f"{URL}/{routed}").json()["allowed_actions"][-1] == "note"


def test_employees_and_other_roles_cannot_write_notes(sign_in):
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)["id"]
    assert meera.post(f"{URL}/{ticket}/claim").status_code == 200
    for client in (junior, sign_in("junior2"), sign_in("reviewer"), sign_in("admin")):
        assert _note(client, ticket).status_code == 403
    # Tomas may write notes, but cannot see this ticket.
    assert _note(sign_in("mentor2"), ticket).status_code == 404
    assert _messages(meera, ticket)["total"] == 0


def test_notes_on_a_draft_are_impossible(sign_in):
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    draft = escalate(junior, submit=False)["id"]
    assert _note(meera, draft).status_code == 404
    own = escalate(meera, submit=False)
    assert "note" not in own["allowed_actions"]
    assert _note(meera, own["id"]).status_code == 403


@pytest.mark.parametrize("body", ["", "   ", "x" * 5001])
def test_note_text_is_checked_like_a_reply(sign_in, body):
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)["id"]
    assert _note(meera, ticket, body).status_code == 422


def test_notes_can_still_be_added_to_a_finished_ticket(sign_in):
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)["id"]
    meera.post(f"{URL}/{ticket}/claim")
    meera.post(f"{URL}/{ticket}/resolve", json={"summary": "Restart the service."})
    seen = meera.get(f"{URL}/{ticket}").json()["allowed_actions"]
    assert seen == ["close", "reopen", "propose_article", "note"]
    assert junior.get(f"{URL}/{ticket}").json()["allowed_actions"] == ["close", "reopen"]
    assert _note(meera, ticket, "For next time: check the logs first.").status_code == 201


# --- The ticket in the employee's conversation (D13) -------------------------------------------


def test_the_employee_sees_each_status_and_the_resolution_in_the_original_chat(sign_in):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    asked = ask(junior, "When does the cafeteria open?")
    conversation = asked["conversation_id"]
    ticket = escalate(junior, asked["reply"]["id"], title="Cafeteria hours")
    number, ticket_id = ticket["ticket_number"], ticket["id"]
    mentor.post(f"{URL}/{ticket_id}/claim")
    mentor.post(f"{URL}/{ticket_id}/request-information", json={"question": "Which building?"})
    junior.post(f"{URL}/{ticket_id}/messages", json={"body": "Building B."})
    mentor.post(f"{URL}/{ticket_id}/messages", json={"body": "Checking."})  # no new status
    _note(mentor, ticket_id)  # leaves no trace
    updated_before = _updated_at(junior, conversation)
    summary = "The cafeteria opens at **8:00**.\n\n```text\nMon-Fri 08:00-15:00\n```"
    mentor.post(f"{URL}/{ticket_id}/resolve", json={"summary": summary})

    items = _chat(junior, conversation)
    # The original question and answer are unchanged and come first.
    assert [m["id"] for m in items[:2]] == [asked["question"]["id"], asked["reply"]["id"]]
    from_ticket = [m for m in items if m["ticket_id"]]
    queued = f"Ticket {number} waits in the queue for a senior employee."
    working = f"Meera Iyer is working on ticket {number}."
    waiting = f"Ticket {number} needs more information from you. Answer on the ticket page."
    shown = [(m["sender_type"], m["kind"], m["ticket_status"], m["content"]) for m in from_ticket]
    assert shown == [
        ("system", "ticket_update", "open", queued),
        ("system", "ticket_update", "in_progress", working),
        ("system", "ticket_update", "waiting_for_employee", waiting),
        ("system", "ticket_update", "in_progress", working),
        ("system", "ticket_update", "resolved", f"Ticket {number} was resolved."),
        ("mentor", "ticket_resolution", None, summary),
    ]
    assert all(m["ticket_id"] == ticket_id and m["ticket_number"] == number for m in from_ticket)
    resolution = from_ticket[-1]
    # Marked as written by a person, with nothing that makes it look like an AI answer.
    assert resolution["sender_name"] == "Meera Iyer"
    assert resolution["question_id"] is None
    assert resolution["sources"] == []
    assert resolution["evidence_status"] is None
    assert resolution["model_asked"] is False
    assert all(m["sender_name"] is None for m in from_ticket[:-1])
    assert NOTE not in json.dumps(items)
    # The conversation moves up in the list, as after a new answer.
    assert _updated_at(junior, conversation) > updated_before


def test_one_notice_per_change_and_none_without_a_new_status(sign_in, users):
    junior, meera, tomas = sign_in("junior1"), sign_in("mentor1"), sign_in("mentor2")
    conversation, ticket = _escalated(junior, preferred_mentor_id=str(users["mentor1"].id))
    number, ticket_id = ticket["ticket_number"], ticket["id"]
    first = [m for m in _chat(junior, conversation) if m["ticket_id"]]
    assert [m["content"] for m in first] == [f"Ticket {number} was sent to Meera Iyer."]

    meera.post(f"{URL}/{ticket_id}/accept")
    meera.post(f"{URL}/{ticket_id}/messages", json={"body": "On it."})
    junior.post(f"{URL}/{ticket_id}/attachments", files={"file": ("log.md", GIT_GUIDE)})
    meera.post(f"{URL}/{ticket_id}/assign", json={"mentor_id": str(users["mentor2"].id)})
    tomas.post(f"{URL}/{ticket_id}/decline", json={"reason": "Not my area."})
    # Claiming goes through "assigned" to "in progress": one notice, with the final status.
    meera.post(f"{URL}/{ticket_id}/claim")
    meera.post(f"{URL}/{ticket_id}/resolve", json={"summary": "Opens at 8."})
    junior.post(f"{URL}/{ticket_id}/close")
    # Reopening goes through "reopened" back to the mentor: one notice again.
    junior.post(f"{URL}/{ticket_id}/reopen", json={"reason": "It changed."})
    meera.post(f"{URL}/{ticket_id}/resolve", json={"summary": "Opens at 9 now."})

    assert _notices(junior, conversation) == [
        ("ticket_update", "assigned"),
        ("ticket_update", "in_progress"),
        ("ticket_update", "assigned"),
        ("ticket_update", "open"),
        ("ticket_update", "in_progress"),
        ("ticket_update", "resolved"),
        ("ticket_resolution", None),
        ("ticket_update", "closed"),
        ("ticket_update", "in_progress"),
        ("ticket_update", "resolved"),
        ("ticket_resolution", None),
    ]
    texts = [m["content"] for m in _chat(junior, conversation) if m["ticket_id"]]
    assert texts[2] == f"Ticket {number} was sent to Tomas Silva."
    assert texts[6] == "Opens at 8." and texts[-1] == "Opens at 9 now."


def test_the_header_names_the_new_mentor_when_a_ticket_is_passed_on_before_it_is_accepted(
    sign_in, users
):
    """D-B compares only the status, so passing on an "assigned" ticket adds no line. The live
    entry in the conversation names the mentor who has the ticket now."""
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    conversation, ticket = _escalated(junior, preferred_mentor_id=str(users["mentor1"].id))
    passed = meera.post(
        f"{URL}/{ticket['id']}/assign", json={"mentor_id": str(users["mentor2"].id)}
    )
    assert passed.status_code == 200, passed.text
    assert passed.json()["status"] == "assigned"

    assert _notices(junior, conversation) == [("ticket_update", "assigned")]
    linked = junior.get(f"{CHAT}/{conversation}").json()["tickets"][0]
    assert (linked["status"], linked["assigned_to"]["name"]) == ("assigned", "Tomas Silva")


def test_drafts_post_nothing_until_they_are_sent(sign_in):
    junior = sign_in("junior1")
    asked = ask(junior, "When does the cafeteria open?")
    conversation = asked["conversation_id"]
    draft = escalate(junior, asked["reply"]["id"], submit=False)
    assert _notices(junior, conversation) == []
    # A draft that was never sent leaves nothing behind when it is cancelled.
    junior.post(f"{URL}/{draft['id']}/cancel", json={})
    assert _notices(junior, conversation) == []

    second = escalate(junior, asked["reply"]["id"], submit=False)
    junior.post(f"{URL}/{second['id']}/submit")
    junior.post(f"{URL}/{second['id']}/cancel", json={"reason": "Found it myself."})
    assert _notices(junior, conversation) == [
        ("ticket_update", "open"),
        ("ticket_update", "cancelled"),
    ]


def test_a_rejected_ticket_says_where_the_reason_is(sign_in):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    conversation, ticket = _escalated(junior)
    mentor.post(f"{URL}/{ticket['id']}/reject", json={"reason": "Ask the office desk."})
    last = _chat(junior, conversation)[-1]
    assert last["content"] == (
        f"Ticket {ticket['ticket_number']} was rejected. The reason is on the ticket page."
    )
    # The reason itself stays on the ticket.
    assert "office desk" not in json.dumps(_chat(junior, conversation))


def test_a_note_never_posts_the_first_notice_of_an_older_ticket(sign_in, db):
    """A ticket from before slice 3.6 has no notice yet. A note must not be the change that adds
    one, or the employee would learn that something happened on the ticket."""
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    conversation, ticket = _escalated(junior)
    mentor.post(f"{URL}/{ticket['id']}/claim")
    db.execute(delete(Message).where(Message.metadata_json["kind"].astext == "ticket_update"))
    db.commit()
    before = junior.get(f"{CHAT}/{conversation}").text

    assert _note(mentor, ticket["id"]).status_code == 201
    assert _notices(junior, conversation) == []
    assert junior.get(f"{CHAT}/{conversation}").text == before
    # The next real change posts the notice as usual.
    mentor.post(f"{URL}/{ticket['id']}/resolve", json={"summary": "Opens at 8."})
    assert _notices(junior, conversation) == [
        ("ticket_update", "resolved"),
        ("ticket_resolution", None),
    ]


def test_a_ticket_without_a_conversation_posts_nowhere(sign_in, db):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)
    mentor.post(f"{URL}/{ticket['id']}/claim")
    mentor.post(f"{URL}/{ticket['id']}/resolve", json={"summary": "Done."})
    assert ticket["conversation_id"] is None
    assert db.scalars(select(Message)).all() == []


def test_mentors_never_get_the_conversation(sign_in):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    conversation, ticket = _escalated(junior)
    assert ticket["conversation_id"] == conversation
    assert junior.get(f"{URL}/{ticket['id']}").json()["conversation_id"] == conversation
    mentor.post(f"{URL}/{ticket['id']}/claim")
    mentor.post(f"{URL}/{ticket['id']}/resolve", json={"summary": "Opens at 8."})

    seen = mentor.get(f"{URL}/{ticket['id']}")
    assert seen.json()["conversation_id"] is None
    assert conversation not in seen.text
    assert mentor.get(f"{CHAT}/{conversation}").status_code == 404
    assert mentor.get(f"{CHAT}/{conversation}/messages").status_code == 404


def test_the_conversation_lists_its_tickets_with_their_current_status(sign_in):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    conversation, ticket = _escalated(junior, title="Cafeteria hours")
    detail = junior.get(f"{CHAT}/{conversation}").json()
    assert detail["escalated"] is True
    assert detail["tickets"] == [
        {
            "id": ticket["id"],
            "ticket_number": ticket["ticket_number"],
            "title": "Cafeteria hours",
            "status": "open",
            "assigned_to": None,
        }
    ]
    mentor.post(f"{URL}/{ticket['id']}/claim")
    linked = junior.get(f"{CHAT}/{conversation}").json()["tickets"][0]
    assert linked["status"] == "in_progress"
    assert linked["assigned_to"]["name"] == "Meera Iyer"
    renamed = junior.patch(f"{CHAT}/{conversation}", json={"title": "Lunch"}).json()
    assert renamed["tickets"][0]["id"] == ticket["id"]
    # Lists stay as they were, and other conversations have no tickets.
    assert "tickets" not in junior.get(CHAT).json()["items"][0]
    other = junior.post(CHAT).json()["id"]
    assert junior.get(f"{CHAT}/{other}").json()["tickets"] == []
    assert sign_in("junior2").get(f"{CHAT}/{conversation}").status_code == 404


# --- Ticket messages are never AI output or AI context ------------------------------------------


class Recording(FakeProvider):
    """The simulated model, which also keeps every prompt it was given."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def generate(self, system, user, json_schema=None) -> LLMResult:
        self.prompts.append(user)
        return super().generate(system, user, json_schema)


class Unsure:
    name, model, mode = "unsure", "test", "live"

    def generate(self, system, user, json_schema=None) -> LLMResult:
        text = {"answer": "", "evidence_status": "insufficient", "source_ids": []}
        return LLMResult(json.dumps(text), self.name, self.model)

    def is_reachable(self) -> bool:
        return True


def test_ticket_messages_are_not_sent_to_the_model(add_document, sign_in):
    add_document()
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    asked = ask(junior, QUESTION)
    conversation = asked["conversation_id"]
    ticket = escalate(junior, asked["reply"]["id"])["id"]
    mentor.post(f"{URL}/{ticket}/claim")
    mentor.post(f"{URL}/{ticket}/resolve", json={"summary": "Use the Bluebird procedure."})

    model = Recording()
    with registry.override(llm=model):
        response = junior.post(
            f"{CHAT}/{conversation}/messages", json={"content": "And for a pushed commit?"}
        )
    assert response.status_code == 201, response.text
    prompt = model.prompts[0]
    assert QUESTION in prompt
    assert "Bluebird" not in prompt
    assert "working on ticket" not in prompt
    assert "was resolved" not in prompt


def test_ticket_messages_do_not_reset_the_count_of_unanswered_questions(sign_in):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    conversation = junior.post(CHAT).json()["id"]

    def unsure(question: str) -> dict:
        with registry.override(llm=Unsure()):
            response = junior.post(f"{CHAT}/{conversation}/messages", json={"content": question})
        assert response.status_code == 201, response.text
        return response.json()["reply"]

    unsure("Question one?")
    second = unsure("Question two?")
    ticket = escalate(junior, second["id"])["id"]
    mentor.post(f"{URL}/{ticket}/claim")
    reply = unsure("Question three?")
    assert "You have asked 3 times in a row without a clear answer." in reply["escalation_reasons"]


def test_the_latest_question_can_still_be_edited_after_a_notice(sign_in):
    junior = sign_in("junior1")
    conversation, _ = _escalated(junior)
    question = _chat(junior, conversation)[0]
    assert _chat(junior, conversation)[-1]["kind"] == "ticket_update"
    response = junior.post(
        f"{CHAT}/{conversation}/messages",
        json={"content": "When does the canteen open?", "replaces": question["id"]},
    )
    assert response.status_code == 201, response.text
    assert response.json()["question"]["replaces"] == question["id"]


def test_search_rating_and_reports_ignore_ticket_messages(sign_in):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    conversation, ticket = _escalated(junior)
    mentor.post(f"{URL}/{ticket['id']}/claim")
    mentor.post(f"{URL}/{ticket['id']}/resolve", json={"summary": "Ask Zanzibar desk."})

    assert junior.get(CHAT, params={"search": "Zanzibar"}).json()["total"] == 0
    assert junior.get(CHAT, params={"search": "working on ticket"}).json()["total"] == 0
    for message in [m for m in _chat(junior, conversation) if m["ticket_id"]]:
        address = f"/api/v1/messages/{message['id']}"
        rated = junior.post(f"{address}/feedback", json={"rating": "helpful"})
        assert rated.status_code == 409
        assert rated.json()["error"]["code"] == "NOT_AN_ANSWER"
        assert junior.post(f"{address}/report", json={"reason": "inaccurate"}).status_code == 409
    # Nor can they be shared in a new ticket: only questions and AI answers can.
    notice = next(m for m in _chat(junior, conversation) if m["kind"] == "ticket_update")
    shared = junior.post(
        URL, json={"title": "Again", "description": "Again please", "message_ids": [notice["id"]]}
    )
    assert shared.status_code == 422
    assert shared.json()["error"]["code"] == "NOT_SHAREABLE"


def test_history_leaves_ticket_messages_out():
    question = Message(id=uuid.uuid4(), sender_type="user", content="Q?", metadata_json={})
    answer = Message(
        id=uuid.uuid4(),
        sender_type="assistant",
        content="A.",
        metadata_json={"question_id": str(question.id), "evidence_status": "supported"},
    )
    later = Message(id=uuid.uuid4(), sender_type="user", content="Later?", metadata_json={})
    ticket = {"ticket_id": str(uuid.uuid4()), "ticket_number": "EB-000001"}
    notice = Message(
        sender_type="system",
        content="Ticket EB-000001 was resolved.",
        metadata_json={"kind": "ticket_update", "status": "resolved", **ticket},
    )
    # Even with a question ID, a mentor's message is never taken for the AI's answer.
    resolution = Message(
        sender_type="mentor",
        content="Do this.",
        metadata_json={"kind": "ticket_resolution", "question_id": str(later.id), **ticket},
    )
    with_ticket = history.turns_of([question, answer, later, notice, resolution])
    assert with_ticket == history.turns_of([question, answer, later])
    assert with_ticket[-1] == history.Turn("Later?")
    assert history.unresolved_streak(with_ticket) == 1
