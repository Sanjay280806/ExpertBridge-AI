import uuid

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created, one_of, short_text, updated, uuid_pk
from app.models.identity import User


class Conversation(Base):
    """A private chat between one employee and the AI assistant."""

    __tablename__ = "conversations"
    __table_args__ = (
        one_of("status", ("active", "archived")),
        Index(None, "owner_user_id", "updated_at"),
    )

    id: Mapped[uuid_pk]
    owner_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[short_text]
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    created_at: Mapped[created]
    updated_at: Mapped[updated]


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        one_of("sender_type", ("user", "assistant", "mentor", "system")),
        Index(None, "conversation_id", "created_at"),
    )

    id: Mapped[uuid_pk]
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    sender_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    sender_type: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    content_format: Mapped[str] = mapped_column(
        String(20), default="markdown", server_default="markdown"
    )
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    created_at: Mapped[created]

    sources: Mapped[list["MessageSource"]] = relationship(
        order_by="MessageSource.citation_number", cascade="all, delete-orphan", passive_deletes=True
    )
    # Read only for a mentor's resolution, whose name the chat shows (slice 3.6).
    sender: Mapped[User | None] = relationship()


class MessageSource(Base):
    """A passage of a document or of an approved article that an AI answer cites.

    Title and excerpt are copied, so an old answer keeps its evidence after its source changes.
    """

    __tablename__ = "message_sources"

    id: Mapped[uuid_pk]
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("knowledge_sources.id", ondelete="SET NULL")
    )
    # Set instead for an approved article (slice 4.1).
    knowledge_article_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("knowledge_articles.id", ondelete="SET NULL")
    )
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("knowledge_chunks.id", ondelete="SET NULL")
    )
    citation_number: Mapped[int]
    source_title: Mapped[short_text]
    page_or_section: Mapped[str | None] = mapped_column(String(300))
    excerpt: Mapped[str] = mapped_column(Text)
    relevance_score: Mapped[float | None]
