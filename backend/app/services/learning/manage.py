"""Writing learning content: skills, modules, ordered lessons and quizzes (spec §7.11, §7.14).

Only learning managers (admins) call these. They never read anyone's progress or results; the
only numbers they see are how many people are enrolled and have completed a module.

A module starts as a draft, which only managers see. Publishing needs at least one lesson.
Archiving hides it from the catalogue, while people already enrolled keep their access.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError, conflict, not_found
from app.models import (
    Category,
    LearningEnrollment,
    LearningLesson,
    LearningModule,
    LessonProgress,
    QuizQuestion,
    Skill,
    utcnow,
)
from app.services import audit
from app.services.auth import CurrentUser

MIN_OPTIONS, MAX_OPTIONS = 2, 6


def _invalid(field: str, message: str) -> AppError:
    return AppError(422, "VALIDATION_ERROR", message, [{"field": field, "message": message}])


def _unique(db: Session, column, value: str, own_id: uuid.UUID | None, message: str) -> None:
    """A clear message for a name in use. The unique index still decides when two race."""
    model = column.class_
    query = select(func.count()).select_from(model).where(column == value)
    if own_id is not None:
        query = query.where(model.id != own_id)
    if db.scalar(query):
        raise conflict("NAME_TAKEN", message)


_SKILL_TAKEN = "Another skill already has this name."
_MODULE_TAKEN = "Another module already has this title."


def _save(db: Session, taken: str) -> None:
    """Commit, turning a duplicate name into a clear message."""
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if "unique" in str(exc.orig).lower():
            raise conflict("NAME_TAKEN", taken) from exc
        raise


# --- Skills ------------------------------------------------------------------------------------


def _check_category(db: Session, category_id: uuid.UUID | None) -> None:
    if category_id is not None and db.get(Category, category_id) is None:
        raise _invalid("category_id", "This category does not exist.")


def create_skill(db: Session, current: CurrentUser, fields: dict) -> Skill:
    _check_category(db, fields.get("category_id"))
    _unique(db, Skill.name, fields["name"], None, _SKILL_TAKEN)
    skill = Skill(**fields)
    db.add(skill)
    db.flush()
    audit.record(db, "learning.skill_created", "skill", skill.id, current.id)
    _save(db, _SKILL_TAKEN)
    return skill


def update_skill(db: Session, current: CurrentUser, skill_id: uuid.UUID, fields: dict) -> Skill:
    skill = db.get(Skill, skill_id)
    if skill is None:
        raise not_found("skill")
    if "category_id" in fields:
        _check_category(db, fields["category_id"])
    if "name" in fields:
        _unique(db, Skill.name, fields["name"], skill.id, _SKILL_TAKEN)
    for name, value in fields.items():
        setattr(skill, name, value)
    audit.record(db, "learning.skill_updated", "skill", skill.id, current.id, fields=sorted(fields))
    _save(db, _SKILL_TAKEN)
    return skill


# --- Modules -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class ManagedModule:
    module: LearningModule
    enrolled: int
    completed: int


def _load(db: Session, module_id: uuid.UUID) -> LearningModule:
    module = db.scalar(
        select(LearningModule)
        .where(LearningModule.id == module_id)
        .options(
            selectinload(LearningModule.lessons),
            selectinload(LearningModule.questions),
            selectinload(LearningModule.skill),
        )
        .execution_options(populate_existing=True)
    )
    if module is None:
        raise not_found("module")
    return module


def _counts(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, int]]:
    rows = db.execute(
        select(
            LearningEnrollment.module_id,
            func.count(),
            func.count().filter(LearningEnrollment.status == "completed"),
        )
        .where(LearningEnrollment.module_id.in_(ids))
        .group_by(LearningEnrollment.module_id)
    )
    return {module_id: (enrolled, completed) for module_id, enrolled, completed in rows}


def list_all(db: Session) -> list[ManagedModule]:
    """Every module in every status, drafts first."""
    modules = db.scalars(
        select(LearningModule)
        .options(
            selectinload(LearningModule.lessons),
            selectinload(LearningModule.questions),
            selectinload(LearningModule.skill),
        )
        .order_by(LearningModule.status, LearningModule.title)
    ).all()
    counts = _counts(db, [module.id for module in modules])
    return [ManagedModule(m, *counts.get(m.id, (0, 0))) for m in modules]


def get(db: Session, module_id: uuid.UUID) -> ManagedModule:
    module = _load(db, module_id)
    return ManagedModule(module, *_counts(db, [module.id]).get(module.id, (0, 0)))


def _check_skill(db: Session, skill_id: uuid.UUID) -> None:
    if db.get(Skill, skill_id) is None:
        raise _invalid("skill_id", "This skill does not exist.")


def create_module(db: Session, current: CurrentUser, fields: dict) -> ManagedModule:
    """Always a draft, so nobody sees it before it has lessons."""
    _check_skill(db, fields["skill_id"])
    _unique(db, LearningModule.title, fields["title"], None, _MODULE_TAKEN)
    module = LearningModule(**fields, status="draft", created_by_user_id=current.id)
    db.add(module)
    db.flush()
    audit.record(db, "learning.module_created", "learning_module", module.id, current.id)
    _save(db, _MODULE_TAKEN)
    return get(db, module.id)


def update_module(
    db: Session, current: CurrentUser, module_id: uuid.UUID, fields: dict
) -> ManagedModule:
    module = _load(db, module_id)
    if "skill_id" in fields:
        _check_skill(db, fields["skill_id"])
    if "title" in fields:
        _unique(db, LearningModule.title, fields["title"], module.id, _MODULE_TAKEN)
    status = fields.pop("status", None)
    for name, value in fields.items():
        setattr(module, name, value)
    if status is not None and status != module.status:
        if status == "published" and not module.lessons:
            raise conflict("MODULE_EMPTY", "Add at least one lesson before publishing.")
        audit.record(
            db,
            f"learning.module_{status}",
            "learning_module",
            module.id,
            current.id,
            old_status=module.status,
        )
        module.status = status
    if fields:
        audit.record(
            db,
            "learning.module_updated",
            "learning_module",
            module.id,
            current.id,
            fields=sorted(fields),
        )
    module.updated_at = utcnow()
    _save(db, _MODULE_TAKEN)
    return get(db, module.id)


def _touch(module: LearningModule) -> None:
    module.updated_at = utcnow()


def _reorder(db: Session, items: list, wanted: list[uuid.UUID]) -> None:
    """Puts the items in the given order. Two steps, because each position is unique."""
    if sorted(wanted) != sorted(item.id for item in items):
        raise _invalid("ids", "Send every item of this module exactly once.")
    by_id = {item.id: item for item in items}
    for position, item_id in enumerate(wanted):
        by_id[item_id].sort_order = -1 - position
    db.flush()
    for position, item_id in enumerate(wanted):
        by_id[item_id].sort_order = position
    db.flush()


# --- Lessons -----------------------------------------------------------------------------------


def _lesson(db: Session, lesson_id: uuid.UUID) -> LearningLesson:
    lesson = db.get(LearningLesson, lesson_id)
    if lesson is None:
        raise not_found("lesson")
    return lesson


def add_lesson(
    db: Session, current: CurrentUser, module_id: uuid.UUID, fields: dict
) -> ManagedModule:
    """Added at the end."""
    module = _load(db, module_id)
    position = max((lesson.sort_order for lesson in module.lessons), default=-1) + 1
    db.add(LearningLesson(module_id=module.id, sort_order=position, **fields))
    _touch(module)
    audit.record(db, "learning.lesson_added", "learning_module", module.id, current.id)
    db.commit()
    return get(db, module.id)


def update_lesson(
    db: Session, current: CurrentUser, lesson_id: uuid.UUID, fields: dict
) -> ManagedModule:
    lesson = _lesson(db, lesson_id)
    for name, value in fields.items():
        setattr(lesson, name, value)
    _touch(lesson.module)
    audit.record(db, "learning.lesson_updated", "learning_module", lesson.module_id, current.id)
    db.commit()
    return get(db, lesson.module_id)


def delete_lesson(db: Session, current: CurrentUser, lesson_id: uuid.UUID) -> ManagedModule:
    """Refused once someone has completed the lesson, so nobody's progress is lost."""
    lesson = _lesson(db, lesson_id)
    module = _load(db, lesson.module_id)
    used = db.scalar(select(func.count()).where(LessonProgress.lesson_id == lesson.id))
    if used:
        raise conflict(
            "LESSON_IN_USE",
            "Someone has already completed this lesson, so it cannot be deleted. Edit it instead.",
        )
    if module.status == "published" and len(module.lessons) == 1:
        raise conflict("MODULE_EMPTY", "A published module needs at least one lesson.")
    db.delete(lesson)
    db.flush()
    _reorder(
        db,
        [item for item in module.lessons if item.id != lesson.id],
        [item.id for item in module.lessons if item.id != lesson.id],
    )
    _touch(module)
    audit.record(db, "learning.lesson_deleted", "learning_module", module.id, current.id)
    db.commit()
    return get(db, module.id)


