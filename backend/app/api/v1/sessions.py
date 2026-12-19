"""Mentoring sessions (slice 7.1). Only the two people of a session ever see it."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response

from app.api.deps import Db, Paging, SignedIn, require
from app.core.permissions import Permission
from app.schemas import MentoringSessionIn, MentoringSessionOut, PageOf, SessionActionIn
from app.services import sessions
from app.services.auth import CurrentUser

router = APIRouter(prefix="/mentoring-sessions", tags=["mentoring sessions"])

Requester = Annotated[CurrentUser, Depends(require(Permission.REQUEST_MENTOR))]


@router.get("")
def list_sessions(
    db: Db, current: SignedIn, page: Paging, when: Literal["upcoming", "past"] = "upcoming"
) -> PageOf[MentoringSessionOut]:
    """Your own, as a junior or a mentor. Upcoming: the next one first. Past: newest first."""
    items, total = sessions.list_own(db, current, when, page.limit, page.offset)
    return PageOf(items=sessions.present(db, current, items), total=total)


@router.post("", status_code=201)
def request_session(body: MentoringSessionIn, db: Db, current: Requester) -> MentoringSessionOut:
    """One to three preferred times. The ticket, if any, must be your own with this mentor."""
    session = sessions.request(
        db,
        current,
        mentor_id=body.mentor_id,
        topic=body.topic,
        notes=body.notes,
        slots=[slot.as_utc() for slot in body.slots],
        time_zone=body.time_zone,
        ticket_id=body.ticket_id,
    )
    return sessions.present(db, current, [session])[0]


@router.get("/{session_id}")
def get_session(session_id: uuid.UUID, db: Db, current: SignedIn) -> MentoringSessionOut:
    return sessions.present(db, current, [sessions.get(db, current, session_id)])[0]


@router.patch("/{session_id}")
def change_session(
    session_id: uuid.UUID, body: SessionActionIn, db: Db, current: SignedIn
) -> MentoringSessionOut:
    """`allowed_actions` of the session says what you may do now. `409 TIME_TAKEN` when one of you
    has another confirmed session at that time."""
    session = sessions.change(
        db,
        current,
        session_id,
        body.action,
        slot=body.slot.as_utc() if body.slot else None,
        note=body.note or None,
        location=body.location or None,
    )
    return sessions.present(db, current, [session])[0]


@router.get("/{session_id}/calendar.ics", response_class=Response)
def calendar_file(session_id: uuid.UUID, db: Db, current: SignedIn) -> Response:
    """A confirmed session as a file for any calendar program (slice 7.8)."""
    return Response(
        sessions.calendar_file(db, current, session_id),
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": "attachment; filename*=UTF-8''mentoring-session.ics",
            "Cache-Control": "no-store",
        },
    )
