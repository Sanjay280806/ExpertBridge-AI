"""What readers say about approved articles, and how often these are used (slice 4.6)."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created, one_of, updated, uuid_pk

ARTICLE_PROBLEMS = ("outdated", "incorrect")


class ArticleFeedback(Base):
    """Helpful or not, from one reader. Rating again changes it."""

    __tablename__ = "knowledge_article_feedback"
    __table_args__ = (UniqueConstraint("article_id", "user_id"),)

    id: Mapped[uuid_pk]
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_articles.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # The text that was rated. A rating does not count for a later version.
    article_version: Mapped[int]
    helpful: Mapped[bool]
    # What was missing, only for "not helpful".
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[created]
    updated_at: Mapped[updated]


class ArticleFlag(Base):
    """An article that a reader reported as outdated or incorrect. Open until a reviewer has dealt
    with it, a new version is approved, or the article is archived."""

    __tablename__ = "article_flags"
    __table_args__ = (
        one_of("reason", ARTICLE_PROBLEMS),
        one_of("status", ("open", "closed")),
        Index(None, "article_id", "status"),
        # One open report for each person and article.
        Index(
            "uq_article_flags_open",
            "article_id",
            "reporter_user_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
    )

    id: Mapped[uuid_pk]
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_articles.id", ondelete="CASCADE")
    )
    # Only so that nobody reports twice. It is never shown.
    reporter_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    article_version: Mapped[int]
    reason: Mapped[str] = mapped_column(String(20))
    comment: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open", server_default="open")
    closed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    closed_at: Mapped[datetime | None]
    created_at: Mapped[created]


class ArticleUsageEvent(Base):
    """Somebody opened an article, or the AI cited it. Never says who, because usage must not become
    a record of single employees (spec section 7.15)."""

    __tablename__ = "article_usage_events"
    __table_args__ = (
        one_of("kind", ("viewed", "cited")),
        Index(None, "article_id", "kind", "created_at"),
    )

    id: Mapped[uuid_pk]
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_articles.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[created]
