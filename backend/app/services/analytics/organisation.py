"""Organisation figures (slice 6.9, spec §4.2, §5.3, §7.15). Definitions: docs/analytics.md.

- Administrators see everyone, or one team. A reviewer with a team (a team lead) sees only their
  team's totals. Anyone else is refused.
- Small groups are hidden: a rate or average over fewer than MIN_GROUP records shows no value.
- No ranking of people and no individual scores: every figure is a total, a rate or an average.
- Everything is counted for the chosen period, by when it happened.
"""

import uuid
from datetime import datetime

from sqlalchemy import ColumnElement, Select, and_, case, exists, func, select
from sqlalchemy.orm import Session

from app.core.errors import permission_denied
from app.core.permissions import Permission, RoleName
from app.models import (
    AIAnswerReview,
    AnswerReport,
    ArticleFeedback,
    ArticleUsageEvent,
    ConfidenceCheck,
    Conversation,
    KnowledgeArticle,
    KnowledgeSource,
    LearningEnrollment,
    Message,
    MessageFeedback,
    QuizAttempt,
    Team,
    Ticket,
    TicketEvent,
    TicketMessage,
    User,
    utcnow,
)
from app.services.analytics.common import OPEN_STATUSES, median_hours, since, submitted_at
from app.services.auth import CurrentUser

MIN_GROUP = 5


def scope_of(current: CurrentUser, team_id: uuid.UUID | None) -> uuid.UUID | None:
    """The team to count, or None for everyone. Team leads always get their own team."""
    if current.can(Permission.VIEW_ANALYTICS):
        return team_id
    if RoleName.REVIEWER in current.roles and current.user.team_id:
        return current.user.team_id
    raise permission_denied()


def _members(team_id: uuid.UUID | None) -> Select | None:
    return None if team_id is None else select(User.id).where(User.team_id == team_id)


def _in(column: ColumnElement, members: Select | None) -> ColumnElement:
    return column.in_(members) if members is not None else column.is_not(None)


def _rate(numerator: int, denominator: int) -> dict:
    hidden = denominator < MIN_GROUP
    return {
        "value": None if hidden or not denominator else round(numerator * 100 / denominator, 1),
        "numerator": None if hidden else numerator,
        "denominator": None if hidden else denominator,
        "hidden": hidden,
    }


def _count(db: Session, query: Select) -> int:
    return db.scalar(select(func.count()).select_from(query.subquery())) or 0


# --- The eight measures (spec §4.2) --------------------------------------------------------------


def _answered_conversations(start: datetime, members: Select | None) -> Select:
    answered = exists().where(
        Message.conversation_id == Conversation.id, Message.sender_type == "assistant"
    )
    return select(Conversation.id).where(
        Conversation.created_at >= start, _in(Conversation.owner_user_id, members), answered
    )


def _without_escalation(db: Session, start: datetime, members: Select | None) -> dict:
    answered = _answered_conversations(start, members)
    escalated = exists().where(Ticket.conversation_id == Conversation.id)
    unhappy = exists().where(
        Message.conversation_id == Conversation.id,
        MessageFeedback.message_id == Message.id,
        MessageFeedback.rating == "not_helpful",
    )
    reported = exists().where(
        Message.conversation_id == Conversation.id, AnswerReport.message_id == Message.id
    )
    resolved = answered.where(~escalated, ~unhappy, ~reported)
    return _rate(_count(db, resolved), _count(db, answered))


def _rated_helpful(db: Session, start: datetime, members: Select | None) -> dict:
    ratings = dict(
        db.execute(
            select(MessageFeedback.rating, func.count())
            .where(MessageFeedback.created_at >= start, _in(MessageFeedback.user_id, members))
            .group_by(MessageFeedback.rating)
        ).all()
    )
    total = sum(ratings.values())
    answers = _count(
        db,
        select(Message.id)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Message.sender_type == "assistant",
            Message.created_at >= start,
            _in(Conversation.owner_user_id, members),
        ),
    )
    result = _rate(ratings.get("helpful", 0), total)
    result["share_rated"] = _rate(total, answers)["value"]
    return result


