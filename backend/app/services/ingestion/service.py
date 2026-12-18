"""Reads an uploaded document, splits it, and makes it searchable."""

import logging
import uuid
from typing import Any

from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import KnowledgeChunk, KnowledgeSource, utcnow
from app.services import registry
from app.services.ingestion.chunking import Chunk, chunk_document
from app.services.ingestion.readers import UnreadableDocument
from app.services.rag.embeddings import EmbeddingError
from app.services.rag.vector_store import VectorRecord, VectorStoreError

logger = logging.getLogger("app.ingestion")


# The database is away for a moment. The worker tries these jobs again later.
DATABASE_AWAY = (OperationalError, InterfaceError)


class IngestionFailed(Exception):
    """The message is shown to the person who manages documents."""


def ingest_source(db: Session, source_id: uuid.UUID) -> None:
    """Safe to run more than once for the same document.

    A repeated job leaves a finished document alone, because answers may be using it. It does not
    try a failed document again either, because that could block the worker for another 30 minutes.
    """
    source = db.scalar(
        select(KnowledgeSource).where(KnowledgeSource.id == source_id).with_for_update()
    )
    if source is None or source.status in ("indexed", "failed", "archived"):
        return
    source.status = "processing"
    source.error_message = None
    db.commit()

    try:
        count = _index(db, source)
    except DATABASE_AWAY:
        raise
    except Exception as exc:
        db.rollback()
        source = db.get(KnowledgeSource, source_id)
        if source is None:
            return
        source.status = "failed"
        source.error_message = _explain(exc)
        source.processed_at = utcnow()
        db.commit()
        logger.warning(
            "Document could not be indexed",
            extra={"source_id": str(source_id)},
            exc_info=None if isinstance(exc, IngestionFailed) else exc,
        )
        return
    logger.info("Document indexed", extra={"source_id": str(source_id), "chunks": count})


def _index(db: Session, source: KnowledgeSource) -> int:
    settings = get_settings()
    try:
        data = registry.storage().read(source.storage_key)
    except OSError as exc:
        raise IngestionFailed("The stored file could not be read. Please upload it again.") from exc
    try:
        chunks = chunk_document(
            data, source.mime_type, settings.ai_chunk_size, settings.ai_chunk_overlap
        )
    except UnreadableDocument as exc:
        raise IngestionFailed(str(exc)) from exc
    if not chunks:
        raise IngestionFailed("No readable text was found in this document.")

    vectors = embed_passages(source.title, chunks)
    save_passages(db, chunks, vectors, source.id, knowledge_source_id=source.id)

    source.status = "indexed"
    source.processed_at = utcnow()
    db.commit()
    return len(chunks)


def embed_passages(title: str, chunks: list[Chunk]) -> list[list[float]]:
    """The title and section are embedded too, so a short passage keeps its topic."""
    return registry.embeddings().embed_documents(
        [f"{title}. {chunk.location or ''}\n{chunk.text}" for chunk in chunks]
    )


def save_passages(
    db: Session,
    chunks: list[Chunk],
    vectors: list[list[float]],
    parent_id: uuid.UUID,
    **parent: Any,
) -> None:
    """Replaces every passage of one document or article, in PostgreSQL and in the search index.

    `parent` holds the columns that name it, such as `knowledge_source_id`. The caller commits.
    """
    db.execute(
        delete(KnowledgeChunk).where(
            or_(
                KnowledgeChunk.knowledge_source_id == parent_id,
                KnowledgeChunk.knowledge_article_id == parent_id,
            )
        )
    )
    records = []
    for chunk, vector in zip(chunks, vectors, strict=True):
        chunk_id = uuid.uuid4()
        db.add(
            KnowledgeChunk(
                id=chunk_id,
                chunk_index=chunk.index,
                content=chunk.text,
                page_or_section=chunk.location,
                vector_id=str(chunk_id),
                **parent,
            )
        )
        records.append(VectorRecord(str(chunk_id), vector, chunk.text, str(parent_id)))
    db.flush()
    registry.vector_store().replace_source(str(parent_id), records)


def reindex(db: Session, source: KnowledgeSource) -> int:
    """Prepares a processed document again, for example for a new search model.

    The document stays usable while this runs, because its old passages are only replaced at the
    end. If it fails, nothing changes.
    """
    try:
        return _index(db, source)
    except Exception:
        db.rollback()
        raise


def _explain(exc: Exception) -> str:
    if isinstance(exc, IngestionFailed):
        return str(exc)
    # The time limit can end the search model or the search index in the middle of their work.
    if isinstance(exc, SoftTimeLimitExceeded) or isinstance(exc.__cause__, SoftTimeLimitExceeded):
        return "This document takes too long to process. Please split it into smaller files."
    if isinstance(exc, EmbeddingError):
        return (
            "The text could not be prepared for search. Check that the search model is available."
        )
    if isinstance(exc, VectorStoreError):
        return "The search index could not be reached. Please upload the document again."
    return "This document could not be processed because of an unexpected problem."
