"""Finds passages the AI is allowed to use."""

import logging
import uuid
from collections.abc import Collection, Iterable
from dataclasses import dataclass

from sqlalchemy import ColumnElement, and_, exists, false, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core.config import get_settings
from app.models import KnowledgeAccessGrant, KnowledgeChunk, KnowledgeSource, Role, User
from app.services import registry
from app.services.rag.keywords import exact_terms, keyword_search

logger = logging.getLogger("app.rag.retrieval")
# How many more passages the vector search returns than are finally kept.
_CANDIDATES = 4
# The usual constant for reciprocal rank fusion. Larger values flatten the difference between ranks.
_FUSION_K = 60


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    source_id: uuid.UUID
    title: str
    location: str | None
    text: str
    score: float
    # Found because it contains an exact term of the question, such as an error code.
    exact_match: bool = False


@dataclass(frozen=True)
class Viewer:
    """The person whose access applies to a search."""

    user_id: uuid.UUID | None
    team_id: uuid.UUID | None
    roles: tuple[str, ...] = ()


def viewer_of(user: User, roles: Iterable[str]) -> Viewer:
    return Viewer(user_id=user.id, team_id=user.team_id, roles=tuple(sorted(roles)))


# Someone without a team or role: sees only documents shared with the whole organisation.
ANYONE = Viewer(user_id=None, team_id=None)


def readable_by(viewer: Viewer) -> ColumnElement[bool]:
    """Organisation documents are open to all. Others need a grant for the person, team or role."""
    grant = KnowledgeAccessGrant
    matches: list[ColumnElement[bool]] = [false()]
    if viewer.user_id is not None:
        matches.append(grant.user_id == viewer.user_id)
    if viewer.team_id is not None:
        matches.append(grant.team_id == viewer.team_id)
    if viewer.roles:
        matches.append(grant.role_id.in_(select(Role.id).where(Role.name.in_(viewer.roles))))
    return or_(
        KnowledgeSource.access_scope == "organisation",
        exists().where(grant.knowledge_source_id == KnowledgeSource.id, or_(*matches)),
    )


def usable_sources(viewer: Viewer | None = None) -> ColumnElement[bool]:
    """The one rule for which documents may be used.

    A document is used when it is processed, approved, not archived, not expired, and no newer
    version of it is approved. With a viewer, it must also be shared with that person. Without
    one, the rule counts documents for document managers and never decides what someone may read.
    The rule is checked in PostgreSQL on every question, so a change takes effect on the very
    next question.
    """
    newer = aliased(KnowledgeSource)
    rules: list[ColumnElement[bool]] = [
        KnowledgeSource.status == "indexed",
        KnowledgeSource.approval_status == "approved",
        or_(KnowledgeSource.expires_at.is_(None), KnowledgeSource.expires_at > func.now()),
        ~exists().where(
            newer.replaces_source_id == KnowledgeSource.id,
            newer.status == "indexed",
            newer.approval_status == "approved",
        ),
    ]
    if viewer is not None:
        rules.append(readable_by(viewer))
    return and_(*rules)


