"""Turns learning records into response shapes. Used by the learning API and the dashboard."""

from sqlalchemy.orm import Session

from app.models import LearningAssignment, QuizAttempt, Skill, User, UserSkill
from app.schemas import (
    AssignmentGivenOut,
    AssignmentMineOut,
    EnrollmentOut,
    LearnerOut,
    LearningCounts,
    LearningModuleDetail,
    LearningModuleSummary,
    LearningPathOut,
    LearningPathStepOut,
    LearningProgressOut,
    LessonOut,
    PrerequisiteOut,
    QuizAttemptOut,
    QuizQuestionOut,
    QuizQuestionResult,
    RecommendationOut,
    SkillOut,
)
from app.services.auth import CurrentUser
from app.services.learning import paths, rules, service
from app.services.learning.service import ModuleView, NumberedAttempt


def skill(item: Skill, own: UserSkill | None) -> SkillOut:
    return SkillOut(
        id=item.id,
        name=item.name,
        description=item.description,
        category=item.category.name if item.category else None,
        target_level=service.target_of(item, own),
        self_assessed_level=own.self_assessed_level if own else None,
        assessed_level=own.assessed_level if own else None,
        current_level=service.current_level(own),
        is_learning_goal=bool(own and own.is_learning_goal),
    )


def summary(view: ModuleView) -> LearningModuleSummary:
    module, enrollment = view.module, view.enrollment
    return LearningModuleSummary(
        id=module.id,
        title=module.title,
        description=module.description,
        skill_id=module.skill_id,
        skill_name=module.skill.name,
        difficulty=module.difficulty,
        estimated_minutes=module.estimated_minutes,
        lesson_count=len(module.lessons),
        question_count=len(module.questions),
        enrollment=EnrollmentOut(
            status=enrollment.status,
            enrolled_at=enrollment.enrolled_at,
            completed_at=enrollment.completed_at,
            completed_lessons=len(view.completed_lessons),
        )
        if enrollment
        else None,
    )


def attempt(numbered: NumberedAttempt) -> QuizAttemptOut:
    item = numbered.attempt
    percent = round(100 * item.score / item.total_questions) if item.total_questions else 0
    return QuizAttemptOut(
        id=item.id,
        module_id=item.module_id,
        module_title=item.module.title,
        number=numbered.number,
        score=item.score,
        total_questions=item.total_questions,
        percent=percent,
        passed=rules.passes(percent),
        attempted_at=item.attempted_at,
        can_review=item.review_json is not None,
    )


def review(item: QuizAttempt) -> list[QuizQuestionResult] | None:
    """From what was kept with the attempt, not from the quiz as it is now."""
    if item.review_json is None:
        return None
    return [QuizQuestionResult.model_validate(row) for row in item.review_json]


def detail(db: Session, current: CurrentUser, view: ModuleView) -> LearningModuleDetail:
    module = view.module
    return LearningModuleDetail(
        **summary(view).model_dump(),
        lessons=[
            LessonOut(
                id=lesson.id,
                title=lesson.title,
                content_markdown=lesson.content_markdown,
                sort_order=lesson.sort_order,
                completed=lesson.id in view.completed_lessons,
            )
            for lesson in module.lessons
        ],
        questions=[
            QuizQuestionOut(
                id=question.id, question=question.question, options=question.options_json
            )
            for question in module.questions
        ],
        attempts=[attempt(item) for item in service.attempts(db, current, module.id)],
        pass_percent=rules.PASS_PERCENT,
        prerequisites=[
            PrerequisiteOut(id=item.module.id, title=item.module.title, completed=item.completed)
            for item in paths.prerequisites_of(db, current, module.id)
        ],
    )


def path(view: paths.PathView) -> LearningPathOut:
    following = view.next_step
    return LearningPathOut(
        id=view.path.id,
        title=view.path.title,
        description=view.path.description,
        steps=[
            LearningPathStepOut(module=summary(step.view), complete_first=list(step.first))
            for step in view.steps
        ],
        completed_steps=view.completed_steps,
        estimated_minutes=sum(step.view.module.estimated_minutes for step in view.steps),
        next_module_id=following.view.module.id if following else None,
        reasons=view.reasons,
    )


def recommendations(db: Session, current: CurrentUser) -> list[RecommendationOut]:
    return [
        RecommendationOut(
            module=summary(view),
            skill_id=item.skill_id,
            skill_name=view.module.skill.name,
            reasons=item.reasons,
        )
        for item, view in service.recommendations(db, current)
    ]


# --- Assignments (slice 5.6) --------------------------------------------------------------------


def learner(user: User) -> LearnerOut:
    return LearnerOut(
        id=user.id,
        name=user.name,
        job_title=user.job_title,
        team=user.team.name if user.team else None,
    )


def given(item: LearningAssignment) -> AssignmentGivenOut:
    return AssignmentGivenOut(
        id=item.id,
        learner=learner(item.learner),
        module_id=item.module_id,
        module_title=item.module.title,
        skill_name=item.module.skill.name,
        difficulty=item.module.difficulty,
        kind=item.kind,
        note=item.note,
        due_date=item.due_date,
        assigned_by=item.assigned_by.name if item.assigned_by else None,
        created_at=item.created_at,
    )


def mine(db: Session, current: CurrentUser) -> list[AssignmentMineOut]:
    from app.services.learning import assignments

    return [
        AssignmentMineOut(
            id=item.id,
            module=summary(view),
            kind=item.kind,
            note=item.note,
            due_date=item.due_date,
            by=assignments.by_text(db, item),
            created_at=item.created_at,
        )
        for item, view in assignments.mine(db, current)
    ]


def counts(db: Session, current: CurrentUser, open_assignments: int) -> LearningCounts:
    views = service.own_modules(db, current)
    done = sum(1 for view in views if view.enrollment and view.enrollment.status == "completed")
    return LearningCounts(
        in_progress_modules=len(views) - done,
        completed_modules=done,
        open_assignments=open_assignments,
    )


def progress(db: Session, current: CurrentUser) -> LearningProgressOut:
    """The person's own progress. Also what their mentor sees while it is shared (slice 5.7)."""
    views = service.own_modules(db, current)
    return LearningProgressOut(
        skills=[skill(item, own) for item, own in service.list_skills(db, current)],
        modules=[summary(view) for view in views],
        completed_modules=sum(
            1 for view in views if view.enrollment and view.enrollment.status == "completed"
        ),
        in_progress_modules=sum(
            1 for view in views if view.enrollment and view.enrollment.status == "enrolled"
        ),
        completed_lessons=sum(len(view.completed_lessons) for view in views),
        attempts=[attempt(item) for item in service.attempts(db, current)[:20]],
    )
