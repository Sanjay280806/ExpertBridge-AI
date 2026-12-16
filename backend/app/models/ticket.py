import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, Sequence, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created, one_of, short_text, updated, uuid_pk
from app.models.identity import User

# Every status from spec section 7.6. Phase 1 uses four of them; slice 3.1 adds the rest.
TICKET_STATUSES = (
    "draft",
    "submitted",
    "open",
    "assigned",
    "in_progress",
    "waiting_for_employee",
    "resolved",
    "closed",
    "reopened",
    "cancelled",
    "rejected",
)
TICKET_PRIORITIES = ("low", "normal", "high", "urgent")

ticket_number_seq = Sequence("ticket_number_seq", metadata=Base.metadata)


class Ticket(Base):
    """A request for help from a senior employee."""

    __tablename__ = "tickets"
    __table_args__ = (
        one_of("status", TICKET_STATUSES),
        one_of("priority", TICKET_PRIORITIES),
        Index(None, "status", "priority"),
        Index(None, "created_by_user_id", "updated_at"),
        Index(None, "assigned_to_user_id", "status"),
    )

    id: Mapped[uuid_pk]
    ticket_number: Mapped[str] = mapped_column(String(20), unique=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    assigned_to_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL"), index=True
    )
    related_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL")
    )
    title: Mapped[short_text]
    description: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(20), default="normal", server_default="normal")
    status: Mapped[str] = mapped_column(String(30), default="open", server_default="open")
    # A copy of only what the employee agreed to share. Mentors never read the conversation.
    visibility_context_json: Mapped[dict | None] = mapped_column(JSONB)
    resolution_summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[created]
    updated_at: Mapped[updated]
    resolved_at: Mapped[datetime | None]

    created_by: Mapped[User] = relationship(foreign_keys=[created_by_user_id])
    assigned_to: Mapped[User | None] = relationship(foreign_keys=[assigned_to_user_id])


class TicketMessage(Base):
    __tablename__ = "ticket_messages"
    __table_args__ = (
        one_of("visibility", ("public", "internal")),
        Index(None, "ticket_id", "created_at"),
    )

    id: Mapped[uuid_pk]
    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"))
    sender_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    body: Mapped[str] = mapped_column(Text)
    visibility: Mapped[str] = mapped_column(String(20), default="public", server_default="public")
    created_at: Mapped[created]

    sender: Mapped[User] = relationship()
