"""Slice 6.7: retention, the access policy for private content (D17), and search clean-up."""

from datetime import timedelta

from sqlalchemy import func, select, update

from app.models import (
    AuditLog,
    Conversation,
    KnowledgeChunk,
    Notification,
    Ticket,
    TicketMessage,
    utcnow,
)
from tests.conftest import ask, escalate

URL = "/api/v1/admin/privacy"


def _age(db, model, column, days: int) -> None:
    db.execute(update(model).values({column: utcnow() - timedelta(days=days)}))
    db.commit()


def test_nothing_is_removed_under_the_default_policy(sign_in, db):
    admin, junior = sign_in("admin"), sign_in("junior1")
    ask(junior, "How do I undo the last commit?")
    _age(db, Conversation, "updated_at", 5000)
    policy = admin.get(URL).json()
    assert policy == {
        "conversation_days": 0,
        "notification_days": 0,
        "closed_ticket_days": 0,
        "audit_days": 0,
        "admin_private_access": False,
    }
    run = admin.post(f"{URL}/retention-run").json()
    assert run == {
        "dry_run": False,
        "conversations": 0,
        "notifications": 0,
        "tickets": 0,
        "audit_entries": 0,
    }
    assert db.scalar(select(func.count()).select_from(Conversation)) == 1


def test_expired_records_are_removed_by_the_job(sign_in, db):
    from app.core.db import session_scope
    from app.workers.tasks import apply_retention

    admin, junior = sign_in("admin"), sign_in("junior1")
    old = ask(junior, "How do I undo the last commit?")
    db.execute(
        update(Conversation)
        .where(Conversation.id == old["conversation_id"])
        .values(updated_at=utcnow() - timedelta(days=40))
    )
    db.commit()
    ask(junior, "A recent question")
    response = admin.put(URL, json={"conversation_days": 30})
    assert response.status_code == 200, response.text

    preview = admin.get(f"{URL}/retention-preview").json()
    assert preview["dry_run"] is True
    assert preview["conversations"] == 1
    assert db.scalar(select(func.count()).select_from(Conversation)) == 2

    apply_retention()  # what the daily job runs
    with session_scope() as session:
        left = session.scalars(select(Conversation.title)).all()
    assert len(left) == 1
    assert junior.get(f"/api/v1/conversations/{old['conversation_id']}").status_code == 404
    assert db.scalar(select(AuditLog).where(AuditLog.action == "retention.run")) is not None


def test_finished_tickets_are_anonymised_and_keep_their_figures(sign_in, db):
    admin, junior = sign_in("admin"), sign_in("junior1")
    ticket = escalate(junior, title="Payment fails", description="Card 4111 declined")
    db.execute(
        update(Ticket).values(
            status="closed", closed_at=utcnow() - timedelta(days=400), resolution_summary="Fixed"
        )
    )
    db.execute(update(TicketMessage).values(body="private detail"))
    db.commit()
    admin.put(URL, json={"closed_ticket_days": 365})
    assert admin.post(f"{URL}/retention-run").json()["tickets"] == 1
    db.expire_all()
    kept = db.get(Ticket, ticket["id"])
    assert kept.description == "Removed after the retention period."
    assert kept.resolution_summary is None
    assert kept.anonymised_at is not None
    assert kept.title == "Payment fails"  # titles and figures stay for analytics
    assert kept.status == "closed"
    # Running again changes nothing.
    assert admin.post(f"{URL}/retention-run").json()["tickets"] == 0


def test_old_notifications_go(sign_in, db):
    admin = sign_in("admin")
    escalate(
        sign_in("junior1"), title="Urgent", description="Payments are down", priority="urgent", urgent_reason="Down"
    )
    assert db.scalar(select(func.count()).select_from(Notification)) >= 1
    _age(db, Notification, "created_at", 100)
    admin.put(URL, json={"notification_days": 90})
    assert admin.post(f"{URL}/retention-run").json()["notifications"] >= 1
    assert db.scalar(select(func.count()).select_from(Notification)) == 0


def test_an_admin_cannot_open_a_private_conversation_under_the_default_policy(sign_in, db):
    junior, admin = sign_in("junior1"), sign_in("admin")
    asked = ask(junior, "A private question")
    conversation = asked["conversation_id"]
    # Neither the normal page nor the admin view.
    assert admin.get(f"/api/v1/conversations/{conversation}").status_code == 404
    refused = admin.get(f"/api/v1/admin/conversations/{conversation}")
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "PRIVATE_CONTENT_LOCKED"
    assert (
        db.scalar(select(AuditLog).where(AuditLog.action == "conversation.opened_by_admin")) is None
    )


def test_when_the_policy_allows_it_every_opening_is_audited(sign_in, db):
    junior, admin = sign_in("junior1"), sign_in("admin")
    conversation = ask(junior, "A private question")["conversation_id"]
    admin.put(URL, json={"admin_private_access": True})
    opened = admin.get(f"/api/v1/admin/conversations/{conversation}")
    assert opened.status_code == 200, opened.text
    assert opened.json()["owner"]["name"] == "Arun Kumar"
    assert opened.json()["messages"][0]["content"] == "A private question"
    entry = db.scalar(select(AuditLog).where(AuditLog.action == "conversation.opened_by_admin"))
    assert str(entry.entity_id) == conversation
    # Still read-only: the normal endpoints stay closed.
    assert admin.get(f"/api/v1/conversations/{conversation}").status_code == 404
    # Other roles never.
    assert sign_in("reviewer").get(f"/api/v1/admin/conversations/{conversation}").status_code == 403


def test_archiving_a_document_removes_its_chunks_and_vectors(add_document, sign_in, db, adapters):
    document = add_document()
    assert db.scalar(
        select(func.count()).where(KnowledgeChunk.knowledge_source_id == document["id"])
    )
    response = sign_in("admin").delete(f"/api/v1/knowledge/sources/{document['id']}")
    assert response.status_code == 200, response.text
    assert (
        db.scalar(select(func.count()).where(KnowledgeChunk.knowledge_source_id == document["id"]))
        == 0
    )
    assert not [r for r in adapters.records.values() if r.source_id == document["id"]]


def test_policy_values_are_checked(sign_in):
    admin = sign_in("admin")
    assert admin.put(URL, json={"audit_days": 30}).status_code == 422
    assert admin.put(URL, json={"conversation_days": -1}).status_code == 422
    assert admin.put(URL, json={"admin_private_access": None}).status_code == 422
    assert admin.put(URL, json={"other": 1}).status_code == 422
