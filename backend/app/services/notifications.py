"""In-app notifications: writing them, and reading your own (slice 3.8, spec section 7.12).

What a notification says is decided in `tickets/notices.py`, `article_notices.py` and `feedback.py`.
This module knows nothing about tickets or articles, so later slices can use it for learning and
sessions.
"""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core import live
from app.core.errors import not_found
from app.models import Notification, NotificationPreference, User, utcnow
from app.services import email
from app.services.auth import CurrentUser


@dataclass(frozen=True)
class Preference:
    key: str
    label: str
    description: str
    enabled: bool
    # Also by email. `None` while the application does not send email (slice 7.7).
    email: bool | None = None


# The choices on the preferences page, in the order shown. One for every type in the model.
CHOICES: dict[str, tuple[str, str]] = {
    "ticket_assigned": (
        "Tickets given to you",
        "For mentors: a ticket is sent or passed on to you.",
    ),
    "ticket_urgent": (
        "Urgent tickets in the queue",
        "For mentors who take requests: an urgent ticket waits for any mentor.",
    ),
    "ticket_reply": ("Replies", "The other person on a ticket writes a reply."),
    "ticket_information_requested": (
        "Requests for information",
        "Your mentor needs to know more before they can go on.",
    ),
    "ticket_status_changed": (
        "Status changes",
        "Someone claims, accepts, declines, passes on, closes, cancels or rejects a ticket.",
    ),
    "ticket_resolved": ("Resolutions", "A mentor resolves your ticket."),
    "ticket_reopened": ("Reopened tickets", "A resolved or closed ticket is opened again."),
    "article_submitted": (
        "Articles to review",
        "For reviewers: somebody sends an article for review.",
    ),
    "article_reviewed": (
        "Decisions on your articles",
        "For authors and owners: approved, sent back, rejected, archived or restored.",
    ),
    "article_assigned": (
        "Articles given to you",
        "For mentors, reviewers and administrators: you are the new owner of an article.",
    ),
    "article_flagged": (
        "Reported articles",
        "For owners and reviewers: a reader reports an article as outdated or incorrect.",
    ),
    "answer_reviewed": (
        "AI answers you reported",
        "A reviewer checks an AI answer that you reported.",
    ),
    "learning_assigned": (
        "Learning from your mentor",
        "Your mentor or an administrator recommends or assigns a learning module to you.",
    ),
    "mentor_request_received": (
        "Requests to mentor",
        "For mentors: a junior asks you to become their mentor.",
    ),
    "mentor_request_accepted": (
        "Accepted mentor requests",
        "A mentor accepts your request and becomes your mentor.",
    ),
    "mentor_request_declined": (
        "Declined mentor requests",
        "A mentor declines your request. The reason is on the Find a mentor page.",
    ),
    "password_reset_requested": (
        "Password reset requests",
        "For administrators: someone asks for a new password on the sign-in page.",
    ),
    "password_changed": (
        "Password changes",
        "Your password was changed with a reset link, so you know if it was not you.",
    ),
    "mentor_assigned": (
        "Your new mentor",
        "An administrator chooses your mentor.",
    ),
    "mentee_assigned": (
        "New mentees",
        "For mentors: an administrator makes you the mentor of a junior.",
    ),
    "announcement": (
        "Announcements",
        "News for everyone from the administrators. It also stays on your home page.",
    ),
    "session_requested": (
        "Requests for a session",
        "For mentors: a junior asks for a mentoring session.",
    ),
    "session_proposed": (
        "Another time for a session",
        "Your mentor proposes another time. Accept it or cancel the session.",
    ),
    "session_confirmed": ("Confirmed sessions", "The time of a mentoring session is agreed."),
    "session_declined": ("Declined sessions", "A mentor declines your request for a session."),
    "session_cancelled": ("Cancelled sessions", "The other person cancels a mentoring session."),
}

# Sent by email too unless the person chooses otherwise (slice 7.7): what somebody waits for, or
# what concerns the safety of the account. Everything else is sent only to people who ask for it.
EMAIL_BY_DEFAULT = frozenset(
    {
        "ticket_assigned",
        "ticket_information_requested",
        "ticket_resolved",
        "mentor_request_received",
        "password_reset_requested",
        "password_changed",
        "session_requested",
        "session_proposed",
        "session_confirmed",
        "session_declined",
        "session_cancelled",
    }
)


# --- Writing -----------------------------------------------------------------------------------


