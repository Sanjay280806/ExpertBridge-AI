"""Escalation: an employee asks for help, and a mentor answers and resolves it."""

import uuid
from typing import Any, Literal

from sqlalchemy import ColumnElement, case, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.errors import conflict, not_found, permission_denied
from app.core.permissions import Permission
from app.models import Conversation, Message, Ticket, TicketMessage, ticket_number_seq, utcnow
from app.schemas import AnswerFacts
from app.services import audit
from app.services.auth import CurrentUser
from app.services.tickets.state_machine import move

View = Literal["mine", "assigned", "unassigned"]

_PRIORITY_ORDER = case({"urgent": 0, "high": 1, "normal": 2, "low": 3}, value=Ticket.priority)


# --- Who may see and do what -------------------------------------------------------------------


def visible_to(current: CurrentUser) -> ColumnElement[bool]:
    """Own tickets, and for mentors the open queue and the tickets assigned to them."""
    rules = [Ticket.created_by_user_id == current.id]
    if current.can(Permission.WORK_TICKETS):
        rules.append(Ticket.assigned_to_user_id == current.id)
        rules.append((Ticket.status == "open") & Ticket.assigned_to_user_id.is_(None))
    return or_(*rules)


def allowed_actions(current: CurrentUser, ticket: Ticket) -> list[str]:
    is_creator = ticket.created_by_user_id == current.id
    is_mentor = current.can(Permission.WORK_TICKETS)
    is_assigned = is_mentor and ticket.assigned_to_user_id == current.id
    actions = []
    if is_mentor and not is_creator and ticket.status == "open":
        actions.append("claim")
    if (is_creator and ticket.status in ("open", "in_progress")) or (
        is_assigned and ticket.status == "in_progress"
    ):
        actions.append("reply")
    if is_assigned and ticket.status == "in_progress":
        actions.append("resolve")
    return actions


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


# --- Reading -----------------------------------------------------------------------------------


def list_tickets(
    db: Session,
    current: CurrentUser,
    view: View,
    limit: int,
    offset: int,
    *,
    unfinished: bool = False,
) -> tuple[list[Ticket], int]:
    if view == "mine":
        rule = Ticket.created_by_user_id == current.id
        order = [Ticket.updated_at.desc(), Ticket.id]
    elif not current.can(Permission.WORK_TICKETS):
        raise permission_denied()
    elif view == "assigned":
        rule = Ticket.assigned_to_user_id == current.id
        done_last = case((Ticket.status == "resolved", 1), else_=0)
        order = [done_last, _PRIORITY_ORDER, Ticket.created_at, Ticket.id]
    else:
        rule = (Ticket.status == "open") & Ticket.assigned_to_user_id.is_(None)
        order = [_PRIORITY_ORDER, Ticket.created_at, Ticket.id]
    if unfinished:
        rule &= Ticket.status != "resolved"

    total = db.scalar(select(func.count()).select_from(Ticket).where(rule)) or 0
    items = db.scalars(
        select(Ticket)
        .where(rule)
        .options(joinedload(Ticket.created_by), joinedload(Ticket.assigned_to))
        .order_by(*order)
        .limit(limit)
        .offset(offset)
    )
    return list(items), total


def list_messages(
    db: Session, ticket: Ticket, limit: int, offset: int
) -> tuple[list[TicketMessage], int]:
    """Newest page first in paging, oldest first inside the page."""
    # Internal notes arrive in slice 3.6. The filter is here now so that they can never leak.
    rule = (TicketMessage.ticket_id == ticket.id) & (TicketMessage.visibility == "public")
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


# --- Changing ----------------------------------------------------------------------------------


def create(
    db: Session,
    current: CurrentUser,
    *,
    title: str,
    description: str,
    priority: str,
    message_id: uuid.UUID | None,
) -> Ticket:
    """Does not use the AI service, so people can get help while the AI is unavailable."""
    message = own_message(db, current, message_id) if message_id else None
    number = db.scalar(select(ticket_number_seq.next_value()))
    ticket = Ticket(
        ticket_number=f"EB-{number:06d}",
        created_by_user_id=current.id,
        conversation_id=message.conversation_id if message else None,
        related_message_id=message.id if message else None,
        title=title,
        description=description,
        priority=priority,
        status="open",
        visibility_context_json=shared_pair(db, message) if message else None,
    )
    db.add(ticket)
    db.flush()
    audit.record(db, "ticket.created", "ticket", ticket.id, current.id, priority=priority)
    db.commit()
    return ticket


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
    return {
        "question": shared_question,
        "answer": {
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
                    "source_title": source.source_title,
                    "page_or_section": source.page_or_section,
                    "excerpt": source.excerpt,
                }
                for source in message.sources
            ],
        },
    }


def claim(db: Session, current: CurrentUser, ticket_id: uuid.UUID) -> Ticket:
    """The row is locked, so when two mentors claim at once only the first one succeeds."""
    ticket = db.scalar(
        select(Ticket)
        .where(Ticket.id == ticket_id)
        .with_for_update(of=Ticket)
        .execution_options(populate_existing=True)
    )
    if ticket is None:
        raise not_found("ticket")
    if ticket.assigned_to_user_id == current.id:
        raise conflict("TICKET_ALREADY_CLAIMED", "You have already claimed this ticket.")
    if ticket.status != "open":
        raise conflict("TICKET_ALREADY_CLAIMED", "Another mentor has already claimed this ticket.")
    if ticket.created_by_user_id == current.id:
        raise conflict("OWN_TICKET", "You cannot claim a ticket that you created yourself.")

    move(ticket, "assigned")
    ticket.assigned_to_user_id = current.id
    audit.record(db, "ticket.assigned", "ticket", ticket.id, current.id, mentor_id=str(current.id))
    # Claiming also means accepting. Both steps are recorded.
    move(ticket, "in_progress")
    audit.record(db, "ticket.accepted", "ticket", ticket.id, current.id)
    db.commit()
    return ticket


def reply(db: Session, current: CurrentUser, ticket_id: uuid.UUID, body: str) -> TicketMessage:
    ticket = get_visible(db, current, ticket_id, lock=True)
    if "reply" not in allowed_actions(current, ticket):
        if ticket.status == "open":
            raise conflict("CLAIM_FIRST", "Claim this ticket before replying.")
        raise conflict("TICKET_FINISHED", "This ticket is resolved, so replies are closed.")
    message = TicketMessage(
        ticket_id=ticket.id, sender_user_id=current.id, body=body, created_at=utcnow()
    )
    db.add(message)
    ticket.updated_at = utcnow()
    db.commit()
    return message


def resolve(db: Session, current: CurrentUser, ticket_id: uuid.UUID, summary: str) -> Ticket:
    ticket = get_visible(db, current, ticket_id, lock=True)
    if ticket.assigned_to_user_id != current.id:
        raise permission_denied()
    move(ticket, "resolved")
    ticket.resolution_summary = summary
    ticket.resolved_at = utcnow()
    audit.record(db, "ticket.resolved", "ticket", ticket.id, current.id)
    db.commit()
    return ticket
