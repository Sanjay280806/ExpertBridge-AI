"""Ratings and reports of AI answers (slice 2.9).

Both are saved apart from the answer. Only the person who asked can rate or report an answer.
A report copies that one question and answer for reviewers; the conversation stays private (D15).
"""

import uuid
from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import conflict
from app.models import AnswerReport, Message, MessageFeedback, utcnow
from app.services import audit
from app.services.auth import CurrentUser
from app.services.tickets.service import own_message, shared_pair


def _own_answer(db: Session, current: CurrentUser, message_id: uuid.UUID) -> Message:
    message = own_message(db, current, message_id)
    if message.sender_type != "assistant":
        raise conflict("NOT_AN_ANSWER", "Only answers from the AI assistant can be rated.")
    return message


def rate(
    db: Session, current: CurrentUser, message_id: uuid.UUID, rating: str, reason: str | None
) -> MessageFeedback:
    """Save or change the asker's rating. A reason is kept only for "not helpful"."""
    message = _own_answer(db, current, message_id)
    feedback = db.scalar(
        select(MessageFeedback).where(
            MessageFeedback.message_id == message.id, MessageFeedback.user_id == current.id
        )
    )
    if feedback is None:
        feedback = MessageFeedback(message_id=message.id, user_id=current.id)
        db.add(feedback)
    feedback.rating = rating
    feedback.reason = reason if rating == "not_helpful" else None
    feedback.updated_at = utcnow()
    db.commit()
    return feedback


def report(
    db: Session, current: CurrentUser, message_id: uuid.UUID, reason: str, details: str | None
) -> AnswerReport:
    message = _own_answer(db, current, message_id)
    already = db.scalar(
        select(AnswerReport.id).where(
            AnswerReport.message_id == message.id, AnswerReport.reporter_user_id == current.id
        )
    )
    if already is not None:
        raise conflict("ALREADY_REPORTED", "You have already reported this answer.")
    item = AnswerReport(
        message_id=message.id,
        reporter_user_id=current.id,
        reason=reason,
        details=details,
        shared_json=shared_pair(db, message),
    )
    db.add(item)
    db.flush()
    # IDs and the reason only: the audit log never holds message text.
    audit.record(db, "answer.reported", "answer_report", item.id, current.id, reason=reason)
    db.commit()
    return item


def mine(
    db: Session, current: CurrentUser, message_ids: Iterable[uuid.UUID]
) -> tuple[dict[uuid.UUID, MessageFeedback], dict[uuid.UUID, AnswerReport]]:
    """The user's own ratings and reports for these messages, by message ID."""
    ids = list(message_ids)
    if not ids:
        return {}, {}
    ratings = db.scalars(
        select(MessageFeedback).where(
            MessageFeedback.message_id.in_(ids), MessageFeedback.user_id == current.id
        )
    )
    reports = db.scalars(
        select(AnswerReport).where(
            AnswerReport.message_id.in_(ids), AnswerReport.reporter_user_id == current.id
        )
    )
    return {f.message_id: f for f in ratings}, {r.message_id: r for r in reports}


def negative_answer_ids(db: Session, conversation_id: uuid.UUID, user_id: uuid.UUID) -> set[str]:
    """Answers in this conversation that the asker rated not helpful or reported.

    They count as unanswered for the mentor recommendation after repeated attempts.
    """
    in_conversation = select(Message.id).where(Message.conversation_id == conversation_id)
    disliked = select(MessageFeedback.message_id).where(
        MessageFeedback.user_id == user_id,
        MessageFeedback.rating == "not_helpful",
        MessageFeedback.message_id.in_(in_conversation),
    )
    reported = select(AnswerReport.message_id).where(
        AnswerReport.reporter_user_id == user_id,
        AnswerReport.message_id.in_(in_conversation),
    )
    return {str(i) for i in db.scalars(disliked.union(reported)) if i is not None}


def list_reports(
    db: Session, limit: int, offset: int, status: str = "open"
) -> tuple[list[AnswerReport], int]:
    """For reviewers, newest first. Each holds only its copied question and answer."""
    rule = AnswerReport.status == status
    total = db.scalar(select(func.count()).select_from(AnswerReport).where(rule)) or 0
    items = db.scalars(
        select(AnswerReport)
        .where(rule)
        .order_by(AnswerReport.created_at.desc(), AnswerReport.id)
        .limit(limit)
        .offset(offset)
    )
    return list(items), total
