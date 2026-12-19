import logging
import uuid
from typing import Any

from sqlalchemy import select, update

from app.core.db import session_scope
from app.core.logging import request_id_var
from app.models import KnowledgeArticle, KnowledgeSource
from app.services.ingestion import articles
from app.services.ingestion.service import DATABASE_AWAY, ingest_source
from app.services.rag.vector_store import VectorStoreError
from app.workers.celery_app import celery_app

logger = logging.getLogger("app.worker")


# For everything that is prepared for search.
_LIMITS: dict[str, Any] = {
    "autoretry_for": DATABASE_AWAY,
    "retry_backoff": 2,
    "retry_backoff_max": 300,
    "max_retries": 12,
    # What takes longer is marked as failed, so that others are not blocked for ever.
    "soft_time_limit": 30 * 60,
    "time_limit": 32 * 60,
}


@celery_app.task(name="ingest_document", **_LIMITS)
def ingest_document(source_id: str, request_id: str | None = None) -> None:
    request_id_var.set(request_id)  # connects the worker's log lines with the upload
    with session_scope() as db:
        ingest_source(db, uuid.UUID(source_id))


# Up to about two minutes of waiting, enough for a restart of the search index.
_SEARCH_INDEX_TRIES = 6


@celery_app.task(
    name="index_article",
    bind=True,
    **_LIMITS | {"autoretry_for": (*DATABASE_AWAY, VectorStoreError)},
)
def index_article(self: Any, article_id: str, request_id: str | None = None) -> None:
    """No list shows an approved article that failed, so the worker tries harder than for a
    document, which an administrator finds under AI health."""
    request_id_var.set(request_id)  # connects the worker's log lines with the approval
    tries_again = self.request.retries < _SEARCH_INDEX_TRIES
    with session_scope() as db:
        articles.index_article(db, uuid.UUID(article_id), tries_again=tries_again)


def resume_unfinished() -> int:
    """Queue documents and articles again that an earlier worker did not finish, for example after
    a restart. Articles that failed get one more chance: they are short, and people would otherwise
    not notice that the AI never uses them."""
    with session_scope() as db:
        db.execute(
            update(KnowledgeArticle)
            .where(KnowledgeArticle.status == "approved", KnowledgeArticle.index_status == "failed")
            .values(index_status="pending")
        )
        db.commit()
        documents = db.scalars(
            select(KnowledgeSource.id).where(KnowledgeSource.status.in_(("pending", "processing")))
        ).all()
        approved = db.scalars(
            select(KnowledgeArticle.id).where(
                KnowledgeArticle.status == "approved", KnowledgeArticle.index_status == "pending"
            )
        ).all()
    for source_id in documents:
        ingest_document.apply_async(args=[str(source_id)])
    for article_id in approved:
        index_article.apply_async(args=[str(article_id)])
    count = len(documents) + len(approved)
    if count:
        logger.info("Unfinished documents and articles were queued again", extra={"count": count})
    return count


# --- Scheduled jobs (Phase 6), run by the worker's built-in scheduler -------------------------


@celery_app.task(name="publish_announcements", autoretry_for=DATABASE_AWAY, max_retries=3)
def publish_announcements() -> int:
    """Sends announcements whose start has come (slice 6.5)."""
    from app.services import announcements

    with session_scope() as db:
        return announcements.publish_due(db)


@celery_app.task(name="apply_retention", autoretry_for=DATABASE_AWAY, max_retries=3)
def apply_retention() -> dict:
    """Removes or anonymises records past their retention period (slice 6.7). Every period is 0
    (keep for ever) until an administrator chooses one."""
    from app.services import privacy

    with session_scope() as db:
        return privacy.run_retention(db, dry_run=False)


@celery_app.task(name="send_emails", autoretry_for=DATABASE_AWAY, max_retries=3)
def send_emails(request_id: str | None = None) -> int:
    """Sends notifications that wait for email (slice 7.7)."""
    from app.services import email

    request_id_var.set(request_id)
    with session_scope() as db:
        return email.send_pending(db)
