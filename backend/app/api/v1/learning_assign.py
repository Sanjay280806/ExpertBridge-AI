"""Recommend or assign learning modules (slice 5.6).

Mentors act only for juniors they mentor; administrators for anyone. The rule is checked in
`services/learning/assignments.py` on every request. None of these routes shows a learner's
progress: that needs the learner's consent (slice 5.7).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.deps import Db, SignedIn, require
from app.core.permissions import Permission
from app.schemas import AssignmentGivenOut, AssignmentIn, AssignmentMineOut, LearnerOut
from app.services.auth import CurrentUser
from app.services.learning import assignments, present

router = APIRouter(tags=["learning"])

Assigner = Annotated[CurrentUser, Depends(require(Permission.ASSIGN_LEARNING))]


@router.get("/learning/learners")
def list_learners(db: Db, current: Assigner) -> list[LearnerOut]:
    """For a mentor, the juniors they mentor; for an administrator, every active person."""
    return [present.learner(user) for user in assignments.learners(db, current)]


@router.get("/learning/assignments")
def list_given(db: Db, current: Assigner) -> list[AssignmentGivenOut]:
    """Open recommendations and assignments: your own, or every one for an administrator."""
    return [present.given(item) for item in assignments.given(db, current)]


@router.post("/learning/assignments", status_code=201)
def create_assignment(body: AssignmentIn, db: Db, current: Assigner) -> AssignmentGivenOut:
    """The learner is notified. A second open one for the same module gives `409`."""
    item = assignments.create(
        db,
        current,
        user_id=body.user_id,
        module_id=body.module_id,
        kind=body.kind,
        note=body.note,
        due_date=body.due_date,
    )
    return present.given(item)


@router.delete("/learning/assignments/{assignment_id}", status_code=204)
def withdraw_assignment(assignment_id: uuid.UUID, db: Db, current: Assigner) -> Response:
    """By the person who made it, or an administrator. The record is kept."""
    assignments.withdraw(db, current, assignment_id)
    return Response(status_code=204)


@router.get("/learning/assignments/me")
def my_assignments(db: Db, current: SignedIn) -> list[AssignmentMineOut]:
    """Modules recommended or assigned to you, with your own progress and who sent them."""
    return present.mine(db, current)