def retrieve(
    db: Session,
    question: str,
    *,
    viewer: Viewer,
    restrict_to: Collection[uuid.UUID] | None = None,
    categories: Collection[uuid.UUID] | None = None,
) -> list[RetrievedChunk]:
    """Return relevant passages, best first. An empty list means there is no evidence.

    Only documents the viewer may use are searched, and every result is checked again in
    PostgreSQL. `restrict_to` narrows the search to some documents, for example those an evaluation
    set was written for, and `categories` to some categories. Neither can widen what
    `usable_sources` allows.
    """
    settings = get_settings()
    query = select(KnowledgeSource.id).where(usable_sources(viewer))
    if restrict_to is not None:
        query = query.where(KnowledgeSource.id.in_(list(restrict_to)))
    if categories is not None:
        query = query.where(KnowledgeSource.category_id.in_(list(categories)))
    allowed_ids = list(db.scalars(query))
    if not allowed_ids:
        db.commit()
        return []
    allowed = [str(id_) for id_ in allowed_ids]
    top_k = settings.ai_retrieval_top_k

    # Exact terms, such as error codes, are looked up word for word in the same documents.
    terms = exact_terms(question)
    by_keyword = [
        chunk.id
        for chunk in keyword_search(
            db, terms, KnowledgeChunk.knowledge_source_id.in_(allowed_ids), top_k
        )
    ]
    db.commit()  # give the database connection back while searching

    vector = registry.embeddings().embed_query(question)
    # More candidates than needed, so that a passage found by its terms often has a score too.
    hits = registry.vector_store().search(vector, top_k * _CANDIDATES, allowed)
    similarity = {hit.id: hit.score for hit in hits}
    by_meaning = [hit.id for hit in hits if hit.score >= settings.ai_min_relevance][:top_k]
    if not by_meaning and not by_keyword:
        logger.info(
            "No passage fits the question, so the AI model is not asked",
            extra={
                "best_score": round(max((hit.score for hit in hits), default=0), 3),
                "minimum": settings.ai_min_relevance,
            },
        )
        return []

    # PostgreSQL decides what may be used. Anything stale in the vector store is dropped here.
    rows = db.execute(
        select(KnowledgeChunk, KnowledgeSource)
        .join(KnowledgeSource)
        .where(
            or_(KnowledgeChunk.vector_id.in_(by_meaning), KnowledgeChunk.id.in_(by_keyword)),
            KnowledgeSource.id.in_(allowed_ids),
            usable_sources(viewer),
        )
    )
    meaning_rank = {vector_id: rank for rank, vector_id in enumerate(by_meaning)}
    keyword_rank = {chunk_id: rank for rank, chunk_id in enumerate(by_keyword)}

    def fused(chunk: KnowledgeChunk) -> float:
        """Reciprocal rank fusion: a passage high in either list, or in both, comes first."""
        total = 0.0
        if chunk.vector_id in meaning_rank:
            total += 1 / (_FUSION_K + meaning_rank[chunk.vector_id])
        if chunk.id in keyword_rank:
            total += 1 / (_FUSION_K + keyword_rank[chunk.id])
        return total

    ranked = sorted(rows, key=lambda row: (-fused(row[0]), row[0].id))[:top_k]
    return [
        RetrievedChunk(
            chunk_id=chunk.id,
            source_id=source.id,
            title=source.title,
            location=chunk.page_or_section,
            text=chunk.content,
            # Found only by its exact terms: its similarity if known, but never below the minimum,
            # because the exact term makes it relevant.
            score=round(
                max(similarity.get(chunk.vector_id, 0.0), settings.ai_min_relevance)
                if chunk.vector_id not in meaning_rank
                else similarity[chunk.vector_id],
                4,
            ),
            exact_match=chunk.id in keyword_rank,
        )
        for chunk, source in ranked
    ]


def retrieve_follow_up(
    db: Session,
    question: str,
    previous: str | None,
    *,
    viewer: Viewer,
    restrict_to: Collection[uuid.UUID] | None = None,
) -> list[RetrievedChunk]:
    """Search for a question that may continue the previous one.

    A follow-up such as "How do I undo that?" means little alone, so the previous question is also
    searched together with it. The best passages of both searches are kept. Both searches follow
    the same access rules as `retrieve`.
    """
    found = retrieve(db, question, viewer=viewer, restrict_to=restrict_to)
    if not previous:
        return found
    best = {chunk.chunk_id: chunk for chunk in found}
    for chunk in retrieve(db, f"{previous}\n{question}", viewer=viewer, restrict_to=restrict_to):
        if chunk.chunk_id not in best or chunk.score > best[chunk.chunk_id].score:
            best[chunk.chunk_id] = chunk
    ranked = sorted(best.values(), key=lambda chunk: chunk.score, reverse=True)
    return ranked[: get_settings().ai_retrieval_top_k]
