import logging
import uuid

from sqlalchemy import select

from app.core.db import session_scope
from app.core.logging import request_id_var
from app.models import KnowledgeSource
from app.services.ingestion.service import DATABASE_AWAY, ingest_source
from app.workers.celery_app import celery_app

logger = logging.getLogger("app.worker")


@celery_app.task(
    name="ingest_document",
    autoretry_for=DATABASE_AWAY,
    retry_backoff=2,
    retry_backoff_max=300,
    max_retries=12,
    # A document that takes longer is marked as failed, so that others are not blocked for ever.
    soft_time_limit=30 * 60,
    time_limit=32 * 60,
)
def ingest_document(source_id: str, request_id: str | None = None) -> None:
    request_id_var.set(request_id)  # connects the worker's log lines with the upload
    with session_scope() as db:
        ingest_source(db, uuid.UUID(source_id))


def resume_unfinished() -> int:
    """Queue documents again that an earlier worker did not finish, for example after a restart."""
    with session_scope() as db:
        unfinished = db.scalars(
            select(KnowledgeSource.id).where(KnowledgeSource.status.in_(("pending", "processing")))
        ).all()
    for source_id in unfinished:
        ingest_document.apply_async(args=[str(source_id)])
    if unfinished:
        logger.info("Unfinished documents were queued again", extra={"count": len(unfinished)})
    return len(unfinished)
