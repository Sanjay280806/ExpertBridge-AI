"""Articles that employees write for others, and the reviewers' decisions on them (phase 4).

An article reaches readers and the AI only after a reviewer who did not write it has approved it
(spec section 7.9, decision D16).
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    Computed,
    ForeignKey,
    Index,
    String,
    Table,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created, one_of, short_text, uuid_pk
from app.models.identity import User
from app.models.knowledge import Category, KnowledgeAccessGrant, KnowledgeSource
from app.models.ticket import Tag

ARTICLE_STATUSES = ("draft", "pending_review", "approved", "rejected", "archived")
# Whether the search index holds the article: "none" until it is approved.
ARTICLE_INDEX_STATUSES = ("none", "pending", "indexed", "failed")
# The last two are about an approved article: it is taken out of use, and put back (slice 4.6).
ARTICLE_DECISIONS = ("approved", "rejected", "changes_requested", "archived", "restored")


article_tags = Table(
    "article_tags",
    Base.metadata,
    Column("article_id", ForeignKey("knowledge_articles.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)

# Documents worth reading with an article.
article_related_sources = Table(
    "article_related_sources",
    Base.metadata,
    Column("article_id", ForeignKey("knowledge_articles.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "knowledge_source_id",
        ForeignKey("knowledge_sources.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
)

# Everyone who ever saved the text. None of them may decide on it (D16), also after the article
# was passed on to another owner.
article_contributors = Table(
    "article_contributors",
    Base.metadata,
    Column("article_id", ForeignKey("knowledge_articles.id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
)


class KnowledgeArticle(Base):
    __tablename__ = "knowledge_articles"
    __table_args__ = (
        one_of("status", ARTICLE_STATUSES),
        one_of("access_scope", ("organisation", "team", "restricted")),
        one_of("index_status", ARTICLE_INDEX_STATUSES),
        CheckConstraint(
            "revises_id IS NULL OR status IN ('draft', 'pending_review', 'rejected')",
            name="new_version_not_in_use",
        ),
        Index(None, "status", "updated_at"),
        Index(None, "author_user_id", "updated_at"),
        Index(None, "owner_user_id", "updated_at"),
        Index(None, "category_id"),
        Index(None, "search_vector", postgresql_using="gin"),
    )

    id: Mapped[uuid_pk]
    title: Mapped[short_text]
    summary: Mapped[str] = mapped_column(Text)
    body_markdown: Mapped[str] = mapped_column(Text)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT")
    )
    author_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    # Looks after the article, and can change and submit it like the author.
    owner_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    # One article per ticket. Empty without a ticket, or if it is deleted later.
    source_ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tickets.id", ondelete="SET NULL"), unique=True
    )
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    # A draft that a reviewer sent back, until somebody changes it (decision D4).
    changes_requested: Mapped[bool] = mapped_column(default=False, server_default=false())
    # `grants` says who a team or restricted article is for. Without any, nobody else reads it.
    access_scope: Mapped[str] = mapped_column(
        String(20), default="organisation", server_default="organisation"
    )
    # Counts the approved texts. A draft already has the number that it gets when it is approved.
    current_version: Mapped[int] = mapped_column(default=1, server_default="1")
    # The approved article that this one is a new version of (decision D10). Readers and the AI keep
    # that article until a reviewer approves this one. Then its text is copied there, and this row
    # is deleted. There is at most one new version at a time.
    revises_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("knowledge_articles.id", ondelete="CASCADE"), unique=True
    )
    # What is different in a new version, in the writer's words.
    change_summary: Mapped[str | None] = mapped_column(Text)
    # Who saved the text last.
    changed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    index_status: Mapped[str] = mapped_column(String(20), default="none", server_default="none")
    published_at: Mapped[datetime | None]
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[created]
    # The last change by a person. Set by hand, because the reviewer's decision is compared with
    # it and the background worker also changes this row.
    updated_at: Mapped[created]
    # The words of the article, for the search on the page (slice 4.5). The title counts most.
    search_vector: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', title), 'A') || "
            "setweight(to_tsvector('english', summary), 'B') || "
            "setweight(to_tsvector('english', body_markdown), 'C')",
            persisted=True,
        ),
        deferred=True,
    )

    author: Mapped[User] = relationship(foreign_keys=[author_user_id])
    owner: Mapped[User] = relationship(foreign_keys=[owner_user_id])
    approver: Mapped[User | None] = relationship(foreign_keys=[approved_by])
    category: Mapped[Category | None] = relationship()
    tags: Mapped[list[Tag]] = relationship(secondary=article_tags, order_by=Tag.name)
    grants: Mapped[list[KnowledgeAccessGrant]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    related_sources: Mapped[list[KnowledgeSource]] = relationship(secondary=article_related_sources)
    contributors: Mapped[list[User]] = relationship(secondary=article_contributors)


class KnowledgeArticleVersion(Base):
    """A text of an article as a reviewer approved it. Never changed."""

    __tablename__ = "knowledge_article_versions"
    __table_args__ = (UniqueConstraint("article_id", "version_number"),)

    id: Mapped[uuid_pk]
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_articles.id", ondelete="CASCADE")
    )
    version_number: Mapped[int]
    title: Mapped[short_text]
    summary: Mapped[str] = mapped_column(Text)
    body_markdown: Mapped[str] = mapped_column(Text)
    # Empty for the first version.
    change_summary: Mapped[str | None] = mapped_column(Text)
    changed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # When it was approved.
    created_at: Mapped[created]

    changed_by: Mapped[User] = relationship(foreign_keys=[changed_by_user_id])
    approver: Mapped[User | None] = relationship(foreign_keys=[approved_by])


class KnowledgeArticleReview(Base):
    """One decision about an article, most often of a reviewer. Never changed: a new decision is a
    new row."""

    __tablename__ = "knowledge_article_reviews"
    __table_args__ = (
        one_of("decision", ARTICLE_DECISIONS),
        Index(None, "article_id", "created_at"),
    )

    id: Mapped[uuid_pk]
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_articles.id", ondelete="CASCADE")
    )
    article_version: Mapped[int]
    reviewer_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    decision: Mapped[str] = mapped_column(String(20))
    # Empty only for an approval without a comment, and for a restored article.
    comments: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[created]

    reviewer: Mapped[User] = relationship()
