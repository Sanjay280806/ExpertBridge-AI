"""Announcements (slice 6.5): shown on every home page and sent once as a notification.

An announcement that starts now is sent at once. One that starts later is sent by the scheduled
job (`publish_due`), which runs every few minutes. Withdrawing hides it, and an edit after it went
out changes only what the home page shows.
"""

import uuid
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError, not_found
from app.models import Announcement, User, utcnow
from app.services import audit, notifications
from app.services.auth import CurrentUser


def _invalid(field: str, message: str) -> AppError:
    return AppError(422, "VALIDATION_ERROR", message, [{"field": field, "message": message}])


def _check_dates(starts_at: datetime, ends_at: datetime | None) -> None:
    if ends_at is not None and ends_at <= starts_at:
        raise _invalid("ends_at", "The end must come after the start.")
    if ends_at is not None and ends_at <= utcnow():
        raise _invalid("ends_at", "The end must be in the future.")


def current(db: Session, now: datetime | None = None) -> list[Announcement]:
    """What every signed-in person sees now, newest first."""
    now = now or utcnow()
    return list(
        db.scalars(
            select(Announcement)
            .options(selectinload(Announcement.created_by))
            .where(
                Announcement.withdrawn_at.is_(None),
                Announcement.starts_at <= now,
                or_(Announcement.ends_at.is_(None), Announcement.ends_at > now),
            )
            .order_by(Announcement.starts_at.desc())
        )
    )


def every(db: Session) -> list[Announcement]:
    """For administrators: also scheduled, ended and withdrawn ones."""
    return list(
        db.scalars(
            select(Announcement)
            .options(selectinload(Announcement.created_by))
            .order_by(Announcement.starts_at.desc(), Announcement.created_at.desc())
        )
    )


def status_of(announcement: Announcement, now: datetime | None = None) -> str:
    now = now or utcnow()
    if announcement.withdrawn_at:
        return "withdrawn"
    if announcement.starts_at > now:
        return "scheduled"
    if announcement.ends_at and announcement.ends_at <= now:
        return "ended"
    return "showing"


def _send(db: Session, announcement: Announcement) -> None:
    """Every active person, except the author; each person's notification choices apply."""
    everyone = db.scalars(select(User.id).where(User.is_active))
    notifications.create(
        db,
        actor_id=announcement.created_by_user_id or uuid.uuid4(),
        recipients=list(everyone),
        type_="announcement",
        title=announcement.title,
        body="A new announcement for everyone. It is on your home page.",
        target_type="announcement",
        target_id=announcement.id,
    )
    announcement.notified_at = utcnow()


def create(
    db: Session,
    current_user: CurrentUser,
    *,
    title: str,
    body: str,
    starts_at: datetime | None,
    ends_at: datetime | None,
) -> Announcement:
    now = utcnow()
    # A start in the past means now, so nobody can back-date an announcement.
    starts = now if starts_at is None or starts_at <= now else starts_at
    _check_dates(starts, ends_at)
    announcement = Announcement(
        title=title,
        body=body,
        starts_at=starts,
        ends_at=ends_at,
        created_by_user_id=current_user.id,
    )
    db.add(announcement)
    db.flush()
    if announcement.starts_at <= now:
        _send(db, announcement)
    audit.record(db, "announcement.created", "announcement", announcement.id, current_user.id)
    db.commit()
    return announcement


def _one(db: Session, announcement_id: uuid.UUID) -> Announcement:
    announcement = db.scalar(
        select(Announcement).where(Announcement.id == announcement_id).with_for_update()
    )
    if announcement is None:
        raise not_found("announcement")
    return announcement


def update(
    db: Session, current_user: CurrentUser, announcement_id: uuid.UUID, changes: dict
) -> Announcement:
    """Title, text and end can change. A start can change only before it went out."""
    announcement = _one(db, announcement_id)
    if announcement.withdrawn_at:
        raise AppError(409, "ANNOUNCEMENT_WITHDRAWN", "A withdrawn announcement cannot change.")
    if "starts_at" in changes and announcement.notified_at:
        raise _invalid("starts_at", "It has started already, so its start cannot change.")
    starts = changes.get("starts_at", announcement.starts_at)
    ends = changes.get("ends_at", announcement.ends_at)
    if "starts_at" in changes or "ends_at" in changes:
        _check_dates(starts, ends)
    changed = sorted(key for key, value in changes.items() if getattr(announcement, key) != value)
    for key in changed:
        setattr(announcement, key, changes[key])
    if changed:
        audit.record(
            db,
            "announcement.updated",
            "announcement",
            announcement.id,
            current_user.id,
            fields=changed,
        )
    db.commit()
    return announcement


def withdraw(db: Session, current_user: CurrentUser, announcement_id: uuid.UUID) -> Announcement:
    announcement = _one(db, announcement_id)
    if not announcement.withdrawn_at:
        announcement.withdrawn_at = utcnow()
        audit.record(db, "announcement.withdrawn", "announcement", announcement.id, current_user.id)
    db.commit()
    return announcement


def publish_due(db: Session) -> int:
    """Sends the announcements whose start has come. Run by the scheduled job."""
    now = utcnow()
    due = db.scalars(
        select(Announcement)
        .where(
            Announcement.notified_at.is_(None),
            Announcement.withdrawn_at.is_(None),
            Announcement.starts_at <= now,
            or_(Announcement.ends_at.is_(None), Announcement.ends_at > now),
        )
        .with_for_update(skip_locked=True)
    ).all()
    for announcement in due:
        _send(db, announcement)
    db.commit()
    return len(due)
