"""Escalation: an employee asks for help, and a mentor answers and resolves it."""

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Literal

from sqlalchemy import ColumnElement, and_, case, func, or_, select, true
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core import live
from app.core.errors import AppError, conflict, not_found, permission_denied
from app.core.permissions import Permission, RoleName
from app.models import (
    AIAnswerReview,
    Category,
    Conversation,
    MentorProfile,
    Message,
    Role,
    RoutingRule,
    Team,
    Ticket,
    TicketAttachment,
    TicketEvent,
    TicketMessage,
    User,
    UserRole,
    ticket_number_seq,
    utcnow,
)
from app.models.review import NEEDS_CORRECTION
from app.models.ticket import TICKET_STATUSES
from app.schemas import AnswerFacts, AnswerReviewIn, ReviewIn, TicketIn
from app.services import audit, registry, tags
from app.services import settings as app_settings
from app.services.auth import CurrentUser
from app.services.files import CheckedFile
from app.services.tickets import chat, notices, reviews, routing
from app.services.tickets.state_machine import FINISHED, LABELS, move

View = Literal["mine", "assigned", "unassigned"]
Sort = Literal["priority", "oldest", "newest", "updated"]


@dataclass(frozen=True)
class Filters:
    """Narrows a list of tickets. Every filter works inside what the user may see (slice 3.5)."""

    statuses: tuple[str, ...] = ()
    priorities: tuple[str, ...] = ()
    category_id: uuid.UUID | None = None
    min_age_days: int | None = None
    search: str = ""

    def rule(self) -> ColumnElement[bool]:
        parts: list[ColumnElement[bool]] = []
        if self.statuses:
            parts.append(Ticket.status.in_(self.statuses))
        if self.priorities:
            parts.append(Ticket.priority.in_(self.priorities))
        if self.category_id:
            parts.append(Ticket.category_id == self.category_id)
        if self.min_age_days:
            parts.append(Ticket.created_at <= utcnow() - timedelta(days=self.min_age_days))
        if text := self.search.strip():
            pattern = "%" + re.sub(r"([\\%_])", r"\\\1", text) + "%"
            parts.append(
                or_(
                    Ticket.ticket_number.ilike(pattern, escape="\\"),
                    Ticket.title.ilike(pattern, escape="\\"),
                    Ticket.description.ilike(pattern, escape="\\"),
                )
            )
        return and_(true(), *parts)


_PRIORITY_ORDER = case({"urgent": 0, "high": 1, "normal": 2, "low": 3}, value=Ticket.priority)


# --- Who may see and do what -------------------------------------------------------------------


def visible_to(current: CurrentUser) -> ColumnElement[bool]:
    """Own tickets, and for mentors the open queue and the tickets assigned to them."""
    rules = [Ticket.created_by_user_id == current.id]
    if current.can(Permission.WORK_TICKETS):
        rules.append(Ticket.assigned_to_user_id == current.id)
        rules.append((Ticket.status == "open") & Ticket.assigned_to_user_id.is_(None))
    return or_(*rules)


def _is_creator(current: CurrentUser, ticket: Ticket) -> bool:
    return ticket.created_by_user_id == current.id


def _is_assigned(current: CurrentUser, ticket: Ticket) -> bool:
    return current.can(Permission.WORK_TICKETS) and ticket.assigned_to_user_id == current.id


def _is_participant(current: CurrentUser, ticket: Ticket) -> bool:
    return _is_creator(current, ticket) or _is_assigned(current, ticket)


def may_assign(current: CurrentUser, ticket: Ticket) -> bool:
    """Your own ticket can be passed on; a ticket in the queue can be given to any mentor."""
    if not current.can(Permission.WORK_TICKETS) or _is_creator(current, ticket):
        return False
    in_queue = ticket.status == "open" and ticket.assigned_to_user_id is None
    return in_queue or ticket.assigned_to_user_id == current.id


def may_read_notes(current: CurrentUser, ticket: Ticket) -> bool:
    """Internal notes are for mentors who may see the ticket (decision D-A, slice 3.6). A mentor's
    own ticket hides them, as for any employee. Reviewers and team leads get no ticket access
    before slice 6.3.

    Visibility is checked again, as in `visible_to`, because `allowed_actions` is also built after a
    change such as reject or assign, which can take the ticket away from this mentor.
    """
    if not current.can(Permission.WORK_TICKETS) or _is_creator(current, ticket):
        return False
    in_queue = ticket.status == "open" and ticket.assigned_to_user_id is None
    return in_queue or ticket.assigned_to_user_id == current.id


def _may_review(current: CurrentUser, ticket: Ticket) -> bool:
    """The assigned mentor, when the employee shared at least one AI answer (slice 3.7)."""
    return _is_assigned(current, ticket) and bool(reviews.shared_answer_ids(ticket))


def _may_propose_article(current: CurrentUser, ticket: Ticket) -> bool:
    return current.can(Permission.PROPOSE_ARTICLES) and _is_assigned(current, ticket)


def _may_reject(current: CurrentUser, ticket: Ticket) -> bool:
    """A mentor, for a ticket in the queue or assigned to them, never for their own ticket."""
    return (
        current.can(Permission.WORK_TICKETS)
        and not _is_creator(current, ticket)
        and ticket.assigned_to_user_id in (None, current.id)
    )


