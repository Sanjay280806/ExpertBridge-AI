"""The only place that decides which ticket status may follow which.

Slice 3.1 extends this table. Nothing else in the application changes a ticket's status.
"""

from app.core.errors import conflict
from app.models import Ticket

TRANSITIONS: dict[str, set[str]] = {
    "open": {"assigned"},
    "assigned": {"in_progress"},
    "in_progress": {"resolved"},
    "resolved": set(),
}

_LABELS = {"in_progress": "in progress"}


def can_move(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, set())


def move(ticket: Ticket, target: str) -> None:
    if not can_move(ticket.status, target):
        label = _LABELS.get(ticket.status, ticket.status)
        raise conflict("INVALID_TICKET_STATUS", f"This ticket is {label}, so that is not possible.")
    ticket.status = target
