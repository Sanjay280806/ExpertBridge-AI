"""Mentoring sessions: asking for a time, agreeing on one, and seeing what comes (slice 7.1, §7.10).

    requested -- the mentor chooses one of the times --> confirmed
    requested -- the mentor proposes another time -----> proposed
    proposed --- the junior accepts it ----------------> confirmed
    requested or proposed -- the mentor declines ------> declined
    anything open -- either person cancels ------------> cancelled

Only the two people of a session ever see it. Notifications name the topic and the time, never the
notes, a reason or where the meeting is.
"""

import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core import live
from app.core.errors import AppError, conflict, not_found, permission_denied
from app.models import MentoringSession, Ticket, User, utcnow
from app.schemas import MentoringSessionOut, Person, SessionSlot
from app.services import audit, mentoring, notifications
from app.services.auth import CurrentUser
from app.services.onboarding import mentor_of

OPEN = ("requested", "proposed", "confirmed")
MAX_SLOTS = 3
MIN_LENGTH, MAX_LENGTH = timedelta(minutes=10), timedelta(hours=4)
MAX_AHEAD = timedelta(days=180)
# So that one person cannot fill a mentor's list.
MAX_UNANSWERED = 5

Slot = tuple[datetime, datetime]
When = Literal["upcoming", "past"]


def _invalid(field: str, message: str) -> AppError:
    return AppError(422, "VALIDATION_ERROR", message, [{"field": field, "message": message}])


def _check_slot(slot: Slot, field: str) -> None:
    start, end = slot
    now = utcnow()
    if start <= now:
        raise _invalid(field, "Choose a time in the future.")
    if start > now + MAX_AHEAD:
        raise _invalid(field, "Choose a time in the next 180 days.")
    if not MIN_LENGTH <= end - start <= MAX_LENGTH:
        raise _invalid(field, "A session lasts from 10 minutes to 4 hours.")


# --- Reading -----------------------------------------------------------------------------------


def _with_people(query):
    return query.options(joinedload(MentoringSession.junior), joinedload(MentoringSession.mentor))


def _own(current: CurrentUser) -> ColumnElement[bool]:
    return or_(
        MentoringSession.junior_user_id == current.id,
        MentoringSession.mentor_user_id == current.id,
    )


def list_own(
    db: Session, current: CurrentUser, when: When, limit: int, offset: int
) -> tuple[list[MentoringSession], int]:
    """Upcoming: still open and not over yet, the next one first. Past: the rest, newest first."""
    upcoming = and_(MentoringSession.status.in_(OPEN), MentoringSession.proposed_end_at > utcnow())
    rule = _own(current) & (upcoming if when == "upcoming" else ~upcoming)
    total = db.scalar(select(func.count()).select_from(MentoringSession).where(rule)) or 0
    start = MentoringSession.proposed_start_at
    rows = db.scalars(
        _with_people(select(MentoringSession))
        .where(rule)
        .order_by(start if when == "upcoming" else start.desc(), MentoringSession.id)
        .limit(limit)
        .offset(offset)
    )
    return list(rows), total


def get(
    db: Session, current: CurrentUser, session_id: uuid.UUID, *, lock: bool = False
) -> MentoringSession:
    """Anyone but the two people gets "not found", so the session's existence is not revealed."""
    query = select(MentoringSession).where(MentoringSession.id == session_id, _own(current))
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    else:
        query = _with_people(query)
    session = db.scalar(query)
    if session is None:
        raise not_found("session")
    return session


# --- Asking ------------------------------------------------------------------------------------


