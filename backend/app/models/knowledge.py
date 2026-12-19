import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Computed,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created, one_of, short_text, uuid_pk
from app.models.identity import Role, Team, User

INGESTION_STATUSES = ("pending", "processing", "indexed", "failed", "archived")
APPROVAL_STATUSES = ("pending", "approved", "rejected")

# Spec section 6. Organisations can change them; until the admin page exists (Phase 6) they are
# inserted by migration 0006.
DEFAULT_CATEGORIES = (
    "Development environment setup",
    "Git and version control",
    "Coding standards and code review",
    "Frontend development",
    "Backend development",
    "APIs and integrations",
    "Databases and SQL",
    "Testing and debugging",
    "CI/CD and deployment concepts",
    "Security best practices",
    "Logging and monitoring",
    "Internal tools and engineering processes",
    "Team onboarding and workflow",
)


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[uuid_pk]
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT")
    )
    active: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Extra words that suggest this category for a question (slice 6.4), beside built-in ones.
    keywords: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    created_at: Mapped[created]


class KnowledgeSource(Base):
    """An uploaded document. The AI uses it only when it is both indexed and approved."""

    __tablename__ = "knowledge_sources"
    __table_args__ = (
        one_of("status", INGESTION_STATUSES),
        one_of("approval_status", APPROVAL_STATUSES),
        one_of("access_scope", ("organisation", "team", "restricted")),
        Index(None, "status", "approval_status"),
        Index(None, "checksum"),
        Index(None, "replaces_source_id"),
        Index(None, "category_id"),
    )

    id: Mapped[uuid_pk]
    title: Mapped[short_text]
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    file_name: Mapped[short_text]
    storage_key: Mapped[str] = mapped_column(String(300), unique=True)
    mime_type: Mapped[str] = mapped_column(String(100))
    file_size: Mapped[int]
    checksum: Mapped[str] = mapped_column(String(64))
    owner_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    access_scope: Mapped[str] = mapped_column(
        String(20), default="organisation", server_default="organisation"
    )
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    error_message: Mapped[str | None] = mapped_column(Text)
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    approval_status: Mapped[str] = mapped_column(
        String(20), default="pending", server_default="pending"
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    approved_at: Mapped[datetime | None]
    # The reason given when the document was rejected.
    review_note: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT")
    )
    # After this moment the AI no longer uses the document.
    expires_at: Mapped[datetime | None]
    # The earlier version. It stays in use until this one is indexed and approved (D7).
    replaces_source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("knowledge_sources.id", ondelete="SET NULL")
    )
    uploaded_at: Mapped[created]
    processed_at: Mapped[datetime | None]
    archived_at: Mapped[datetime | None]

    owner: Mapped[User] = relationship(foreign_keys=[owner_user_id])
    category: Mapped[Category | None] = relationship()
    grants: Mapped[list["KnowledgeAccessGrant"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True
    )
    chunks: Mapped[list["KnowledgeChunk"]] = relationship(
        back_populates="source", cascade="all, delete-orphan", passive_deletes=True
    )


class KnowledgeChunk(Base):
    """One passage of a document or of an approved article (D9): always exactly one of the two."""

    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(knowledge_source_id, knowledge_article_id) = 1",
            name="exactly_one_parent",
        ),
        UniqueConstraint("knowledge_source_id", "chunk_index"),
        UniqueConstraint("knowledge_article_id", "chunk_index"),
        Index(None, "search_vector", postgresql_using="gin"),
    )

    id: Mapped[uuid_pk]
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("knowledge_sources.id", ondelete="CASCADE")
    )
    knowledge_article_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("knowledge_articles.id", ondelete="CASCADE")
    )
    # The version of the article that this passage is from. Empty for documents.
    article_version: Mapped[int | None]
    chunk_index: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    page_or_section: Mapped[str | None] = mapped_column(String(300))
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    vector_id: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[created]
    # For finding exact terms such as error codes and commands (slice 2.11). PostgreSQL fills it
    # from the section name and the text: an error code is often the heading of its section.
    # "simple" keeps words as written, without stemming or a list of stop words.
    search_vector: Mapped[str | None] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('simple', coalesce(page_or_section, '') || ' ' || content)",
            persisted=True,
        ),
        deferred=True,
    )

    source: Mapped[KnowledgeSource | None] = relationship(back_populates="chunks")


class KnowledgeAccessGrant(Base):
    """Who may use a team or restricted document or article: a team, a role or one person (D8).

    One for the whole organisation has no grants. Anyone matching any grant may use it.
    """

    __tablename__ = "knowledge_access_grants"
    __table_args__ = (
        CheckConstraint("num_nonnulls(team_id, role_id, user_id) = 1", name="exactly_one_grantee"),
        CheckConstraint(
            "num_nonnulls(knowledge_source_id, knowledge_article_id) = 1",
            name="exactly_one_parent",
        ),
        UniqueConstraint(
            "knowledge_source_id",
            "knowledge_article_id",
            "team_id",
            "role_id",
            "user_id",
            name="uq_knowledge_access_grants_grantee",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[uuid_pk]
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "knowledge_sources.id", ondelete="CASCADE", name="fk_knowledge_access_grants_source"
        ),
        index=True,
    )
    # Set instead for an article (slice 4.2).
    knowledge_article_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "knowledge_articles.id", ondelete="CASCADE", name="fk_knowledge_access_grants_article"
        ),
        index=True,
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("teams.id", ondelete="CASCADE"), index=True
    )
    role_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[created]

    team: Mapped[Team | None] = relationship()
    role: Mapped[Role | None] = relationship()
