"""What employees say about AI answers. Kept apart from the answer itself (slice 2.9)."""

import uuid

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created, one_of, updated, uuid_pk

RATINGS = ("helpful", "not_helpful")
REPORT_REASONS = ("inaccurate", "unsafe", "outdated")
REPORT_STATUSES = ("open", "closed")


class MessageFeedback(Base):
    """Helpful or not, from the person who asked. Rating again changes it."""

    __tablename__ = "message_feedback"
    __table_args__ = (
        one_of("rating", RATINGS),
        UniqueConstraint("message_id", "user_id"),
    )

    id: Mapped[uuid_pk]
    message_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    rating: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[created]
    updated_at: Mapped[updated]


class AnswerReport(Base):
    """An answer reported as wrong. Reviewers see only the copied question and answer (D15).

    The copy stays when the conversation changes, so reviewers never need the conversation.
    """

    __tablename__ = "answer_reports"
    __table_args__ = (
        one_of("reason", REPORT_REASONS),
        one_of("status", REPORT_STATUSES),
        UniqueConstraint("message_id", "reporter_user_id"),
    )

    id: Mapped[uuid_pk]
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL")
    )
    reporter_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reason: Mapped[str] = mapped_column(String(20))
    details: Mapped[str | None] = mapped_column(Text)
    shared_json: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), default="open", server_default="open")
    created_at: Mapped[created]