def request(
    db: Session,
    current: CurrentUser,
    *,
    mentor_id: uuid.UUID,
    topic: str,
    notes: str,
    slots: list[Slot],
    time_zone: str,
    ticket_id: uuid.UUID | None,
) -> MentoringSession:
    mentor, profile = mentoring.get_mentor(db, mentor_id)
    if mentor.id == current.id:
        raise AppError(422, "SELF_REQUEST", "You cannot ask yourself for a session.")
    # Your own mentor can always be asked; others only while they take requests.
    own_mentor = mentor_of(db, current.id)
    is_own = own_mentor is not None and own_mentor[0].id == mentor.id
    if not is_own and profile is not None and not profile.accepting_requests:
        raise conflict("MENTOR_NOT_ACCEPTING", f"{mentor.name} is not taking requests right now.")
    for slot in slots:
        _check_slot(slot, "slots")
    if len(set(slots)) != len(slots):
        raise _invalid("slots", "Each time must be different.")
    if ticket_id is not None:
        _check_ticket(db, current, ticket_id, mentor.id)
    # Locked, so that two requests sent at once are both counted.
    db.execute(select(User.id).where(User.id == current.id).with_for_update())
    unanswered = db.scalar(
        select(func.count()).where(
            MentoringSession.junior_user_id == current.id,
            MentoringSession.status == "requested",
            MentoringSession.proposed_end_at > utcnow(),
        )
    )
    if (unanswered or 0) >= MAX_UNANSWERED:
        raise conflict(
            "TOO_MANY_REQUESTS",
            f"You already have {MAX_UNANSWERED} requests without an answer. Cancel one first.",
        )
    slots = sorted(slots)
    session = MentoringSession(
        junior_user_id=current.id,
        mentor_user_id=mentor.id,
        ticket_id=ticket_id,
        topic=topic,
        notes=notes,
        slots_json=[
            {"start_at": start.isoformat(), "end_at": end.isoformat()} for start, end in slots
        ],
        # The latest one, so that the request stays open until every preferred time is over.
        proposed_start_at=slots[-1][0],
        proposed_end_at=slots[-1][1],
        status="requested",
        time_zone=time_zone,
    )
    db.add(session)
    db.flush()
    _tell(
        db,
        current,
        session,
        mentor.id,
        "session_requested",
        f"{current.user.name} asks for a mentoring session",
        f"About “{topic}”. Choose one of the times, propose another or decline.",
    )
    audit.record(db, "session.requested", "mentoring_session", session.id, current.id)
    db.commit()
    return get(db, current, session.id)


def _check_ticket(
    db: Session, current: CurrentUser, ticket_id: uuid.UUID, mentor_id: uuid.UUID
) -> None:
    """Only your own ticket, and only with the mentor who works on it: nobody else may open it."""
    ticket = db.scalar(
        select(Ticket).where(Ticket.id == ticket_id, Ticket.created_by_user_id == current.id)
    )
    if ticket is None:
        raise not_found("ticket")
    if ticket.assigned_to_user_id != mentor_id:
        raise _invalid("ticket_id", "Choose a ticket that this mentor works on.")


# --- Answering ---------------------------------------------------------------------------------


def allowed_actions(current: CurrentUser, session: MentoringSession) -> list[str]:
    """What this person may do now. The page shows exactly these buttons."""
    if session.status not in OPEN or session.proposed_end_at <= utcnow():
        return []
    if session.mentor_user_id == current.id:
        return {
            "requested": ["accept", "propose", "decline"],
            "proposed": ["propose", "decline"],
            "confirmed": ["set_location", "propose", "cancel"],
        }[session.status]
    return {
        "requested": ["cancel"],
        "proposed": ["confirm", "cancel"],
        "confirmed": ["cancel"],
    }[session.status]


_MENTOR_ONLY = ("accept", "propose", "decline", "set_location")


def change(
    db: Session,
    current: CurrentUser,
    session_id: uuid.UUID,
    action: str,
    *,
    slot: Slot | None = None,
    note: str | None = None,
    location: str | None = None,
) -> MentoringSession:
    session = get(db, current, session_id, lock=True)
    is_mentor = session.mentor_user_id == current.id
    if (action in _MENTOR_ONLY and not is_mentor) or (action == "confirm" and is_mentor):
        raise permission_denied()
    if action not in allowed_actions(current, session):
        raise conflict(
            "SESSION_CHANGED",
            "That is not possible any more: the session was answered, cancelled or is over.",
        )
    steps: dict[str, Callable[[], None]] = {
        "accept": lambda: _accept(db, current, session, slot, location),
        "propose": lambda: _propose(db, current, session, slot, note, location),
        "confirm": lambda: _confirm(db, current, session),
        "decline": lambda: _decline(db, current, session, note),
        "cancel": lambda: _cancel(db, current, session, note),
        "set_location": lambda: _set_location(session, location),
    }
    steps[action]()
    session.updated_at = utcnow()
    audit.record(db, f"session.{action}", "mentoring_session", session.id, current.id)
    live.tell(db, "sessions", [session.junior_user_id, session.mentor_user_id])
    db.commit()
    return get(db, current, session.id)


