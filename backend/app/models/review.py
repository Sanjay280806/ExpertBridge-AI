"""Verdicts of mentors and reviewers on AI answers (slices 3.7 and 4.7, spec section 7.8, D1).

Each review is its own record, and a new review never replaces an older one: the latest counts,
and the history stays. The AI answer itself is never changed. Labels such as "Human-corrected" are
calculated from these records, never stored.
"""

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created, one_of, uuid_pk
from app.models.identity import User

# All five from the spec (decision D1). "insufficient": the documents held too little to answer.
VERDICTS = ("correct", "partially_correct", "incorrect", "insufficient", "not_applicable")
# A corrected answer is required for these. "correct" needs none, so none is kept.
NEEDS_CORRECTION = frozenset({"partially_correct", "incorrect"})


class AIAnswerReview(Base):
    """One verdict on one AI answer that an employee shared: on a ticket, where its mentor reviews
    it, or in a report, where a reviewer does."""

    __tablename__ = "ai_answer_reviews"
    __table_args__ = (
        one_of("verdict", VERDICTS),
        CheckConstraint("num_nonnulls(ticket_id, report_id) = 1", name="one_origin"),
    )

    id: Mapped[uuid_pk]
    # Empty if the answer was deleted later, for example by a retention rule (slice 6.7).
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"), index=True
    )
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tickets.id", ondelete="CASCADE"), index=True
    )
    report_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("answer_reports.id", ondelete="CASCADE"), index=True
    )
    reviewer_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    verdict: Mapped[str] = mapped_column(String(20))
    corrected_answer: Mapped[str | None] = mapped_column(Text)
    # What was missing or wrong. Empty only for "correct", where it is optional.
    explanation: Mapped[str] = mapped_column(Text)
    suitable_for_reuse: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_at: Mapped[created]

    reviewer: Mapped[User] = relationship()