# Who may make each change, and from which statuses (spec section 7.6, slice 3.1).
_RULES: dict[str, tuple[Callable[[CurrentUser, Ticket], bool], frozenset[str]]] = {
    # A draft is seen and changed only by its author (slice 3.2).
    "edit": (_is_creator, frozenset({"draft"})),
    "submit": (_is_creator, frozenset({"draft"})),
    # A routed ticket waits for its mentor to accept or decline it (slice 3.4).
    "accept": (_is_assigned, frozenset({"assigned"})),
    "decline": (_is_assigned, frozenset({"assigned"})),
    "assign": (may_assign, frozenset({"open", "assigned", "in_progress"})),
    "request_information": (_is_assigned, frozenset({"in_progress"})),
    "resume": (_is_assigned, frozenset({"waiting_for_employee"})),
    "resolve": (_is_assigned, frozenset({"in_progress", "waiting_for_employee"})),
    "close": (_is_participant, frozenset({"resolved"})),
    "reopen": (_is_participant, frozenset({"resolved", "closed"})),
    "cancel": (
        _is_creator,
        frozenset(
            {"draft", "submitted", "open", "assigned", "in_progress", "waiting_for_employee"}
        ),
    ),
    "reject": (_may_reject, frozenset({"submitted", "open", "assigned"})),
    # From accepting the ticket, and still after resolving it, to compare with the resolution.
    "review_answer": (
        _may_review,
        frozenset({"in_progress", "waiting_for_employee", "resolved", "closed"}),
    ),
    # One article per ticket (slice 4.1). Whether there is one already is checked in articles.py.
    "propose_article": (_may_propose_article, frozenset({"resolved", "closed"})),
    # Last, so that it follows the changes of status in `allowed_actions`.
    "note": (may_read_notes, frozenset(TICKET_STATUSES) - {"draft"}),
}

_CREATOR_REPLIES = frozenset({"open", "assigned", "in_progress", "waiting_for_employee"})
_MENTOR_REPLIES = frozenset({"in_progress", "waiting_for_employee"})


def allowed_actions(
    current: CurrentUser, ticket: Ticket, *, has_article: bool = False
) -> list[str]:
    """What the user may do now. The interface shows exactly these buttons."""
    actions = []
    in_queue = ticket.status == "open" and ticket.assigned_to_user_id is None
    if in_queue and current.can(Permission.WORK_TICKETS) and not _is_creator(current, ticket):
        actions.append("claim")
    if (_is_creator(current, ticket) and ticket.status in _CREATOR_REPLIES) or (
        _is_assigned(current, ticket) and ticket.status in _MENTOR_REPLIES
    ):
        actions.append("reply")
    # Files go with replies, and the author may add them to a draft before sending it.
    if "reply" in actions or (_is_creator(current, ticket) and ticket.status == "draft"):
        actions.append("attach")
    actions += [
        action
        for action, (who, statuses) in _RULES.items()
        if ticket.status in statuses and who(current, ticket)
    ]
    if has_article and "propose_article" in actions:
        actions.remove("propose_article")
    return actions


def _require(current: CurrentUser, ticket: Ticket, action: str) -> None:
    """Not allowed for this person: 403. Allowed, but not in this status: a clear conflict."""
    who, statuses = _RULES[action]
    if not who(current, ticket):
        raise permission_denied()
    if ticket.status not in statuses:
        label = LABELS.get(ticket.status, ticket.status)
        raise conflict("INVALID_TICKET_STATUS", f"This ticket is {label}, so that is not possible.")


def get_visible(
    db: Session, current: CurrentUser, ticket_id: uuid.UUID, *, lock: bool = False
) -> Ticket:
    """Tickets the user may not see are 'not found', so their existence is not revealed."""
    query = select(Ticket).where(Ticket.id == ticket_id)
    if lock:
        query = query.with_for_update(of=Ticket).execution_options(populate_existing=True)
    ticket = db.scalar(query.where(visible_to(current)))
    if ticket is None:
        raise not_found("ticket")
    return ticket


def lock_for_article(db: Session, current: CurrentUser, ticket_id: uuid.UUID) -> Ticket:
    """The ticket that its mentor writes an article from (slice 4.1). Locked until the article is
    saved."""
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "propose_article")
    return ticket


# --- Reading -----------------------------------------------------------------------------------


def _view_rule(current: CurrentUser, view: View) -> ColumnElement[bool]:
    """The tickets of one list. Each is a subset of what the user may see (`visible_to`)."""
    if view == "mine":
        return Ticket.created_by_user_id == current.id
    if not current.can(Permission.WORK_TICKETS):
        raise permission_denied()
    if view == "assigned":
        return Ticket.assigned_to_user_id == current.id
    return (Ticket.status == "open") & Ticket.assigned_to_user_id.is_(None)


def _order(view: View, sort: Sort | None) -> list[Any]:
    if sort is None:
        sort = "updated" if view == "mine" else "priority"
    if sort == "oldest":
        return [Ticket.created_at, Ticket.id]
    if sort == "newest":
        return [Ticket.created_at.desc(), Ticket.id]
    if sort == "updated":
        return [Ticket.updated_at.desc(), Ticket.id]
    # Most important first, then the one waiting longest. Finished tickets last.
    done_last = case((Ticket.status.in_(FINISHED), 1), else_=0)
    return [done_last, _PRIORITY_ORDER, Ticket.created_at, Ticket.id]


def list_tickets(
    db: Session,
    current: CurrentUser,
    view: View,
    limit: int,
    offset: int,
    *,
    unfinished: bool = False,
    filters: Filters | None = None,
    sort: Sort | None = None,
) -> tuple[list[Ticket], int]:
    rule = _view_rule(current, view) & visible_to(current)
    if unfinished:
        rule &= Ticket.status.not_in(FINISHED)
    if filters:
        rule &= filters.rule()

    total = db.scalar(select(func.count()).select_from(Ticket).where(rule)) or 0
    items = db.scalars(
        select(Ticket)
        .where(rule)
        .options(
            joinedload(Ticket.created_by),
            joinedload(Ticket.assigned_to),
            joinedload(Ticket.category),
        )
        .order_by(*_order(view, sort))
        .limit(limit)
        .offset(offset)
    )
    return list(items), total


