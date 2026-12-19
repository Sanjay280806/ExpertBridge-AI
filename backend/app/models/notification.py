"""In-app notifications and which types each person wants (slice 3.8, spec section 11.6)."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created, one_of, short_text, uuid_pk

# Each type can be switched off, so a type is also the key of a preference.
NOTIFICATION_TYPES = (
    "ticket_assigned",
    "ticket_urgent",
    "ticket_reply",
    "ticket_information_requested",
    "ticket_status_changed",
    "ticket_resolved",
    "ticket_reopened",
    "article_submitted",
    "article_reviewed",
    "article_assigned",
    "article_flagged",
    "answer_reviewed",
    # A mentor or administrator recommends or assigns a learning module (slice 5.6).
    "learning_assigned",
    # Asking a mentor to become yours, and their answer (slice 5.8).
    "mentor_request_received",
    "mentor_request_accepted",
    "mentor_request_declined",
    # Password resets (slice 6.2): someone asks for one, and a person's password was changed.
    "password_reset_requested",
    "password_changed",
    # An administrator chooses a junior's mentor (slice 6.3): one for each side.
    "mentor_assigned",
    "mentee_assigned",
    # An administrator's announcement starts (slice 6.5). Sent to everyone.
    "announcement",
    # Mentoring sessions (slice 7.1).
    "session_requested",
    "session_proposed",
    "session_confirmed",
    "session_declined",
    "session_cancelled",
)

# Waiting to be sent by email, sent, or given up (slice 7.7). Empty: not meant for email.
EMAIL_STATUSES = ("pending", "sent", "failed")


class Notification(Base):
    """Something that happened, for one person. Never holds the text of a reply, note, reason or
    resolution: the page it opens checks access again before it shows any of that."""

    __tablename__ = "notifications"
    __table_args__ = (
        one_of("type", NOTIFICATION_TYPES),
        one_of("email_status", EMAIL_STATUSES),
        Index(None, "recipient_user_id", "read_at"),
        Index(
            "ix_notifications_email_pending",
            "created_at",
            postgresql_where=text("email_status = 'pending'"),
        ),
        Index(None, "recipient_user_id", "created_at"),
    )

    id: Mapped[uuid_pk]
    recipient_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(40))
    title: Mapped[short_text]
    body: Mapped[str] = mapped_column(Text)
    # What opens on a click: a ticket, an article or a conversation. No foreign key, because these
    # are different tables.
    target_type: Mapped[str] = mapped_column(String(30))
    target_id: Mapped[uuid.UUID]
    read_at: Mapped[datetime | None]
    email_status: Mapped[str | None] = mapped_column(String(10))
    created_at: Mapped[created]


class NotificationPreference(Base):
    """Only choices that a person made. Without a row, the type is on."""

    __tablename__ = "notification_preferences"
    __table_args__ = (one_of("preference_key", NOTIFICATION_TYPES),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    preference_key: Mapped[str] = mapped_column(String(40), primary_key=True)
    enabled: Mapped[bool]
    # Also by email (slice 7.7). Empty: the default of the type.
    email: Mapped[bool | None]
