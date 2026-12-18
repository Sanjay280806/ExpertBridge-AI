"""Optional before and after confidence checks for modules and resolved tickets (slice 5.7, D19).

Off until an administrator switches them on, because the spec collects them only where the
organisation chooses. Answers belong to the person: never shared, never used to judge them.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import conflict, not_found
from app.models import ConfidenceCheck, LearningEnrollment, LearningModule, Ticket, utcnow
from app.services import audit, settings
from app.services.auth import CurrentUser

FINISHED_TICKET = ("resolved", "closed")


def enabled(db: Session) -> bool:
    return bool(settings.get(db, settings.CONFIDENCE_CHECKS))


def own(db: Session, current: CurrentUser) -> list[ConfidenceCheck]:
    """Only your own, newest first."""
    return list(
        db.scalars(
            select(ConfidenceCheck)
            .where(ConfidenceCheck.user_id == current.id)
            .order_by(ConfidenceCheck.created_at.desc(), ConfidenceCheck.id)
        )
    )


def titles(db: Session, items: list[ConfidenceCheck]) -> dict[uuid.UUID, str]:
    """What each answer was about: the module's title, or the ticket's number and title."""
    modules = {i.subject_id for i in items if i.subject_type == "module"}
    tickets = {i.subject_id for i in items if i.subject_type == "ticket"}
    found: dict[uuid.UUID, str] = {}
    if modules:
        for module_id, title in db.execute(
            select(LearningModule.id, LearningModule.title).where(LearningModule.id.in_(modules))
        ):
            found[module_id] = title
    if tickets:
        for ticket_id, number, title in db.execute(
            select(Ticket.id, Ticket.ticket_number, Ticket.title).where(Ticket.id.in_(tickets))
        ):
            found[ticket_id] = f"{number} {title}"
    return found


def _check_subject(
    db: Session, current: CurrentUser, subject_type: str, subject_id: uuid.UUID, stage: str
) -> None:
    if subject_type == "module":
        enrollment = db.scalar(
            select(LearningEnrollment).where(
                LearningEnrollment.user_id == current.id,
                LearningEnrollment.module_id == subject_id,
            )
        )
        if enrollment is None:
            raise not_found("module")
        if stage == "after" and enrollment.status != "completed":
            raise conflict("NOT_FINISHED", "Answer this after you complete the module.")
        return
    ticket = db.get(Ticket, subject_id)
    # Only the person who asked; for anyone else the ticket does not exist.
    if ticket is None or ticket.created_by_user_id != current.id:
        raise not_found("ticket")
    if ticket.status not in FINISHED_TICKET:
        raise conflict("NOT_FINISHED", "Answer this once the ticket is resolved.")


def record(
    db: Session,
    current: CurrentUser,
    *,
    subject_type: str,
    subject_id: uuid.UUID,
    stage: str,
    rating: int,
) -> ConfidenceCheck:
    if not enabled(db):
        raise conflict("CONFIDENCE_CHECKS_OFF", "Confidence checks are switched off.")
    _check_subject(db, current, subject_type, subject_id, stage)
    item = ConfidenceCheck(
        user_id=current.id,
        subject_type=subject_type,
        subject_id=subject_id,
        stage=stage,
        rating=rating,
        created_at=utcnow(),
    )
    db.add(item)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise conflict("ALREADY_ANSWERED", "You already answered this one.") from None
    # The rating itself is not audited: it is the person's own.
    audit.record(
        db, "learning.confidence_checked", subject_type, subject_id, current.id, stage=stage
    )
    db.commit()
    return item