@dataclass(frozen=True)
class Workload:
    active: int
    resolved_last_30_days: int
    # Over the tickets this mentor answered first in the last 30 days. Empty without any.
    average_first_response_minutes: int | None


def counts(
    db: Session, current: CurrentUser, view: View
) -> tuple[int, dict[str, int], dict[str, int], Workload | None]:
    """Counts for one list. They use the same rule as the list, so hidden tickets never count."""
    rule = _view_rule(current, view) & visible_to(current)

    def by(column: Any) -> dict[str, int]:
        rows = db.execute(select(column, func.count()).where(rule).group_by(column))
        return {key: count for key, count in rows}

    by_status, by_priority = by(Ticket.status), by(Ticket.priority)
    workload = _workload(db, current) if view == "assigned" else None
    return sum(by_status.values()), by_status, by_priority, workload


def _workload(db: Session, current: CurrentUser) -> Workload:
    mine = Ticket.assigned_to_user_id == current.id
    since = utcnow() - timedelta(days=30)
    active = db.scalar(
        select(func.count()).where(
            mine, Ticket.status.in_(("assigned", "in_progress", "waiting_for_employee"))
        )
    )
    resolved = db.scalar(
        select(func.count()).where(
            mine, Ticket.resolved_at.is_not(None), Ticket.resolved_at >= since
        )
    )
    seconds = db.scalar(
        select(func.avg(func.extract("epoch", Ticket.first_response_at - Ticket.created_at))).where(
            mine, Ticket.first_response_at.is_not(None), Ticket.first_response_at >= since
        )
    )
    minutes = round(float(seconds) / 60) if seconds is not None else None
    return Workload(active or 0, resolved or 0, minutes)


def list_messages(
    db: Session, current: CurrentUser, ticket: Ticket, limit: int, offset: int
) -> tuple[list[TicketMessage], int]:
    """Newest page first in paging, oldest first inside the page.

    Internal notes are left out in the query itself for everyone who may not read them, so that
    neither the items nor the total show that a note exists.
    """
    rule = TicketMessage.ticket_id == ticket.id
    if not may_read_notes(current, ticket):
        rule &= TicketMessage.visibility == "public"
    total = db.scalar(select(func.count()).select_from(TicketMessage).where(rule)) or 0
    items = db.scalars(
        select(TicketMessage)
        .where(rule)
        .options(joinedload(TicketMessage.sender))
        .order_by(TicketMessage.created_at.desc(), TicketMessage.id)
        .limit(limit)
        .offset(offset)
    )
    return list(reversed(list(items))), total


def list_events(db: Session, ticket: Ticket) -> list[TicketEvent]:
    """The whole timeline, oldest first. A ticket has a few dozen events at most."""
    return list(
        db.scalars(
            select(TicketEvent)
            .where(TicketEvent.ticket_id == ticket.id)
            .options(joinedload(TicketEvent.actor))
            .order_by(TicketEvent.created_at, TicketEvent.id)
        )
    )


# --- Changing ----------------------------------------------------------------------------------


def _event(
    db: Session,
    ticket: Ticket,
    actor_id: uuid.UUID | None,
    event_type: str,
    old: dict[str, Any] | None,
    new: dict[str, Any] | None,
) -> None:
    db.add(
        TicketEvent(
            ticket_id=ticket.id,
            actor_user_id=actor_id,
            event_type=event_type,
            old_value_json=old,
            new_value_json=new,
            created_at=utcnow(),
        )
    )


def _change_status(
    db: Session,
    ticket: Ticket,
    actor_id: uuid.UUID | None,
    target: str,
    *,
    reason: str | None = None,
) -> None:
    """Every status change goes through here: the state machine, a timeline event and an audit
    entry. The audit entry holds only the statuses, never the reason text."""
    old = ticket.status
    move(ticket, target)
    ticket.updated_at = utcnow()
    new: dict[str, Any] = {"status": target}
    if reason:
        new["reason"] = reason
    _event(db, ticket, actor_id, "status_changed", {"status": old}, new)
    audit.record(db, "ticket.status_changed", "ticket", ticket.id, actor_id, old=old, new=target)


# After these a ticket may have entered or left the queue that every mentor sees.
_QUEUE_CHANGES = frozenset(
    {"submitted", "claimed", "declined", "assigned", "reopened", "cancelled", "rejected"}
)


def _after_change(
    db: Session,
    current: CurrentUser,
    ticket: Ticket,
    action: notices.Action | None,
    *,
    internal: bool = False,
) -> None:
    """Called at the end of every change to a ticket, just before it is saved, so that what follows
    from a change is decided in one place: the notice in the employee's conversation (D13) and the
    notifications (slice 3.8).

    `action` says what happened, for the notifications. It is None for a change that nobody is
    told about: saving a draft, adding a file, or a review, which the resolution follows.

    `internal` is set for an internal note, which must leave no trace that the employee can see.
    It posts nothing in the conversation, not even a notice that an older ticket never got, and
    sends no notification. Only the mentor's own open pages are told to read the ticket again.

    Everyone else who can see the ticket has their open pages updated (slice 7.2).
    """
    mentor_id = ticket.assigned_to_user_id
    if internal:
        live.tell(db, "tickets", [mentor_id])
        return
    # The person who made the change may have the ticket open in another window.
    live.tell(
        db,
        "tickets",
        [ticket.created_by_user_id, mentor_id, current.id],
        mentors=action in _QUEUE_CHANGES,
    )
    resolved_by = current.id if action == "resolved" else None
    chat.post_updates(db, ticket, resolved_by=resolved_by)
    if action is not None:
        notices.send(
            db, ticket, current.user, action, queue_mentors=_mentors_to_alert(db, ticket, action)
        )


