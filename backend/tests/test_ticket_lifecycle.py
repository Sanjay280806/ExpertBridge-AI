"""Slice 3.1: the full ticket lifecycle, with a timeline event for every change."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select, update

from app.models import AuditLog, User
from tests.conftest import escalate

URL = "/api/v1/tickets"


def _claimed(sign_in, junior_name="junior1", mentor_name="mentor1"):
    junior, mentor = sign_in(junior_name), sign_in(mentor_name)
    ticket = escalate(junior)
    assert mentor.post(f"{URL}/{ticket['id']}/claim").status_code == 200
    return junior, mentor, ticket["id"]


def _resolved(sign_in):
    junior, mentor, ticket = _claimed(sign_in)
    response = mentor.post(f"{URL}/{ticket}/resolve", json={"summary": "Restart the service."})
    assert response.status_code == 200, response.text
    return junior, mentor, ticket


def _timeline(client, ticket):
    response = client.get(f"{URL}/{ticket}/events")
    assert response.status_code == 200, response.text
    return [(e["kind"], e["from_status"], e["to_status"]) for e in response.json()]


# --- Asking the employee for information ------------------------------------------------------


def test_mentor_asks_for_information_and_the_reply_resumes_the_ticket(sign_in):
    junior, mentor, ticket = _claimed(sign_in)

    asked = mentor.post(
        f"{URL}/{ticket}/request-information", json={"question": "Which error do you see?"}
    ).json()
    assert asked["status"] == "waiting_for_employee"
    assert asked["allowed_actions"] == ["reply", "attach", "resume", "resolve", "note"]
    seen = junior.get(f"{URL}/{ticket}").json()
    assert seen["status"] == "waiting_for_employee"
    assert seen["allowed_actions"] == ["reply", "attach", "cancel"]

    junior.post(f"{URL}/{ticket}/messages", json={"body": "Error 502."})
    assert junior.get(f"{URL}/{ticket}").json()["status"] == "in_progress"
    messages = junior.get(f"{URL}/{ticket}/messages").json()["items"]
    assert [m["body"] for m in messages] == ["Which error do you see?", "Error 502."]
    assert _timeline(junior, ticket)[-2:] == [
        ("status_changed", "in_progress", "waiting_for_employee"),
        ("status_changed", "waiting_for_employee", "in_progress"),
    ]


def test_mentor_can_resume_or_resolve_while_waiting(sign_in):
    _, mentor, ticket = _claimed(sign_in)
    mentor.post(f"{URL}/{ticket}/request-information", json={"question": "Any news?"})
    assert mentor.post(f"{URL}/{ticket}/resume").json()["status"] == "in_progress"

    mentor.post(f"{URL}/{ticket}/request-information", json={"question": "Still there?"})
    resolved = mentor.post(f"{URL}/{ticket}/resolve", json={"summary": "Fixed by a restart."})
    assert resolved.json()["status"] == "resolved"


def test_only_the_assigned_mentor_asks_for_information(sign_in):
    junior, _, ticket = _claimed(sign_in)
    other = sign_in("mentor2")
    body = {"question": "Which error do you see?"}
    assert other.post(f"{URL}/{ticket}/request-information", json=body).status_code == 404
    assert junior.post(f"{URL}/{ticket}/request-information", json=body).status_code == 403
    assert junior.post(f"{URL}/{ticket}/resume").status_code == 403


# --- Closing and reopening --------------------------------------------------------------------


def test_resolved_ticket_is_closed_and_reopened_by_the_employee(sign_in):
    junior, mentor, ticket = _resolved(sign_in)
    assert junior.get(f"{URL}/{ticket}").json()["allowed_actions"] == ["close", "reopen"]

    closed = junior.post(f"{URL}/{ticket}/close").json()
    assert closed["status"] == "closed"
    assert closed["closed_at"]
    assert closed["allowed_actions"] == ["reopen"]
    late = junior.post(f"{URL}/{ticket}/messages", json={"body": "One more thing"})
    assert late.json()["error"]["message"] == "This ticket is closed. Reopen it to reply."

    reopened = junior.post(f"{URL}/{ticket}/reopen", json={"reason": "It broke again."}).json()
    # Back to the same mentor, who can reply at once.
    assert reopened["status"] == "in_progress"
    assert reopened["assigned_to"]["name"] == "Meera Iyer"
    assert reopened["resolved_at"] is None and reopened["closed_at"] is None
    assert mentor.get(f"{URL}/{ticket}").json()["allowed_actions"] == [
        "reply",
        "attach",
        "assign",
        "request_information",
        "resolve",
        "note",
    ]

    events = junior.get(f"{URL}/{ticket}/events").json()
    reopen = next(e for e in events if e["to_status"] == "reopened")
    assert reopen["reason"] == "It broke again."
    assert reopen["actor"]["name"] == "Arun Kumar"
    # The return to the mentor is done by the system, not by the employee.
    assert events[-1]["to_status"] == "in_progress" and events[-1]["actor"] is None


def test_mentor_can_close_and_reopen_too(sign_in):
    _, mentor, ticket = _resolved(sign_in)
    assert mentor.post(f"{URL}/{ticket}/close").json()["status"] == "closed"
    reopened = mentor.post(f"{URL}/{ticket}/reopen", json={"reason": "Wrong fix."})
    assert reopened.json()["status"] == "in_progress"


def test_reopened_ticket_goes_to_the_queue_when_the_mentor_is_gone(sign_in, db):
    junior, _, ticket = _resolved(sign_in)
    db.execute(update(User).where(User.email.like("mentor1@%")).values(is_active=False))
    db.commit()

    reopened = junior.post(f"{URL}/{ticket}/reopen", json={"reason": "It broke again."}).json()
    assert reopened["status"] == "open"
    assert reopened["assigned_to"] is None
    queue = sign_in("mentor2").get(URL, params={"view": "unassigned"}).json()
    assert [t["id"] for t in queue["items"]] == [ticket]
    assert _timeline(junior, ticket)[-3:] == [
        ("status_changed", "resolved", "reopened"),
        ("status_changed", "reopened", "open"),
        ("assigned", None, None),
    ]


@pytest.mark.parametrize("body", [{}, {"reason": ""}, {"reason": "  "}, {"reason": "x" * 1001}])
def test_reopening_needs_a_reason(sign_in, body):
    junior, _, ticket = _resolved(sign_in)
    assert junior.post(f"{URL}/{ticket}/reopen", json=body).status_code == 422


def test_unfinished_ticket_cannot_be_closed_or_reopened(sign_in):
    junior, _, ticket = _claimed(sign_in)
    close = junior.post(f"{URL}/{ticket}/close")
    assert close.status_code == 409
    assert close.json()["error"] == {
        "code": "INVALID_TICKET_STATUS",
        "message": "This ticket is in progress, so that is not possible.",
        "details": [],
    }
    reopen = junior.post(f"{URL}/{ticket}/reopen", json={"reason": "Why not"})
    assert reopen.status_code == 409


# --- Cancelling and rejecting -----------------------------------------------------------------


def test_employee_cancels_their_ticket(sign_in):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)["id"]
    assert junior.get(f"{URL}/{ticket}").json()["allowed_actions"] == ["reply", "attach", "cancel"]

    cancelled = junior.post(f"{URL}/{ticket}/cancel", json={"reason": "Solved it myself."})
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["allowed_actions"] == []
    assert mentor.get(URL, params={"view": "unassigned"}).json()["total"] == 0
    late = mentor.post(f"{URL}/{ticket}/claim")
    assert late.status_code == 409
    assert late.json()["error"]["message"] == "This ticket no longer waits for a mentor."
    assert junior.post(f"{URL}/{ticket}/messages", json={"body": "Hi"}).status_code == 409


def test_employee_can_cancel_while_a_mentor_works_on_it(sign_in):
    junior, mentor, ticket = _claimed(sign_in)
    assert junior.post(f"{URL}/{ticket}/cancel", json={}).json()["status"] == "cancelled"
    # The mentor still sees the ticket, and that it was cancelled.
    assert mentor.get(f"{URL}/{ticket}").json()["status"] == "cancelled"
    assert mentor.post(f"{URL}/{ticket}/cancel", json={}).status_code == 403


def test_mentor_rejects_a_ticket_with_a_reason(sign_in):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)["id"]
    assert mentor.get(f"{URL}/{ticket}").json()["allowed_actions"] == [
        "claim",
        "assign",
        "reject",
        "note",
    ]
    assert mentor.post(f"{URL}/{ticket}/reject", json={}).status_code == 422

    reason = "This is a facilities question. Please ask the office desk."
    rejected = mentor.post(f"{URL}/{ticket}/reject", json={"reason": reason}).json()
    assert rejected["status"] == "rejected"
    events = junior.get(f"{URL}/{ticket}/events").json()
    assert events[-1]["to_status"] == "rejected"
    assert events[-1]["reason"] == reason
    assert events[-1]["actor"]["name"] == "Meera Iyer"
    assert junior.get(f"{URL}/{ticket}").json()["allowed_actions"] == []


def test_rejecting_is_for_mentors_and_only_before_the_work_starts(sign_in):
    junior, mentor, ticket = _claimed(sign_in)
    body = {"reason": "Not for us."}
    assert junior.post(f"{URL}/{ticket}/reject", json=body).status_code == 403
    # Claimed means accepted: from now on it is resolved, not rejected.
    assert mentor.post(f"{URL}/{ticket}/reject", json=body).status_code == 409

    own = escalate(mentor)["id"]
    assert sign_in("mentor1").post(f"{URL}/{own}/reject", json=body).status_code == 403


# --- Every change is recorded -----------------------------------------------------------------


def test_timeline_records_every_change_with_who_and_what(sign_in):
    junior, mentor, ticket = _claimed(sign_in)
    mentor.post(f"{URL}/{ticket}/request-information", json={"question": "Which version?"})
    junior.post(f"{URL}/{ticket}/messages", json={"body": "Version 2."})
    mentor.post(f"{URL}/{ticket}/resolve", json={"summary": "Update to version 3."})
    junior.post(f"{URL}/{ticket}/close")

    assert _timeline(junior, ticket) == [
        ("created", None, "draft"),
        ("status_changed", "draft", "submitted"),
        ("status_changed", "submitted", "open"),
        ("status_changed", "open", "assigned"),
        ("assigned", None, None),
        ("status_changed", "assigned", "in_progress"),
        ("status_changed", "in_progress", "waiting_for_employee"),
        ("status_changed", "waiting_for_employee", "in_progress"),
        ("status_changed", "in_progress", "resolved"),
        ("status_changed", "resolved", "closed"),
    ]
    events = mentor.get(f"{URL}/{ticket}/events").json()
    assigned = next(e for e in events if e["kind"] == "assigned")
    assert assigned["mentor"]["name"] == "Meera Iyer"
    assert [e["actor"]["name"] if e["actor"] else None for e in events] == [
        "Arun Kumar",
        "Arun Kumar",
        None,  # the system puts a submitted ticket in the queue
        "Meera Iyer",
        "Meera Iyer",
        "Meera Iyer",
        "Meera Iyer",
        "Arun Kumar",  # the reply that answered the question
        "Meera Iyer",
        "Arun Kumar",
    ]


def test_audit_log_keeps_statuses_but_never_the_reason_text(sign_in, db):
    junior, _, ticket = _resolved(sign_in)
    junior.post(f"{URL}/{ticket}/reopen", json={"reason": "secret reason text"})
    entries = db.scalars(select(AuditLog).where(AuditLog.action == "ticket.status_changed"))
    facts = [entry.metadata_json for entry in entries]
    assert {"old": "resolved", "new": "reopened"} in facts
    assert "secret reason text" not in json.dumps(facts)


@pytest.mark.parametrize("stranger", ["junior2", "mentor2", "reviewer", "admin"])
def test_timeline_is_hidden_from_everyone_not_involved(sign_in, stranger):
    _, _, ticket = _claimed(sign_in)
    client = sign_in(stranger)
    assert client.get(f"{URL}/{ticket}/events").status_code == 404
    assert client.post(f"{URL}/{ticket}/close").status_code == 404
    assert client.post(f"{URL}/{ticket}/cancel", json={}).status_code == 404


def test_two_changes_at_once_give_one_success_and_one_conflict(sign_in):
    """Every change locks the ticket, so a second, late change gets a clear conflict."""
    junior, mentor, ticket = _claimed(sign_in)
    attempts = [
        lambda: mentor.post(f"{URL}/{ticket}/resolve", json={"summary": "First."}),
        lambda: junior.post(f"{URL}/{ticket}/cancel", json={}),
    ]
    with ThreadPoolExecutor(2) as pool:
        responses = [r.result() for r in [pool.submit(a) for a in attempts]]
    assert sorted(r.status_code for r in responses) == [200, 409]
    loser = next(r for r in responses if r.status_code == 409)
    assert loser.json()["error"]["code"] == "INVALID_TICKET_STATUS"


def test_finished_tickets_leave_the_dashboard(sign_in):
    junior = sign_in("junior1")
    kept = escalate(junior, title="Still open")
    cancelled = escalate(junior, title="Cancelled")
    junior.post(f"{URL}/{cancelled['id']}/cancel", json={})
    panel = junior.get("/api/v1/dashboard").json()["employee"]["open_tickets"]
    assert [t["title"] for t in panel["items"]] == [kept["title"]]
    assert panel["total"] == 1
