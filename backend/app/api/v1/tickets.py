import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import Db, Paging, SignedIn, require
from app.core.permissions import Permission
from app.models import Ticket
from app.schemas import (
    PageOf,
    TicketIn,
    TicketMessageOut,
    TicketOut,
    TicketReplyIn,
    TicketResolveIn,
    TicketSummary,
)
from app.services.auth import CurrentUser
from app.services.tickets import service as tickets

router = APIRouter(prefix="/tickets", tags=["tickets"])
Creator = Annotated[CurrentUser, Depends(require(Permission.CREATE_TICKET))]
Mentor = Annotated[CurrentUser, Depends(require(Permission.WORK_TICKETS))]


def _out(current: CurrentUser, ticket: Ticket) -> TicketOut:
    return TicketOut.of(ticket, tickets.allowed_actions(current, ticket))


@router.get("")
def list_tickets(
    db: Db, current: SignedIn, page: Paging, view: tickets.View = "mine"
) -> PageOf[TicketSummary]:
    items, total = tickets.list_tickets(db, current, view, page.limit, page.offset)
    return PageOf(items=[TicketSummary.model_validate(item) for item in items], total=total)


@router.post("", status_code=201)
def create_ticket(body: TicketIn, db: Db, current: Creator) -> TicketOut:
    ticket = tickets.create(
        db,
        current,
        title=body.title,
        description=body.description,
        priority=body.priority,
        message_id=body.message_id,
    )
    return _out(current, ticket)


@router.get("/{ticket_id}")
def get_ticket(ticket_id: uuid.UUID, db: Db, current: SignedIn) -> TicketOut:
    return _out(current, tickets.get_visible(db, current, ticket_id))


@router.post("/{ticket_id}/claim")
def claim_ticket(ticket_id: uuid.UUID, db: Db, current: Mentor) -> TicketOut:
    return _out(current, tickets.claim(db, current, ticket_id))


@router.get("/{ticket_id}/messages")
def list_messages(
    ticket_id: uuid.UUID, db: Db, current: SignedIn, page: Paging
) -> PageOf[TicketMessageOut]:
    ticket = tickets.get_visible(db, current, ticket_id)
    items, total = tickets.list_messages(db, ticket, page.limit, page.offset)
    return PageOf(items=[TicketMessageOut.of(item) for item in items], total=total)


@router.post("/{ticket_id}/messages", status_code=201)
def reply(ticket_id: uuid.UUID, body: TicketReplyIn, db: Db, current: SignedIn) -> TicketMessageOut:
    return TicketMessageOut.of(tickets.reply(db, current, ticket_id, body.body))


@router.post("/{ticket_id}/resolve")
def resolve_ticket(
    ticket_id: uuid.UUID, body: TicketResolveIn, db: Db, current: Mentor
) -> TicketOut:
    return _out(current, tickets.resolve(db, current, ticket_id, body.summary))
