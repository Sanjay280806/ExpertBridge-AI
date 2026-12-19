"""Pieces shared by personal and organisation analytics."""

from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.orm import Session

from app.models import Ticket, TicketEvent, utcnow

OPEN_STATUSES = ("submitted", "open", "assigned", "in_progress", "waiting_for_employee", "reopened")
DONE_STATUSES = ("resolved", "closed")

# The periods offered, in days.
PERIODS = {"30d": 30, "90d": 90, "365d": 365}


def since(period: str) -> datetime:
    return utcnow() - timedelta(days=PERIODS[period])


def submitted_at() -> Select:
    """When each ticket left the draft state: its first status change to anything but a draft.

    A subquery of (ticket_id, submitted_at). Tickets created straight away have that change at
    creation."""
    return (
        select(
            TicketEvent.ticket_id.label("ticket_id"),
            func.min(TicketEvent.created_at).label("submitted_at"),
        )
        .where(
            TicketEvent.event_type == "status_changed",
            TicketEvent.new_value_json["status"].astext != "draft",
        )
        .group_by(TicketEvent.ticket_id)
    )


def hours(interval: ColumnElement) -> ColumnElement:
    return func.extract("epoch", interval) / 3600.0


def average_hours(db: Session, query: Select) -> float | None:
    """The average of a one-column query of intervals, in hours with one decimal."""
    value = db.scalar(select(func.avg(hours(query.subquery().c[0]))))
    return round(float(value), 1) if value is not None else None


def median_hours(db: Session, query: Select) -> float | None:
    """The median of a one-column query of intervals, in hours with one decimal."""
    column = query.subquery().c[0]
    value = db.scalar(select(func.percentile_cont(0.5).within_group(hours(column))))
    return round(float(value), 1) if value is not None else None


def counts_by(db: Session, column: ColumnElement, *where: ColumnElement) -> dict[str, int]:
    return {
        str(key): int(n)
        for key, n in db.execute(
            select(column, func.count()).select_from(Ticket).where(*where).group_by(column)
        ).all()
    }