def _submitted(start: datetime, members: Select | None) -> Select:
    sent = submitted_at().subquery()
    return (
        select(Ticket.id, sent.c.submitted_at)
        .join(sent, sent.c.ticket_id == Ticket.id)
        .where(sent.c.submitted_at >= start, _in(Ticket.created_by_user_id, members))
    )


def _answered(db: Session, start: datetime, members: Select | None) -> dict:
    submitted = _submitted(start, members).subquery()
    replied = exists().where(
        TicketMessage.ticket_id == submitted.c.id,
        TicketMessage.visibility == "public",
        TicketMessage.sender_user_id != Ticket.created_by_user_id,
        Ticket.id == submitted.c.id,
    )
    total = _count(db, select(submitted.c.id))
    answered = _count(db, select(submitted.c.id).where(replied))
    result = _rate(answered, total)
    result["count"] = answered if total >= MIN_GROUP else None
    return result


def _first_response(db: Session, start: datetime, members: Select | None) -> dict:
    submitted = _submitted(start, members).subquery()
    intervals = (
        select(Ticket.first_response_at - submitted.c.submitted_at)
        .join(submitted, submitted.c.id == Ticket.id)
        .where(Ticket.first_response_at.is_not(None))
    )
    n = _count(db, intervals)
    hidden = n < MIN_GROUP
    return {
        "value": None if hidden else median_hours(db, intervals),
        "denominator": None if hidden else n,
        "hidden": hidden,
    }


def _reopen_rate(db: Session, start: datetime, members: Select | None) -> dict:
    resolved = select(Ticket.id).where(
        Ticket.resolved_at >= start, _in(Ticket.created_by_user_id, members)
    )
    reopened = exists().where(
        TicketEvent.ticket_id == Ticket.id,
        TicketEvent.event_type == "status_changed",
        TicketEvent.new_value_json["status"].astext == "reopened",
    )
    return _rate(_count(db, resolved.where(reopened)), _count(db, resolved))


def _verified_articles(db: Session, start: datetime, members: Select | None) -> dict:
    count = _count(
        db,
        select(KnowledgeArticle.id).where(
            KnowledgeArticle.published_at >= start,
            KnowledgeArticle.status.in_(("approved", "archived")),
            _in(KnowledgeArticle.author_user_id, members),
        ),
    )
    return {"value": count, "hidden": False}


def _learning_results(db: Session, start: datetime, members: Select | None) -> dict:
    enrolments = dict(
        db.execute(
            select(LearningEnrollment.status, func.count())
            .where(
                LearningEnrollment.enrolled_at >= start, _in(LearningEnrollment.user_id, members)
            )
            .group_by(LearningEnrollment.status)
        ).all()
    )
    completion = _rate(enrolments.get("completed", 0), sum(enrolments.values()))
    attempts = select(
        QuizAttempt.score * 100.0 / func.nullif(QuizAttempt.total_questions, 0)
    ).where(QuizAttempt.attempted_at >= start, _in(QuizAttempt.user_id, members))
    n = _count(db, attempts)
    score = db.scalar(select(func.avg(attempts.subquery().c[0]))) if n >= MIN_GROUP else None
    completion["average_quiz_score"] = round(float(score), 1) if score is not None else None
    completion["quiz_attempts"] = n if n >= MIN_GROUP else None
    return completion


def _confidence_change(db: Session, start: datetime, members: Select | None) -> dict:
    """Only where both a before and an after rating were collected (D19)."""
    before = ConfidenceCheck.__table__.alias("before")
    after = ConfidenceCheck.__table__.alias("after")
    pairs = (
        select((after.c.rating - before.c.rating).label("change"))
        .select_from(before)
        .join(
            after,
            and_(
                after.c.user_id == before.c.user_id,
                after.c.subject_type == before.c.subject_type,
                after.c.subject_id == before.c.subject_id,
                after.c.stage == "after",
            ),
        )
        .where(
            before.c.stage == "before",
            after.c.created_at >= start,
            _in(before.c.user_id, members),
        )
    )
    n = _count(db, pairs)
    hidden = n < MIN_GROUP
    value = None if hidden else db.scalar(select(func.avg(pairs.subquery().c.change)))
    return {
        "value": round(float(value), 2) if value is not None else None,
        "denominator": None if hidden else n,
        "hidden": hidden,
    }


