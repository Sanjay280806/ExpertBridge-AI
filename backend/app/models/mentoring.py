"""Asking for a mentor (slice 5.8) and mentoring sessions (slice 7.1), spec §7.10.

Accepting replaces the junior's active `mentor_assignments` row. Every request is kept.
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created, one_of, short_text, updated, uuid_pk
from app.models.identity import User

MENTOR_REQUEST_STATUSES = ("pending", "accepted", "declined", "cancelled")


class MentorRequest(Base):
    __tablename__ = "mentor_requests"
    __table_args__ = (
        one_of("status", MENTOR_REQUEST_STATUSES),
        # One open request per junior at a time, so a mentor is not asked behind another's back.
        Index(
            "uq_mentor_requests_pending_junior",
            "junior_user_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index(None, "mentor_user_id", "status"),
    )

    id: Mapped[uuid_pk]
    junior_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    mentor_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    message: Mapped[str] = mapped_column(Text, default="", server_default="")
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    # The mentor's reason for declining. Shown to the junior, never put in a notification.
    decision_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[created]
    decided_at: Mapped[datetime | None]

    junior: Mapped[User] = relationship(foreign_keys=[junior_user_id])
    mentor: Mapped[User] = relationship(foreign_keys=[mentor_user_id])


SESSION_STATUSES = ("requested", "proposed", "confirmed", "declined", "cancelled")


class MentoringSession(Base):
    """A meeting between a junior and a mentor (slice 7.1, spec §7.10 and §11.6).

    The junior asks with one to three preferred times. The mentor chooses one, proposes another
    time, or declines. `proposed_start_at` and `proposed_end_at` hold the time that counts now: the
    last preferred one while `requested`, the mentor's while `proposed`, the agreed one after that.
    """

    __tablename__ = "mentoring_sessions"
    __table_args__ = (
        one_of("status", SESSION_STATUSES),
        CheckConstraint("proposed_end_at > proposed_start_at", name="ends_after_start"),
        CheckConstraint("junior_user_id <> mentor_user_id", name="two_people"),
        Index(None, "junior_user_id", "proposed_end_at"),
        Index(None, "mentor_user_id", "proposed_end_at"),
    )

    id: Mapped[uuid_pk]
    junior_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    mentor_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tickets.id", ondelete="SET NULL")
    )
    topic: Mapped[short_text]
    notes: Mapped[str] = mapped_column(Text, default="", server_default="")
    # The junior's preferred times: [{"start_at": "...", "end_at": "..."}], in UTC.
    slots_json: Mapped[list[dict]] = mapped_column(JSONB)
    proposed_start_at: Mapped[datetime]
    proposed_end_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(20), default="requested", server_default="requested")
    # A room or a link. Only the two people of the session see it.
    meeting_location_or_link: Mapped[str | None] = mapped_column(String(500))
    # The time zone the junior chose the times in, such as "Asia/Kolkata".
    time_zone: Mapped[str] = mapped_column(String(64))
    # The last message with a proposal, a decline or a cancellation. Never in a notification.
    response_note: Mapped[str | None] = mapped_column(Text)
    cancelled_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[created]
    updated_at: Mapped[updated]

    junior: Mapped[User] = relationship(foreign_keys=[junior_user_id])
    mentor: Mapped[User] = relationship(foreign_keys=[mentor_user_id])
