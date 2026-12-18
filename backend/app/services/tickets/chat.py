"""What the employee's own AI conversation shows about their ticket (decision D13, slice 3.6).

The conversation that a ticket came from gets a short system notice when the ticket's status
changes, and the mentor's resolution as a message from a person. The conversation stays private:
mentors never read it, and these messages only ever go to its owner.

None of these messages has a question ID, so the AI never takes them for one of its answers, and
`history.py` leaves them out of the context that is sent to the model.
"""

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Conversation, Message, Ticket, TicketEvent, User, utcnow

UPDATE = "ticket_update"
RESOLUTION = "ticket_resolution"
KINDS = frozenset({UPDATE, RESOLUTION})


def is_ticket_message(message: Message) -> bool:
    """A notice or resolution from a ticket. Never AI output, and never AI context."""
    return message.sender_type == "mentor" or (message.metadata_json or {}).get("kind") in KINDS


def _notice_text(ticket: Ticket, mentor: str | None) -> str:
    """Written for the employee who asked, in their own conversation."""
    number = ticket.ticket_number
    texts = {
        "submitted": f"Ticket {number} was sent to the senior employees.",
        "open": f"Ticket {number} waits in the queue for a senior employee.",
        "assigned": f"Ticket {number} was sent to {mentor or 'a senior employee'}.",
        "in_progress": f"{mentor or 'A senior employee'} is working on ticket {number}.",
        "waiting_for_employee": (
            f"Ticket {number} needs more information from you. Answer on the ticket page."
        ),
        "resolved": f"Ticket {number} was resolved.",
        "closed": f"Ticket {number} was closed.",
        "reopened": f"Ticket {number} was reopened.",
        "cancelled": f"Ticket {number} was cancelled.",
        "rejected": f"Ticket {number} was rejected. The reason is on the ticket page.",
    }
    return texts.get(ticket.status, f"Ticket {number} changed.")


def _latest_status(db: Session, conversation_id: uuid.UUID, ticket_id: uuid.UUID) -> str | None:
    """The status in the latest notice about this ticket in this conversation."""
    return db.scalar(
        select(Message.metadata_json["status"].astext)
        .where(
            Message.conversation_id == conversation_id,
            Message.sender_type == "system",
            Message.metadata_json["kind"].astext == UPDATE,
            Message.metadata_json["ticket_id"].astext == str(ticket_id),
        )
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(1)
    )


def _was_sent(db: Session, ticket: Ticket) -> bool:
    """Only a draft can be cancelled without ever being sent."""
    return (
        db.scalar(
            select(TicketEvent.id)
            .where(
                TicketEvent.ticket_id == ticket.id,
                TicketEvent.event_type == "status_changed",
                TicketEvent.new_value_json["status"].astext == "submitted",
            )
            .limit(1)
        )
        is not None
    )


def post_updates(db: Session, ticket: Ticket, *, resolved_by: uuid.UUID | None = None) -> None:
    """Called once at the end of every change to a ticket, before it is saved.

    Posts at most one notice per request, with the ticket's final status, and only when that
    differs from the latest notice: a claim that also accepts gives one line, not two. Drafts
    post nothing. With `resolved_by`, the mentor's summary follows as a message from that person.
    """
    if ticket.conversation_id is None or ticket.status == "draft":
        return
    conversation = db.get(Conversation, ticket.conversation_id)
    # The ticket only links its creator's own conversation. Checked again, as it is private.
    if conversation is None or conversation.owner_user_id != ticket.created_by_user_id:
        return

    now = utcnow()
    posted = False
    last = _latest_status(db, conversation.id, ticket.id)
    if ticket.status != last and (
        last is not None or ticket.status != "cancelled" or _was_sent(db, ticket)
    ):
        # Read by ID: the relationship may still hold the mentor from before this change.
        mentor = db.get(User, ticket.assigned_to_user_id) if ticket.assigned_to_user_id else None
        db.add(
            Message(
                conversation_id=conversation.id,
                sender_type="system",
                content=_notice_text(ticket, mentor.name if mentor else None),
                content_format="text",
                metadata_json={
                    "kind": UPDATE,
                    "ticket_id": str(ticket.id),
                    "ticket_number": ticket.ticket_number,
                    "status": ticket.status,
                },
                created_at=now,
            )
        )
        posted = True
    if resolved_by is not None and ticket.resolution_summary:
        db.add(
            Message(
                conversation_id=conversation.id,
                sender_user_id=resolved_by,
                sender_type="mentor",
                content=ticket.resolution_summary,
                content_format="markdown",
                metadata_json={
                    "kind": RESOLUTION,
                    "ticket_id": str(ticket.id),
                    "ticket_number": ticket.ticket_number,
                },
                # Just after the notice, so the chat always shows them in this order.
                created_at=now + timedelta(microseconds=1),
            )
        )
        posted = True
    if posted:
        conversation.updated_at = now
