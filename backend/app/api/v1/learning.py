"""Your own skills, learning modules, quizzes, progress and recommendations (spec §7.11).

Every route here reads and writes only the signed-in person's own records.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import Db, SignedIn
from app.schemas import (
    Difficulty,
    LearningModuleDetail,
    LearningModuleSummary,
    LearningPathOut,
    LearningProgressOut,
    QuizAttemptIn,
    QuizResultOut,
    QuizReviewOut,
    RecommendationOut,
    SkillOut,
)
from app.services.learning import paths, present, service

router = APIRouter(tags=["learning"])


@router.get("/skills")
def list_skills(db: Db, current: SignedIn) -> list[SkillOut]:
    """Every skill, with your own levels and target."""
    return [present.skill(skill, own) for skill, own in service.list_skills(db, current)]


@router.get("/learning/modules")
def list_modules(
    db: Db,
    current: SignedIn,
    search: Annotated[str, Query(max_length=200)] = "",
    skill_id: uuid.UUID | None = None,
    difficulty: Difficulty | None = None,
) -> list[LearningModuleSummary]:
    """Published modules, with your enrolment in each. `search` looks in the title, description
    and skill name."""
    views = service.list_modules(db, current, search, skill_id, difficulty)
    return [present.summary(view) for view in views]


@router.get("/learning/modules/{module_id}")
def get_module(module_id: uuid.UUID, db: Db, current: SignedIn) -> LearningModuleDetail:
    """Lessons and quiz questions. Correct answers are sent only after you submit the quiz."""
    return present.detail(db, current, service.get_module(db, current, module_id))


@router.post("/learning/modules/{module_id}/enroll")
def enroll(module_id: uuid.UUID, db: Db, current: SignedIn) -> LearningModuleDetail:
    """Enrolling again returns the existing enrolment."""
    view, _created = service.enroll(db, current, module_id)
    return present.detail(db, current, view)


@router.post("/learning/lessons/{lesson_id}/complete")
def complete_lesson(lesson_id: uuid.UUID, db: Db, current: SignedIn) -> LearningModuleDetail:
    """The module completes by itself once every lesson is done and the quiz is passed."""
    return present.detail(db, current, service.complete_lesson(db, current, lesson_id))


@router.post("/learning/modules/{module_id}/quiz-attempts")
def submit_quiz(
    module_id: uuid.UUID, body: QuizAttemptIn, db: Db, current: SignedIn
) -> QuizResultOut:
    """Scored on the server. The result includes the correct answers and explanations."""
    attempt, view = service.submit_quiz(db, current, module_id, body.answers)
    own = {row.skill_id: row for _, row in service.list_skills(db, current) if row}
    return QuizResultOut(
        attempt=present.attempt(attempt),
        results=present.review(attempt.attempt) or [],
        module=present.detail(db, current, view),
        skill=present.skill(view.module.skill, own.get(view.module.skill_id)),
    )


@router.get("/learning/quiz-attempts/{attempt_id}")
def get_attempt(attempt_id: uuid.UUID, db: Db, current: SignedIn) -> QuizReviewOut:
    """One of your own attempts with the answers as they were. Anyone else's gives `404`."""
    attempt = service.get_attempt(db, current, attempt_id)
    return QuizReviewOut(attempt=present.attempt(attempt), results=present.review(attempt.attempt))


@router.get("/learning/paths")
def list_paths(db: Db, current: SignedIn) -> list[LearningPathOut]:
    """Published paths with your progress and your next step: those you started first, then those
    that fit your skills best, with the reasons (slice 7.5)."""
    return [present.path(view) for view in paths.list_paths(db, current)]


@router.get("/learning/paths/{path_id}")
def get_path(path_id: uuid.UUID, db: Db, current: SignedIn) -> LearningPathOut:
    return present.path(paths.get_path(db, current, path_id))


@router.get("/learning/progress/me")
def my_progress(db: Db, current: SignedIn) -> LearningProgressOut:
    return present.progress(db, current)


@router.get("/learning/recommendations/me")
def my_recommendations(db: Db, current: SignedIn) -> list[RecommendationOut]:
    """Each with the reasons, from your own ratings and quiz results only."""
    return present.recommendations(db, current)
