"""Learning for the signed-in person: skills, modules, lessons, quizzes and recommendations.

Everything here reads and writes only the current user's own records (spec §7.11). Learning
records are never used to judge anyone for employment, and never read private conversations.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError, conflict, not_found
from app.models import (
    LearningEnrollment,
    LearningLesson,
    LearningModule,
    LessonProgress,
    ModulePrerequisite,
    QuizAttempt,
    Skill,
    SkillAssessment,
    UserInterest,
    UserSkill,
    utcnow,
)
from app.services import audit
from app.services.auth import CurrentUser
from app.services.learning import rules

# --- Skills and self-assessment ----------------------------------------------------------------


def list_skills(db: Session, current: CurrentUser) -> list[tuple[Skill, UserSkill | None]]:
    skills = db.scalars(
        select(Skill).options(selectinload(Skill.category)).order_by(Skill.sort_order, Skill.name)
    )
    own = _own_skills(db, current)
    return [(skill, own.get(skill.id)) for skill in skills]


def _own_skills(db: Session, current: CurrentUser) -> dict[uuid.UUID, UserSkill]:
    rows = db.scalars(select(UserSkill).where(UserSkill.user_id == current.id))
    return {row.skill_id: row for row in rows}


def assess(db: Session, current: CurrentUser, skill_id: uuid.UUID, level: int) -> UserSkill:
    """The person's own rating. It can be corrected at any time (§7.11)."""
    if db.get(Skill, skill_id) is None:
        raise not_found("skill")
    row = _own_skill(db, current, skill_id)
    row.self_assessed_level = level
    row.updated_at = utcnow()
    # Every rating is kept, so the person can see how it changed (slice 5.6).
    db.add(SkillAssessment(user_id=current.id, skill_id=skill_id, level=level, created_at=utcnow()))
    audit.record(db, "learning.self_assessed", "skill", skill_id, current.id, level=level)
    db.commit()
    return row


def set_goal(db: Session, current: CurrentUser, skill_id: uuid.UUID, on: bool) -> UserSkill:
    """Choose a skill to develop, or stop. Levels are kept (slice 5.6)."""
    if db.get(Skill, skill_id) is None:
        raise not_found("skill")
    row = _own_skill(db, current, skill_id)
    row.is_learning_goal = on
    row.updated_at = utcnow()
    audit.record(db, "learning.goal_changed", "skill", skill_id, current.id, goal=on)
    db.commit()
    return row


def assessment_history(
    db: Session, current: CurrentUser, limit: int = 100
) -> list[SkillAssessment]:
    """Your own ratings, newest first."""
    return list(
        db.scalars(
            select(SkillAssessment)
            .where(SkillAssessment.user_id == current.id)
            .options(selectinload(SkillAssessment.skill))
            .order_by(SkillAssessment.created_at.desc(), SkillAssessment.id)
            .limit(limit)
        )
    )


def interest_ids(db: Session, current: CurrentUser) -> set[uuid.UUID]:
    return set(
        db.scalars(select(UserInterest.category_id).where(UserInterest.user_id == current.id))
    )


def set_goals(db: Session, current: CurrentUser, skill_ids: set[uuid.UUID]) -> None:
    """Exactly these skills become skills to develop. Levels are kept. The caller commits."""
    own = _own_skills(db, current)
    for skill_id in skill_ids | set(own):
        if skill_id not in own and skill_id in skill_ids:
            own[skill_id] = UserSkill(user_id=current.id, skill_id=skill_id)
            db.add(own[skill_id])
        own[skill_id].is_learning_goal = skill_id in skill_ids


def set_interests(db: Session, current: CurrentUser, category_ids: set[uuid.UUID]) -> None:
    """Exactly these categories become interests. The caller commits."""
    existing = interest_ids(db, current)
    for category_id in existing - category_ids:
        db.delete(db.get(UserInterest, (current.id, category_id)))
    db.add_all(
        UserInterest(user_id=current.id, category_id=category_id)
        for category_id in category_ids - existing
    )


def _own_skill(db: Session, current: CurrentUser, skill_id: uuid.UUID) -> UserSkill:
    row = db.scalar(
        select(UserSkill).where(UserSkill.user_id == current.id, UserSkill.skill_id == skill_id)
    )
    if row is None:
        row = UserSkill(user_id=current.id, skill_id=skill_id)
        db.add(row)
    return row


def target_of(skill: Skill, own: UserSkill | None) -> int:
    return own.target_level if own and own.target_level else skill.target_level