def _check_free(db: Session, session: MentoringSession, slot: Slot) -> None:
    """Nobody can be in two sessions at once. Both people are locked, in a fixed order, so that two
    sessions confirmed at the same moment cannot overlap."""
    people = sorted((session.junior_user_id, session.mentor_user_id))
    db.execute(select(User.id).where(User.id.in_(people)).order_by(User.id).with_for_update())
    start, end = slot
    taken = db.scalar(
        select(MentoringSession)
        .where(
            MentoringSession.id != session.id,
            MentoringSession.status == "confirmed",
            MentoringSession.proposed_start_at < end,
            MentoringSession.proposed_end_at > start,
            or_(
                MentoringSession.junior_user_id.in_(people),
                MentoringSession.mentor_user_id.in_(people),
            ),
        )
        .limit(1)
    )
    if taken is not None:
        raise conflict(
            "TIME_TAKEN", "One of you has another session at that time. Choose a different time."
        )


def slots_of(session: MentoringSession) -> list[Slot]:
    return [
        (datetime.fromisoformat(item["start_at"]), datetime.fromisoformat(item["end_at"]))
        for item in session.slots_json
    ]


def _accept(
    db: Session,
    current: CurrentUser,
    session: MentoringSession,
    slot: Slot | None,
    location: str | None,
) -> None:
    if slot is None or slot not in slots_of(session):
        raise _invalid("slot", "Choose one of the preferred times.")
    _check_slot(slot, "slot")
    _check_free(db, session, slot)
    session.proposed_start_at, session.proposed_end_at = slot
    session.status = "confirmed"
    session.meeting_location_or_link = location
    session.response_note = None
    _tell(
        db,
        current,
        session,
        session.junior_user_id,
        "session_confirmed",
        f"{current.user.name} confirmed your session",
        f"“{session.topic}”, {_time_for(db, session, session.junior_user_id)}.",
    )


def _propose(
    db: Session,
    current: CurrentUser,
    session: MentoringSession,
    slot: Slot | None,
    note: str | None,
    location: str | None,
) -> None:
    if slot is None:
        raise _invalid("slot", "Choose the time you propose.")
    _check_slot(slot, "slot")
    _check_free(db, session, slot)
    session.proposed_start_at, session.proposed_end_at = slot
    session.status = "proposed"
    session.response_note = note
    if location is not None:
        session.meeting_location_or_link = location
    _tell(
        db,
        current,
        session,
        session.junior_user_id,
        "session_proposed",
        f"{current.user.name} proposes another time",
        f"“{session.topic}”, {_time_for(db, session, session.junior_user_id)}. "
        "Accept it or cancel the session.",
    )


def _confirm(db: Session, current: CurrentUser, session: MentoringSession) -> None:
    slot = (session.proposed_start_at, session.proposed_end_at)
    _check_slot(slot, "slot")
    _check_free(db, session, slot)
    session.status = "confirmed"
    _tell(
        db,
        current,
        session,
        session.mentor_user_id,
        "session_confirmed",
        f"{current.user.name} accepted the time you proposed",
        f"“{session.topic}”, {_time_for(db, session, session.mentor_user_id)}.",
    )


def _decline(
    db: Session, current: CurrentUser, session: MentoringSession, note: str | None
) -> None:
    if not note:
        raise _invalid("note", "Write why, so that they know what to do next.")
    session.status = "declined"
    session.response_note = note
    _tell(
        db,
        current,
        session,
        session.junior_user_id,
        "session_declined",
        f"{current.user.name} declined your session",
        f"“{session.topic}”. The reason is on the Sessions page.",
    )


def _cancel(db: Session, current: CurrentUser, session: MentoringSession, note: str | None) -> None:
    others_time = _time_for(db, session, _other(current, session))
    was_confirmed = session.status == "confirmed"
    session.status = "cancelled"
    session.response_note = note
    session.cancelled_by_user_id = current.id
    _tell(
        db,
        current,
        session,
        _other(current, session),
        "session_cancelled",
        f"{current.user.name} cancelled a mentoring session",
        f"“{session.topic}”" + (f", {others_time}." if was_confirmed else "."),
    )


def _set_location(session: MentoringSession, location: str | None) -> None:
    session.meeting_location_or_link = location


def _other(current: CurrentUser, session: MentoringSession) -> uuid.UUID:
    if session.junior_user_id == current.id:
        return session.mentor_user_id
    return session.junior_user_id