def _mentors_to_alert(db: Session, ticket: Ticket, action: notices.Action) -> list[uuid.UUID]:
    """When an urgent ticket enters the queue: every mentor who can take it, by the same rule as
    routing. A reply on a ticket that already waits there alerts nobody again."""
    entered_queue = action in ("submitted", "declined", "reopened") and ticket.status == "open"
    if not entered_queue or ticket.priority != "urgent":
        return []
    return [mentor.id for mentor in candidates(db, ticket) if mentor.can_take]


def create(db: Session, current: CurrentUser, form: TicketIn) -> Ticket:
    """Does not use the AI service, so people can get help while the AI is unavailable."""
    number = db.scalar(select(ticket_number_seq.next_value()))
    ticket = Ticket(
        ticket_number=f"EB-{number:06d}",
        created_by_user_id=current.id,
        status="draft",
        created_at=utcnow(),
    )
    _fill(db, current, ticket, form)
    db.add(ticket)
    db.flush()
    _event(
        db, ticket, current.id, "created", None, {"status": "draft", "priority": ticket.priority}
    )
    audit.record(db, "ticket.created", "ticket", ticket.id, current.id, priority=ticket.priority)
    if form.submit:
        _submit(db, current, ticket)
    _after_change(db, current, ticket, "submitted" if form.submit else None)
    db.commit()
    return ticket


def update_draft(db: Session, current: CurrentUser, ticket_id: uuid.UUID, form: TicketIn) -> Ticket:
    """Saves the whole form again. With `submit`, the draft is also sent."""
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "edit")
    _fill(db, current, ticket, form)
    ticket.updated_at = utcnow()
    if form.submit:
        _submit(db, current, ticket)
    _after_change(db, current, ticket, "submitted" if form.submit else None)
    db.commit()
    return ticket


def submit(db: Session, current: CurrentUser, ticket_id: uuid.UUID) -> Ticket:
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "submit")
    _submit(db, current, ticket)
    _after_change(db, current, ticket, "submitted")
    db.commit()
    return ticket


def _submit(db: Session, current: CurrentUser, ticket: Ticket) -> None:
    _change_status(db, ticket, current.id, "submitted")
    _route(db, ticket)


def _workloads(db: Session) -> dict[uuid.UUID, int]:
    active = ("assigned", "in_progress", "waiting_for_employee")
    rows = db.execute(
        select(Ticket.assigned_to_user_id, func.count())
        .where(Ticket.status.in_(active), Ticket.assigned_to_user_id.is_not(None))
        .group_by(Ticket.assigned_to_user_id)
    )
    return {mentor: count for mentor, count in rows}


def candidates(db: Session, ticket: Ticket) -> list[routing.Candidate]:
    """Every mentor who could work on this ticket. Never the employee who asked."""
    workloads = _workloads(db)
    limit = int(app_settings.get(db, app_settings.MENTOR_TICKET_LIMIT))
    by_hours = bool(app_settings.get(db, app_settings.RESPECT_WORKING_HOURS))
    now = utcnow()
    return [
        routing.Candidate(
            id=user.id,
            name=user.name,
            team_id=user.team_id,
            expertise=tuple(profile.expertise_tags if profile else ()),
            availability=profile.availability_status if profile else "available",
            accepting=profile.accepting_requests if profile else True,
            workload=workloads.get(user.id, 0),
            on_duty=not by_hours or routing.on_duty(schedule_of(profile), now),
            full=limit > 0 and workloads.get(user.id, 0) >= limit,
        )
        for user, profile in list_mentors(db)
        if user.id != ticket.created_by_user_id
    ]


def schedule_of(profile: MentorProfile | None) -> dict[str, Any] | None:
    """The mentor's regular working hours, if they gave them (slice 7.4)."""
    hours = profile.working_hours_json if profile else None
    return hours.get("schedule") if isinstance(hours, dict) else None


def _rules(db: Session) -> tuple[routing.Rule, ...]:
    """The organisation's active routing rules, in order (slice 6.4)."""
    rows = db.scalars(
        select(RoutingRule)
        .where(RoutingRule.active)
        .options(selectinload(RoutingRule.category))
        .order_by(RoutingRule.position, RoutingRule.created_at)
    )
    return tuple(
        routing.Rule(
            category=rule.category.name if rule.category else None,
            tag=rule.tag,
            mentor_id=rule.mentor_user_id,
        )
        for rule in rows
    )


def _route(db: Session, ticket: Ticket) -> None:
    """The system chooses the mentor by fixed rules (routing.py), or leaves the ticket in the
    queue."""
    route = routing.choose(routing_request(db, ticket), candidates(db, ticket))
    ticket.routing_reason = route.reason
    if route.mentor_id is None:
        _change_status(db, ticket, None, "open")
    else:
        _assign(db, ticket, None, route.mentor_id, reason=route.reason)


def routing_request(db: Session, ticket: Ticket) -> routing.Request:
    """What the rules know about the ticket."""
    # Read by ID: an edited draft may still hold the category it had before.
    category = db.get(Category, ticket.category_id) if ticket.category_id else None
    team = db.get(Team, ticket.preferred_team_id) if ticket.preferred_team_id else None
    return routing.Request(
        category=category.name if category else None,
        tags=tuple(tag.name for tag in ticket.tags),
        preferred_mentor_id=ticket.preferred_mentor_id,
        preferred_team_id=ticket.preferred_team_id,
        preferred_team=team.name if team else None,
        rules=_rules(db),
    )


def _invalid(field: str, code: str, message: str) -> AppError:
    return AppError(422, code, message, [{"field": field, "message": message}])


