"""First-login onboarding (spec §7.2, slice 5.3).

The person confirms their job title and experience, chooses areas of interest and skills to
develop, and sees their mentor. Every choice is optional. It is completed once; afterwards the
same choices are changed on the profile and learning pages.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import AppError, conflict
from app.models import Category, MentorAssignment, MentorProfile, Skill, User, UserSkill
from app.services import audit
from app.services.auth import CurrentUser
from app.services.learning import service as learning

MAX_CHOICES = 20


@dataclass(frozen=True)
class Choices:
    job_title: str | None
    experience_level: str | None
    # Only the fields sent are changed.
    sent: set[str]
    interests: set[uuid.UUID]
    learning_goals: set[uuid.UUID]


def mentor_of(db: Session, user_id: uuid.UUID) -> tuple[User, MentorProfile | None] | None:
    """The junior's active mentor, if they have one and that account is still active."""
    row = db.execute(
        select(User, MentorProfile)
        .join(MentorAssignment, MentorAssignment.mentor_user_id == User.id)
        .outerjoin(MentorProfile, MentorProfile.user_id == User.id)
        .where(
            MentorAssignment.junior_user_id == user_id,
            MentorAssignment.active,
            User.is_active,
        )
        .options(joinedload(User.team))
    ).first()
    return (row[0], row[1]) if row else None


def categories(db: Session) -> list[Category]:
    return list(db.scalars(select(Category).where(Category.active).order_by(Category.name)))


def learning_goal_ids(db: Session, current: CurrentUser) -> set[uuid.UUID]:
    return set(
        db.scalars(
            select(UserSkill.skill_id).where(
                UserSkill.user_id == current.id, UserSkill.is_learning_goal
            )
        )
    )


def _check_known(db: Session, model, ids: set[uuid.UUID], field: str) -> None:
    if len(ids) > MAX_CHOICES:
        raise _invalid(field, f"Choose at most {MAX_CHOICES}.")
    if not ids:
        return
    found = db.scalar(select(func.count()).select_from(model).where(model.id.in_(ids)))
    if found != len(ids):
        raise _invalid(field, "One of the choices does not exist. Reload the page and try again.")


def change_interests(db: Session, current: CurrentUser, category_ids: set[uuid.UUID]) -> None:
    """After the welcome steps, from the Learning page (slice 5.6)."""
    _check_known(db, Category, category_ids, "category_ids")
    learning.set_interests(db, current, category_ids)
    audit.record(
        db, "learning.interests_changed", "user", current.id, current.id, count=len(category_ids)
    )
    db.commit()


def _invalid(field: str, message: str) -> AppError:
    return AppError(422, "VALIDATION_ERROR", message, [{"field": field, "message": message}])


def complete(db: Session, current: CurrentUser, choices: Choices) -> User:
    """Saves the choices and marks onboarding as done. A second time gives `409`."""
    user = db.get(User, current.id, with_for_update=True)
    if user is None or user.onboarding_completed:
        raise conflict("ONBOARDING_DONE", "You have already completed the welcome steps.")
    _check_known(db, Category, choices.interests, "interests")
    _check_known(db, Skill, choices.learning_goals, "learning_goals")
    if "job_title" in choices.sent:
        user.job_title = choices.job_title
    if "experience_level" in choices.sent:
        user.experience_level = choices.experience_level
    learning.set_interests(db, current, choices.interests)
    learning.set_goals(db, current, choices.learning_goals)
    user.onboarding_completed = True
    audit.record(
        db,
        "user.onboarding_completed",
        "user",
        user.id,
        user.id,
        interests=len(choices.interests),
        learning_goals=len(choices.learning_goals),
    )
    db.commit()
    db.refresh(user)
    return user
