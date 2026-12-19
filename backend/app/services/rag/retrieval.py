"""Finds passages the AI is allowed to use, in company documents and in approved articles."""

import logging
import uuid
from collections.abc import Collection, Iterable
from dataclasses import dataclass

from sqlalchemy import ColumnElement, and_, exists, false, func, or_, select
from sqlalchemy.orm import InstrumentedAttribute, Session, aliased

from app.core.config import get_settings
from app.models import (
    KnowledgeAccessGrant,
    KnowledgeArticle,
    KnowledgeChunk,
    KnowledgeSource,
    Role,
    User,
)
from app.services import registry
from app.services.rag.keywords import exact_terms, keyword_search
from app.services.rag.rerank import RerankError

logger = logging.getLogger("app.rag.retrieval")
# How many more passages the vector search returns than are finally kept.
_CANDIDATES = 4
# The usual constant for reciprocal rank fusion. Larger values flatten the difference between ranks.
_FUSION_K = 60


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    # The document, or None for a passage of an article, which has `article_id` instead.
    source_id: uuid.UUID | None
    title: str
    location: str | None
    text: str
    score: float
    # Found because it contains an exact term of the question, such as an error code.
    exact_match: bool = False
    article_id: uuid.UUID | None = None

    @property
    def parent_id(self) -> uuid.UUID | None:
        """The document or article it is from. Two passages with one parent are one source."""
        return self.source_id or self.article_id


@dataclass(frozen=True)
class Viewer:
    """The person whose access applies to a search."""

    user_id: uuid.UUID | None
    team_id: uuid.UUID | None
    roles: tuple[str, ...] = ()


def viewer_of(user: User, roles: Iterable[str]) -> Viewer:
    return Viewer(user_id=user.id, team_id=user.team_id, roles=tuple(sorted(roles)))


# Someone without a team or role: sees only what is shared with the whole organisation.
ANYONE = Viewer(user_id=None, team_id=None)


def _shared_with(
    viewer: Viewer,
    item: type[KnowledgeSource] | type[KnowledgeArticle],
    granted_item: InstrumentedAttribute[uuid.UUID | None],
) -> ColumnElement[bool]:
    """What is for the whole organisation is open to all. The rest needs a grant for the person,
    their team or one of their roles. `granted_item` is the column of a grant that names it."""
    grant = KnowledgeAccessGrant
    matches: list[ColumnElement[bool]] = [false()]
    if viewer.user_id is not None:
        matches.append(grant.user_id == viewer.user_id)
    if viewer.team_id is not None:
        matches.append(grant.team_id == viewer.team_id)
    if viewer.roles:
        matches.append(grant.role_id.in_(select(Role.id).where(Role.name.in_(viewer.roles))))
    return or_(
        item.access_scope == "organisation",
        exists().where(granted_item == item.id, or_(*matches)),
    )


def readable_by(viewer: Viewer) -> ColumnElement[bool]:
    """The documents that are shared with this person."""
    return _shared_with(viewer, KnowledgeSource, KnowledgeAccessGrant.knowledge_source_id)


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


def readable_articles(viewer: Viewer) -> ColumnElement[bool]:
    """The articles that are shared with this person (slice 4.2), whatever their status."""
    return _shared_with(viewer, KnowledgeArticle, KnowledgeAccessGrant.knowledge_article_id)


def usable_articles(viewer: Viewer) -> ColumnElement[bool]:
    """The one rule for which articles may be used: approved by a reviewer, prepared for search,
    and readable by this person. Checked in PostgreSQL on every question, like documents."""
    return and_(
        KnowledgeArticle.status == "approved",
        KnowledgeArticle.index_status == "indexed",
        readable_articles(viewer),
    )


def retrieve(
    db: Session,
    question: str,
    *,
    viewer: Viewer,
    restrict_to: Collection[uuid.UUID] | None = None,
    categories: Collection[uuid.UUID] | None = None,
) -> list[RetrievedChunk]:
    """Return relevant passages, best first. An empty list means there is no evidence.

    With a reranker (slice 7.3), more candidates are found and it decides which come first.
    """
    found = _search(db, question, viewer=viewer, restrict_to=restrict_to, categories=categories)
    return _best(found, [question])