def _fill(db: Session, current: CurrentUser, ticket: Ticket, form: TicketIn) -> None:
    """Checks every reference in the form and copies the form into the ticket."""
    if form.category_id is not None:
        category = db.get(Category, form.category_id)
        if category is None or not category.active:
            raise _invalid(
                "category_id", "UNKNOWN_CATEGORY", "Choose one of the listed categories."
            )
    if form.preferred_team_id is not None and db.get(Team, form.preferred_team_id) is None:
        raise _invalid("preferred_team_id", "UNKNOWN_TEAM", "Choose one of the listed teams.")
    if form.preferred_mentor_id is not None and form.preferred_mentor_id not in {
        mentor.id for mentor, _ in list_mentors(db) if mentor.id != current.id
    }:
        raise _invalid(
            "preferred_mentor_id", "UNKNOWN_MENTOR", "Choose one of the listed senior mentors."
        )

    ticket.title = form.title
    ticket.description = form.description
    ticket.priority = form.priority or app_settings.get(db, app_settings.DEFAULT_PRIORITY)
    ticket.urgent_reason = form.urgent_reason
    ticket.category_id = form.category_id
    ticket.attempted_steps = form.attempted_steps
    ticket.expected_outcome = form.expected_outcome
    ticket.preferred_mentor_id = form.preferred_mentor_id
    ticket.preferred_team_id = form.preferred_team_id
    ticket.tags = tags.named(db, form.tags)

    if form.message_id is not None:
        ids = _with_question(db, own_message(db, current, form.message_id))
    else:
        ids = form.message_ids
    messages = _own_messages(db, current, ids)
    ticket.conversation_id = messages[0].conversation_id if messages else None
    answers = [message for message in messages if message.sender_type == "assistant"]
    ticket.related_message_id = (answers or messages)[-1].id if messages else None
    ticket.visibility_context_json = (
        {"messages": [_copy(message) for message in messages]} if messages else None
    )


def _with_question(db: Session, message: Message) -> list[uuid.UUID]:
    """An AI answer is shared together with the question it answers. For a notice such as "the AI
    is not available", only the question is shared."""
    own = [message.id] if message.sender_type in ("user", "assistant") else []
    question_id = message.metadata_json.get("question_id")
    question = db.get(Message, uuid.UUID(question_id)) if question_id else None
    if question is not None and question.conversation_id == message.conversation_id:
        return [question.id, *own]
    return own


def _own_messages(db: Session, current: CurrentUser, ids: list[uuid.UUID]) -> list[Message]:
    """Questions and answers from one of the user's own conversations, oldest first."""
    if not ids:
        return []
    messages = list(
        db.scalars(
            select(Message)
            .join(Conversation)
            .where(Message.id.in_(ids), Conversation.owner_user_id == current.id)
            .options(selectinload(Message.sources))
            .order_by(Message.created_at, Message.id)
        )
    )
    if len(messages) != len(set(ids)):
        raise not_found("message")
    if len({message.conversation_id for message in messages}) > 1:
        raise _invalid(
            "message_ids", "SHARE_ONE_CONVERSATION", "Choose messages from one conversation."
        )
    if any(message.sender_type not in ("user", "assistant") for message in messages):
        raise _invalid(
            "message_ids", "NOT_SHAREABLE", "Only your questions and AI answers can be shared."
        )
    return messages


def _copy(message: Message) -> dict[str, Any]:
    # The ID lets the author keep or remove the message while the ticket is a draft. It gives no
    # access to the conversation.
    if message.sender_type == "user":
        return {
            "id": str(message.id),
            "sender_type": "user",
            "content": message.content,
            "created_at": message.created_at.isoformat(),
        }
    answer = _answer_copy(message)
    return {
        "id": str(message.id),
        "sender_type": "assistant",
        "content": message.content,
        "created_at": answer["created_at"],
        "answer": answer,
    }


def list_mentors(db: Session) -> list[tuple[User, MentorProfile | None]]:
    """Active users with the mentor role, with their profile if they have one."""
    rows = db.execute(
        select(User, MentorProfile)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .outerjoin(MentorProfile, MentorProfile.user_id == User.id)
        .where(Role.name == RoleName.MENTOR, User.is_active)
        .options(joinedload(User.team))
        .order_by(User.name, User.id)
    )
    return [(user, profile) for user, profile in rows.unique()]


def own_message(db: Session, current: CurrentUser, message_id: uuid.UUID) -> Message:
    """A message from one of the user's own conversations. Anything else is "not found"."""
    message = db.scalar(
        select(Message)
        .join(Conversation)
        .where(Message.id == message_id, Conversation.owner_user_id == current.id)
        .options(selectinload(Message.sources))
    )
    if message is None:
        raise not_found("message")
    return message


def shared_pair(db: Session, message: Message) -> dict[str, Any]:
    """Copy one question with its answer. Nothing else in the conversation is shared.

    Used for tickets and for reported answers (D15).
    """
    if message.sender_type == "user":
        return {"question": message.content, "answer": None}

    question_id = message.metadata_json.get("question_id")
    question = db.get(Message, uuid.UUID(question_id)) if question_id else None
    shared_question = (
        question.content
        if question is not None and question.conversation_id == message.conversation_id
        else None
    )
    if message.sender_type != "assistant":
        return {"question": shared_question, "answer": None}
    return {"question": shared_question, "answer": _answer_copy(message)}


