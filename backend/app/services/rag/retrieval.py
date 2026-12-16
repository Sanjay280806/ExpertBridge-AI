"""Finds passages the AI is allowed to use."""

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy import ColumnElement, and_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import KnowledgeChunk, KnowledgeSource
from app.services import registry

logger = logging.getLogger("app.rag.retrieval")


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    source_id: uuid.UUID
    title: str
    location: str | None
    text: str
    score: float


def usable_sources() -> ColumnElement[bool]:
    """The one rule for which documents may be used. Slice 2.4 adds team access here."""
    return and_(KnowledgeSource.status == "indexed", KnowledgeSource.approval_status == "approved")


def retrieve(db: Session, question: str) -> list[RetrievedChunk]:
    """Return relevant passages, best first. An empty list means there is no evidence."""
    settings = get_settings()
    allowed = [str(id_) for id_ in db.scalars(select(KnowledgeSource.id).where(usable_sources()))]
    db.commit()  # give the database connection back while searching
    if not allowed:
        return []

    vector = registry.embeddings().embed_query(question)
    hits = registry.vector_store().search(vector, settings.ai_retrieval_top_k, allowed)
    scores = {hit.id: hit.score for hit in hits if hit.score >= settings.ai_min_relevance}
    if not scores:
        logger.info(
            "No passage fits the question, so the AI model is not asked",
            extra={
                "best_score": round(max((hit.score for hit in hits), default=0), 3),
                "minimum": settings.ai_min_relevance,
            },
        )

    # PostgreSQL decides what may be used. Anything stale in the vector store is dropped here.
    rows = db.execute(
        select(KnowledgeChunk, KnowledgeSource)
        .join(KnowledgeSource)
        .where(KnowledgeChunk.vector_id.in_(scores), usable_sources())
    )
    found = [
        RetrievedChunk(
            chunk_id=chunk.id,
            source_id=source.id,
            title=source.title,
            location=chunk.page_or_section,
            text=chunk.content,
            score=round(scores[chunk.vector_id], 4),
        )
        for chunk, source in rows
    ]
    return sorted(found, key=lambda item: item.score, reverse=True)
