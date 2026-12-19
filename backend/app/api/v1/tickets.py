import uuid
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy import select

from app.api.deps import Db, Paging, SignedIn, require
from app.api.v1.knowledge import checked_upload
from app.core.permissions import Permission
from app.models import Category, Team, Ticket, User
from app.schemas import (
    CategoryOut,
    MentorOut,
    PageOf,
    TeamOut,
    TicketAssignIn,
    TicketAttachmentOut,
    TicketCancelIn,
    TicketCounts,
    TicketEventOut,
    TicketFormOptions,
    TicketIn,
    TicketMessageOut,
    TicketOut,
    TicketQuestionIn,
    TicketReasonIn,
    TicketReplyIn,
    TicketResolveIn,
    TicketSummary,
)
from app.services import articles
from app.services import settings as app_settings
from app.services.auth import CurrentUser
from app.services.tickets import reviews
from app.services.tickets import service as tickets

router = APIRouter(prefix="/tickets", tags=["tickets"])
Creator = Annotated[CurrentUser, Depends(require(Permission.CREATE_TICKET))]
Mentor = Annotated[CurrentUser, Depends(require(Permission.WORK_TICKETS))]


def _out(db: Db, current: CurrentUser, ticket: Ticket) -> TicketOut:
    """With the reviews of its shared AI answers (slice 3.7), for everyone who may see it, and the
    article written from it (slice 4.1), for those who may open that."""
    found = articles.of_ticket(db, current, ticket)
    actions = tickets.allowed_actions(current, ticket, has_article=found.exists)
    return TicketOut.of(
        ticket,
        actions,
        current.id,
        reviews.on_ticket(db, ticket),
        article=found.article,
        article_owner=found.ask,
    )


Statuses = Literal[
    "draft",
    "submitted",
    "open",
    "assigned",
    "in_progress",
    "waiting_for_employee",
    "resolved",
    "closed",
    "reopened",
    "cancelled",
    "rejected",
]
Priorities = Literal["low", "normal", "high", "urgent"]


@router.get("")
def list_tickets(
    db: Db,
    current: SignedIn,
    page: Paging,
    view: tickets.View = "mine",
    status: Annotated[list[Statuses], Query(max_length=11)] = [],  # noqa: B006 - FastAPI copies it
    priority: Annotated[list[Priorities], Query(max_length=4)] = [],  # noqa: B006
    category_id: uuid.UUID | None = None,
    min_age_days: Annotated[int | None, Query(ge=1, le=365)] = None,
    search: Annotated[str, Query(max_length=200)] = "",
    sort: tickets.Sort | None = None,
) -> PageOf[TicketSummary]:
    """One list, with filters and sorting. Every filter works only inside what you may see."""
    filters = tickets.Filters(tuple(status), tuple(priority), category_id, min_age_days, search)
    items, total = tickets.list_tickets(
        db, current, view, page.limit, page.offset, filters=filters, sort=sort
    )
    return PageOf(items=[TicketSummary.model_validate(item) for item in items], total=total)


@router.get("/summary")
def ticket_counts(db: Db, current: SignedIn, view: tickets.View = "mine") -> TicketCounts:
    """Counts by status and priority for one list. Hidden tickets are never counted."""
    return TicketCounts.of(*tickets.counts(db, current, view))


@router.post("", status_code=201)
def create_ticket(body: TicketIn, db: Db, current: Creator) -> TicketOut:
    """Sends the ticket, or with `"submit": false` saves a draft that only you can see."""
    return _out(db, current, tickets.create(db, current, body))


def mentor_out(user: User, profile) -> MentorOut:
    return MentorOut(
        id=user.id,
        name=user.name,
        job_title=user.job_title,
        team=user.team.name if user.team else None,
        expertise_tags=profile.expertise_tags if profile else [],
        availability_status=profile.availability_status if profile else "available",
        accepting_requests=profile.accepting_requests if profile else True,
    )