def current_level(own: UserSkill | None) -> int | None:
    """A passed quiz is never lowered by a self-assessment (see rules.SkillState.current)."""
    if own is None:
        return None
    if own.assessed_level is not None:
        return max(own.assessed_level, own.self_assessed_level or 0)
    return own.self_assessed_level


# --- Modules -----------------------------------------------------------------------------------


@dataclass
class ModuleView:
    """A module with the current user's enrolment and lesson progress."""

    module: LearningModule
    enrollment: LearningEnrollment | None
    completed_lessons: set[uuid.UUID]


def list_modules(
    db: Session,
    current: CurrentUser,
    search: str = "",
    skill_id: uuid.UUID | None = None,
    difficulty: str | None = None,
) -> list[ModuleView]:
    """Published modules. The search looks in the title, the description and the skill name."""
    query = (
        select(LearningModule)
        .join(Skill, Skill.id == LearningModule.skill_id)
        .where(LearningModule.status == "published")
        .options(
            selectinload(LearningModule.lessons),
            selectinload(LearningModule.questions),
            selectinload(LearningModule.skill),
        )
        .order_by(LearningModule.title)
    )
    if search.strip():
        pattern = f"%{_escape_like(search.strip())}%"
        query = query.where(
            LearningModule.title.ilike(pattern, escape="\\")
            | LearningModule.description.ilike(pattern, escape="\\")
            | Skill.name.ilike(pattern, escape="\\")
        )
    if skill_id is not None:
        query = query.where(LearningModule.skill_id == skill_id)
    if difficulty is not None:
        query = query.where(LearningModule.difficulty == difficulty)
    modules = db.scalars(query).all()
    return _views(db, current, list(modules))


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _views(db: Session, current: CurrentUser, modules: list[LearningModule]) -> list[ModuleView]:
    ids = [module.id for module in modules]
    enrollments = {
        row.module_id: row
        for row in db.scalars(
            select(LearningEnrollment).where(
                LearningEnrollment.user_id == current.id, LearningEnrollment.module_id.in_(ids)
            )
        )
    }
    done: dict[uuid.UUID, set[uuid.UUID]] = {}
    if enrollments:
        rows = db.execute(
            select(LearningEnrollment.module_id, LessonProgress.lesson_id)
            .join(LessonProgress, LessonProgress.enrollment_id == LearningEnrollment.id)
            .where(LearningEnrollment.id.in_([row.id for row in enrollments.values()]))
        )
        for module_id, lesson_id in rows:
            done.setdefault(module_id, set()).add(lesson_id)
    return [ModuleView(m, enrollments.get(m.id), done.get(m.id, set())) for m in modules]


def get_module(db: Session, current: CurrentUser, module_id: uuid.UUID) -> ModuleView:
    """Published modules, and modules the person is already enrolled in."""
    module = db.get(LearningModule, module_id)
    if module is None:
        raise not_found("module")
    view = _views(db, current, [module])[0]
    if module.status != "published" and view.enrollment is None:
        raise not_found("module")
    return view


def enroll(db: Session, current: CurrentUser, module_id: uuid.UUID) -> tuple[ModuleView, bool]:
    """Enrolling twice is harmless: the second time returns the existing enrolment."""
    view = get_module(db, current, module_id)
    if view.enrollment is not None:
        return view, False
    if view.module.status != "published":
        raise not_found("module")
    db.add(LearningEnrollment(module_id=module_id, user_id=current.id, enrolled_at=utcnow()))
    audit.record(db, "learning.enrolled", "learning_module", module_id, current.id)
    db.commit()
    return get_module(db, current, module_id), True


def _enrollment(db: Session, current: CurrentUser, module: LearningModule) -> LearningEnrollment:
    enrollment = db.scalar(
        select(LearningEnrollment)
        .where(LearningEnrollment.user_id == current.id, LearningEnrollment.module_id == module.id)
        .with_for_update()
    )
    if enrollment is None:
        raise conflict("NOT_ENROLLED", "Enrol in this module first.")
    return enrollment


def complete_lesson(db: Session, current: CurrentUser, lesson_id: uuid.UUID) -> ModuleView:
    lesson = db.get(LearningLesson, lesson_id)
    if lesson is None:
        raise not_found("lesson")
    module = get_module(db, current, lesson.module_id).module
    enrollment = _enrollment(db, current, module)
    exists = db.scalar(
        select(LessonProgress.id).where(
            LessonProgress.enrollment_id == enrollment.id, LessonProgress.lesson_id == lesson_id
        )
    )
    if exists is None:
        db.add(
            LessonProgress(enrollment_id=enrollment.id, lesson_id=lesson_id, completed_at=utcnow())
        )
        db.flush()
    _check_completion(db, current, enrollment, module)
    db.commit()
    return get_module(db, current, module.id)


