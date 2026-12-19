"""Your own figures (slice 6.8, spec §7.15). Only the signed-in person's records are counted.

- Everyone: your tickets by status, your learning, and the ratings and reports you gave AI answers.
- Mentors also: tickets assigned to you by status, your average time to first response and to
  resolution, your mentoring, and the categories you handle most.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Permission
from app.models import (
    AnswerReport,
    Category,
    Conversation,
    LearningEnrollment,
    MentorAssignment,
    MentorRequest,
    Message,
    MessageFeedback,
    QuizAttempt,
    Ticket,
)
from app.services.analytics.common import (
    DONE_STATUSES,
    OPEN_STATUSES,
    average_hours,
    counts_by,
    submitted_at,
)
from app.services.auth import CurrentUser


def build(db: Session, current: CurrentUser) -> dict:
    result = {"employee": _employee(db, current), "mentor": None}
    if current.can(Permission.WORK_TICKETS):
        result["mentor"] = _mentor(db, current)
    return result


def _employee(db: Session, current: CurrentUser) -> dict:
    by_status = counts_by(db, Ticket.status, Ticket.created_by_user_id == current.id)
    return {
        "tickets": {
            "by_status": by_status,
            "open": sum(by_status.get(s, 0) for s in OPEN_STATUSES),
            "resolved": sum(by_status.get(s, 0) for s in DONE_STATUSES),
        },
        "learning": _learning(db, current),
        "feedback": _feedback(db, current),
    }


def _learning(db: Session, current: CurrentUser) -> dict:
    statuses = dict(
        db.execute(
            select(LearningEnrollment.status, func.count())
            .where(LearningEnrollment.user_id == current.id)
            .group_by(LearningEnrollment.status)
        ).all()
    )
    # Each module's best attempt, as a share of its questions.
    best = (
        select(func.max(QuizAttempt.score * 100.0 / func.nullif(QuizAttempt.total_questions, 0)))
        .where(QuizAttempt.user_id == current.id)
        .group_by(QuizAttempt.module_id)
        .subquery()
    )
    average = db.scalar(select(func.avg(best.c[0])))
    return {
        "enrolled": sum(statuses.values()),
        "completed": statuses.get("completed", 0),
        "in_progress": sum(n for status, n in statuses.items() if status != "completed"),
        "average_quiz_score": round(float(average)) if average is not None else None,
        "quiz_attempts": db.scalar(select(func.count()).where(QuizAttempt.user_id == current.id)),
    }


def _feedback(db: Session, current: CurrentUser) -> dict:
    ratings = dict(
        db.execute(
            select(MessageFeedback.rating, func.count())
            .where(MessageFeedback.user_id == current.id)
            .group_by(MessageFeedback.rating)
        ).all()
    )
    recent = db.execute(
        select(MessageFeedback.created_at, MessageFeedback.rating, Conversation.title)
        .join(Message, Message.id == MessageFeedback.message_id)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(MessageFeedback.user_id == current.id)
        .order_by(MessageFeedback.created_at.desc())
        .limit(10)
    ).all()
    return {
        "helpful": ratings.get("helpful", 0),
        "not_helpful": ratings.get("not_helpful", 0),
        "reports": db.scalar(
            select(func.count()).where(AnswerReport.reporter_user_id == current.id)
        ),
        "recent": [
            {"created_at": at, "rating": rating, "conversation": title}
            for at, rating, title in recent
        ],
    }


def _mentor(db: Session, current: CurrentUser) -> dict:
    mine = Ticket.assigned_to_user_id == current.id
    by_status = counts_by(db, Ticket.status, mine)
    sent = submitted_at().subquery()
    first_response = (
        select(Ticket.first_response_at - sent.c.submitted_at)
        .join(sent, sent.c.ticket_id == Ticket.id)
        .where(mine, Ticket.first_response_at.is_not(None))
    )
    resolution = (
        select(Ticket.resolved_at - sent.c.submitted_at)
        .join(sent, sent.c.ticket_id == Ticket.id)
        .where(mine, Ticket.resolved_at.is_not(None))
    )
    categories = db.execute(
        select(Category.name, func.count())
        .join(Ticket, Ticket.category_id == Category.id)
        .where(mine)
        .group_by(Category.name)
        .order_by(func.count().desc(), Category.name)
        .limit(5)
    ).all()
    requests = dict(
        db.execute(
            select(MentorRequest.status, func.count())
            .where(MentorRequest.mentor_user_id == current.id)
            .group_by(MentorRequest.status)
        ).all()
    )
    return {
        "tickets": {
            "by_status": by_status,
            "open": sum(by_status.get(s, 0) for s in OPEN_STATUSES),
            "resolved": sum(by_status.get(s, 0) for s in DONE_STATUSES),
        },
        "average_first_response_hours": average_hours(db, first_response),
        "average_resolution_hours": average_hours(db, resolution),
        "mentoring": {
            "active_mentees": db.scalar(
                select(func.count()).where(
                    MentorAssignment.mentor_user_id == current.id, MentorAssignment.active
                )
            ),
            "requests_received": sum(requests.values()),
            "requests_accepted": requests.get("accepted", 0),
        },
        "common_categories": [{"name": name, "tickets": n} for name, n in categories],
    }
