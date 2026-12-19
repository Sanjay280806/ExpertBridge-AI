"""Learning content for learning managers (admins): skills, modules, lessons and quizzes.

Managers see every module in every status, with the answers to quiz questions, and only counts of
enrolments: never who is enrolled or how anyone scored.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import Db, require
from app.core.permissions import Permission
from app.models import LearningPath
from app.schemas import (
    LessonIn,
    LessonPatch,
    ManagedLessonOut,
    ManagedModuleOut,
    ManagedModuleSummary,
    ManagedPathOut,
    ManagedQuestionOut,
    ModuleIn,
    ModulePatch,
    ModuleRef,
    OrderIn,
    PathIn,
    PathPatch,
    PrerequisitesIn,
    QuestionIn,
    QuestionPatch,
    SkillIn,
    SkillOut,
    SkillPatch,
)
from app.services.auth import CurrentUser
from app.services.learning import manage, paths, present
from app.services.learning.manage import ManagedModule

router = APIRouter(tags=["learning content"])

Manager = Annotated[CurrentUser, Depends(require(Permission.MANAGE_LEARNING))]


def _summary(item: ManagedModule) -> ManagedModuleSummary:
    module = item.module
    return ManagedModuleSummary(
        id=module.id,
        title=module.title,
        description=module.description,
        skill_id=module.skill_id,
        skill_name=module.skill.name,
        difficulty=module.difficulty,
        estimated_minutes=module.estimated_minutes,
        status=module.status,
        lesson_count=len(module.lessons),
        question_count=len(module.questions),
        enrolled=item.enrolled,
        completed=item.completed,
        updated_at=module.updated_at,
    )


def _full(db: Db, item: ManagedModule) -> ManagedModuleOut:
    return ManagedModuleOut(
        **_summary(item).model_dump(),
        lessons=[
            ManagedLessonOut(
                id=lesson.id,
                title=lesson.title,
                content_markdown=lesson.content_markdown,
                sort_order=lesson.sort_order,
            )
            for lesson in item.module.lessons
        ],
        questions=[
            ManagedQuestionOut(
                id=question.id,
                question=question.question,
                options=question.options_json,
                correct_option=question.correct_option,
                explanation=question.explanation,
                sort_order=question.sort_order,
            )
            for question in item.module.questions
        ],
        prerequisites=[
            ModuleRef.model_validate(module)
            for module in paths.managed_prerequisites(db, item.module.id)
        ],
    )


def _path(path: LearningPath) -> ManagedPathOut:
    return ManagedPathOut(
        id=path.id,
        title=path.title,
        description=path.description,
        status=path.status,
        steps=[ModuleRef.model_validate(step.module) for step in path.steps],
        updated_at=path.updated_at,
    )


def _question_fields(body: QuestionIn | QuestionPatch) -> dict:
    fields = body.model_dump(exclude_unset=True)
    if "options" in fields:
        fields["options_json"] = fields.pop("options")
    return fields


# --- Skills ------------------------------------------------------------------------------------


@router.post("/skills", status_code=201)
def create_skill(body: SkillIn, db: Db, current: Manager) -> SkillOut:
    return present.skill(manage.create_skill(db, current, body.model_dump()), None)


@router.patch("/skills/{skill_id}")
def update_skill(skill_id: uuid.UUID, body: SkillPatch, db: Db, current: Manager) -> SkillOut:
    """Changing `target_level` changes the target for everyone who has not set their own."""
    fields = body.model_dump(exclude_unset=True)
    return present.skill(manage.update_skill(db, current, skill_id, fields), None)


# --- Modules -----------------------------------------------------------------------------------


@router.get("/learning/manage/modules")
def list_all_modules(db: Db, _: Manager) -> list[ManagedModuleSummary]:
    """Every module, drafts and archived ones too."""
    return [_summary(item) for item in manage.list_all(db)]


@router.get("/learning/manage/modules/{module_id}")
def get_managed_module(module_id: uuid.UUID, db: Db, _: Manager) -> ManagedModuleOut:
    return _full(db, manage.get(db, module_id))


@router.post("/learning/modules", status_code=201)
def create_module(body: ModuleIn, db: Db, current: Manager) -> ManagedModuleOut:
    """Starts as a draft. Add lessons, then publish it with `PATCH` and `status`."""
    return _full(db, manage.create_module(db, current, body.model_dump()))


@router.patch("/learning/modules/{module_id}")
def update_module(
    module_id: uuid.UUID, body: ModulePatch, db: Db, current: Manager
) -> ManagedModuleOut:
    """`status`: `published` needs at least one lesson; `archived` hides it from the catalogue
    and keeps it for the people already enrolled."""
    fields = body.model_dump(exclude_unset=True)
    return _full(db, manage.update_module(db, current, module_id, fields))


# --- Lessons -----------------------------------------------------------------------------------


@router.post("/learning/modules/{module_id}/lessons", status_code=201)
def add_lesson(module_id: uuid.UUID, body: LessonIn, db: Db, current: Manager) -> ManagedModuleOut:
    return _full(db, manage.add_lesson(db, current, module_id, body.model_dump()))


@router.patch("/learning/lessons/{lesson_id}")
def update_lesson(
    lesson_id: uuid.UUID, body: LessonPatch, db: Db, current: Manager
) -> ManagedModuleOut:
    return _full(
        db, manage.update_lesson(db, current, lesson_id, body.model_dump(exclude_unset=True))
    )


@router.delete("/learning/lessons/{lesson_id}")
def delete_lesson(lesson_id: uuid.UUID, db: Db, current: Manager) -> ManagedModuleOut:
    """Refused (`409 LESSON_IN_USE`) once someone has completed it."""
    return _full(db, manage.delete_lesson(db, current, lesson_id))


@router.put("/learning/modules/{module_id}/lesson-order")
def order_lessons(
    module_id: uuid.UUID, body: OrderIn, db: Db, current: Manager
) -> ManagedModuleOut:
    """Every lesson ID of the module, in the new order."""
    return _full(db, manage.order_lessons(db, current, module_id, body.ids))


# --- Quiz questions ----------------------------------------------------------------------------


@router.post("/learning/modules/{module_id}/questions", status_code=201)
def add_question(
    module_id: uuid.UUID, body: QuestionIn, db: Db, current: Manager
) -> ManagedModuleOut:
    return _full(db, manage.add_question(db, current, module_id, _question_fields(body)))


@router.patch("/learning/questions/{question_id}")
def update_question(
    question_id: uuid.UUID, body: QuestionPatch, db: Db, current: Manager
) -> ManagedModuleOut:
    return _full(db, manage.update_question(db, current, question_id, _question_fields(body)))


@router.delete("/learning/questions/{question_id}")
def delete_question(question_id: uuid.UUID, db: Db, current: Manager) -> ManagedModuleOut:
    """Earlier attempts keep their score."""
    return _full(db, manage.delete_question(db, current, question_id))


@router.put("/learning/modules/{module_id}/question-order")
def order_questions(
    module_id: uuid.UUID, body: OrderIn, db: Db, current: Manager
) -> ManagedModuleOut:
    return _full(db, manage.order_questions(db, current, module_id, body.ids))


# --- Prerequisites and paths (slice 7.5) ---------------------------------------------------------


@router.put("/learning/modules/{module_id}/prerequisites")
def set_prerequisites(
    module_id: uuid.UUID, body: PrerequisitesIn, db: Db, current: Manager
) -> ManagedModuleOut:
    """Exactly these modules come before this one. Two modules cannot build on each other."""
    paths.set_prerequisites(db, current, module_id, body.ids)
    return _full(db, manage.get(db, module_id))


@router.get("/learning/manage/paths")
def list_managed_paths(db: Db, _: Manager) -> list[ManagedPathOut]:
    """Every path, drafts and archived ones too."""
    return [_path(path) for path in paths.list_managed(db)]


@router.post("/learning/paths", status_code=201)
def create_path(body: PathIn, db: Db, current: Manager) -> ManagedPathOut:
    """Starts as a draft. Publish it with `PATCH` and `status`."""
    return _path(paths.create_path(db, current, body.title, body.description, body.module_ids))


@router.patch("/learning/paths/{path_id}")
def update_path(path_id: uuid.UUID, body: PathPatch, db: Db, current: Manager) -> ManagedPathOut:
    """`409 PATH_EMPTY` when it is published without a published module."""
    return _path(paths.update_path(db, current, path_id, body.model_dump(exclude_unset=True)))
