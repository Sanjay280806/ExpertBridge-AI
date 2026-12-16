import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created, one_of, short_text, uuid_pk
from app.models.identity import User

INGESTION_STATUSES = ("pending", "processing", "indexed", "failed", "archived")
APPROVAL_STATUSES = ("pending", "approved", "rejected")


class KnowledgeSource(Base):
    """An uploaded document. The AI uses it only when it is both indexed and approved."""

    __tablename__ = "knowledge_sources"
    __table_args__ = (
        one_of("status", INGESTION_STATUSES),
        one_of("approval_status", APPROVAL_STATUSES),
        one_of("access_scope", ("organisation", "team", "restricted")),
        Index(None, "status", "approval_status"),
        Index(None, "checksum"),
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
    uploaded_at: Mapped[created]
    processed_at: Mapped[datetime | None]

    owner: Mapped[User] = relationship(foreign_keys=[owner_user_id])
    chunks: Mapped[list["KnowledgeChunk"]] = relationship(
        back_populates="source", cascade="all, delete-orphan", passive_deletes=True
    )


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (UniqueConstraint("knowledge_source_id", "chunk_index"),)

    id: Mapped[uuid_pk]
    knowledge_source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_sources.id", ondelete="CASCADE")
    )
    chunk_index: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    page_or_section: Mapped[str | None] = mapped_column(String(300))
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    vector_id: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[created]

    source: Mapped[KnowledgeSource] = relationship(back_populates="chunks")
