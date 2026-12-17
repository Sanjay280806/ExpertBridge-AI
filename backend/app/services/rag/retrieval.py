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

logger = logging.getLogger("app.rag.retrieval")


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    source_id: uuid.UUID
    title: str
    location: str | None
    text: str
    score: float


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
    allowed = [str(id_) for id_ in db.scalars(query)]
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
        .where(
            KnowledgeChunk.vector_id.in_(scores),
            KnowledgeSource.id.in_([uuid.UUID(id_) for id_ in allowed]),
            usable_sources(viewer),
        )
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
