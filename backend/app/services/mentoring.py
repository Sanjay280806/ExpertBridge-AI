"""Mentor directory, mentor profiles and requests to become someone's mentor (slice 5.8, §7.10).

The directory shows only what the organisation permits (`MentorProfileOut`): name, job title,
team, expertise, availability, working hours, a short description and whether they take
requests. Never an email address, workload or tickets.

A junior has at most one open request. Accepting it ends the junior's active mentor assignment
and starts a new one with the accepting mentor; consent to share progress with the earlier mentor
ends with it (slice 5.7).
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError, conflict, not_found
from app.models import (
    Category,
    LearningShare,
    MentorAssignment,
    MentorProfile,
    MentorRequest,
    Skill,
    Team,
    User,
    utcnow,
)
from app.schemas import MentorProfileOut, MentorRequestOut, Person
from app.services import audit, notifications
from app.services.auth import CurrentUser
from app.services.onboarding import mentor_of
from app.services.tickets import service as tickets

Mentor = tuple[User, MentorProfile | None]

# The newest decided requests a mentor sees beside the open ones.
RECENT_DECIDED = 20


# --- Directory ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Filters:
    search: str = ""
    skill_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    team_id: uuid.UUID | None = None


def _words(profile: MentorProfile | None) -> list[str]:
    return [tag.casefold() for tag in (profile.expertise_tags if profile else [])]


def directory(db: Session, filters: Filters) -> list[Mentor]:
    """Active mentors, filtered. A skill matches an expertise tag that names the skill or its
    category ("SQL" finds "Databases and SQL" and "PostgreSQL SQL tuning")."""
    mentors = tickets.list_mentors(db)
    if filters.team_id:
        mentors = [(u, p) for u, p in mentors if u.team_id == filters.team_id]
    if filters.category_id:
        category = db.get(Category, filters.category_id)
        name = category.name.casefold() if category else None
        mentors = [(u, p) for u, p in mentors if name in _words(p)]
    if filters.skill_id:
        skill = db.get(Skill, filters.skill_id)
        terms = (
            {skill.name.casefold()}
            | ({skill.category.name.casefold()} if skill.category else set())
            if skill
            else set()
        )
        mentors = [
            (u, p) for u, p in mentors if any(term in tag for tag in _words(p) for term in terms)
        ]
    if search := filters.search.strip().casefold():
        mentors = [
            (u, p)
            for u, p in mentors
            if search in u.name.casefold()
            or search in (u.job_title or "").casefold()
            or (p is not None and search in p.bio.casefold())
            or any(search in tag for tag in _words(p))
        ]
    return mentors


def get_mentor(db: Session, mentor_id: uuid.UUID) -> Mentor:
    for user, profile in tickets.list_mentors(db):
        if user.id == mentor_id:
            return user, profile
    raise not_found("mentor")


def filter_options(db: Session) -> tuple[list[Skill], list[Category], list[Team]]:
    skills = list(db.scalars(select(Skill).order_by(Skill.sort_order, Skill.name)))
    categories = list(db.scalars(select(Category).where(Category.active).order_by(Category.name)))
    teams = list(db.scalars(select(Team).options(joinedload(Team.department)).order_by(Team.name)))
    return skills, categories, teams


def working_hours(profile: MentorProfile | None) -> str | None:
    hours = profile.working_hours_json if profile else None
    return hours.get("text") if isinstance(hours, dict) else None


# --- Your own profile as a mentor --------------------------------------------------------------


def own_profile(db: Session, current: CurrentUser) -> MentorProfile:
    """Made on first use, with the defaults: available and taking requests."""
    profile = db.get(MentorProfile, current.id)
    if profile is None:
        profile = MentorProfile(
            user_id=current.id,
            bio="",
            expertise_tags=[],
            availability_status="available",
            accepting_requests=True,
        )
        db.add(profile)
        db.commit()
    return profile


def update_profile(
    db: Session,
    current: CurrentUser,
    *,
    bio: str,
    expertise_tags: list[str],
    availability_status: str,
    working_hours: str | None,
    schedule: dict | None = None,
    accepting_requests: bool,
) -> MentorProfile:
    profile = own_profile(db, current)
    tags: list[str] = []
    for tag in expertise_tags:
        if tag.casefold() not in {t.casefold() for t in tags}:
            tags.append(tag)
    profile.bio = bio
    profile.expertise_tags = tags
    profile.availability_status = availability_status
    # The text is for people to read; routing uses the regular hours in `schedule` (slice 7.4).
    hours = {"text": working_hours, "schedule": schedule}
    profile.working_hours_json = {key: value for key, value in hours.items() if value} or None
    profile.accepting_requests = accepting_requests
    audit.record(
        db,
        "mentoring.profile_updated",
        "user",
        current.id,
        current.id,
        availability=availability_status,
        accepting_requests=accepting_requests,
    )
    db.commit()
    return profile


# --- Requests ----------------------------------------------------------------------------------


def _with_people(query):
    return query.options(joinedload(MentorRequest.junior), joinedload(MentorRequest.mentor))


def _pending_for_junior(db: Session, junior_id: uuid.UUID) -> MentorRequest | None:
    return db.scalar(
        _with_people(select(MentorRequest)).where(
            MentorRequest.junior_user_id == junior_id, MentorRequest.status == "pending"
        )
    )


def send(db: Session, current: CurrentUser, mentor_id: uuid.UUID, message: str) -> MentorRequest:
    mentor, profile = get_mentor(db, mentor_id)
    if mentor.id == current.id:
        raise AppError(422, "SELF_REQUEST", "You cannot be your own mentor.")
    if profile is not None and not profile.accepting_requests:
        raise conflict("MENTOR_NOT_ACCEPTING", f"{mentor.name} is not taking requests right now.")
    current_mentor = mentor_of(db, current.id)
    if current_mentor and current_mentor[0].id == mentor.id:
        raise conflict("ALREADY_YOUR_MENTOR", f"{mentor.name} is already your mentor.")
    if _pending_for_junior(db, current.id) is not None:
        raise conflict(
            "REQUEST_PENDING",
            "You already have an open request. Cancel it before you ask someone else.",
        )
    request = MentorRequest(
        junior_user_id=current.id, mentor_user_id=mentor.id, message=message, created_at=utcnow()
    )
    db.add(request)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict(
            "REQUEST_PENDING",
            "You already have an open request. Cancel it before you ask someone else.",
        ) from None
    notifications.create(
        db,
        actor_id=current.id,
        recipients=[mentor.id],
        type_="mentor_request_received",
        title=f"{current.user.name} asks you to be their mentor",
        body="Accept or decline the request on the Mentoring page.",
        target_type="mentor_request",
        target_id=request.id,
    )
    audit.record(db, "mentoring.requested", "mentor_request", request.id, current.id)
    db.commit()
    return _reload(db, request.id)


def _reload(db: Session, request_id: uuid.UUID) -> MentorRequest:
    return db.scalar(_with_people(select(MentorRequest)).where(MentorRequest.id == request_id))


def mine(db: Session, current: CurrentUser) -> list[MentorRequest]:
    """Requests you sent, newest first."""
    return list(
        db.scalars(
            _with_people(select(MentorRequest))
            .where(MentorRequest.junior_user_id == current.id)
            .order_by(MentorRequest.created_at.desc(), MentorRequest.id)
        )
    )


def pending_of(db: Session, current: CurrentUser) -> MentorRequest | None:
    return _pending_for_junior(db, current.id)


def incoming(db: Session, current: CurrentUser) -> list[MentorRequest]:
    """Requests to you: every open one, oldest first, then the newest decided ones."""
    pending = db.scalars(
        _with_people(select(MentorRequest))
        .where(MentorRequest.mentor_user_id == current.id, MentorRequest.status == "pending")
        .order_by(MentorRequest.created_at, MentorRequest.id)
    ).all()
    decided = db.scalars(
        _with_people(select(MentorRequest))
        .where(
            MentorRequest.mentor_user_id == current.id,
            MentorRequest.status.in_(("accepted", "declined")),
        )
        .order_by(MentorRequest.decided_at.desc(), MentorRequest.id)
        .limit(RECENT_DECIDED)
    ).all()
    return [*pending, *decided]


def _open_request(db: Session, request_id: uuid.UUID, *, mentor_id=None, junior_id=None):
    """An open request for this mentor or from this junior. Anything else is `404` or `409`."""
    request = _reload(db, request_id)
    if request is None or (mentor_id and request.mentor_user_id != mentor_id):
        raise not_found("request")
    if junior_id and request.junior_user_id != junior_id:
        raise not_found("request")
    if request.status != "pending":
        raise conflict("REQUEST_DECIDED", "This request was already answered or cancelled.")
    return request


def accept(db: Session, current: CurrentUser, request_id: uuid.UUID) -> MentorRequest:
    request = _open_request(db, request_id, mentor_id=current.id)
    junior_id = request.junior_user_id
    now = utcnow()
    # The earlier mentor's relationship ends, and so does the consent to share with them.
    db.execute(
        update(MentorAssignment)
        .where(MentorAssignment.junior_user_id == junior_id, MentorAssignment.active)
        .values(active=False, end_at=now)
    )
    db.execute(
        update(LearningShare)
        .where(
            LearningShare.user_id == junior_id,
            LearningShare.withdrawn_at.is_(None),
            LearningShare.mentor_user_id != current.id,
        )
        .values(withdrawn_at=now)
    )
    db.flush()
    db.add(
        MentorAssignment(
            junior_user_id=junior_id,
            mentor_user_id=current.id,
            assigned_by_user_id=current.id,
            start_at=now,
        )
    )
    request.status = "accepted"
    request.decided_at = now
    notifications.create(
        db,
        actor_id=current.id,
        recipients=[junior_id],
        type_="mentor_request_accepted",
        title=f"{current.user.name} is now your mentor",
        body=f"{current.user.name} accepted your request.",
        target_type="mentor_request",
        target_id=request.id,
    )
    audit.record(db, "mentoring.accepted", "mentor_request", request.id, current.id)
    db.commit()
    return _reload(db, request.id)


def decline(db: Session, current: CurrentUser, request_id: uuid.UUID, reason: str) -> MentorRequest:
    request = _open_request(db, request_id, mentor_id=current.id)
    request.status = "declined"
    request.decision_reason = reason
    request.decided_at = utcnow()
    # The reason is not in the notification: only the junior's own page shows it.
    notifications.create(
        db,
        actor_id=current.id,
        recipients=[request.junior_user_id],
        type_="mentor_request_declined",
        title=f"{current.user.name} declined your mentor request",
        body="See the reason on the Find a mentor page.",
        target_type="mentor_request",
        target_id=request.id,
    )
    audit.record(db, "mentoring.declined", "mentor_request", request.id, current.id)
    db.commit()
    return _reload(db, request.id)


def cancel(db: Session, current: CurrentUser, request_id: uuid.UUID) -> MentorRequest:
    request = _open_request(db, request_id, junior_id=current.id)
    request.status = "cancelled"
    request.decided_at = utcnow()
    audit.record(db, "mentoring.cancelled", "mentor_request", request.id, current.id)
    db.commit()
    return _reload(db, request.id)


# --- Presenting --------------------------------------------------------------------------------


def profile_out(user: User, profile: MentorProfile | None) -> MentorProfileOut:
    return MentorProfileOut(
        id=user.id,
        name=user.name,
        job_title=user.job_title,
        team=user.team.name if user.team else None,
        expertise_tags=profile.expertise_tags if profile else [],
        availability_status=profile.availability_status if profile else "available",
        accepting_requests=profile.accepting_requests if profile else True,
        bio=profile.bio if profile else "",
        working_hours=working_hours(profile),
        schedule=tickets.schedule_of(profile),
    )


def request_out(request: MentorRequest) -> MentorRequestOut:
    return MentorRequestOut(
        id=request.id,
        junior=Person.model_validate(request.junior),
        mentor=Person.model_validate(request.mentor),
        message=request.message,
        status=request.status,
        decision_reason=request.decision_reason if request.status == "declined" else None,
        created_at=request.created_at,
        decided_at=request.decided_at,
    )
