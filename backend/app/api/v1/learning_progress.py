"""Progress over time, sharing it with a mentor, and confidence checks (slice 5.7).

A mentor sees a junior's progress only while the junior shares it and the mentor is still theirs;
both are checked in `services/learning/progress.py` on every request.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import Db, SignedIn, require
from app.core.permissions import Permission
from app.models import ConfidenceCheck, LearningShare, User
from app.schemas import (
    ConfidenceCheckIn,
    ConfidenceCheckOut,
    LearningSettingsIn,
    LearningSettingsOut,
    MenteeOut,
    MentorRef,
    ProgressEventOut,
    SharedProgressOut,
    SharingIn,
    SharingOut,
)
from app.services import settings
from app.services.auth import CurrentUser
from app.services.learning import confidence, present
from app.services.learning import progress as learning_progress

router = APIRouter(tags=["learning"])

Assigner = Annotated[CurrentUser, Depends(require(Permission.ASSIGN_LEARNING))]
Manager = Annotated[CurrentUser, Depends(require(Permission.MANAGE_LEARNING))]


def _events(db: Db, user_id: uuid.UUID) -> list[ProgressEventOut]:
    return [
        ProgressEventOut(at=e.at, kind=e.kind, text=e.text, module_id=e.module_id)
        for e in learning_progress.history(db, user_id)
    ]


@router.get("/learning/progress/me/history")
def my_history(db: Db, current: SignedIn) -> list[ProgressEventOut]:
    """What you did, newest first: enrolments, lessons, completions, quizzes and ratings."""
    return _events(db, current.id)


def _sharing(found: tuple[User | None, LearningShare | None]) -> SharingOut:
    mentor, share = found
    return SharingOut(
        mentor=MentorRef(id=mentor.id, name=mentor.name, job_title=mentor.job_title)
        if mentor
        else None,
        shared=share is not None,
        shared_since=share.created_at if share else None,
    )


@router.get("/learning/sharing")
def get_sharing(db: Db, current: SignedIn) -> SharingOut:
    """Your mentor, and whether you share your progress with them."""
    return _sharing(learning_progress.sharing(db, current))


@router.put("/learning/sharing")
def put_sharing(body: SharingIn, db: Db, current: SignedIn) -> SharingOut:
    """Share with your mentor, or stop at once. Without a mentor, sharing gives `409 NO_MENTOR`."""
    return _sharing(learning_progress.set_sharing(db, current, body.shared))


@router.get("/learning/mentees")
def list_mentees(db: Db, current: Assigner) -> list[MenteeOut]:
    """The juniors you mentor, and whether each shares their progress with you."""
    return [
        MenteeOut(
            learner=present.learner(junior),
            shared=share is not None,
            shared_since=share.created_at if share else None,
        )
        for junior, share in learning_progress.mentees(db, current)
    ]


@router.get("/learning/progress/{user_id}")
def shared_progress(user_id: uuid.UUID, db: Db, current: SignedIn) -> SharedProgressOut:
    """A junior's progress for their mentor, while shared. Otherwise `404`, also for admins."""
    learner, share = learning_progress.shared_learner(db, current, user_id)
    return SharedProgressOut(
        learner=present.learner(learner),
        shared_since=share.created_at,
        progress=present.progress(db, learning_progress.as_learner(learner)),
        history=_events(db, learner.id),
    )


@router.get("/learning/settings")
def get_learning_settings(db: Db, _: SignedIn) -> LearningSettingsOut:
    return LearningSettingsOut(confidence_checks=confidence.enabled(db))


@router.put("/learning/settings")
def put_learning_settings(
    body: LearningSettingsIn, db: Db, current: Manager
) -> LearningSettingsOut:
    """Switch the optional confidence checks on or off for everyone."""
    settings.put(db, current, settings.CONFIDENCE_CHECKS, body.confidence_checks)
    return LearningSettingsOut(confidence_checks=confidence.enabled(db))


@router.get("/confidence-checks/me")
def my_confidence_checks(db: Db, current: SignedIn) -> list[ConfidenceCheckOut]:
    """Only your own. Nobody else, including your mentor, sees them."""
    items = confidence.own(db, current)
    titles = confidence.titles(db, items)
    return [_check(item, titles.get(item.subject_id, "")) for item in items]


@router.post("/confidence-checks", status_code=201)
def add_confidence_check(body: ConfidenceCheckIn, db: Db, current: SignedIn) -> ConfidenceCheckOut:
    """Once per module or ticket and stage. `409 CONFIDENCE_CHECKS_OFF` while switched off."""
    item = confidence.record(
        db,
        current,
        subject_type=body.subject_type,
        subject_id=body.subject_id,
        stage=body.stage,
        rating=body.rating,
    )
    return _check(item, confidence.titles(db, [item]).get(item.subject_id, ""))


def _check(item: ConfidenceCheck, title: str) -> ConfidenceCheckOut:
    return ConfidenceCheckOut(
        id=item.id,
        subject_type=item.subject_type,
        subject_id=item.subject_id,
        subject_title=title,
        stage=item.stage,
        rating=item.rating,
        created_at=item.created_at,
    )