@router.get("/form-options")
def form_options(db: Db, current: Creator) -> TicketFormOptions:
    """Choices for the escalation form. You cannot choose yourself as the mentor."""
    categories = db.scalars(select(Category).where(Category.active).order_by(Category.name))
    teams = db.scalars(select(Team).order_by(Team.name))
    return TicketFormOptions(
        categories=[CategoryOut.model_validate(category) for category in categories],
        teams=[TeamOut.of(team) for team in teams],
        mentors=[
            mentor_out(user, profile)
            for user, profile in tickets.list_mentors(db)
            if user.id != current.id
        ],
        default_priority=app_settings.get(db, app_settings.DEFAULT_PRIORITY),
    )


@router.get("/{ticket_id}")
def get_ticket(ticket_id: uuid.UUID, db: Db, current: SignedIn) -> TicketOut:
    return _out(db, current, tickets.get_visible(db, current, ticket_id))


@router.post("/{ticket_id}/claim")
def claim_ticket(ticket_id: uuid.UUID, db: Db, current: Mentor) -> TicketOut:
    return _out(db, current, tickets.claim(db, current, ticket_id))


@router.get("/{ticket_id}/messages")
def list_messages(
    ticket_id: uuid.UUID, db: Db, current: SignedIn, page: Paging
) -> PageOf[TicketMessageOut]:
    """Replies, and for mentors on the ticket also internal notes, in the order they were written.
    Everyone else never receives a note, nor counts one in `total`."""
    ticket = tickets.get_visible(db, current, ticket_id)
    items, total = tickets.list_messages(db, current, ticket, page.limit, page.offset)
    return PageOf(items=[TicketMessageOut.of(item) for item in items], total=total)


@router.post("/{ticket_id}/messages", status_code=201)
def reply(ticket_id: uuid.UUID, body: TicketReplyIn, db: Db, current: SignedIn) -> TicketMessageOut:
    return TicketMessageOut.of(tickets.reply(db, current, ticket_id, body.body))


@router.post("/{ticket_id}/internal-notes", status_code=201)
def add_internal_note(
    ticket_id: uuid.UUID, body: TicketReplyIn, db: Db, current: Mentor
) -> TicketMessageOut:
    """A private note for mentors who may see the ticket, never for the employee who asked."""
    return TicketMessageOut.of(tickets.add_note(db, current, ticket_id, body.body))


@router.post("/{ticket_id}/resolve")
def resolve_ticket(
    ticket_id: uuid.UUID, body: TicketResolveIn, db: Db, current: Mentor
) -> TicketOut:
    return _out(db, current, tickets.resolve(db, current, ticket_id, body.summary))


@router.get("/{ticket_id}/attachments")
def list_attachments(ticket_id: uuid.UUID, db: Db, current: SignedIn) -> list[TicketAttachmentOut]:
    """Files on the ticket and its replies, for everyone who may see the ticket."""
    ticket = tickets.get_visible(db, current, ticket_id)
    return [
        TicketAttachmentOut.model_validate(item) for item in tickets.list_attachments(db, ticket)
    ]


@router.post("/{ticket_id}/attachments", status_code=201)
def add_attachment(
    ticket_id: uuid.UUID,
    db: Db,
    current: SignedIn,
    file: Annotated[UploadFile, File()],
    message_id: Annotated[uuid.UUID | None, Form()] = None,
) -> TicketAttachmentOut:
    """The same checks as documents. With `message_id`, the file belongs to that reply of yours."""
    checked = checked_upload(current, file)
    saved = tickets.attach(db, current, ticket_id, checked, message_id)
    return TicketAttachmentOut.model_validate(saved)