MEASURES = (
    ("resolved_without_escalation", "Resolved without escalation", "%", _without_escalation),
    ("rated_helpful", "Rated helpful", "%", _rated_helpful),
    ("escalations_answered", "Escalations answered", "%", _answered),
    ("time_to_first_response", "Time to first response (median)", "hours", _first_response),
    ("reopen_rate", "Reopen rate", "%", _reopen_rate),
    ("verified_articles", "Verified articles", "articles", _verified_articles),
    ("learning_results", "Module completion", "%", _learning_results),
    ("confidence_change", "Confidence change", "points", _confidence_change),
)


# --- Charts ---------------------------------------------------------------------------------------


def _weekly(db: Session, start: datetime, members: Select | None) -> list[dict]:
    """Questions, escalations and ratings per week."""
    week = func.date_trunc("week", Message.created_at)
    questions = dict(
        db.execute(
            select(week, func.count())
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Message.sender_type == "user",
                Message.created_at >= start,
                _in(Conversation.owner_user_id, members),
            )
            .group_by(week)
        ).all()
    )
    sent = _submitted(start, members).subquery()
    ticket_week = func.date_trunc("week", sent.c.submitted_at)
    escalations = dict(db.execute(select(ticket_week, func.count()).group_by(ticket_week)).all())
    rating_week = func.date_trunc("week", MessageFeedback.created_at)
    ratings = {
        row[0]: row[1:]
        for row in db.execute(
            select(
                rating_week,
                func.count().filter(MessageFeedback.rating == "helpful"),
                func.count().filter(MessageFeedback.rating == "not_helpful"),
            )
            .where(MessageFeedback.created_at >= start, _in(MessageFeedback.user_id, members))
            .group_by(rating_week)
        ).all()
    }
    weeks = sorted(set(questions) | set(escalations) | set(ratings))
    return [
        {
            "week": w.date().isoformat(),
            "questions": questions.get(w, 0),
            "escalations": escalations.get(w, 0),
            "helpful": ratings.get(w, (0, 0))[0],
            "not_helpful": ratings.get(w, (0, 0))[1],
        }
        for w in weeks
    ]


def _unresolved(db: Session, members: Select | None) -> dict:
    """Open tickets now, by how long they have waited since they were created."""
    age = func.extract("epoch", utcnow() - Ticket.created_at) / 86400
    bucket = case(
        (age < 1, "under 1 day"),
        (age < 3, "1–3 days"),
        (age < 7, "3–7 days"),
        else_="over 7 days",
    )
    rows = dict(
        db.execute(
            select(bucket, func.count())
            .where(Ticket.status.in_(OPEN_STATUSES), _in(Ticket.created_by_user_id, members))
            .group_by(bucket)
        ).all()
    )
    order = ("under 1 day", "1–3 days", "3–7 days", "over 7 days")
    return {
        "count": sum(rows.values()),
        "by_age": [{"age": name, "tickets": rows.get(name, 0)} for name in order],
    }


def _articles(db: Session, start: datetime, members: Select | None) -> dict:
    """Use of articles, which records no person (spec §7.15), so a team sees the use of the
    articles its members wrote; and feedback from people in scope."""
    uses = dict(
        db.execute(
            select(ArticleUsageEvent.kind, func.count())
            .join(KnowledgeArticle, KnowledgeArticle.id == ArticleUsageEvent.article_id)
            .where(
                ArticleUsageEvent.created_at >= start,
                _in(KnowledgeArticle.author_user_id, members),
            )
            .group_by(ArticleUsageEvent.kind)
        ).all()
    )
    votes = dict(
        db.execute(
            select(ArticleFeedback.helpful, func.count())
            .where(ArticleFeedback.created_at >= start, _in(ArticleFeedback.user_id, members))
            .group_by(ArticleFeedback.helpful)
        ).all()
    )
    return {
        "uses": [{"kind": kind, "count": n} for kind, n in sorted(uses.items())],
        "helpful": _rate(votes.get(True, 0), sum(votes.values())),
    }


