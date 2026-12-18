"""A junior asks a senior mentor to become their mentor (slice 5.8, spec §7.10).

Accepting replaces the junior's active `mentor_assignments` row. Every request is kept.
"""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created, one_of, uuid_pk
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