def _answer_copy(message: Message) -> dict[str, Any]:
    """An AI answer with its sources and facts, as tickets and reports keep it."""
    return {
        "content": message.content,
        "evidence_status": message.metadata_json.get("evidence_status"),
        "model_asked": message.metadata_json.get("model") is not None,
        "simulated": message.metadata_json.get("simulated", False),
        **AnswerFacts.stored(message.metadata_json),
        "created_at": message.created_at.isoformat(),
        "sources": [
            {
                "citation_number": source.citation_number,
                "source_id": str(source.knowledge_source_id)
                if source.knowledge_source_id
                else None,
                "article_id": str(source.knowledge_article_id)
                if source.knowledge_article_id
                else None,
                "source_title": source.source_title,
                "page_or_section": source.page_or_section,
                "excerpt": source.excerpt,
            }
            for source in message.sources
        ],
    }


def claim(db: Session, current: CurrentUser, ticket_id: uuid.UUID) -> Ticket:
    """The row is locked, so when two mentors claim at once only the first one succeeds."""
    ticket = db.scalar(
        select(Ticket)
        .where(Ticket.id == ticket_id)
        .with_for_update(of=Ticket)
        .execution_options(populate_existing=True)
    )
    # Nobody but its author may learn that a draft exists.
    if ticket is None or ticket.status in ("draft", "submitted"):
        raise not_found("ticket")
    if ticket.assigned_to_user_id == current.id:
        raise conflict("TICKET_ALREADY_CLAIMED", "You have already claimed this ticket.")
    if ticket.status != "open":
        # Without a mentor it was cancelled or rejected while it waited.
        message = (
            "Another mentor has already claimed this ticket."
            if ticket.assigned_to_user_id
            else "This ticket no longer waits for a mentor."
        )
        raise conflict("TICKET_ALREADY_CLAIMED", message)
    if ticket.created_by_user_id == current.id:
        raise conflict("OWN_TICKET", "You cannot claim a ticket that you created yourself.")

    _assign(db, ticket, current.id, current.id)
    ticket.routing_reason = f"{current.user.name} claimed it from the queue."
    # Claiming also means accepting. Both steps are recorded.
    _change_status(db, ticket, current.id, "in_progress")
    audit.record(db, "ticket.accepted", "ticket", ticket.id, current.id)
    _after_change(db, current, ticket, "claimed")
    db.commit()
    return ticket


def _assign(
    db: Session,
    ticket: Ticket,
    actor_id: uuid.UUID | None,
    mentor_id: uuid.UUID | None,
    *,
    reason: str | None = None,
) -> None:
    old = ticket.assigned_to_user_id
    if mentor_id is not None:
        _change_status(db, ticket, actor_id, "assigned")
    ticket.assigned_to_user_id = mentor_id
    _event(
        db,
        ticket,
        actor_id,
        "assigned",
        {"mentor_id": str(old) if old else None},
        {"mentor_id": str(mentor_id) if mentor_id else None}
        | ({"reason": reason} if reason else {}),
    )
    audit.record(
        db, "ticket.assigned", "ticket", ticket.id, actor_id, mentor_id=str(mentor_id or "")
    )


def _add_message(db: Session, ticket: Ticket, sender_id: uuid.UUID, body: str) -> TicketMessage:
    message = TicketMessage(
        ticket_id=ticket.id, sender_user_id=sender_id, body=body, created_at=utcnow()
    )
    db.add(message)
    ticket.updated_at = utcnow()
    if sender_id != ticket.created_by_user_id and ticket.first_response_at is None:
        ticket.first_response_at = message.created_at
    return message


def reply(db: Session, current: CurrentUser, ticket_id: uuid.UUID, body: str) -> TicketMessage:
    ticket = get_visible(db, current, ticket_id, lock=True)
    if "reply" not in allowed_actions(current, ticket):
        if ticket.status == "open" and not _is_creator(current, ticket):
            raise conflict("CLAIM_FIRST", "Claim this ticket before replying.")
        if ticket.status in ("resolved", "closed"):
            raise conflict(
                "TICKET_FINISHED", f"This ticket is {LABELS[ticket.status]}. Reopen it to reply."
            )
        raise conflict(
            "TICKET_FINISHED", f"This ticket is {LABELS[ticket.status]}, so replies are closed."
        )
    message = _add_message(db, ticket, current.id, body)
    # The answer the mentor asked for: the ticket goes back to the mentor.
    if ticket.status == "waiting_for_employee" and _is_creator(current, ticket):
        _change_status(db, ticket, current.id, "in_progress")
    _after_change(db, current, ticket, "replied")
    db.commit()
    return message


def request_information(
    db: Session, current: CurrentUser, ticket_id: uuid.UUID, question: str
) -> Ticket:
    """The mentor's question is posted as a reply, and the ticket waits for the employee."""
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "request_information")
    _add_message(db, ticket, current.id, question)
    _change_status(db, ticket, current.id, "waiting_for_employee")
    _after_change(db, current, ticket, "information_requested")
    db.commit()
    return ticket


def add_note(db: Session, current: CurrentUser, ticket_id: uuid.UUID, body: str) -> TicketMessage:
    """A private note between mentors (spec section 7.7, decision D-A). Text only.

    It must leave no trace that the employee can see: no timeline event, no change to the ticket's
    `updated_at` or first response time, and nothing in the employee's conversation. The audit
    entry holds only IDs.
    """
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "note")
    note = TicketMessage(
        ticket_id=ticket.id,
        sender_user_id=current.id,
        body=body,
        visibility="internal",
        created_at=utcnow(),
    )
    db.add(note)
    db.flush()
    audit.record(db, "ticket.note_added", "ticket", ticket.id, current.id, note=str(note.id))
    _after_change(db, current, ticket, None, internal=True)
    db.commit()
    return note


MAX_CORRECTION_CHARS = 8000
MAX_EXPLANATION_CHARS = 4000