def _best(found: list[RetrievedChunk], questions: list[str]) -> list[RetrievedChunk]:
    """The passages that are finally kept. With a reranker they are sorted again, each by the
    question it fits best. If that fails, the order of the search stays."""
    top_k = get_settings().ai_retrieval_top_k
    reranker = registry.reranker()
    if reranker is None or len(found) < 2:
        return found[:top_k]
    passages = [f"{chunk.title}\n{chunk.text}" for chunk in found]
    try:
        scores = [reranker.scores(question, passages) for question in questions]
    except RerankError:
        logger.warning("Reranking failed, so the order of the search is kept", exc_info=True)
        return found[:top_k]
    best = [max(each) for each in zip(*scores, strict=True)]
    order = sorted(range(len(found)), key=lambda index: -best[index])
    return [found[index] for index in order[:top_k]]


def _search(
    db: Session,
    question: str,
    *,
    viewer: Viewer,
    restrict_to: Collection[uuid.UUID] | None = None,
    categories: Collection[uuid.UUID] | None = None,
) -> list[RetrievedChunk]:
    """The candidates, best first: as many as are kept, or more when a reranker chooses from them.

    Documents and approved articles are searched together, with one ranking. Only those the viewer
    may use are searched, and every result is checked again in PostgreSQL. `restrict_to` narrows
    the search to some documents, for example those an evaluation set was written for, so it leaves
    out every article. `categories` narrows it to some categories. Neither can widen what
    `usable_sources` and `usable_articles` allow.
    """
    settings = get_settings()
    documents = select(KnowledgeSource.id).where(usable_sources(viewer))
    articles = select(KnowledgeArticle.id).where(usable_articles(viewer))
    if restrict_to is not None:
        documents = documents.where(KnowledgeSource.id.in_(list(restrict_to)))
        articles = articles.where(false())
    if categories is not None:
        documents = documents.where(KnowledgeSource.category_id.in_(list(categories)))
        articles = articles.where(KnowledgeArticle.category_id.in_(list(categories)))
    document_ids = list(db.scalars(documents))
    article_ids = list(db.scalars(articles))
    if not document_ids and not article_ids:
        db.commit()
        return []
    allowed = [str(id_) for id_ in (*document_ids, *article_ids)]
    top_k = settings.ai_retrieval_top_k
    wanted = top_k if registry.reranker() is None else top_k * _CANDIDATES

    # Exact terms, such as error codes, are looked up word for word in the same places.
    terms = exact_terms(question)
    in_allowed = or_(
        KnowledgeChunk.knowledge_source_id.in_(document_ids),
        KnowledgeChunk.knowledge_article_id.in_(article_ids),
    )
    by_keyword = [chunk.id for chunk in keyword_search(db, terms, in_allowed, wanted)]
    db.commit()  # give the database connection back while searching

    vector = registry.embeddings().embed_query(question)
    # More candidates than needed, so that a passage found by its terms often has a score too.
    hits = registry.vector_store().search(vector, top_k * _CANDIDATES, allowed)
    similarity = {hit.id: hit.score for hit in hits}
    by_meaning = [hit.id for hit in hits if hit.score >= settings.ai_min_relevance][:wanted]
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
        select(KnowledgeChunk, KnowledgeSource, KnowledgeArticle)
        .outerjoin(KnowledgeSource, KnowledgeSource.id == KnowledgeChunk.knowledge_source_id)
        .outerjoin(KnowledgeArticle, KnowledgeArticle.id == KnowledgeChunk.knowledge_article_id)
        .where(
            or_(KnowledgeChunk.vector_id.in_(by_meaning), KnowledgeChunk.id.in_(by_keyword)),
            or_(
                and_(KnowledgeSource.id.in_(document_ids), usable_sources(viewer)),
                and_(KnowledgeArticle.id.in_(article_ids), usable_articles(viewer)),
            ),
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

    ranked = sorted(rows, key=lambda row: (-fused(row[0]), row[0].id))[:wanted]
    return [
        RetrievedChunk(
            chunk_id=chunk.id,
            source_id=source.id if source else None,
            article_id=article.id if article else None,
            title=(source or article).title,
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
        for chunk, source, article in ranked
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
    found = _search(db, question, viewer=viewer, restrict_to=restrict_to)
    if not previous:
        return _best(found, [question])
    together = f"{previous}\n{question}"
    best = {chunk.chunk_id: chunk for chunk in found}
    for chunk in _search(db, together, viewer=viewer, restrict_to=restrict_to):
        if chunk.chunk_id not in best or chunk.score > best[chunk.chunk_id].score:
            best[chunk.chunk_id] = chunk
    ranked = sorted(best.values(), key=lambda chunk: chunk.score, reverse=True)
    return _best(ranked, [question, together])
