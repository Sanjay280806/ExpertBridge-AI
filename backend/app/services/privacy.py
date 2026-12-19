"""Privacy and retention (slice 6.7, spec §5.4, §14, decision D17).

- Retention: records older than the chosen number of days are removed or anonymised by a scheduled
  job. Every period is 0 (keep for ever) until an administrator chooses one, so nothing is removed
  by default. A dry run counts what would go, without changing anything.
- Admin access to private content: off by default. When an administrator switches it on, they can
  read (never change) another person's conversation, and every opening is audited.
- Search index: a document or article taken out of use loses its chunks and vectors.
- Conversations are never used to train models: answers come from a hosted or local model through
  its normal API, and nothing here exports conversations.
"""

import logging
import uuid
from datetime import timedelta

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError, not_found
from app.models import (
    AuditLog,
    Conversation,
    KnowledgeChunk,
    Notification,
    Ticket,
    TicketAttachment,
    TicketMessage,
    utcnow,
)
from app.services import audit, registry
from app.services import settings as app_settings
from app.services.auth import CurrentUser
from app.services.rag.vector_store import VectorStoreError

logger = logging.getLogger("app.privacy")

REMOVED = "Removed after the retention period."
FINISHED = ("resolved", "closed", "cancelled", "rejected")

POLICY = {
    "conversation_days": app_settings.RETAIN_CONVERSATIONS,
    "notification_days": app_settings.RETAIN_NOTIFICATIONS,
    "closed_ticket_days": app_settings.RETAIN_CLOSED_TICKETS,
    "audit_days": app_settings.RETAIN_AUDIT,
    "admin_private_access": app_settings.ADMIN_PRIVATE_ACCESS,
}


def policy(db: Session) -> dict:
    return {name: app_settings.get(db, key) for name, key in POLICY.items()}


def change_policy(db: Session, current: CurrentUser, changes: dict) -> dict:
    before = policy(db)
    for name, value in changes.items():
        if before[name] != value:
            app_settings.put(db, current, POLICY[name], value)
    return policy(db)


# --- The search index ---------------------------------------------------------------------------


def remove_from_search(db: Session, parent_id: uuid.UUID) -> None:
    """Deletes the chunks of a document or article, and its vectors. Answers that cited them keep
    their citation text; the link to the chunk becomes empty."""
    db.execute(
        delete(KnowledgeChunk).where(
            or_(
                KnowledgeChunk.knowledge_source_id == parent_id,
                KnowledgeChunk.knowledge_article_id == parent_id,
            )
        )
    )
    try:
        registry.vector_store().replace_source(str(parent_id), [])
    except VectorStoreError:
        # The database change alone stops its use; the vectors only take space.
        logger.warning("Could not remove vectors", extra={"parent_id": str(parent_id)})


# --- Retention ----------------------------------------------------------------------------------


def _cutoff(db: Session, key: str):
    days = int(app_settings.get(db, key) or 0)
    return utcnow() - timedelta(days=days) if days > 0 else None


def _finished_before(cutoff):
    ended = func.coalesce(Ticket.closed_at, Ticket.resolved_at, Ticket.updated_at)
    return (Ticket.status.in_(FINISHED), ended < cutoff, Ticket.anonymised_at.is_(None))


def run_retention(db: Session, *, dry_run: bool, actor_id: uuid.UUID | None = None) -> dict:
    """Counts, and unless `dry_run` removes, what is past its retention period."""
    counts = {"conversations": 0, "notifications": 0, "tickets": 0, "audit_entries": 0}

    if cutoff := _cutoff(db, app_settings.RETAIN_CONVERSATIONS):
        # Tickets keep their own copy of what was shared (D14), so they are not affected.
        old = select(Conversation.id).where(Conversation.updated_at < cutoff)
        counts["conversations"] = db.scalar(select(func.count()).select_from(old.subquery())) or 0
        if not dry_run:
            db.execute(delete(Conversation).where(Conversation.id.in_(old)))

    if cutoff := _cutoff(db, app_settings.RETAIN_NOTIFICATIONS):
        old = select(Notification.id).where(Notification.created_at < cutoff)
        counts["notifications"] = db.scalar(select(func.count()).select_from(old.subquery())) or 0
        if not dry_run:
            db.execute(delete(Notification).where(Notification.id.in_(old)))

    if cutoff := _cutoff(db, app_settings.RETAIN_CLOSED_TICKETS):
        # Anonymised, not deleted: the figures (status, times, category) stay for analytics.
        ids = list(db.scalars(select(Ticket.id).where(*_finished_before(cutoff))))
        counts["tickets"] = len(ids)
        if ids and not dry_run:
            _anonymise_tickets(db, ids)

    if cutoff := _cutoff(db, app_settings.RETAIN_AUDIT):
        old = select(AuditLog.id).where(AuditLog.created_at < cutoff)
        counts["audit_entries"] = db.scalar(select(func.count()).select_from(old.subquery())) or 0
        if not dry_run:
            db.execute(delete(AuditLog).where(AuditLog.id.in_(old)))

    if not dry_run:
        audit.record(db, "retention.run", "setting", None, actor_id, **counts)
        db.commit()
    return counts


def _anonymise_tickets(db: Session, ids: list[uuid.UUID]) -> None:
    db.execute(
        update(Ticket)
        .where(Ticket.id.in_(ids))
        .values(
            description=REMOVED,
            attempted_steps=None,
            expected_outcome=None,
            urgent_reason=None,
            resolution_summary=None,
            visibility_context_json=None,
            anonymised_at=utcnow(),
        )
    )
    db.execute(update(TicketMessage).where(TicketMessage.ticket_id.in_(ids)).values(body=REMOVED))
    keys = list(
        db.scalars(select(TicketAttachment.storage_key).where(TicketAttachment.ticket_id.in_(ids)))
    )
    db.execute(delete(TicketAttachment).where(TicketAttachment.ticket_id.in_(ids)))
    for key in keys:
        try:
            registry.storage().delete(key)
        except OSError:
            logger.warning("Could not delete an attachment file", extra={"key": key})


# --- Admin access to private content (D17) -------------------------------------------------------


def open_private_conversation(
    db: Session, current: CurrentUser, conversation_id: uuid.UUID
) -> Conversation:
    """Only while the policy allows it, and audited every time."""
    if not app_settings.get(db, app_settings.ADMIN_PRIVATE_ACCESS):
        raise AppError(
            403,
            "PRIVATE_CONTENT_LOCKED",
            "Private conversations are closed to administrators by the access policy.",
        )
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise not_found("conversation")
    audit.record(
        db,
        "conversation.opened_by_admin",
        "conversation",
        conversation.id,
        current.id,
        owner_id=str(conversation.owner_user_id),
    )
    db.commit()
    return conversation