def checked_review(form: ReviewIn) -> tuple[str | None, str]:
    """The rules of the form, checked again so that no caller can save a review it would refuse."""
    corrected = (form.corrected_answer or "").strip() or None
    explanation = (form.explanation or "").strip()
    if form.verdict == "correct":
        corrected = None  # Nothing to correct, so the label stays "Human-reviewed".
    elif form.verdict in NEEDS_CORRECTION and not corrected:
        raise _invalid(
            "corrected_answer",
            "CORRECTION_REQUIRED",
            "Write the corrected answer: the AI answer was not fully correct.",
        )
    if form.verdict != "correct" and not explanation:
        raise _invalid(
            "explanation", "EXPLANATION_REQUIRED", "Say what was missing or wrong in the AI answer."
        )
    if corrected and len(corrected) > MAX_CORRECTION_CHARS:
        raise _invalid(
            "corrected_answer",
            "TOO_LONG",
            f"Keep the corrected answer under {MAX_CORRECTION_CHARS} characters.",
        )
    if len(explanation) > MAX_EXPLANATION_CHARS:
        raise _invalid(
            "explanation",
            "TOO_LONG",
            f"Keep the explanation under {MAX_EXPLANATION_CHARS} characters.",
        )
    return corrected, explanation


def review_answer(
    db: Session, current: CurrentUser, message_id: uuid.UUID, form: AnswerReviewIn
) -> AIAnswerReview:
    """The assigned mentor's verdict on one AI answer that the employee shared (spec section 7.8).

    Each review is a new record: the latest counts, and the history stays. The AI answer itself is
    never changed. The timeline and the audit log get the verdict, never the text.
    """
    corrected, explanation = checked_review(form)
    ticket = get_visible(db, current, form.ticket_id, lock=True)
    if not _is_assigned(current, ticket):
        raise permission_denied()
    # Only an answer from the ticket's own snapshot: mentors never reach the conversation (D14).
    if message_id not in reviews.shared_answer_ids(ticket):
        raise not_found("answer")
    _require(current, ticket, "review_answer")
    answer = db.get(Message, message_id)
    if (
        answer is None
        or answer.sender_type != "assistant"
        or answer.conversation_id != ticket.conversation_id
    ):
        raise not_found("answer")

    review = AIAnswerReview(
        message_id=answer.id,
        ticket_id=ticket.id,
        reviewer_user_id=current.id,
        verdict=form.verdict,
        corrected_answer=corrected,
        explanation=explanation,
        suitable_for_reuse=form.suitable_for_reuse,
        created_at=utcnow(),
    )
    db.add(review)
    db.flush()
    _event(db, ticket, current.id, "answer_reviewed", None, {"verdict": form.verdict})
    audit.record(
        db,
        "answer.reviewed",
        "ai_answer_review",
        review.id,
        current.id,
        ticket=str(ticket.id),
        message=str(answer.id),
        verdict=form.verdict,
    )
    # The employee sees the review on the ticket, so it counts as activity. The status stays.
    ticket.updated_at = utcnow()
    _after_change(db, current, ticket, None)
    db.commit()
    db.refresh(review, ["reviewer"])
    return review


def resume(db: Session, current: CurrentUser, ticket_id: uuid.UUID) -> Ticket:
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "resume")
    _change_status(db, ticket, current.id, "in_progress")
    _after_change(db, current, ticket, "resumed")
    db.commit()
    return ticket


def resolve(db: Session, current: CurrentUser, ticket_id: uuid.UUID, summary: str) -> Ticket:
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "resolve")
    _change_status(db, ticket, current.id, "resolved")
    ticket.resolution_summary = summary
    ticket.resolved_at = utcnow()
    # A resolution without any reply is the first response too.
    ticket.first_response_at = ticket.first_response_at or ticket.resolved_at
    audit.record(db, "ticket.resolved", "ticket", ticket.id, current.id)
    # The employee also finds the resolution in the conversation the question came from (D13).
    _after_change(db, current, ticket, "resolved")
    db.commit()
    return ticket


def close(db: Session, current: CurrentUser, ticket_id: uuid.UUID) -> Ticket:
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "close")
    _change_status(db, ticket, current.id, "closed")
    ticket.closed_at = utcnow()
    _after_change(db, current, ticket, "closed")
    db.commit()
    return ticket


def reopen(db: Session, current: CurrentUser, ticket_id: uuid.UUID, reason: str) -> Ticket:
    """Back to the same mentor, who knows the ticket, or to the queue when that person's account is
    off or they are no longer a mentor. Otherwise nobody could work on it."""
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "reopen")
    _change_status(db, ticket, current.id, "reopened", reason=reason)
    ticket.resolved_at = None
    ticket.closed_at = None
    mentor = notices.assigned_mentor(db, ticket)
    if mentor is not None and mentor.is_active:
        _change_status(db, ticket, None, "in_progress")
    else:
        _change_status(db, ticket, None, "open")
        if ticket.assigned_to_user_id is not None:
            _assign(db, ticket, None, None)
    _after_change(db, current, ticket, "reopened")
    db.commit()
    return ticket


def accept(db: Session, current: CurrentUser, ticket_id: uuid.UUID) -> Ticket:
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "accept")
    _change_status(db, ticket, current.id, "in_progress")
    audit.record(db, "ticket.accepted", "ticket", ticket.id, current.id)
    _after_change(db, current, ticket, "accepted")
    db.commit()
    return ticket


def decline(db: Session, current: CurrentUser, ticket_id: uuid.UUID, reason: str) -> Ticket:
    """Back to the queue, where any other mentor can claim it. It is not routed again."""
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "decline")
    _change_status(db, ticket, current.id, "open", reason=reason)
    _assign(db, ticket, current.id, None)
    ticket.routing_reason = f"{current.user.name} declined it, so it waits in the queue."
    audit.record(db, "ticket.declined", "ticket", ticket.id, current.id)
    _after_change(db, current, ticket, "declined")
    db.commit()
    return ticket


