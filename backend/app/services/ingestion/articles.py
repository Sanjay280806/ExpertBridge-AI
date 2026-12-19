"""Makes approved articles searchable, with the same steps as documents (slice 4.1).

Only an approved article ever gets passages. Its status is checked again just before they are
saved, because the work before that can take a while.
"""

import logging
import uuid

from sqlalchemy import ColumnElement, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import KnowledgeArticle
from app.services.ingestion.chunking import Chunk, chunk_document, split_text
from app.services.ingestion.service import DATABASE_AWAY, embed_passages, save_passages
from app.services.rag.vector_store import VectorStoreError

logger = logging.getLogger("app.ingestion")


def index_article(db: Session, article_id: uuid.UUID, *, tries_again: bool = False) -> None:
    """Safe to run more than once: only an approved article that waits for it is prepared.

    With `tries_again`, the caller repeats the work when the search index is away for a moment, so
    the article keeps waiting instead of being marked as failed.
    """
    waiting = KnowledgeArticle.index_status == "pending"
    started: list[int] = []  # the version this job works on, once it is known
    try:
        count = _index(db, article_id, waiting, started=started)
    except DATABASE_AWAY:
        raise  # the worker tries again later
    except Exception as exc:
        db.rollback()
        if tries_again and isinstance(exc, VectorStoreError):
            raise
        # Only that version failed. A newer one approved meanwhile keeps waiting for its own job.
        same = [KnowledgeArticle.current_version == started[0]] if started else []
        article = _locked(db, article_id, waiting, *same)
        if article is not None:
            article.index_status = "failed"
        db.commit()
        logger.warning(
            "Article could not be indexed", extra={"article_id": str(article_id)}, exc_info=exc
        )
        return
    if count:
        logger.info("Article indexed", extra={"article_id": str(article_id), "chunks": count})


def reindex(db: Session, article_id: uuid.UUID) -> int:
    """Prepares an approved article again, for example for a new search model. If it fails, nothing
    changes."""
    try:
        return _index(db, article_id)
    except Exception:
        db.rollback()
        raise


def _locked(
    db: Session, article_id: uuid.UUID, *rules: ColumnElement[bool]
) -> KnowledgeArticle | None:
    return db.scalar(
        select(KnowledgeArticle)
        .where(KnowledgeArticle.id == article_id, KnowledgeArticle.status == "approved", *rules)
        .with_for_update(of=KnowledgeArticle)
        .execution_options(populate_existing=True)
    )


def _index(
    db: Session,
    article_id: uuid.UUID,
    *rules: ColumnElement[bool],
    started: list[int] | None = None,
) -> int:
    """Returns the number of passages, or 0 when there is nothing to do. `started` is given the
    version that is prepared, before the slow part."""
    article = _locked(db, article_id, *rules)
    db.commit()  # not locked during the slow part
    if article is None:
        return 0
    version = article.current_version
    if started is not None:
        started.append(version)
    chunks = split_article(article)
    vectors = embed_passages(article.title, chunks)

    article = _locked(db, article_id, KnowledgeArticle.current_version == version, *rules)
    if article is None:
        db.commit()  # done by another worker, or no longer approved
        return 0
    save_passages(
        db, chunks, vectors, article.id, knowledge_article_id=article.id, article_version=version
    )
    article.index_status = "indexed"
    db.commit()
    return len(chunks)


def split_article(article: KnowledgeArticle) -> list[Chunk]:
    """The title and summary form the first passage. They often hold the words that people search
    for, such as an error code that the text itself never repeats."""
    settings = get_settings()
    body = article.body_markdown
    size, overlap = settings.ai_chunk_size, settings.ai_chunk_overlap
    passages = chunk_document(body.encode(), "text/markdown", size, overlap)
    # A text that consists only of headings has no sections, but its words still count.
    parts = [(p.location, p.text) for p in passages] or [
        (None, piece) for piece in split_text(body, size, overlap)
    ]
    first = ("Summary", f"{article.title}\n\n{article.summary}")
    return [Chunk(index, location, text) for index, (location, text) in enumerate([first, *parts])]
