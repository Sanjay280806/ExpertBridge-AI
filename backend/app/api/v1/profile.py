"""Your own profile, picture and skills (spec §7.1, slice 5.2). `GET /users/me` is in auth.py."""

import uuid

from fastapi import APIRouter, Response, UploadFile

from app.api.deps import Db, SignedIn
from app.api.v1.tickets import mentor_out
from app.core.config import get_settings
from app.core.errors import not_found
from app.core.rate_limit import check_rate_limit
from app.schemas import (
    AssignedMentor,
    CategoryOut,
    GoalIn,
    InterestsIn,
    InterestsOut,
    Me,
    OnboardingIn,
    OnboardingOut,
    ProfileIn,
    SkillAssessmentIn,
    SkillAssessmentOut,
    SkillOut,
)
from app.services import onboarding, profile
from app.services.learning import present
from app.services.learning import service as learning

router = APIRouter(tags=["profile"])


@router.patch("/users/me")
def update_me(body: ProfileIn, db: Db, current: SignedIn) -> Me:
    """Changes only the fields sent. Roles, department and team are refused (422).

    A new email needs `current_password`. Demo accounts keep their email.
    """
    changes = profile.Changes(
        body.model_dump(exclude_unset=True, exclude={"current_password"}), body.current_password
    )
    return Me.of(current, profile.update(db, current, changes))


@router.put("/users/me/avatar")
def upload_avatar(file: UploadFile, db: Db, current: SignedIn) -> Me:
    """PNG or JPEG up to 1 MB. Stored as a new PNG of at most 512 pixels, without its metadata."""
    check_rate_limit("upload", str(current.id), get_settings().rate_limit_upload_per_minute)
    return Me.of(current, profile.set_avatar(db, current, file.file))


@router.delete("/users/me/avatar")
def remove_avatar(db: Db, current: SignedIn) -> Me:
    return Me.of(current, profile.remove_avatar(db, current))


@router.get("/users/me/avatar")
def get_avatar(current: SignedIn) -> Response:
    data = profile.read_avatar(current.user)
    if data is None:
        raise not_found("picture")
    return Response(
        data,
        media_type="image/png",
        # The address changes with each new picture, so it may be kept for a day.
        headers={"Cache-Control": "private, max-age=86400"},
    )


@router.get("/users/me/skills")
def my_skills(db: Db, current: SignedIn) -> list[SkillOut]:
    """Only the skills you have rated or have a quiz result for. `GET /skills` has them all."""
    return [
        present.skill(skill, own)
        for skill, own in learning.list_skills(db, current)
        if own and (own.self_assessed_level or own.assessed_level)
    ]


@router.put("/users/me/skills/{skill_id}")
def assess_skill(
    skill_id: uuid.UUID, body: SkillAssessmentIn, db: Db, current: SignedIn
) -> SkillOut:
    """Your own rating, from 1 to 5. It can be changed at any time."""
    own = learning.assess(db, current, skill_id, body.level)
    return present.skill(own.skill, own)


@router.put("/users/me/skills/{skill_id}/goal")
def set_goal(skill_id: uuid.UUID, body: GoalIn, db: Db, current: SignedIn) -> SkillOut:
    """Choose a skill to develop, or stop. Recommendations change at once (slice 5.6)."""
    own = learning.set_goal(db, current, skill_id, body.is_learning_goal)
    return present.skill(own.skill, own)


@router.get("/users/me/skill-history")
def skill_history(db: Db, current: SignedIn) -> list[SkillAssessmentOut]:
    """Your own ratings as you gave them, newest first. Nobody else sees them."""
    return [
        SkillAssessmentOut(
            skill_id=item.skill_id,
            skill_name=item.skill.name,
            level=item.level,
            created_at=item.created_at,
        )
        for item in learning.assessment_history(db, current)
    ]


def _interests(db: Db, current: SignedIn) -> InterestsOut:
    return InterestsOut(
        categories=[CategoryOut.model_validate(item) for item in onboarding.categories(db)],
        selected=sorted(learning.interest_ids(db, current)),
    )


@router.get("/users/me/interests")
def get_interests(db: Db, current: SignedIn) -> InterestsOut:
    """The areas to choose from, and your own choice."""
    return _interests(db, current)


@router.put("/users/me/interests")
def put_interests(body: InterestsIn, db: Db, current: SignedIn) -> InterestsOut:
    """Exactly these categories become your interests. Unknown IDs give `422`."""
    onboarding.change_interests(db, current, set(body.category_ids))
    return _interests(db, current)


@router.get("/users/me/onboarding")
def get_onboarding(db: Db, current: SignedIn) -> OnboardingOut:
    """The choices for the welcome steps, what you chose, and your mentor if one is assigned."""
    assigned = onboarding.mentor_of(db, current.id)
    mentor = None
    if assigned:
        user, mentor_profile = assigned
        mentor = AssignedMentor(
            **mentor_out(user, mentor_profile).model_dump(),
            bio=mentor_profile.bio if mentor_profile else "",
        )
    return OnboardingOut(
        completed=current.user.onboarding_completed,
        mentor=mentor,
        categories=[CategoryOut.model_validate(item) for item in onboarding.categories(db)],
        skills=[present.skill(skill, own) for skill, own in learning.list_skills(db, current)],
        interests=sorted(learning.interest_ids(db, current)),
        learning_goals=sorted(onboarding.learning_goal_ids(db, current)),
    )


@router.post("/users/me/complete-onboarding")
def complete_onboarding(body: OnboardingIn, db: Db, current: SignedIn) -> Me:
    """Saves the welcome choices once. Everything is optional. A second time gives `409`."""
    choices = onboarding.Choices(
        job_title=body.job_title,
        experience_level=body.experience_level,
        sent=body.model_fields_set,
        interests=set(body.interests),
        learning_goals=set(body.learning_goals),
    )
    return Me.of(current, onboarding.complete(db, current, choices))