def _ingestion(db: Session) -> dict:
    """Documents by status. Organisation-wide: documents belong to no team."""
    rows = dict(
        db.execute(
            select(KnowledgeSource.status, func.count()).group_by(KnowledgeSource.status)
        ).all()
    )
    return {"by_status": [{"status": s, "documents": n} for s, n in sorted(rows.items())]}


def _ai_quality(db: Session, start: datetime, members: Select | None) -> list[dict]:
    """Ratings, reports and review verdicts by provider, model and prompt version."""
    meta = Message.metadata_json
    key = (
        meta["provider"].astext.label("provider"),
        meta["model"].astext.label("model"),
        meta["prompt_version"].astext.label("prompt_version"),
    )
    scope = and_(
        Message.sender_type == "assistant",
        Message.created_at >= start,
        _in(Conversation.owner_user_id, members),
    )
    base = select(*key).join(Conversation, Conversation.id == Message.conversation_id).where(scope)
    answers = db.execute(base.add_columns(func.count()).group_by(*key)).all()
    helpful = db.execute(
        base.join(MessageFeedback, MessageFeedback.message_id == Message.id)
        .add_columns(
            func.count().filter(MessageFeedback.rating == "helpful"),
            func.count().filter(MessageFeedback.rating == "not_helpful"),
        )
        .group_by(*key)
    ).all()
    reports = db.execute(
        base.join(AnswerReport, AnswerReport.message_id == Message.id)
        .add_columns(func.count())
        .group_by(*key)
    ).all()
    verdicts = db.execute(
        base.join(AIAnswerReview, AIAnswerReview.message_id == Message.id)
        .add_columns(AIAnswerReview.verdict, func.count())
        .group_by(*key, AIAnswerReview.verdict)
    ).all()
    rows: dict[tuple, dict] = {}
    for provider, model, prompt, n in answers:
        rows[(provider, model, prompt)] = {
            "provider": provider,
            "model": model,
            "prompt_version": prompt,
            "answers": n,
            "helpful": 0,
            "not_helpful": 0,
            "reports": 0,
            "verdicts": {},
        }
    for provider, model, prompt, good, bad in helpful:
        row = rows.get((provider, model, prompt))
        if row:
            row["helpful"], row["not_helpful"] = good, bad
    for provider, model, prompt, n in reports:
        if row := rows.get((provider, model, prompt)):
            row["reports"] = n
    for provider, model, prompt, verdict, n in verdicts:
        if row := rows.get((provider, model, prompt)):
            row["verdicts"][verdict] = n
    for row in rows.values():
        row["helpful_rate"] = _rate(row["helpful"], row["helpful"] + row["not_helpful"])["value"]
    return sorted(rows.values(), key=lambda row: -row["answers"])


def build(db: Session, current: CurrentUser, period: str, team_id: uuid.UUID | None) -> dict:
    team_id = scope_of(current, team_id)
    members = _members(team_id)
    start = since(period)
    team = db.get(Team, team_id) if team_id else None
    return {
        "period": period,
        "since": start,
        "team": {"id": team.id, "name": team.name} if team else None,
        "min_group": MIN_GROUP,
        "measures": [
            {"key": key, "label": label, "unit": unit, **measure(db, start, members)}
            for key, label, unit, measure in MEASURES
        ],
        "weekly": _weekly(db, start, members),
        "unresolved": _unresolved(db, members),
        "articles": _articles(db, start, members),
        "ingestion": _ingestion(db) if team_id is None else None,
        "ai_quality": _ai_quality(db, start, members),
    }
