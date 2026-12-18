"""Reading the reviews of AI answers, and the labels calculated from them (slices 3.7 and 4.7).

A label is never stored: it follows from the review records, so it can never say more than they
do. Without a review an answer is "ai_generated", and the assistant never claims a human review that
has no record. "Knowledge-base approved" belongs to a source and not to an answer: the interface
shows it for a citation with an `article_id` (slice 4.1).

Reviews are written by `service.review_answer`, next to the other changes to a ticket, and for a
reported answer by `feedback.review`.
"""

import uuid
from collections.abc import Iterable
from typing import Literal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import AIAnswerReview, AnswerReport, Ticket

Label = Literal["ai_generated", "human_reviewed", "human_corrected"]


def label_of(review: AIAnswerReview | None) -> Label:
    """The label for an answer whose latest review is `review`.

    "ai_generated" means only that no person has reviewed it yet. The interface shows no badge for a
    "Not enough evidence" standard text with that label, because the AI did not write that text.
    """
    if review is None:
        return "ai_generated"
    return "human_corrected" if review.corrected_answer else "human_reviewed"


def shared_answer_ids(ticket: Ticket) -> set[uuid.UUID]:
    """The AI answers in the ticket's shared snapshot (D14). Only these can be reviewed on it.

    Tickets from before slice 3.2 copied their answer without its ID, so it cannot be reviewed.
    """
    messages = (ticket.visibility_context_json or {}).get("messages") or []
    return {
        uuid.UUID(message["id"])
        for message in messages
        if message.get("sender_type") == "assistant" and message.get("id")
    }


def on_ticket(db: Session, ticket: Ticket) -> list[AIAnswerReview]:
    """Every review on this ticket, newest first. Each one is kept, so the history is visible."""
    return list(
        db.scalars(
            select(AIAnswerReview)
            .where(AIAnswerReview.ticket_id == ticket.id)
            .options(joinedload(AIAnswerReview.reviewer))
            .order_by(AIAnswerReview.created_at.desc(), AIAnswerReview.id.desc())
        )
    )


def latest_by_message(reviews: Iterable[AIAnswerReview]) -> dict[uuid.UUID, AIAnswerReview]:
    """The latest review of each answer, from reviews that are ordered newest first."""
    latest: dict[uuid.UUID, AIAnswerReview] = {}
    for review in reviews:
        if review.message_id is not None:
            latest.setdefault(review.message_id, review)
    return latest


def latest_by_report(
    db: Session, report_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, AIAnswerReview]:
    """The latest review of each of these reports. An open report has none."""
    rows = db.scalars(
        select(AIAnswerReview)
        .where(AIAnswerReview.report_id.in_(list(report_ids)))
        .options(joinedload(AIAnswerReview.reviewer))
        .order_by(AIAnswerReview.created_at.desc(), AIAnswerReview.id.desc())
    )
    latest: dict[uuid.UUID, AIAnswerReview] = {}
    for review in rows:
        latest.setdefault(review.report_id, review)
    return latest


def latest_for_owner(
    db: Session, owner_id: uuid.UUID, message_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, tuple[AIAnswerReview, Ticket | None]]:
    """For the owner's own chat: the latest review of each of these answers, with its ticket. A
    review of the owner's report has no ticket.

    Only reviews of what the owner shared count, so nobody learns about other people's tickets. One
    query for the whole page of messages. An answer has a few reviews at most.
    """
    ids = list(message_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(AIAnswerReview, Ticket)
        .outerjoin(Ticket, Ticket.id == AIAnswerReview.ticket_id)
        .outerjoin(AnswerReport, AnswerReport.id == AIAnswerReview.report_id)
        .where(
            AIAnswerReview.message_id.in_(ids),
            or_(Ticket.created_by_user_id == owner_id, AnswerReport.reporter_user_id == owner_id),
        )
        .options(joinedload(AIAnswerReview.reviewer))
        .order_by(AIAnswerReview.created_at.desc(), AIAnswerReview.id.desc())
    )
    latest: dict[uuid.UUID, tuple[AIAnswerReview, Ticket | None]] = {}
    for review, ticket in rows:
        latest.setdefault(review.message_id, (review, ticket))
    return latest