def _passed_quiz(db: Session, current: CurrentUser, module: LearningModule) -> bool:
    attempts = db.execute(
        select(QuizAttempt.score, QuizAttempt.total_questions).where(
            QuizAttempt.user_id == current.id, QuizAttempt.module_id == module.id
        )
    )
    return any(total and rules.passes(round(100 * score / total)) for score, total in attempts)


def _check_completion(
    db: Session, current: CurrentUser, enrollment: LearningEnrollment, module: LearningModule
) -> None:
    """A module is complete when every lesson is done and, if it has a quiz, the quiz is passed."""
    if enrollment.status == "completed":
        return
    done = db.scalar(select(func.count()).where(LessonProgress.enrollment_id == enrollment.id))
    lessons = len(module.lessons)
    if (done or 0) < lessons:
        return
    if module.questions and not _passed_quiz(db, current, module):
        return
    enrollment.status = "completed"
    enrollment.completed_at = utcnow()
    audit.record(db, "learning.module_completed", "learning_module", module.id, current.id)


# --- Quizzes -----------------------------------------------------------------------------------


def _invalid(message: str) -> AppError:
    return AppError(422, "INVALID_ANSWERS", message, [{"field": "answers", "message": message}])


@dataclass(frozen=True)
class NumberedAttempt:
    """An attempt with its number among the person's attempts at the same quiz, from 1."""

    attempt: QuizAttempt
    number: int


def submit_quiz(
    db: Session, current: CurrentUser, module_id: uuid.UUID, answers: dict[uuid.UUID, int]
) -> tuple[NumberedAttempt, ModuleView]:
    """Scored here, never in the browser. Correct answers are only returned with the result."""
    module = get_module(db, current, module_id).module
    enrollment = _enrollment(db, current, module)
    questions = {question.id: question for question in module.questions}
    if not questions:
        raise conflict("NO_QUIZ", "This module has no quiz.")
    for question_id, option in answers.items():
        question = questions.get(question_id)
        if question is None:
            raise _invalid("Answer only the questions of this quiz.")
        if not 0 <= option < len(question.options_json):
            raise _invalid("Choose one of the options for each question.")

    result = rules.score_quiz(
        {question.id: question.correct_option for question in module.questions}, answers
    )
    attempt = QuizAttempt(
        module_id=module.id,
        user_id=current.id,
        score=result.score,
        total_questions=result.total,
        answers_json={str(key): value for key, value in answers.items()},
        # What the person saw and what was right, so the attempt can be reviewed later even if
        # the quiz is edited (slice 5.5).
        review_json=[
            {
                "question_id": str(item.question_id),
                "question": questions[item.question_id].question,
                "options": list(questions[item.question_id].options_json),
                "chosen": item.chosen,
                "correct_option": questions[item.question_id].correct_option,
                "correct": item.correct,
                "explanation": questions[item.question_id].explanation,
            }
            for item in result.marked
        ],
        attempted_at=utcnow(),
    )
    db.add(attempt)
    db.flush()
    if result.passed:
        own = _own_skill(db, current, module.skill_id)
        reached = rules.DIFFICULTY_LEVEL[module.difficulty]
        own.assessed_level = max(own.assessed_level or 0, reached)
        own.updated_at = utcnow()
    _check_completion(db, current, enrollment, module)
    audit.record(
        db,
        "learning.quiz_attempted",
        "learning_module",
        module.id,
        current.id,
        score=result.score,
        total=result.total,
    )
    db.commit()
    numbered = next(item for item in attempts(db, current, module.id) if item.attempt == attempt)
    return numbered, get_module(db, current, module.id)


def attempts(
    db: Session, current: CurrentUser, module_id: uuid.UUID | None = None
) -> list[NumberedAttempt]:
    """Only your own, newest first, each numbered within its quiz."""
    number = func.row_number().over(
        partition_by=QuizAttempt.module_id,
        order_by=(QuizAttempt.attempted_at, QuizAttempt.id),
    )
    query = (
        select(QuizAttempt, number)
        .where(QuizAttempt.user_id == current.id)
        .options(selectinload(QuizAttempt.module))
    )
    if module_id is not None:
        # Numbering is per quiz, so leaving out other quizzes does not change it.
        query = query.where(QuizAttempt.module_id == module_id)
    rows = db.execute(query.order_by(QuizAttempt.attempted_at.desc(), QuizAttempt.id.desc()))
    return [NumberedAttempt(attempt, count) for attempt, count in rows]


