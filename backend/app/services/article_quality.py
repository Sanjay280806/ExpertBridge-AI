"""What readers say about an approved article, and how often it is used (slice 4.6, spec sections
7.9 and 7.15).

Who may rate, report or close a report is decided in app.services.articles. The people who look
after an article read the comments and reports without a name. Usage is only counted, so nobody can
see who read an article.
"""

import uuid
from collections.abc import Collection, Iterable
from dataclasses import dataclass

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import ArticleFeedback, ArticleFlag, ArticleUsageEvent, KnowledgeArticle, utcnow

_MAX_COMMENTS = 10


# --- Ratings -----------------------------------------------------------------------------------


def rate(
    db: Session, user_id: uuid.UUID, article: KnowledgeArticle, helpful: bool, comment: str | None
) -> None:
    """Saves or changes the rating. A comment is kept only for "not helpful"."""
    values = {
        "article_version": article.current_version,
        "helpful": helpful,
        "comment": None if helpful else comment or None,
        "updated_at": utcnow(),
    }
    db.execute(
        insert(ArticleFeedback)
        .values(article_id=article.id, user_id=user_id, **values)
        .on_conflict_do_update(index_elements=["article_id", "user_id"], set_=values)
    )


def _ratings_of(article: KnowledgeArticle) -> tuple:
    """Only those of the text as it is now: a new version can be rated again."""
    return (
        ArticleFeedback.article_id == article.id,
        ArticleFeedback.article_version == article.current_version,
    )


def own_rating(
    db: Session, user_id: uuid.UUID, article: KnowledgeArticle
) -> ArticleFeedback | None:
    return db.scalar(
        select(ArticleFeedback).where(*_ratings_of(article), ArticleFeedback.user_id == user_id)
    )


# --- Reports -----------------------------------------------------------------------------------


def is_flagged():
    """For lists: somebody's report is still open."""
    return (
        select(ArticleFlag.id)
        .where(ArticleFlag.article_id == KnowledgeArticle.id, ArticleFlag.status == "open")
        .exists()
    )


def flagged_total(db: Session) -> int:
    articles = select(func.count()).select_from(KnowledgeArticle).where(is_flagged())
    return db.scalar(articles) or 0


def first_flagged():
    """For lists: when the oldest open report was made."""
    return (
        select(func.min(ArticleFlag.created_at))
        .where(ArticleFlag.article_id == KnowledgeArticle.id, ArticleFlag.status == "open")
        .scalar_subquery()
    )


def open_counts(db: Session, article_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(ArticleFlag.article_id, func.count())
        .where(ArticleFlag.article_id.in_(article_ids), ArticleFlag.status == "open")
        .group_by(ArticleFlag.article_id)
    )
    return {article_id: number for article_id, number in rows}


def own_flag(db: Session, user_id: uuid.UUID, article: KnowledgeArticle) -> ArticleFlag | None:
    """The person's own report, while it is open."""
    return db.scalar(
        select(ArticleFlag).where(
            ArticleFlag.article_id == article.id,
            ArticleFlag.reporter_user_id == user_id,
            ArticleFlag.status == "open",
        )
    )


def open_flags(db: Session, article: KnowledgeArticle) -> list[ArticleFlag]:
    """The longest waiting first."""
    return list(
        db.scalars(
            select(ArticleFlag)
            .where(ArticleFlag.article_id == article.id, ArticleFlag.status == "open")
            .order_by(ArticleFlag.created_at, ArticleFlag.id)
        )
    )


def flag(
    db: Session, user_id: uuid.UUID, article: KnowledgeArticle, reason: str, comment: str
) -> ArticleFlag:
    """The caller has locked the article and checked that the person has no open report."""
    item = ArticleFlag(
        article_id=article.id,
        reporter_user_id=user_id,
        article_version=article.current_version,
        reason=reason,
        comment=comment,
    )
    db.add(item)
    db.flush()
    return item


def close_flags(
    db: Session,
    user_id: uuid.UUID,
    article: KnowledgeArticle,
    only: Collection[uuid.UUID] | None = None,
) -> int:
    """Closes the open reports, or only these. Returns how many were closed."""
    rules = [ArticleFlag.article_id == article.id, ArticleFlag.status == "open"]
    if only is not None:
        rules.append(ArticleFlag.id.in_(only))
    result = db.execute(
        update(ArticleFlag)
        .where(*rules)
        .values(status="closed", closed_by_user_id=user_id, closed_at=utcnow())
    )
    return result.rowcount


# --- Usage -------------------------------------------------------------------------------------


def record_view(db: Session, article: KnowledgeArticle) -> None:
    db.add(ArticleUsageEvent(article_id=article.id, kind="viewed"))


def record_citations(db: Session, article_ids: Iterable[uuid.UUID | None]) -> None:
    """Once for each answer, also when the answer cites several passages of the article."""
    cited = {id_ for id_ in article_ids if id_}
    db.add_all(ArticleUsageEvent(article_id=id_, kind="cited") for id_ in cited)


# --- For the people who look after the article -------------------------------------------------


@dataclass(frozen=True)
class Quality:
    """Ratings of the current version, and how often the article was used since it exists."""

    helpful: int
    not_helpful: int
    comments: list[ArticleFeedback]  # the newest first
    views: int
    citations: int


def quality_of(db: Session, article: KnowledgeArticle) -> Quality:
    number = func.count()
    helpful, not_helpful = db.execute(
        select(
            number.filter(ArticleFeedback.helpful),
            number.filter(ArticleFeedback.helpful.is_(False)),
        ).where(*_ratings_of(article))
    ).one()
    comments = db.scalars(
        select(ArticleFeedback)
        .where(*_ratings_of(article), ArticleFeedback.comment.is_not(None))
        .order_by(ArticleFeedback.updated_at.desc(), ArticleFeedback.id)
        .limit(_MAX_COMMENTS)
    )
    usage = {
        kind: times
        for kind, times in db.execute(
            select(ArticleUsageEvent.kind, number)
            .where(ArticleUsageEvent.article_id == article.id)
            .group_by(ArticleUsageEvent.kind)
        )
    }
    return Quality(
        helpful=helpful,
        not_helpful=not_helpful,
        comments=list(comments),
        views=usage.get("viewed", 0),
        citations=usage.get("cited", 0),
    )