def order_lessons(
    db: Session, current: CurrentUser, module_id: uuid.UUID, ids: list[uuid.UUID]
) -> ManagedModule:
    module = _load(db, module_id)
    _reorder(db, list(module.lessons), ids)
    _touch(module)
    audit.record(db, "learning.lessons_ordered", "learning_module", module.id, current.id)
    db.commit()
    return get(db, module.id)


# --- Quiz questions ----------------------------------------------------------------------------


def _check_question(fields: dict, current: QuizQuestion | None = None) -> None:
    options = fields.get("options_json", current.options_json if current else [])
    correct = fields.get("correct_option", current.correct_option if current else 0)
    if not MIN_OPTIONS <= len(options) <= MAX_OPTIONS:
        raise _invalid("options", f"Give from {MIN_OPTIONS} to {MAX_OPTIONS} options.")
    if len({option.casefold() for option in options}) != len(options):
        raise _invalid("options", "Each option must be different.")
    if not 0 <= correct < len(options):
        raise _invalid("correct_option", "Choose which option is correct.")


def _question(db: Session, question_id: uuid.UUID) -> QuizQuestion:
    question = db.get(QuizQuestion, question_id)
    if question is None:
        raise not_found("question")
    return question


def add_question(
    db: Session, current: CurrentUser, module_id: uuid.UUID, fields: dict
) -> ManagedModule:
    module = _load(db, module_id)
    _check_question(fields)
    position = max((question.sort_order for question in module.questions), default=-1) + 1
    db.add(QuizQuestion(module_id=module.id, sort_order=position, **fields))
    _touch(module)
    audit.record(db, "learning.question_added", "learning_module", module.id, current.id)
    db.commit()
    return get(db, module.id)


