"""Mentor directory, your own mentor profile, and requests to become someone's mentor (slice 5.8).

Every route returns only what the organisation permits about a mentor (`MentorProfileOut`).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import Db, SignedIn, require
from app.core.permissions import Permission
from app.schemas import (
    CategoryOut,
    MentorDeclineIn,
    MentorFilterOptions,
    MentorProfileIn,
    MentorProfileOut,
    MentorRequestIn,
    MentorRequestOut,
    SkillRef,
    TeamOut,
)
from app.services import mentoring
from app.services.auth import CurrentUser
from app.services.mentoring import profile_out, request_out

router = APIRouter(tags=["mentors"])

Requester = Annotated[CurrentUser, Depends(require(Permission.REQUEST_MENTOR))]
Mentoring = Annotated[CurrentUser, Depends(require(Permission.PROVIDE_MENTORING))]


@router.get("/mentors")
def list_mentors(
    db: Db,
    _: SignedIn,
    search: Annotated[str, Query(max_length=100)] = "",
    skill_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
) -> list[MentorProfileOut]:
    """Senior mentors, filtered by a word, a skill, an expertise category or a team."""
    filters = mentoring.Filters(search, skill_id, category_id, team_id)
    return [profile_out(user, profile) for user, profile in mentoring.directory(db, filters)]


@router.get("/mentors/filter-options")
def mentor_filter_options(db: Db, _: SignedIn) -> MentorFilterOptions:
    skills, categories, teams = mentoring.filter_options(db)
    return MentorFilterOptions(
        skills=[SkillRef.model_validate(skill) for skill in skills],
        categories=[CategoryOut.model_validate(category) for category in categories],
        teams=[TeamOut.of(team) for team in teams],
    )


@router.get("/mentors/me/profile")
def my_mentor_profile(db: Db, current: Mentoring) -> MentorProfileOut:
    """Your own profile as a mentor, as others see it in the directory."""
    return profile_out(current.user, mentoring.own_profile(db, current))


@router.put("/mentors/me/profile")
def update_my_mentor_profile(body: MentorProfileIn, db: Db, current: Mentoring) -> MentorProfileOut:
    profile = mentoring.update_profile(db, current, **body.model_dump())
    return profile_out(current.user, profile)


@router.get("/mentors/{mentor_id}")
def get_mentor(mentor_id: uuid.UUID, db: Db, _: SignedIn) -> MentorProfileOut:
    """One mentor. `404` for anyone who is not an active mentor."""
    return profile_out(*mentoring.get_mentor(db, mentor_id))


@router.post("/mentor-requests", status_code=201)
def send_request(body: MentorRequestIn, db: Db, current: Requester) -> MentorRequestOut:
    """Ask a mentor to become yours. One open request at a time."""
    return request_out(mentoring.send(db, current, body.mentor_id, body.message))


@router.get("/mentor-requests/me")
def my_requests(db: Db, current: Requester) -> list[MentorRequestOut]:
    """The requests you sent, newest first, with the reason of a declined one."""
    return [request_out(item) for item in mentoring.mine(db, current)]


@router.delete("/mentor-requests/{request_id}")
def cancel_request(request_id: uuid.UUID, db: Db, current: Requester) -> MentorRequestOut:
    return request_out(mentoring.cancel(db, current, request_id))


@router.get("/mentor-requests/incoming")
def incoming_requests(db: Db, current: Mentoring) -> list[MentorRequestOut]:
    """Requests to you: open ones first, oldest first, then the 20 newest answered ones."""
    return [request_out(item) for item in mentoring.incoming(db, current)]


@router.post("/mentor-requests/{request_id}/accept")
def accept_request(request_id: uuid.UUID, db: Db, current: Mentoring) -> MentorRequestOut:
    """You become the junior's mentor. Their earlier mentor relationship ends."""
    return request_out(mentoring.accept(db, current, request_id))


@router.post("/mentor-requests/{request_id}/decline")
def decline_request(
    request_id: uuid.UUID, body: MentorDeclineIn, db: Db, current: Mentoring
) -> MentorRequestOut:
    return request_out(mentoring.decline(db, current, request_id, body.reason))
