"""Learning paths and prerequisites (slice 7.5, spec §7.11).

A path is a list of modules in a recommended order. A prerequisite says that one module builds on
another. Both are advice: nobody is ever kept from starting a module.

Progress in a path follows from the modules a person completed, so nothing about them is stored
with the path. Which path fits is decided by plain rules from their own skills, and each says why.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError, conflict, not_found
from app.models import (
    LearningModule,
    LearningPath,
    LearningPathStep,
    ModulePrerequisite,
    utcnow,
)
from app.services import audit
from app.services.auth import CurrentUser
from app.services.learning import rules, service
from app.services.learning.service import ModuleView

_TITLE_TAKEN = "Another path already has this title."
# One number for this lock, so that two changes at once cannot make a circle between them.
_PREREQUISITE_LOCK = 7005


def _invalid(field: str, message: str) -> AppError:
    return AppError(422, "VALIDATION_ERROR", message, [{"field": field, "message": message}])


# --- Prerequisites -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Prerequisite:
    module: LearningModule
    completed: bool


def prerequisites_of(db: Session, current: CurrentUser, module_id: uuid.UUID) -> list[Prerequisite]:
    """For the learner: published modules only, since they cannot open the others."""
    modules = [item for item in _before(db, module_id) if item.status == "published"]
    done = completed_ids(db, current)
    return [Prerequisite(module, module.id in done) for module in modules]


def _before(db: Session, module_id: uuid.UUID) -> list[LearningModule]:
    return list(
        db.scalars(
            select(LearningModule)
            .join(ModulePrerequisite, ModulePrerequisite.prerequisite_id == LearningModule.id)
            .where(ModulePrerequisite.module_id == module_id)
            .order_by(LearningModule.title)
        )
    )


def managed_prerequisites(db: Session, module_id: uuid.UUID) -> list[LearningModule]:
    """For learning managers: in every status."""
    return _before(db, module_id)


def completed_ids(db: Session, current: CurrentUser) -> set[uuid.UUID]:
    return {
        view.module.id
        for view in service.own_modules(db, current)
        if view.enrollment and view.enrollment.status == "completed"
    }


def set_prerequisites(
    db: Session, current: CurrentUser, module_id: uuid.UUID, ids: list[uuid.UUID]
) -> None:
    """Exactly these modules come before this one. A circle is refused: nobody could start it."""
    db.execute(select(func.pg_advisory_xact_lock(_PREREQUISITE_LOCK)))
    module = db.get(LearningModule, module_id)
    if module is None:
        raise not_found("module")
    wanted = list(dict.fromkeys(ids))
    if module_id in wanted:
        raise _invalid("ids", "A module cannot come before itself.")
    found = {
        item.id: item
        for item in db.scalars(select(LearningModule).where(LearningModule.id.in_(wanted)))
    }
    if len(found) != len(wanted):
        raise _invalid("ids", "One of these modules does not exist.")
    graph = service.prerequisite_map(db)
    for prerequisite_id in wanted:
        if _leads_to(graph, prerequisite_id, module_id):
            raise _invalid(
                "ids", f"{found[prerequisite_id].title} already builds on {module.title}."
            )
    db.execute(delete(ModulePrerequisite).where(ModulePrerequisite.module_id == module_id))
    db.add_all(ModulePrerequisite(module_id=module_id, prerequisite_id=item) for item in wanted)
    module.updated_at = utcnow()
    audit.record(
        db,
        "learning.prerequisites_changed",
        "learning_module",
        module_id,
        current.id,
        count=len(wanted),
    )
    db.commit()


def _leads_to(graph: dict[uuid.UUID, list[uuid.UUID]], start: uuid.UUID, target: uuid.UUID) -> bool:
    seen, waiting = set(), [start]
    while waiting:
        node = waiting.pop()
        if node == target:
            return True
        if node not in seen:
            seen.add(node)
            waiting += graph.get(node, [])
    return False


# --- Paths for the learner ---------------------------------------------------------------------


@dataclass(frozen=True)
class Step:
    view: ModuleView
    # Titles of modules to complete first that the person has not completed yet.
    first: tuple[str, ...]

    @property
    def completed(self) -> bool:
        return bool(self.view.enrollment and self.view.enrollment.status == "completed")


@dataclass(frozen=True)
class PathView:
    path: LearningPath
    steps: list[Step]
    # Why this path may fit, from the person's own skills. Empty when nothing speaks for it.
    reasons: list[str]

    @property
    def completed_steps(self) -> int:
        return sum(step.completed for step in self.steps)

    @property
    def started(self) -> bool:
        return any(step.view.enrollment for step in self.steps)

    @property
    def next_step(self) -> Step | None:
        """The first module not completed, in the order of the path."""
        return next((step for step in self.steps if not step.completed), None)


def _published(db: Session):
    return (
        select(LearningPath)
        .where(LearningPath.status == "published")
        .options(selectinload(LearningPath.steps))
    )


def list_paths(db: Session, current: CurrentUser) -> list[PathView]:
    """Started paths first, then those with the most reasons, then by title. Completed ones last."""
    views = _path_views(db, current, list(db.scalars(_published(db))))
    return sorted(
        views,
        key=lambda item: (
            item.next_step is None,
            not item.started,
            -len(item.reasons),
            item.path.title,
        ),
    )


def get_path(db: Session, current: CurrentUser, path_id: uuid.UUID) -> PathView:
    views = _path_views(
        db, current, list(db.scalars(_published(db).where(LearningPath.id == path_id)))
    )
    if not views:
        raise not_found("learning path")
    return views[0]


def _path_views(db: Session, current: CurrentUser, paths: list[LearningPath]) -> list[PathView]:
    """Steps that are not published any more are left out, and so is a path without any step."""
    modules = {view.module.id: view for view in service.list_modules(db, current)}
    graph = service.prerequisite_map(db)
    done = completed_ids(db, current)
    skills = service.list_skills(db, current)
    found = []
    for path in paths:
        steps = [
            Step(
                modules[step.module_id],
                tuple(
                    modules[item].module.title
                    for item in graph.get(step.module_id, [])
                    if item in modules and item not in done
                ),
            )
            for step in path.steps
            if step.module_id in modules
        ]
        if steps:
            found.append(PathView(path, steps, _reasons(steps, skills)))
    return found


def _reasons(steps: list[Step], skills: list) -> list[str]:
    """The same signals as recommendations: a chosen skill, or a level below the target."""
    taught = {step.view.module.skill_id for step in steps if not step.completed}
    reasons = []
    for skill, own in skills:
        if skill.id not in taught:
            continue
        level, target = service.current_level(own), service.target_of(skill, own)
        if own and own.is_learning_goal:
            reasons.append(f"It teaches {skill.name}, which you chose as a skill to develop.")
        elif level is not None and level < target:
            reasons.append(
                f"It teaches {skill.name}: you are at {rules.level_text(level)}, and the target "
                f"is {rules.level_text(target)}."
            )
    return reasons


# --- Paths for learning managers ---------------------------------------------------------------


def list_managed(db: Session) -> list[LearningPath]:
    return list(
        db.scalars(
            select(LearningPath)
            .options(
                selectinload(LearningPath.steps)
                .joinedload(LearningPathStep.module)
                .joinedload(LearningModule.skill)
            )
            .order_by(LearningPath.title)
            .execution_options(populate_existing=True)
        )
    )


def get_managed(db: Session, path_id: uuid.UUID) -> LearningPath:
    for path in list_managed(db):
        if path.id == path_id:
            return path
    raise not_found("learning path")


def create_path(
    db: Session, current: CurrentUser, title: str, description: str, module_ids: list[uuid.UUID]
) -> LearningPath:
    """Always a draft, which only learning managers see."""
    _check_title(db, title, None)
    path = LearningPath(
        title=title, description=description, status="draft", created_by_user_id=current.id
    )
    db.add(path)
    db.flush()
    _set_steps(db, path, module_ids)
    audit.record(db, "learning.path_created", "learning_path", path.id, current.id)
    _save(db)
    return get_managed(db, path.id)


def update_path(
    db: Session, current: CurrentUser, path_id: uuid.UUID, fields: dict
) -> LearningPath:
    path = db.scalar(select(LearningPath).where(LearningPath.id == path_id).with_for_update())
    if path is None:
        raise not_found("learning path")
    if "title" in fields:
        _check_title(db, fields["title"], path.id)
        path.title = fields["title"]
    if "description" in fields:
        path.description = fields["description"]
    if "module_ids" in fields:
        _set_steps(db, path, fields["module_ids"])
    path.status = fields.get("status", path.status)
    if path.status == "published":
        _check_publishable(db, path)
    path.updated_at = utcnow()
    audit.record(
        db, "learning.path_updated", "learning_path", path.id, current.id, fields=sorted(fields)
    )
    _save(db)
    return get_managed(db, path.id)


def _check_title(db: Session, title: str, own_id: uuid.UUID | None) -> None:
    query = select(func.count()).select_from(LearningPath).where(LearningPath.title == title)
    if own_id is not None:
        query = query.where(LearningPath.id != own_id)
    if db.scalar(query):
        raise conflict("NAME_TAKEN", _TITLE_TAKEN)


def _save(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("NAME_TAKEN", _TITLE_TAKEN) from exc


def _set_steps(db: Session, path: LearningPath, module_ids: list[uuid.UUID]) -> None:
    """Exactly these modules, in this order. A module may not come before one it builds on."""
    wanted = list(dict.fromkeys(module_ids))
    titles = dict(
        db.execute(
            select(LearningModule.id, LearningModule.title).where(LearningModule.id.in_(wanted))
        ).all()
    )
    if len(titles) != len(wanted):
        raise _invalid("module_ids", "One of these modules does not exist.")
    graph = service.prerequisite_map(db)
    place = {module_id: position for position, module_id in enumerate(wanted)}
    for module_id in wanted:
        for earlier in graph.get(module_id, []):
            if place.get(earlier, -1) > place[module_id]:
                raise _invalid(
                    "module_ids",
                    f"Put {titles[earlier]} before {titles[module_id]}, which builds on it.",
                )
    db.execute(delete(LearningPathStep).where(LearningPathStep.path_id == path.id))
    db.add_all(
        LearningPathStep(path_id=path.id, module_id=module_id, position=position)
        for module_id, position in place.items()
    )
    db.flush()


def _check_publishable(db: Session, path: LearningPath) -> None:
    usable = db.scalar(
        select(func.count())
        .select_from(LearningPathStep)
        .join(LearningModule, LearningModule.id == LearningPathStep.module_id)
        .where(LearningPathStep.path_id == path.id, LearningModule.status == "published")
    )
    if not usable:
        raise conflict("PATH_EMPTY", "Add at least one published module before publishing.")
