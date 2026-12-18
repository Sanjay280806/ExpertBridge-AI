"""A person's learning over time, and sharing it with their mentor (slice 5.7, spec §7.11).

Progress belongs to the learner. A mentor sees it only while the learner shares it with them and
they are still the learner's active mentor; both are checked on every request. Confidence checks
are never shared.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import conflict, not_found
from app.models import (
    LearningEnrollment,
    LearningLesson,
    LearningModule,
    LearningShare,
    LessonProgress,
    MentorAssignment,
    QuizAttempt,
    SkillAssessment,
    User,
    utcnow,
)
from app.services import audit
from app.services.auth import CurrentUser
from app.services.learning import rules

HISTORY_LIMIT = 60


@dataclass(frozen=True)
class Event:
    at: datetime
    kind: str
    text: str
    module_id: uuid.UUID | None = None


def history(db: Session, user_id: uuid.UUID, limit: int = HISTORY_LIMIT) -> list[Event]:
    """What the person did, newest first: enrolments, lessons, completions, quizzes and ratings.

    Built from the records themselves, so it is always in step with them.
    """
    events: list[Event] = []
    enrollments = db.scalars(
        select(LearningEnrollment)
        .where(LearningEnrollment.user_id == user_id)
        .options(selectinload(LearningEnrollment.module))
    ).all()
    for item in enrollments:
        title = item.module.title
        events.append(Event(item.enrolled_at, "enrolled", f"Enrolled in {title}", item.module_id))
        if item.completed_at is not None:
            events.append(
                Event(item.completed_at, "completed", f"Completed {title}", item.module_id)
            )
    lessons = db.execute(
        select(
            LessonProgress.completed_at,
            LearningLesson.title,
            LearningModule.title,
            LearningModule.id,
        )
        .join(LearningEnrollment, LearningEnrollment.id == LessonProgress.enrollment_id)
        .join(LearningLesson, LearningLesson.id == LessonProgress.lesson_id)
        .join(LearningModule, LearningModule.id == LearningLesson.module_id)
        .where(LearningEnrollment.user_id == user_id)
    )
    for at, lesson, module, module_id in lessons:
        events.append(Event(at, "lesson", f"Finished the lesson {lesson} in {module}", module_id))
    attempts = db.scalars(
        select(QuizAttempt)
        .where(QuizAttempt.user_id == user_id)
        .options(selectinload(QuizAttempt.module))
    )
    for item in attempts:
        percent = round(100 * item.score / item.total_questions) if item.total_questions else 0
        result = "passed" if rules.passes(percent) else "not passed"
        events.append(
            Event(
                item.attempted_at,
                "quiz",
                f"Quiz in {item.module.title}: {item.score} of {item.total_questions} "
                f"({percent}%), {result}",
                item.module_id,
            )
        )
    ratings = db.scalars(
        select(SkillAssessment)
        .where(SkillAssessment.user_id == user_id)
        .options(selectinload(SkillAssessment.skill))
    )
    for item in ratings:
        events.append(
            Event(
                item.created_at,
                "rating",
                f"Rated {item.skill.name} as {rules.level_text(item.level)}",
            )
        )
    events.sort(key=lambda event: event.at, reverse=True)
    return events[:limit]


# --- Sharing with the mentor -------------------------------------------------------------------


def _active_mentor(db: Session, user_id: uuid.UUID) -> User | None:
    return db.scalar(
        select(User)
        .join(MentorAssignment, MentorAssignment.mentor_user_id == User.id)
        .where(MentorAssignment.junior_user_id == user_id, MentorAssignment.active)
    )


def _open_share(db: Session, user_id: uuid.UUID, mentor_id: uuid.UUID) -> LearningShare | None:
    return db.scalar(
        select(LearningShare).where(
            LearningShare.user_id == user_id,
            LearningShare.mentor_user_id == mentor_id,
            LearningShare.withdrawn_at.is_(None),
        )
    )


def sharing(db: Session, current: CurrentUser) -> tuple[User | None, LearningShare | None]:
    """Your mentor, and your open consent for them, if any."""
    mentor = _active_mentor(db, current.id)
    return mentor, _open_share(db, current.id, mentor.id) if mentor else None


def set_sharing(
    db: Session, current: CurrentUser, shared: bool
) -> tuple[User | None, LearningShare | None]:
    mentor = _active_mentor(db, current.id)
    if shared:
        if mentor is None:
            raise conflict(
                "NO_MENTOR", "You do not have a mentor yet, so there is nobody to share with."
            )
        if _open_share(db, current.id, mentor.id) is None:
            db.add(LearningShare(user_id=current.id, mentor_user_id=mentor.id, created_at=utcnow()))
            audit.record(
                db, "learning.shared", "user", current.id, current.id, mentor_id=str(mentor.id)
            )
    else:
        # Every open consent ends, also one for an earlier mentor.
        now = utcnow()
        for row in db.scalars(
            select(LearningShare).where(
                LearningShare.user_id == current.id, LearningShare.withdrawn_at.is_(None)
            )
        ):
            row.withdrawn_at = now
            audit.record(
                db,
                "learning.share_withdrawn",
                "user",
                current.id,
                current.id,
                mentor_id=str(row.mentor_user_id),
            )
    db.commit()
    return sharing(db, current)


def mentees(db: Session, current: CurrentUser) -> list[tuple[User, LearningShare | None]]:
    """The juniors this person mentors now, each with their consent if they gave it."""
    juniors = db.scalars(
        select(User)
        .join(MentorAssignment, MentorAssignment.junior_user_id == User.id)
        .where(
            MentorAssignment.mentor_user_id == current.id,
            MentorAssignment.active,
            User.is_active,
        )
        .options(selectinload(User.team))
        .order_by(User.name)
    ).all()
    return [(junior, _open_share(db, junior.id, current.id)) for junior in juniors]


def shared_learner(
    db: Session, current: CurrentUser, user_id: uuid.UUID
) -> tuple[User, LearningShare]:
    """`404` unless the learner shares with this person and this person is still their mentor.

    The same answer for every refusal, so nothing is learned about people one may not see.
    """
    learner = db.get(User, user_id)
    mentor = _active_mentor(db, user_id) if learner and learner.is_active else None
    share = _open_share(db, user_id, current.id) if mentor and mentor.id == current.id else None
    if learner is None or share is None:
        raise not_found("shared progress")
    audit.record(db, "learning.progress_viewed", "user", user_id, current.id)
    db.commit()
    return learner, share


def as_learner(learner: User) -> CurrentUser:
    """Reads the learner's own records with the same functions as their own pages.

    No session and no permissions: it can only be used to read, never to act for them.
    """
    return CurrentUser(learner, uuid.UUID(int=0), [], set())
