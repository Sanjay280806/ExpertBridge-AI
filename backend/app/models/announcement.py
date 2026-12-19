"""Announcements from administrators (slice 6.5, spec §7.3, §7.12)."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created, short_text, uuid_pk
from app.models.identity import User


class Announcement(Base):
    """Shown on every home page between its start and end, and sent once as a notification
    when it starts. Withdrawing hides it at once; it is never deleted, so the audit trail holds."""

    __tablename__ = "announcements"
    __table_args__ = (
        CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name="ends_after_start"),
        Index(None, "starts_at", "ends_at"),
    )

    id: Mapped[uuid_pk]
    title: Mapped[short_text]
    body: Mapped[str] = mapped_column(Text)
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime | None]
    # Set when the notifications went out, so a scheduled announcement is sent exactly once.
    notified_at: Mapped[datetime | None]
    withdrawn_at: Mapped[datetime | None]
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[created]

    created_by: Mapped[User | None] = relationship()
