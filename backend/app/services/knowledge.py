"""Managing the company documents that the AI may use."""

import logging
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import conflict, not_found
from app.models import KnowledgeSource, utcnow
from app.services import audit, registry
from app.services.files import CheckedFile
from app.workers import queue

logger = logging.getLogger("app.knowledge")


def list_sources(db: Session, limit: int, offset: int) -> tuple[list[KnowledgeSource], int]:
    total = db.scalar(select(func.count()).select_from(KnowledgeSource)) or 0
    items = db.scalars(
        select(KnowledgeSource)
        .options(joinedload(KnowledgeSource.owner))
        .order_by(KnowledgeSource.uploaded_at.desc(), KnowledgeSource.id)
        .limit(limit)
        .offset(offset)
    )
    return list(items), total


def get_source(db: Session, source_id: uuid.UUID, *, lock: bool = False) -> KnowledgeSource:
    query = select(KnowledgeSource).where(KnowledgeSource.id == source_id)
    if lock:
        query = query.with_for_update(of=KnowledgeSource)
    source = db.scalar(query)
    if source is None:
        raise not_found("document")
    return source


def add_source(
    db: Session, owner_id: uuid.UUID, file: CheckedFile, title: str, description: str = ""
) -> KnowledgeSource:
    storage = registry.storage()
    key = storage.save("knowledge", file.extension, file.data)
    source = KnowledgeSource(
        title=title,
        description=description,
        file_name=file.name,
        storage_key=key,
        mime_type=file.mime_type,
        file_size=len(file.data),
        checksum=file.checksum,
        owner_user_id=owner_id,
    )
    try:
        db.add(source)
        db.flush()
        audit.record(db, "document.uploaded", "knowledge_source", source.id, owner_id)
        db.commit()
    except Exception:
        storage.delete(key)
        raise

    try:
        queue.enqueue_ingestion(source.id)
    except queue.QueueUnavailable:
        logger.warning("Could not queue document", extra={"source_id": str(source.id)})
        source.status = "failed"
        source.error_message = (
            "The processing service could not be reached. Please upload the document again."
        )
        db.commit()
    return source


def approve(db: Session, actor_id: uuid.UUID, source_id: uuid.UUID) -> KnowledgeSource:
    source = get_source(db, source_id, lock=True)
    if source.approval_status == "approved":
        return source
    if source.status != "indexed":
        raise conflict(
            "DOCUMENT_NOT_READY", "This document can be approved once it has been processed."
        )
    source.approval_status = "approved"
    source.approved_by = actor_id
    source.approved_at = utcnow()
    audit.record(db, "document.approved", "knowledge_source", source.id, actor_id)
    db.commit()
    return source
