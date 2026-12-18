"""Slice 3.3: files on tickets and replies, with the document checks and an access check on
every download."""

import pytest
from sqlalchemy import select

from app.models import AuditLog, TicketAttachment
from app.services import registry
from tests.conftest import escalate

URL = "/api/v1/tickets"
NOTES = b"# Error log\n\nThe build fails with error E1234 after the upgrade.\n"


def _claimed(sign_in):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)
    assert mentor.post(f"{URL}/{ticket['id']}/claim").status_code == 200
    return junior, mentor, ticket["id"]


def _attach(client, ticket, content=NOTES, name="error-log.md", **data):
    return client.post(f"{URL}/{ticket}/attachments", files={"file": (name, content)}, data=data)


def test_both_people_on_the_ticket_can_open_the_file(sign_in):
    junior, mentor, ticket = _claimed(sign_in)
    response = _attach(junior, ticket)
    assert response.status_code == 201, response.text
    saved = response.json()
    assert saved["file_name"] == "error-log.md"
    assert saved["size"] == len(NOTES)
    assert saved["message_id"] is None
    assert saved["uploaded_by"]["name"]
    assert "storage_key" not in saved

    for client in (junior, mentor):
        listed = client.get(f"{URL}/{ticket}/attachments").json()
        assert [item["id"] for item in listed] == [saved["id"]]
        download = client.get(f"{URL}/{ticket}/attachments/{saved['id']}")
        assert download.status_code == 200
        assert download.content == NOTES
        assert download.headers["content-disposition"].startswith("attachment;")
        assert "error-log.md" in download.headers["content-disposition"]
        assert download.headers["cache-control"] == "private, no-store"


@pytest.mark.parametrize("name", ["junior2", "mentor2", "reviewer", "admin"])
def test_anyone_else_is_refused(sign_in, name):
    junior, _, ticket = _claimed(sign_in)
    saved = _attach(junior, ticket).json()
    other = sign_in(name)
    assert other.get(f"{URL}/{ticket}/attachments").status_code == 404
    assert other.get(f"{URL}/{ticket}/attachments/{saved['id']}").status_code == 404
    assert _attach(other, ticket).status_code == 404


def test_a_file_cannot_be_opened_through_another_ticket(sign_in):
    junior, _, ticket = _claimed(sign_in)
    saved = _attach(junior, ticket).json()
    own_other = escalate(junior)
    response = junior.get(f"{URL}/{own_other['id']}/attachments/{saved['id']}")
    assert response.status_code == 404


def test_a_file_on_a_reply(sign_in):
    junior, mentor, ticket = _claimed(sign_in)
    reply = mentor.post(f"{URL}/{ticket}/messages", json={"body": "Here is the fix."}).json()
    saved = _attach(mentor, ticket, b"Run the migration again.", "fix.txt", message_id=reply["id"])
    assert saved.status_code == 201, saved.text
    assert saved.json()["message_id"] == reply["id"]
    assert junior.get(f"{URL}/{ticket}/attachments").json()[0]["message_id"] == reply["id"]

    # Only to your own reply on this ticket.
    refused = _attach(junior, ticket, message_id=reply["id"])
    assert refused.status_code == 404
    other = escalate(junior)
    assert _attach(junior, other["id"], message_id=reply["id"]).status_code == 404


@pytest.mark.parametrize(
    ("name", "content", "status", "code"),
    [
        ("notes.exe", b"MZ", 415, "UNSUPPORTED_FILE_TYPE"),
        ("notes.pdf", b"not a pdf at all", 415, "FILE_CONTENT_MISMATCH"),
        ("notes.txt", b"%PDF-1.4 binary", 415, "FILE_CONTENT_MISMATCH"),
        ("notes.md", b"   ", 422, "FILE_EMPTY"),
    ],
)
def test_the_same_checks_as_documents(sign_in, name, content, status, code):
    junior, _, ticket = _claimed(sign_in)
    response = _attach(junior, ticket, content, name)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert junior.get(f"{URL}/{ticket}/attachments").json() == []


def test_too_large_files_are_refused(sign_in, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_size_mb", 1)
    junior, _, ticket = _claimed(sign_in)
    response = _attach(junior, ticket, b"a" * (1024 * 1024 + 1), "big.txt")
    assert response.status_code == 413


def test_files_are_stored_privately_under_a_generated_name(sign_in, db):
    junior, _, ticket = _claimed(sign_in)
    _attach(junior, ticket, name="../../etc/passwd.md")
    stored = db.scalar(select(TicketAttachment))
    assert stored.original_filename == "passwd.md"
    assert stored.storage_key.startswith("tickets/")
    assert "passwd" not in stored.storage_key
    assert registry.storage().read(stored.storage_key) == NOTES


def test_the_creator_may_add_files_to_a_draft_but_a_mentor_in_the_queue_may_not(sign_in):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    draft = escalate(junior, submit=False)
    assert "attach" in draft["allowed_actions"]
    assert _attach(junior, draft["id"]).status_code == 201

    queued = escalate(junior)
    assert "attach" not in mentor.get(f"{URL}/{queued['id']}").json()["allowed_actions"]
    assert _attach(mentor, queued["id"]).status_code == 403


def test_no_files_after_the_ticket_is_finished(sign_in):
    junior, mentor, ticket = _claimed(sign_in)
    mentor.post(f"{URL}/{ticket}/resolve", json={"summary": "Done."})
    assert "attach" not in junior.get(f"{URL}/{ticket}").json()["allowed_actions"]
    response = _attach(junior, ticket)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "TICKET_FINISHED"


def test_at_most_ten_files(sign_in, monkeypatch):
    from app.core.config import get_settings

    # Uploads also count towards the per-minute limit, which is 10 by default.
    monkeypatch.setattr(get_settings(), "rate_limit_upload_per_minute", 50)
    junior, _, ticket = _claimed(sign_in)
    for index in range(10):
        assert _attach(junior, ticket, name=f"log-{index}.md").status_code == 201
    response = _attach(junior, ticket, name="one-more.md")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "TOO_MANY_ATTACHMENTS"


def test_adding_and_opening_are_recorded(sign_in, db):
    junior, mentor, ticket = _claimed(sign_in)
    saved = _attach(junior, ticket).json()
    mentor.get(f"{URL}/{ticket}/attachments/{saved['id']}")

    events = junior.get(f"{URL}/{ticket}/events").json()
    assert events[-1]["kind"] == "attachment_added"
    assert events[-1]["file_name"] == "error-log.md"
    actions = db.scalars(select(AuditLog.action).where(AuditLog.action.like("ticket.attach%")))
    assert sorted(actions) == ["ticket.attachment_added", "ticket.attachment_opened"]
    # The audit log never holds the file name or content.
    facts = db.scalars(select(AuditLog.metadata_json).where(AuditLog.action.like("ticket.att%")))
    assert all("error-log" not in str(item) for item in facts)