@router.get("/{ticket_id}/attachments/{attachment_id}")
def download_attachment(
    ticket_id: uuid.UUID, attachment_id: uuid.UUID, db: Db, current: SignedIn
) -> Response:
    """Always a download, never shown in the page, and never kept in a shared cache."""
    attachment, data = tickets.open_attachment(db, current, ticket_id, attachment_id)
    name = quote(attachment.original_filename)
    return Response(
        data,
        media_type=attachment.mime_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{name}",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/{ticket_id}/events")
def list_events(ticket_id: uuid.UUID, db: Db, current: SignedIn) -> list[TicketEventOut]:
    """The activity timeline, for everyone who may see the ticket."""
    ticket = tickets.get_visible(db, current, ticket_id)
    events = tickets.list_events(db, ticket)
    ids = {
        uuid.UUID(mentor)
        for event in events
        if (mentor := (event.new_value_json or {}).get("mentor_id"))
    }
    people = {str(u.id): u for u in db.scalars(select(User).where(User.id.in_(ids)))} if ids else {}
    return [TicketEventOut.of(event, people) for event in events]


@router.post("/{ticket_id}/request-information")
def request_information(
    ticket_id: uuid.UUID, body: TicketQuestionIn, db: Db, current: Mentor
) -> TicketOut:
    return _out(db, current, tickets.request_information(db, current, ticket_id, body.question))


@router.post("/{ticket_id}/resume")
def resume_ticket(ticket_id: uuid.UUID, db: Db, current: Mentor) -> TicketOut:
    return _out(db, current, tickets.resume(db, current, ticket_id))


@router.post("/{ticket_id}/close")
def close_ticket(ticket_id: uuid.UUID, db: Db, current: SignedIn) -> TicketOut:
    return _out(db, current, tickets.close(db, current, ticket_id))


@router.post("/{ticket_id}/reopen")
def reopen_ticket(
    ticket_id: uuid.UUID, body: TicketReasonIn, db: Db, current: SignedIn
) -> TicketOut:
    return _out(db, current, tickets.reopen(db, current, ticket_id, body.reason))


@router.post("/{ticket_id}/cancel")
def cancel_ticket(
    ticket_id: uuid.UUID, body: TicketCancelIn, db: Db, current: SignedIn
) -> TicketOut:
    return _out(db, current, tickets.cancel(db, current, ticket_id, body.reason))


@router.post("/{ticket_id}/reject")
def reject_ticket(ticket_id: uuid.UUID, body: TicketReasonIn, db: Db, current: Mentor) -> TicketOut:
    return _out(db, current, tickets.reject(db, current, ticket_id, body.reason))


@router.post("/{ticket_id}/accept")
def accept_ticket(ticket_id: uuid.UUID, db: Db, current: Mentor) -> TicketOut:
    """The mentor the ticket was routed or assigned to takes it on."""
    return _out(db, current, tickets.accept(db, current, ticket_id))


@router.post("/{ticket_id}/decline")
def decline_ticket(
    ticket_id: uuid.UUID, body: TicketReasonIn, db: Db, current: Mentor
) -> TicketOut:
    """Back to the queue, with a reason that the employee sees."""
    return _out(db, current, tickets.decline(db, current, ticket_id, body.reason))


@router.post("/{ticket_id}/assign")
def assign_ticket(ticket_id: uuid.UUID, body: TicketAssignIn, db: Db, current: Mentor) -> TicketOut:
    """Gives a ticket from the queue to a mentor, or passes your own ticket on."""
    return _out(db, current, tickets.assign(db, current, ticket_id, body.mentor_id, body.reason))


@router.patch("/{ticket_id}")
def update_draft(ticket_id: uuid.UUID, body: TicketIn, db: Db, current: Creator) -> TicketOut:
    """Only drafts can be changed, and only by their author."""
    return _out(db, current, tickets.update_draft(db, current, ticket_id, body))


@router.post("/{ticket_id}/submit")
def submit_draft(ticket_id: uuid.UUID, db: Db, current: Creator) -> TicketOut:
    return _out(db, current, tickets.submit(db, current, ticket_id))
