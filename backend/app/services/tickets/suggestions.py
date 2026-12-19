"""Tickets that may be better off with another mentor (slice 7.4).

The same fixed rules as routing choose the mentor. Nothing moves by itself: a mentor or an
administrator decides. A ticket is suggested when

- it waited in the queue longer than the organisation's limit and a mentor fits it,
- its mentor did not accept it within that time, or is away, or
- it is not accepted yet and its mentor has as many tickets as the organisation allows.

Administrators may move these tickets but not read them (D17), so a suggestion holds the number,
the category, the priority and the people, never the title.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import conflict, not_found, permission_denied
from app.core.permissions import Permission
from app.models import Ticket, TicketEvent, User, utcnow
from app.services import settings
from app.services.auth import CurrentUser
from app.services.tickets import routing, service

# The statuses in which a mentor can still be changed (state_machine.py).
_MOVABLE = ("open", "assigned", "in_progress")
_PRIORITY = {"urgent": 0, "high": 1, "normal": 2, "low": 3}
_MAX_TICKETS = 200


@dataclass(frozen=True)
class Suggestion:
    ticket: Ticket
    waiting_hours: int
    mentor: User
    reason: str


def _may_see(current: CurrentUser, ticket: Ticket) -> bool:
    if ticket.created_by_user_id == current.id:
        return False
    return current.can(Permission.MANAGE_ESCALATION) or service.may_assign(current, ticket)


def _require_allowed(current: CurrentUser) -> None:
    if not (current.can(Permission.MANAGE_ESCALATION) or current.can(Permission.WORK_TICKETS)):
        raise permission_denied()


def listing(db: Session, current: CurrentUser) -> list[Suggestion]:
    """The most urgent first, then the longest wait. A mentor gets those they could assign."""
    _require_allowed(current)
    after_hours = int(settings.get(db, settings.SUGGEST_AFTER_HOURS))
    if after_hours == 0:
        return []
    query = (
        select(Ticket)
        .where(Ticket.status.in_(_MOVABLE), Ticket.created_by_user_id != current.id)
        .options(joinedload(Ticket.assigned_to), joinedload(Ticket.category))
        .order_by(Ticket.updated_at, Ticket.id)
        .limit(_MAX_TICKETS)
    )
    if not current.can(Permission.MANAGE_ESCALATION):
        query = query.where(service.visible_to(current))
    tickets = [ticket for ticket in db.scalars(query) if _may_see(current, ticket)]
    since = _in_status_since(db, tickets)
    found = [_suggest(db, ticket, since[ticket.id], after_hours) for ticket in tickets]
    return sorted(
        (item for item in found if item),
        key=lambda item: (_PRIORITY[item.ticket.priority], -item.waiting_hours),
    )


def _in_status_since(db: Session, tickets: list[Ticket]) -> dict[uuid.UUID, datetime]:
    """When each ticket got its present status or mentor. A reply does not start the wait again."""
    changes = dict(
        db.execute(
            select(TicketEvent.ticket_id, func.max(TicketEvent.created_at))
            .where(
                TicketEvent.ticket_id.in_([ticket.id for ticket in tickets]),
                TicketEvent.event_type.in_(("status_changed", "assigned")),
            )
            .group_by(TicketEvent.ticket_id)
        ).all()
    )
    return {ticket.id: changes.get(ticket.id, ticket.created_at) for ticket in tickets}


def _suggest(db: Session, ticket: Ticket, since: datetime, after_hours: int) -> Suggestion | None:
    candidates = service.candidates(db, ticket)
    hours = int((utcnow() - since).total_seconds() // 3600)
    holder = next((c for c in candidates if c.id == ticket.assigned_to_user_id), None)
    why = _why(ticket, holder, hours, after_hours)
    if why is None:
        return None
    # The employee's own choice was followed when the ticket was sent, so it is not repeated here.
    request = replace(service.routing_request(db, ticket), preferred_mentor_id=None)
    others = [c for c in candidates if c.id != ticket.assigned_to_user_id]
    route = routing.choose(request, others)
    mentor = db.get(User, route.mentor_id) if route.mentor_id else None
    if mentor is None:
        return None
    load = next(c.workload for c in others if c.id == mentor.id)
    fits = f"{mentor.name} fits it and has {load} open {'ticket' if load == 1 else 'tickets'}."
    return Suggestion(ticket, hours, mentor, f"{why} {fits}")


def _why(
    ticket: Ticket, holder: routing.Candidate | None, hours: int, after_hours: int
) -> str | None:
    waited = hours >= after_hours
    if ticket.assigned_to_user_id is None:
        return f"It waits in the queue for {hours} hours." if waited else None
    if holder is None:
        return "Its mentor is not a mentor any more."
    if holder.availability == "away":
        return f"{holder.name} is away."
    if ticket.status == "assigned" and waited:
        return f"{holder.name} did not accept it for {hours} hours."
    if ticket.status == "assigned" and holder.full:
        return f"{holder.name} has as many tickets as allowed."
    return None


def apply(db: Session, current: CurrentUser, ticket_id: uuid.UUID, mentor_id: uuid.UUID) -> None:
    """Worked out again first: the ticket may have moved, or the mentor gone away, since the list
    was read. Only the suggested mentor is accepted, so this is no way around `assign`."""
    _require_allowed(current)
    ticket = db.scalar(
        select(Ticket)
        .where(Ticket.id == ticket_id)
        .with_for_update(of=Ticket)
        .execution_options(populate_existing=True)
    )
    if ticket is None or ticket.status == "draft" or not _may_see(current, ticket):
        raise not_found("suggestion")
    after_hours = int(settings.get(db, settings.SUGGEST_AFTER_HOURS))
    found = None
    if after_hours and ticket.status in _MOVABLE:
        since = _in_status_since(db, [ticket])[ticket.id]
        found = _suggest(db, ticket, since, after_hours)
    if found is None or found.mentor.id != mentor_id:
        raise conflict("SUGGESTION_CHANGED", "This suggestion is out of date. Read the list again.")
    service.reassign(db, current, ticket, found.mentor)
    db.commit()
    db.expire_all()
