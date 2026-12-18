"""The only place that decides which ticket status may follow which.

The table is the full lifecycle from spec section 7.6. Who may make each change is checked in the
ticket service. Nothing else in the application changes a ticket's status.
"""

from app.core.errors import conflict
from app.models import Ticket

# Drafts arrived in slice 3.2, and routing, decline and reassignment in slice 3.4. All changes are
# listed here, so every slice uses the same rules.
TRANSITIONS: dict[str, set[str]] = {
    "draft": {"submitted", "cancelled"},
    "submitted": {"open", "assigned", "cancelled", "rejected"},
    "open": {"assigned", "cancelled", "rejected"},
    "assigned": {"in_progress", "open", "assigned", "cancelled", "rejected"},
    "in_progress": {"waiting_for_employee", "resolved", "assigned", "cancelled"},
    "waiting_for_employee": {"in_progress", "resolved", "cancelled"},
    "resolved": {"closed", "reopened"},
    "closed": {"reopened"},
    "reopened": {"in_progress", "open"},
    "cancelled": set(),
    "rejected": set(),
}

# Finished tickets: nothing more is expected from anyone.
FINISHED = frozenset({"resolved", "closed", "cancelled", "rejected"})

LABELS = {
    "draft": "a draft",
    "submitted": "submitted",
    "open": "open",
    "assigned": "assigned",
    "in_progress": "in progress",
    "waiting_for_employee": "waiting for the employee",
    "resolved": "resolved",
    "closed": "closed",
    "reopened": "reopened",
    "cancelled": "cancelled",
    "rejected": "rejected",
}


def can_move(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, set())


def move(ticket: Ticket, target: str) -> None:
    if not can_move(ticket.status, target):
        label = LABELS.get(ticket.status, ticket.status)
        raise conflict("INVALID_TICKET_STATUS", f"This ticket is {label}, so that is not possible.")
    ticket.status = target