def assign(
    db: Session,
    current: CurrentUser,
    ticket_id: uuid.UUID,
    mentor_id: uuid.UUID,
    reason: str | None,
) -> Ticket:
    """Gives a ticket from the queue to a mentor, or passes your own ticket on. The new mentor
    accepts or declines it, as with routing."""
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "assign")
    mentors = {user.id: user for user, _ in list_mentors(db)}
    target = mentors.get(mentor_id)
    if target is None or mentor_id in (ticket.created_by_user_id, current.id):
        message = "Choose another senior mentor from the list."
        raise _invalid("mentor_id", "UNKNOWN_MENTOR", message)
    reassign(db, current, ticket, target, reason)
    db.commit()
    return ticket


def reassign(
    db: Session, current: CurrentUser, ticket: Ticket, mentor: User, reason: str | None = None
) -> None:
    """The caller has checked the right to do this, and saves. An earlier mentor who did not make
    the change themselves is told, without the title: they cannot open the ticket any more."""
    before = ticket.assigned_to_user_id
    _assign(db, ticket, current.id, mentor.id, reason=reason)
    ticket.routing_reason = f"{current.user.name} assigned it to {mentor.name}."
    _after_change(db, current, ticket, "assigned")
    if before is not None:
        notices.tell_earlier_mentor(db, ticket, current.user, before, mentor)
        live.tell(db, "tickets", [before])


def cancel(db: Session, current: CurrentUser, ticket_id: uuid.UUID, reason: str | None) -> Ticket:
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "cancel")
    _change_status(db, ticket, current.id, "cancelled", reason=reason)
    _after_change(db, current, ticket, "cancelled")
    db.commit()
    return ticket


def reject(db: Session, current: CurrentUser, ticket_id: uuid.UUID, reason: str) -> Ticket:
    ticket = get_visible(db, current, ticket_id, lock=True)
    _require(current, ticket, "reject")
    _change_status(db, ticket, current.id, "rejected", reason=reason)
    _after_change(db, current, ticket, "rejected")
    db.commit()
    return ticket


# --- Attachments (slice 3.3) -------------------------------------------------------------------

MAX_ATTACHMENTS = 10


def list_attachments(db: Session, ticket: Ticket) -> list[TicketAttachment]:
    """Every file on the ticket and its public replies, oldest first. The caller has already
    checked that the user may see the ticket."""
    public = select(TicketMessage.id).where(TicketMessage.visibility == "public")
    return list(
        db.scalars(
            select(TicketAttachment)
            .where(
                TicketAttachment.ticket_id == ticket.id,
                TicketAttachment.message_id.is_(None) | TicketAttachment.message_id.in_(public),
            )
            .options(joinedload(TicketAttachment.uploaded_by))
            .order_by(TicketAttachment.created_at, TicketAttachment.id)
        )
    )


def attach(
    db: Session,
    current: CurrentUser,
    ticket_id: uuid.UUID,
    file: CheckedFile,
    message_id: uuid.UUID | None = None,
) -> TicketAttachment:
    """Adds a checked file to the ticket, or to one of the user's own replies on it."""
    ticket = get_visible(db, current, ticket_id, lock=True)
    if "attach" not in allowed_actions(current, ticket):
        if not _is_participant(current, ticket):
            raise permission_denied()
        label = LABELS.get(ticket.status, ticket.status)
        raise conflict("TICKET_FINISHED", f"This ticket is {label}, so files cannot be added.")
    if message_id is not None:
        message = db.get(TicketMessage, message_id)
        own = message and message.ticket_id == ticket.id and message.sender_user_id == current.id
        if not own or message.visibility != "public":
            raise not_found("reply")
    count = db.scalar(
        select(func.count())
        .select_from(TicketAttachment)
        .where(TicketAttachment.ticket_id == ticket.id)
    )
    if (count or 0) >= MAX_ATTACHMENTS:
        raise conflict(
            "TOO_MANY_ATTACHMENTS", f"A ticket can have at most {MAX_ATTACHMENTS} files."
        )

    storage = registry.storage()
    key = storage.save("tickets", file.extension, file.data)
    attachment = TicketAttachment(
        ticket_id=ticket.id,
        message_id=message_id,
        uploaded_by_user_id=current.id,
        storage_key=key,
        original_filename=file.name,
        mime_type=file.mime_type,
        file_size=len(file.data),
        checksum=file.checksum,
        created_at=utcnow(),
    )
    try:
        db.add(attachment)
        db.flush()
        _event(db, ticket, current.id, "attachment_added", None, {"file_name": file.name})
        audit.record(
            db,
            "ticket.attachment_added",
            "ticket",
            ticket.id,
            current.id,
            attachment=str(attachment.id),
        )
        ticket.updated_at = utcnow()
        _after_change(db, current, ticket, None)
        db.commit()
    except Exception:
        storage.delete(key)
        raise
    db.refresh(attachment, ["uploaded_by"])
    return attachment


def open_attachment(
    db: Session, current: CurrentUser, ticket_id: uuid.UUID, attachment_id: uuid.UUID
) -> tuple[TicketAttachment, bytes]:
    """Checked on every download: only people who may see the ticket get its files. Anyone else
    gets 'not found', so the file's existence is not revealed either."""
    ticket = get_visible(db, current, ticket_id)
    attachment = next(
        (item for item in list_attachments(db, ticket) if item.id == attachment_id), None
    )
    if attachment is None:
        raise not_found("file")
    try:
        data = registry.storage().read(attachment.storage_key)
    except OSError as exc:
        raise not_found("file") from exc
    audit.record(
        db,
        "ticket.attachment_opened",
        "ticket",
        ticket.id,
        current.id,
        attachment=str(attachment.id),
    )
    db.commit()
    return attachment, data
