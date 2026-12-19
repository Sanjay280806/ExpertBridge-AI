"""Who is told about a change to a ticket, and in which words (slice 3.8, spec section 7.12).

`service._after_change` calls `send` once for every change, in the same transaction, so a change and
its notifications are always saved together or not at all.

A notification names the ticket, its title and who did what. It never holds the text of a reply, an
internal note, a reason or a resolution, because it stays readable after access to the ticket ends.
Only people who can open the ticket at that moment are told.
"""

import uuid
from collections.abc import Iterable
from typing import Literal

from sqlalchemy.orm import Session

from app.core.permissions import Permission, permissions_for
from app.models import Ticket, User
from app.services import notifications

# What happened. An internal note is not in this list on purpose: it must leave no trace.
Action = Literal[
    "submitted",
    "replied",
    "information_requested",
    "resolved",
    "reopened",
    "claimed",
    "accepted",
    "declined",
    "assigned",
    "resumed",
    "closed",
    "cancelled",
    "rejected",
]

# Actions without a type of their own: the end of the title, and the verb for who did it.
_STATUS_CHANGES: dict[str, tuple[str, str]] = {
    "claimed": ("is in progress", "claimed"),
    "accepted": ("is in progress", "accepted"),
    "declined": ("is back in the queue", "declined"),
    "resumed": ("is in progress again", "continues with"),
    "closed": ("was closed", "closed"),
    "cancelled": ("was cancelled", "cancelled"),
    "rejected": ("was rejected", "rejected"),
}


def assigned_mentor(db: Session, ticket: Ticket) -> User | None:
    """The mentor of this ticket, or None when there is none who can open it: someone who is no
    longer a mentor cannot, so they are not told about it and it is not given back to them.

    Read by ID: the relationship may still hold the mentor from before this change.
    """
    mentor = db.get(User, ticket.assigned_to_user_id) if ticket.assigned_to_user_id else None
    if mentor is None:
        return None
    allowed = permissions_for([role.name for role in mentor.roles])
    return mentor if Permission.WORK_TICKETS in allowed else None


def send(
    db: Session,
    ticket: Ticket,
    actor: User,
    action: Action,
    *,
    queue_mentors: Iterable[uuid.UUID] = (),
) -> None:
    """At most one notification for each person: every branch tells each person one thing, with the
    most specific type. `notifications.create` leaves out the person who made the change.

    `queue_mentors` are the mentors who can take an urgent ticket that just entered the queue.
    """
    number, about = ticket.ticket_number, f"“{ticket.title}”"
    creator_id = ticket.created_by_user_id
    mentor = assigned_mentor(db, ticket)

    def tell(people: Iterable[uuid.UUID | None], type_: str, title: str, body: str) -> None:
        notifications.create(
            db,
            actor_id=actor.id,
            recipients=[person for person in people if person is not None],
            type_=type_,
            title=title,
            body=body,
            target_type="ticket",
            target_id=ticket.id,
        )

    mentor_id = mentor.id if mentor else None
    both = (creator_id, mentor_id)

    if action in ("submitted", "assigned"):
        # A sent ticket that no mentor matched has no mentor yet, so this tells nobody.
        start = "Urgent ticket" if ticket.priority == "urgent" else "Ticket"
        verb = "sent" if action == "submitted" else "gave you"
        tell(
            [mentor_id],
            "ticket_assigned",
            f"{start} {number} was assigned to you",
            f"{actor.name} {verb} {about}. Accept or decline it.",
        )
        if action == "assigned" and mentor is not None:
            tell(
                [creator_id],
                "ticket_status_changed",
                f"Ticket {number} has a new mentor",
                f"{actor.name} assigned {about} to {mentor.name}.",
            )
    elif action == "replied":
        tell(
            both,
            "ticket_reply",
            f"New reply on ticket {number}",
            f"{actor.name} replied on {about}.",
        )
    elif action == "information_requested":
        tell(
            [creator_id],
            "ticket_information_requested",
            f"Ticket {number} needs more information",
            f"{actor.name} asked you a question about {about}.",
        )
    elif action == "resolved":
        tell(
            [creator_id],
            "ticket_resolved",
            f"Ticket {number} was resolved",
            f"{actor.name} resolved {about}.",
        )
    elif action == "reopened":
        # Back in the queue there is no mentor, so then only `queue_mentors` hear of it.
        tell(
            both,
            "ticket_reopened",
            f"Ticket {number} was reopened",
            f"{actor.name} reopened {about}.",
        )
    else:
        title, verb = _STATUS_CHANGES[action]
        tell(
            both,
            "ticket_status_changed",
            f"Ticket {number} {title}",
            f"{actor.name} {verb} {about}.",
        )

    tell(
        queue_mentors,
        "ticket_urgent",
        f"Urgent ticket {number} waits in the queue",
        f"{about} needs a mentor. You can claim it.",
    )


def tell_earlier_mentor(
    db: Session, ticket: Ticket, actor: User, earlier_id: uuid.UUID, mentor: User
) -> None:
    """When someone else moved the ticket (slice 7.4). Only the number: the ticket is closed to them
    now. `notifications.create` leaves them out when they passed it on themselves."""
    notifications.create(
        db,
        actor_id=actor.id,
        recipients=[earlier_id],
        type_="ticket_status_changed",
        title=f"Ticket {ticket.ticket_number} has another mentor now",
        body=f"{actor.name} gave it to {mentor.name}. You have nothing more to do.",
        target_type="ticket",
        target_id=ticket.id,
    )
