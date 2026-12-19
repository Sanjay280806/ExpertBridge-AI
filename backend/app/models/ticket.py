import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Sequence,
    String,
    Table,
    Text,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created, one_of, short_text, updated, uuid_pk
from app.models.identity import Team, User
from app.models.knowledge import Category

# Every status from spec section 7.6. The changes between them are in tickets/state_machine.py.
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

AVAILABILITY = ("available", "busy", "away")

ticket_number_seq = Sequence("ticket_number_seq", metadata=Base.metadata)


class Tag(Base):
    """A short free label, such as "docker" or "payments". Stored in lower case, once."""

    __tablename__ = "tags"

    id: Mapped[uuid_pk]
    name: Mapped[str] = mapped_column(String(30), unique=True)
    created_at: Mapped[created]


ticket_tags = Table(
    "ticket_tags",
    Base.metadata,
    Column("ticket_id", ForeignKey("tickets.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class MentorProfile(Base):
    """What a senior mentor knows and whether they take requests. Used to choose and route."""

    __tablename__ = "mentor_profiles"
    __table_args__ = (one_of("availability_status", AVAILABILITY),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    bio: Mapped[str] = mapped_column(Text, default="", server_default="")
    # Category names and free words, such as "Databases and SQL" or "PostgreSQL".
    expertise_tags: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    availability_status: Mapped[str] = mapped_column(
        String(20), default="available", server_default="available"
    )
    # {"text": "Mon-Fri, 9:00-17:00"} for people to read, and since slice 7.4 optionally
    # "schedule": {"days": [0..6], "start": "09:00", "end": "17:00", "time_zone": "Asia/Kolkata"}.
    working_hours_json: Mapped[dict | None] = mapped_column(JSONB)
    accepting_requests: Mapped[bool] = mapped_column(default=True, server_default=true())
    updated_at: Mapped[updated]

    user: Mapped[User] = relationship()


class MentorAssignment(Base):
    """A junior's own mentor (spec §11.1). At most one is active per junior; ended ones are kept."""

    __tablename__ = "mentor_assignments"
    __table_args__ = (
        Index(
            "uq_mentor_assignments_active_junior",
            "junior_user_id",
            unique=True,
            postgresql_where=text("active"),
        ),
    )

    id: Mapped[uuid_pk]
    junior_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    mentor_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    assigned_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    start_at: Mapped[created]
    end_at: Mapped[datetime | None]
    active: Mapped[bool] = mapped_column(default=True, server_default=true())

    mentor: Mapped[User] = relationship(foreign_keys=[mentor_user_id])


class RoutingRule(Base):
    """Sends tickets with a category or tag to a chosen mentor (slice 6.4).

    Checked in `position` order after the employee's preferred mentor and before the built-in
    rules. A rule whose mentor is away or not taking requests is passed over.
    """

    __tablename__ = "routing_rules"
    __table_args__ = (
        CheckConstraint("category_id IS NOT NULL OR tag IS NOT NULL", name="category_or_tag"),
    )

    id: Mapped[uuid_pk]
    position: Mapped[int]
    # Kept when a category is deactivated, so the rule shows what it was for.
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE")
    )
    tag: Mapped[str | None] = mapped_column(String(30))
    mentor_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[created]

    category: Mapped[Category | None] = relationship()
    mentor: Mapped[User] = relationship(foreign_keys=[mentor_user_id])


class Ticket(Base):
    """A request for help from a senior employee."""

    __tablename__ = "tickets"
    __table_args__ = (
        one_of("status", TICKET_STATUSES),
        one_of("priority", TICKET_PRIORITIES),
        Index(None, "status", "priority"),
        Index(None, "created_by_user_id", "updated_at"),
        Index(None, "assigned_to_user_id", "status"),
        Index(None, "created_at"),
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
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL")
    )
    attempted_steps: Mapped[str | None] = mapped_column(Text)
    expected_outcome: Mapped[str | None] = mapped_column(Text)
    preferred_mentor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    preferred_team_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("teams.id", ondelete="SET NULL")
    )
    # Urgent needs a reason (decision D18).
    urgent_reason: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(20), default="normal", server_default="normal")
    status: Mapped[str] = mapped_column(String(30), default="open", server_default="open")
    # A copy of only what the employee agreed to share. Mentors never read the conversation.
    visibility_context_json: Mapped[dict | None] = mapped_column(JSONB)
    resolution_summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[created]
    updated_at: Mapped[updated]
    resolved_at: Mapped[datetime | None]
    closed_at: Mapped[datetime | None]
    # Why the ticket went to this mentor, or why it waits in the queue (slice 3.4).
    routing_reason: Mapped[str | None] = mapped_column(Text)
    # The first reply or resolution from a mentor, for response times (slice 3.5).
    first_response_at: Mapped[datetime | None]
    # The retention job removed its text after the retention period (slice 6.7).
    anonymised_at: Mapped[datetime | None]

    created_by: Mapped[User] = relationship(foreign_keys=[created_by_user_id])
    assigned_to: Mapped[User | None] = relationship(foreign_keys=[assigned_to_user_id])
    category: Mapped[Category | None] = relationship()
    preferred_mentor: Mapped[User | None] = relationship(foreign_keys=[preferred_mentor_id])
    preferred_team: Mapped[Team | None] = relationship()
    tags: Mapped[list[Tag]] = relationship(secondary=ticket_tags, order_by=Tag.name)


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


class TicketEvent(Base):
    """One entry in a ticket's activity timeline: who changed what, from which value to which.

    Values hold statuses, people's IDs and reasons, never message text.
    """

    __tablename__ = "ticket_events"
    __table_args__ = (Index(None, "ticket_id", "created_at"),)

    id: Mapped[uuid_pk]
    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"))
    # Empty for changes made by the system, such as routing.
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    event_type: Mapped[str] = mapped_column(String(40))
    old_value_json: Mapped[dict | None] = mapped_column(JSONB)
    new_value_json: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[created]

    actor: Mapped[User | None] = relationship()


class TicketAttachment(Base):
    """A file added to a ticket, or to one reply on it (slice 3.3). The file itself is in private
    storage under `storage_key`, and is only ever sent to people who may see the ticket."""

    __tablename__ = "ticket_attachments"
    __table_args__ = (Index(None, "ticket_id", "created_at"),)

    id: Mapped[uuid_pk]
    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"))
    # Empty for a file on the ticket itself rather than on a reply.
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ticket_messages.id", ondelete="CASCADE")
    )
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    storage_key: Mapped[str] = mapped_column(String(300), unique=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(100))
    file_size: Mapped[int]
    checksum: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[created]

    uploaded_by: Mapped[User] = relationship()