def create(
    db: Session,
    *,
    actor_id: uuid.UUID,
    recipients: Iterable[uuid.UUID],
    type_: str,
    title: str,
    body: str,
    target_type: str,
    target_id: uuid.UUID,
) -> None:
    """One notification for each recipient, saved together with the change it is about.

    Left out: the person who made the change, people whose account is not active, and people who
    switched this type off. Two mentions of the same person give one notification.
    """
    others = set(recipients) - {actor_id}
    if not others:
        return
    switched_off = select(NotificationPreference.user_id).where(
        NotificationPreference.preference_key == type_, NotificationPreference.enabled.is_(False)
    )
    wanted = db.execute(
        select(User.id, User.email).where(
            User.id.in_(others), User.is_active, User.id.not_in(switched_off)
        )
    ).all()
    by_email = _wants_email(db, type_, wanted)
    now = utcnow()
    db.add_all(
        Notification(
            recipient_user_id=user_id,
            type=type_,
            title=title,
            body=body,
            target_type=target_type,
            target_id=target_id,
            created_at=now,
            email_status="pending" if user_id in by_email else None,
        )
        for user_id, _ in wanted
    )
    live.tell(db, "notifications", [user_id for user_id, _ in wanted])
    if by_email:
        email.send_soon(db)


def _wants_email(db: Session, type_: str, people: Iterable[tuple]) -> set[uuid.UUID]:
    """Who also gets this by email: their own choice, or else the default of the type."""
    reachable = {user_id for user_id, address in people if email.can_reach(address)}
    if not reachable:
        return set()
    chosen = dict(
        db.execute(
            select(NotificationPreference.user_id, NotificationPreference.email).where(
                NotificationPreference.preference_key == type_,
                NotificationPreference.user_id.in_(reachable),
                NotificationPreference.email.is_not(None),
            )
        ).all()
    )
    return {person for person in reachable if chosen.get(person, type_ in EMAIL_BY_DEFAULT)}


# --- Reading your own --------------------------------------------------------------------------


def list_own(
    db: Session, current: CurrentUser, limit: int, offset: int = 0, *, unread_only: bool = False
) -> tuple[list[Notification], int]:
    """Newest first, with the total for the same filter."""
    rule = Notification.recipient_user_id == current.id
    if unread_only:
        rule &= Notification.read_at.is_(None)
    total = db.scalar(select(func.count()).select_from(Notification).where(rule)) or 0
    items = db.scalars(
        select(Notification)
        .where(rule)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(items), total


def unread_count(db: Session, current: CurrentUser) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.recipient_user_id == current.id, Notification.read_at.is_(None))
        )
        or 0
    )


def mark_read(db: Session, current: CurrentUser, notification_id: uuid.UUID) -> Notification:
    """Reading twice is fine and keeps the first time. Someone else's is "not found"."""
    notification = db.scalar(
        select(Notification).where(
            Notification.id == notification_id, Notification.recipient_user_id == current.id
        )
    )
    if notification is None:
        raise not_found("notification")
    if notification.read_at is None:
        notification.read_at = utcnow()
        db.commit()
    return notification


def mark_all_read(db: Session, current: CurrentUser) -> int:
    """Returns how many were unread."""
    result = db.execute(
        update(Notification)
        .where(Notification.recipient_user_id == current.id, Notification.read_at.is_(None))
        .values(read_at=utcnow())
    )
    db.commit()
    return result.rowcount


# --- Preferences -------------------------------------------------------------------------------


def preferences(db: Session, current: CurrentUser) -> list[Preference]:
    """Every type, on unless the person switched it off."""
    rows = db.execute(
        select(
            NotificationPreference.preference_key,
            NotificationPreference.enabled,
            NotificationPreference.email,
        ).where(NotificationPreference.user_id == current.id)
    )
    saved = {key: (enabled, by_email) for key, enabled, by_email in rows}

    def wants_email(key: str) -> bool | None:
        if not email.can_reach(current.user.email):
            return None
        choice = saved.get(key, (True, None))[1]
        return key in EMAIL_BY_DEFAULT if choice is None else choice

    return [
        Preference(key, label, description, saved.get(key, (True, None))[0], wants_email(key))
        for key, (label, description) in CHOICES.items()
    ]


def set_preferences(
    db: Session,
    current: CurrentUser,
    changes: Mapping[str, bool],
    by_email: Mapping[str, bool] | None = None,
) -> list[Preference]:
    """Only the types given change. Notifications that already exist stay. A type that is switched
    off is not sent by email either: the email is a copy of the notification."""
    if by_email:
        statement = insert(NotificationPreference).values(
            [
                {"user_id": current.id, "preference_key": key, "enabled": True, "email": wanted}
                for key, wanted in by_email.items()
            ]
        )
        db.execute(
            statement.on_conflict_do_update(
                index_elements=["user_id", "preference_key"],
                set_={"email": statement.excluded.email},
            )
        )
        db.commit()
    if changes:
        # One statement, so that two open tabs saving at once cannot collide.
        statement = insert(NotificationPreference).values(
            [
                {"user_id": current.id, "preference_key": key, "enabled": enabled}
                for key, enabled in changes.items()
            ]
        )
        db.execute(
            statement.on_conflict_do_update(
                index_elements=["user_id", "preference_key"],
                set_={"enabled": statement.excluded.enabled},
            )
        )
        db.commit()
    return preferences(db, current)