def _time_for(db: Session, session: MentoringSession, person_id: uuid.UUID) -> str:
    """In the time zone of the person who reads it, with its name, so it cannot be mistaken."""
    person = db.get(User, person_id)
    zone = (person.time_zone if person else None) or session.time_zone
    start = session.proposed_start_at.astimezone(ZoneInfo(zone))
    return f"{start:%a} {start.day} {start:%b %Y, %H:%M} ({zone})"


def _tell(
    db: Session,
    current: CurrentUser,
    session: MentoringSession,
    recipient: uuid.UUID,
    type_: str,
    title: str,
    body: str,
) -> None:
    notifications.create(
        db,
        actor_id=current.id,
        recipients=[recipient],
        type_=type_,
        title=title[:200],
        body=body,
        target_type="mentoring_session",
        target_id=session.id,
    )
    live.tell(db, "sessions", [session.junior_user_id, session.mentor_user_id])


# --- Calendar file (slice 7.8) --------------------------------------------------------------------


def _escape(text: str) -> str:
    text = text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return text.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")


def _fold(line: str) -> str:
    """At most 75 bytes a line, as RFC 5545 asks, never inside a character."""
    parts, part, size = [], "", 0
    for char in line:
        width = len(char.encode())
        if size + width > (75 if not parts else 74):
            parts.append(part)
            part, size = "", 0
        part += char
        size += width
    return "\r\n ".join([*parts, part])


def calendar_file(db: Session, current: CurrentUser, session_id: uuid.UUID) -> str:
    """A confirmed session for any calendar program. It needs no account with a calendar service,
    and a later download of the same session replaces the entry."""
    session = get(db, current, session_id)
    if session.status != "confirmed":
        raise conflict("SESSION_NOT_CONFIRMED", "Only a confirmed session has a calendar file.")
    other = session.mentor if session.junior_user_id == current.id else session.junior

    def utc(moment: datetime) -> str:
        return moment.astimezone(ZoneInfo("UTC")).strftime("%Y%m%dT%H%M%SZ")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//ExpertBridge AI//Mentoring sessions//EN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{session.id}@expertbridge",
        f"SEQUENCE:{int(session.updated_at.timestamp())}",
        f"DTSTAMP:{utc(session.updated_at)}",
        f"DTSTART:{utc(session.proposed_start_at)}",
        f"DTEND:{utc(session.proposed_end_at)}",
        f"SUMMARY:{_escape(f'Mentoring with {other.name}: {session.topic}')}",
        *([f"DESCRIPTION:{_escape(session.notes)}"] if session.notes else []),
        *(
            [f"LOCATION:{_escape(session.meeting_location_or_link)}"]
            if session.meeting_location_or_link
            else []
        ),
        "STATUS:CONFIRMED",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "".join(f"{_fold(line)}\r\n" for line in lines)


# --- Presenting --------------------------------------------------------------------------------


def present(
    db: Session, current: CurrentUser, items: list[MentoringSession]
) -> list[MentoringSessionOut]:
    ids = {item.ticket_id for item in items if item.ticket_id}
    numbers: dict[uuid.UUID, str] = (
        dict(db.execute(select(Ticket.id, Ticket.ticket_number).where(Ticket.id.in_(ids))).all())
        if ids
        else {}
    )
    now = utcnow()
    return [
        MentoringSessionOut(
            id=item.id,
            junior=Person.model_validate(item.junior),
            mentor=Person.model_validate(item.mentor),
            topic=item.topic,
            notes=item.notes,
            status=item.status,
            slots=[SessionSlot(start_at=start, end_at=end) for start, end in slots_of(item)],
            # While it is only requested, no time is agreed or proposed yet.
            start_at=None if item.status == "requested" else item.proposed_start_at,
            end_at=None if item.status == "requested" else item.proposed_end_at,
            time_zone=item.time_zone,
            location=item.meeting_location_or_link,
            response_note=item.response_note,
            cancelled_by_me=item.cancelled_by_user_id == current.id,
            ticket_id=item.ticket_id,
            ticket_number=numbers.get(item.ticket_id) if item.ticket_id else None,
            is_over=item.proposed_end_at <= now,
            allowed_actions=allowed_actions(current, item),
            created_at=item.created_at,
        )
        for item in items
    ]
