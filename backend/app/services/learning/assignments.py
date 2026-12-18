"""Mentors and administrators recommend or assign modules to learners (slice 5.6, spec §7.11).

Who may act for whom is decided here, on every request:

- a mentor only for juniors with an active mentor assignment to them;
- an administrator (`learning.manage`) for any active person.

Assigning never shows the learner's progress: that needs the learner's consent (slice 5.7).
"""

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError, conflict, not_found
from app.core.permissions import Permission
from app.models import LearningAssignment, LearningModule, MentorAssignment, User, utcnow
from app.services import audit, notifications
from app.services.auth import CurrentUser
from app.services.learning import rules
from app.services.learning.service import ModuleView, _views

KIND_TEXT = {"recommended": "Recommended", "assigned": "Assigned"}


def _is_admin(current: CurrentUser) -> bool:
    return current.can(Permission.MANAGE_LEARNING)


def _mentees(db: Session, mentor_id: uuid.UUID):
    return select(MentorAssignment.junior_user_id).where(
        MentorAssignment.mentor_user_id == mentor_id, MentorAssignment.active
    )


def learners(db: Session, current: CurrentUser) -> list[User]:
    """The people this person may recommend or assign to, by name."""
    query = (
        select(User)
        .where(User.is_active, User.id != current.id)
        .options(selectinload(User.team))
        .order_by(User.name)
    )
    if not _is_admin(current):
        query = query.where(User.id.in_(_mentees(db, current.id)))
    return list(db.scalars(query))


def _learner(db: Session, current: CurrentUser, user_id: uuid.UUID) -> User:
    """`403` for a person outside one's care, so a mentor learns nothing more about them."""
    if user_id == current.id:
        raise AppError(422, "SELF_ASSIGNMENT", "Choose another person. Your own learning is yours.")
    allowed = select(User).where(User.id == user_id, User.is_active)
    if not _is_admin(current):
        allowed = allowed.where(User.id.in_(_mentees(db, current.id)))
    learner = db.scalar(allowed)
    if learner is None:
        raise AppError(
            403,
            "NOT_YOUR_MENTEE",
            "You can only recommend or assign learning to juniors you mentor.",
        )
    return learner


def is_mentor_of(db: Session, mentor_id: uuid.UUID | None, junior_id: uuid.UUID) -> bool:
    if mentor_id is None:
        return False
    return (
        db.scalar(
            select(MentorAssignment.id).where(
                MentorAssignment.mentor_user_id == mentor_id,
                MentorAssignment.junior_user_id == junior_id,
                MentorAssignment.active,
            )
        )
        is not None
    )


def by_text(db: Session, assignment: LearningAssignment) -> str:
    """Who recommended or assigned it, as the learner knows them."""
    person = assignment.assigned_by
    if person is None:
        return "Someone who has left"
    if is_mentor_of(db, person.id, assignment.user_id):
        return f"Your mentor {person.name}"
    return person.name


def create(
    db: Session,
    current: CurrentUser,
    *,
    user_id: uuid.UUID,
    module_id: uuid.UUID,
    kind: str,
    note: str,
    due_date: date | None,
) -> LearningAssignment:
    learner = _learner(db, current, user_id)
    module = db.get(LearningModule, module_id)
    if module is None or module.status != "published":
        raise not_found("module")
    if due_date is not None and due_date < utcnow().date():
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Choose a date from today on.",
            [{"field": "due_date", "message": "Choose a date from today on."}],
        )
    assignment = LearningAssignment(
        user_id=learner.id,
        module_id=module.id,
        assigned_by_user_id=current.id,
        kind=kind,
        note=note.strip(),
        due_date=due_date,
        created_at=utcnow(),
    )
    db.add(assignment)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict(
            "ALREADY_ASSIGNED",
            f"{learner.name} already has {module.title} from you or someone else. "
            "Withdraw that first to change it.",
        ) from None
    db.refresh(assignment)
    who = by_text(db, assignment)
    notifications.create(
        db,
        actor_id=current.id,
        recipients=[learner.id],
        type_="learning_assigned",
        title=f"{KIND_TEXT[kind]}: {module.title}",
        body=f"{who} {'recommended' if kind == 'recommended' else 'assigned'} it to you.",
        target_type="learning_module",
        target_id=module.id,
    )
    audit.record(
        db,
        f"learning.{kind}",
        "learning_module",
        module.id,
        current.id,
        learner_id=str(learner.id),
    )
    db.commit()
    return assignment


def _open(query):
    return query.where(LearningAssignment.withdrawn_at.is_(None)).options(
        selectinload(LearningAssignment.module).selectinload(LearningModule.skill),
        selectinload(LearningAssignment.learner),
        selectinload(LearningAssignment.assigned_by),
    )


def given(db: Session, current: CurrentUser) -> list[LearningAssignment]:
    """Open ones this person made; an administrator sees every open one. Newest first."""
    query = _open(select(LearningAssignment))
    if not _is_admin(current):
        # Only while the junior is still theirs: a mentor who moved on no longer sees them.
        query = query.where(
            LearningAssignment.assigned_by_user_id == current.id,
            LearningAssignment.user_id.in_(_mentees(db, current.id)),
        )
    return list(
        db.scalars(query.order_by(LearningAssignment.created_at.desc(), LearningAssignment.id))
    )


def withdraw(db: Session, current: CurrentUser, assignment_id: uuid.UUID) -> None:
    """By the person who made it, or an administrator. Anyone else gets `404`."""
    assignment = db.get(LearningAssignment, assignment_id)
    if (
        assignment is None
        or assignment.withdrawn_at is not None
        or not (_is_admin(current) or assignment.assigned_by_user_id == current.id)
    ):
        raise not_found("assignment")
    assignment.withdrawn_at = utcnow()
    audit.record(
        db,
        "learning.assignment_withdrawn",
        "learning_assignment",
        assignment.id,
        current.id,
    )
    db.commit()


def mine(db: Session, current: CurrentUser) -> list[tuple[LearningAssignment, ModuleView]]:
    """The learner's own open ones for published modules, due soonest first, then newest."""
    rows = list(
        db.scalars(
            _open(select(LearningAssignment))
            .join(LearningModule, LearningModule.id == LearningAssignment.module_id)
            .where(LearningAssignment.user_id == current.id, LearningModule.status == "published")
            .order_by(
                LearningAssignment.due_date.asc().nulls_last(),
                LearningAssignment.created_at.desc(),
            )
        )
    )
    modules = db.scalars(
        select(LearningModule)
        .where(LearningModule.id.in_([row.module_id for row in rows]))
        .options(
            selectinload(LearningModule.lessons),
            selectinload(LearningModule.questions),
            selectinload(LearningModule.skill),
        )
    ).all()
    views = {view.module.id: view for view in _views(db, current, list(modules))}
    return [(row, views[row.module_id]) for row in rows]


def endorsements(
    db: Session, current: CurrentUser
) -> tuple[list[rules.Endorsement], set[uuid.UUID]]:
    """For the rules: modules recommended to the person, and modules assigned to them."""
    endorsed: list[rules.Endorsement] = []
    assigned: set[uuid.UUID] = set()
    for row in db.scalars(
        _open(select(LearningAssignment)).where(LearningAssignment.user_id == current.id)
    ):
        if row.kind == "assigned":
            assigned.add(row.module_id)
        else:
            endorsed.append(rules.Endorsement(row.module_id, by_text(db, row)))
    return endorsed, assigned