def update_question(
    db: Session, current: CurrentUser, question_id: uuid.UUID, fields: dict
) -> ManagedModule:
    """Earlier attempts keep the score they were given."""
    question = _question(db, question_id)
    _check_question(fields, question)
    for name, value in fields.items():
        setattr(question, name, value)
    module = _load(db, question.module_id)
    _touch(module)
    audit.record(db, "learning.question_updated", "learning_module", module.id, current.id)
    db.commit()
    return get(db, module.id)


def delete_question(db: Session, current: CurrentUser, question_id: uuid.UUID) -> ManagedModule:
    """Earlier attempts keep their score."""
    question = _question(db, question_id)
    module = _load(db, question.module_id)
    rest = [item for item in module.questions if item.id != question.id]
    db.delete(question)
    db.flush()
    _reorder(db, rest, [item.id for item in rest])
    _touch(module)
    audit.record(db, "learning.question_deleted", "learning_module", module.id, current.id)
    db.commit()
    return get(db, module.id)


def order_questions(
    db: Session, current: CurrentUser, module_id: uuid.UUID, ids: list[uuid.UUID]
) -> ManagedModule:
    module = _load(db, module_id)
    _reorder(db, list(module.questions), ids)
    _touch(module)
    audit.record(db, "learning.questions_ordered", "learning_module", module.id, current.id)
    db.commit()
    return get(db, module.id)