def get_attempt(db: Session, current: CurrentUser, attempt_id: uuid.UUID) -> NumberedAttempt:
    """One of your own attempts. Anyone else's is `404`, as if it did not exist."""
    module_id = db.scalar(
        select(QuizAttempt.module_id).where(
            QuizAttempt.id == attempt_id, QuizAttempt.user_id == current.id
        )
    )
    if module_id is None:
        raise not_found("quiz attempt")
    return next(item for item in attempts(db, current, module_id) if item.attempt.id == attempt_id)


# --- Recommendations and progress ------------------------------------------------------------


def _failed_quizzes(db: Session, current: CurrentUser) -> dict[uuid.UUID, tuple[str, int]]:
    """For each skill: the latest quiz attempt, when it was not passed."""
    latest: dict[uuid.UUID, tuple[str, int]] = {}
    passed: set[uuid.UUID] = set()
    rows = db.execute(
        select(
            LearningModule.skill_id,
            LearningModule.title,
            QuizAttempt.score,
            QuizAttempt.total_questions,
        )
        .join(LearningModule, LearningModule.id == QuizAttempt.module_id)
        .where(QuizAttempt.user_id == current.id)
        .order_by(QuizAttempt.attempted_at.desc(), QuizAttempt.id)
    )
    for skill_id, title, score, total in rows:
        if skill_id in latest or skill_id in passed:
            continue
        percent = round(100 * score / total) if total else 0
        if rules.passes(percent):
            passed.add(skill_id)
        else:
            latest[skill_id] = (title, percent)
    return latest


def prerequisite_map(db: Session) -> dict[uuid.UUID, list[uuid.UUID]]:
    """For each module, the modules to complete before it (slice 7.5)."""
    found: dict[uuid.UUID, list[uuid.UUID]] = {}
    rows = db.execute(
        select(ModulePrerequisite.module_id, ModulePrerequisite.prerequisite_id)
        .join(LearningModule, LearningModule.id == ModulePrerequisite.prerequisite_id)
        .order_by(LearningModule.title)
    )
    for module_id, prerequisite_id in rows:
        found.setdefault(module_id, []).append(prerequisite_id)
    return found


def recommendations(
    db: Session, current: CurrentUser
) -> list[tuple[rules.Recommendation, ModuleView]]:
    failed = _failed_quizzes(db, current)
    interests = interest_ids(db, current)
    states = [
        rules.SkillState(
            skill.id,
            skill.name,
            target_of(skill, own),
            own.self_assessed_level if own else None,
            own.assessed_level if own else None,
            failed.get(skill.id),
            goal=bool(own and own.is_learning_goal),
            interest=skill.category.name
            if skill.category_id in interests and skill.category
            else None,
        )
        for skill, own in list_skills(db, current)
    ]
    views = {view.module.id: view for view in list_modules(db, current)}
    before = prerequisite_map(db)
    options = [
        rules.ModuleOption(
            view.module.id,
            view.module.title,
            view.module.skill_id,
            view.module.difficulty,
            completed=bool(view.enrollment and view.enrollment.status == "completed"),
            enrolled=view.enrollment is not None,
            prerequisites=tuple(before.get(view.module.id, ())),
        )
        for view in views.values()
    ]
    # Here to avoid a circular import: assignments uses this module's views.
    from app.services.learning import assignments

    endorsed, assigned = assignments.endorsements(db, current)
    # Assigned modules have their own list, so they are not repeated here.
    options = [option for option in options if option.module_id not in assigned]
    return [(item, views[item.module_id]) for item in rules.recommend(states, options, endorsed)]


def own_modules(db: Session, current: CurrentUser) -> list[ModuleView]:
    """Every module the person is enrolled in, newest first."""
    modules = db.scalars(
        select(LearningModule)
        .join(LearningEnrollment, LearningEnrollment.module_id == LearningModule.id)
        .where(LearningEnrollment.user_id == current.id)
        .options(
            selectinload(LearningModule.lessons),
            selectinload(LearningModule.questions),
            selectinload(LearningModule.skill),
        )
        .order_by(LearningEnrollment.enrolled_at.desc())
    ).all()
    return _views(db, current, list(modules))
