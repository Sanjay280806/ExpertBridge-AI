"""Choosing a new password with a single-use link (slice 6.2, spec §7.1, decision D22).

Without email (slice 7.7), or for someone whom email cannot reach:

1. Someone who forgot their password asks on the sign-in page. The answer is the same whether or
   not the email belongs to an account. For an active account, administrators are told in the
   application, at most once an hour per person.
2. An administrator issues a reset link and passes it on. Issuing is audited.
3. The link works once and expires. Using it ends every session of the person, withdraws their
   other links, and tells them in the application that their password was changed.

With email, the person gets the link themselves and administrators are not asked. If the email
cannot be sent, administrators are told after all.

Demo accounts keep their public password, so they cannot be reset.
"""

import secrets
import uuid
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import session_scope
from app.core.errors import AppError, conflict, not_found
from app.core.permissions import Permission
from app.core.rate_limit import check_rate_limit, reset_rate_limit
from app.core.security import hash_password, password_reset_hash
from app.models import AuditLog, PasswordReset, User, utcnow
from app.services import audit, email, notifications
from app.services.auth import CurrentUser, is_demo_account
from app.services.people import who_may
from app.services.people_admin import end_sessions

RESET_PATH = "/reset-password/"
# Administrators hear about one request per person an hour, however often it is sent.
_REQUEST_QUIET = timedelta(hours=1)
# An email can get lost, so a new one may be asked for sooner.
_EMAIL_QUIET = timedelta(minutes=5)
REQUEST_ACTION = "auth.password_reset_requested"


def _limits(email: str, client: str) -> None:
    limit = get_settings().rate_limit_login_per_minute
    check_rate_limit("password-reset", email, limit)
    check_rate_limit("login-client", client, limit * 12)


def request(db: Session, address: str, client: str) -> None:
    """Always returns nothing, so the answer does not reveal which accounts exist."""
    address = address.strip().lower()
    _limits(address, client)
    user = db.scalar(select(User).where(User.email == address))
    if user is None or not user.is_active or is_demo_account(user.email):
        return
    by_email = email.can_reach(user.email)
    since = utcnow() - (_EMAIL_QUIET if by_email else _REQUEST_QUIET)
    recent = db.scalar(
        select(func.count()).where(
            AuditLog.action == REQUEST_ACTION,
            AuditLog.entity_id == user.id,
            AuditLog.created_at > since,
        )
    )
    if recent:
        return
    audit.record(db, REQUEST_ACTION, "user", user.id, None)
    if by_email:
        db.commit()
        # Afterwards, so that the time this takes does not show that the account exists.
        email.in_background(_email_link, user.id)
        return
    _tell_admins(db, user)
    db.commit()


def _email_link(user_id: uuid.UUID) -> None:
    """Earlier links keep working until one is used: otherwise anyone who knows the address could
    make a link useless that an administrator just passed on."""
    with session_scope() as db:
        user = db.get(User, user_id)
        if user is None or not user.is_active:
            return
        reset, token = _new_reset(user.id, None)
        db.add(reset)
        db.flush()
        audit.record(db, "password_reset.emailed", "user", user.id, None, reset_id=str(reset.id))
        db.commit()
        if not email.send_reset_link(user.email, user.name, f"{RESET_PATH}{token}"):
            reset.revoked_at = utcnow()
            _tell_admins(db, user)
            db.commit()


def _tell_admins(db: Session, user: User) -> None:
    admins = db.scalars(who_may(Permission.MANAGE_USERS).with_only_columns(User.id)).all()
    notifications.create(
        db,
        actor_id=user.id,
        recipients=admins,
        type_="password_reset_requested",
        title="Password reset requested",
        body=f"{user.name} asked for a new password. If you can confirm it was them, issue a "
        "reset link on the People page and pass it on.",
        target_type="user",
        target_id=user.id,
    )


def _new_reset(user_id: uuid.UUID, issued_by: uuid.UUID | None) -> tuple[PasswordReset, str]:
    """The record, and the token that only the link holds."""
    token = secrets.token_urlsafe(32)
    now = utcnow()
    reset = PasswordReset(
        user_id=user_id,
        token_hash=password_reset_hash(token),
        issued_by_user_id=issued_by,
        created_at=now,
        expires_at=now + timedelta(hours=get_settings().password_reset_expire_hours),
    )
    return reset, token


def _open(query):
    return query.where(
        PasswordReset.used_at.is_(None),
        PasswordReset.revoked_at.is_(None),
        PasswordReset.expires_at > utcnow(),
    )


def _withdraw_open(db: Session, user_id: uuid.UUID, keep: uuid.UUID | None = None) -> None:
    query = update(PasswordReset).where(
        PasswordReset.user_id == user_id,
        PasswordReset.used_at.is_(None),
        PasswordReset.revoked_at.is_(None),
    )
    if keep is not None:
        query = query.where(PasswordReset.id != keep)
    db.execute(query.values(revoked_at=utcnow()))


def issue(db: Session, current: CurrentUser, user_id: uuid.UUID) -> tuple[PasswordReset, str]:
    """Returns the reset and its link. The link is shown once and never stored."""
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise not_found("person")
    if is_demo_account(user.email):
        raise AppError(
            403,
            "DEMO_PASSWORD_FIXED",
            "Demo accounts keep their password, so that the sign-in details stay correct.",
        )
    if not user.is_active:
        raise conflict(
            "USER_INACTIVE", "This account is deactivated. Reactivate it before resetting."
        )
    # Only the newest link works.
    _withdraw_open(db, user.id)
    reset, token = _new_reset(user.id, current.id)
    db.add(reset)
    db.flush()
    audit.record(db, "password_reset.issued", "user", user.id, current.id, reset_id=str(reset.id))
    db.commit()
    db.refresh(reset)
    return reset, f"{RESET_PATH}{token}"


def _no_reset() -> AppError:
    # One message for every reason, so a guessed link reveals nothing.
    return AppError(
        404,
        "RESET_LINK_INVALID",
        "This reset link does not work. It may have expired or been used already. "
        "Ask an administrator for a new one.",
    )


def find(db: Session, token: str, *, lock: bool = False) -> PasswordReset:
    query = _open(
        select(PasswordReset).where(PasswordReset.token_hash == password_reset_hash(token))
    )
    if lock:
        query = query.with_for_update()
    reset = db.scalar(query)
    if reset is None or not reset.user.is_active:
        raise _no_reset()
    return reset


def use(db: Session, token: str, password: str, client: str) -> None:
    """Sets the new password and signs the person out everywhere, including this browser."""
    check_rate_limit("login-client", client, get_settings().rate_limit_login_per_minute * 12)
    reset = find(db, token, lock=True)
    user = db.scalar(select(User).where(User.id == reset.user_id).with_for_update())
    user.password_hash = hash_password(password)
    reset.used_at = utcnow()
    _withdraw_open(db, user.id, keep=reset.id)
    ended = end_sessions(db, user.id)
    audit.record(
        db,
        "password_reset.used",
        "user",
        user.id,
        user.id,
        reset_id=str(reset.id),
        sessions_ended=ended,
    )
    notifications.create(
        db,
        # Told by the administrator who issued the link, since nobody is told of their own change.
        actor_id=reset.issued_by_user_id or uuid.UUID(int=0),
        recipients=[user.id],
        type_="password_changed",
        title="Your password was changed",
        body="Your password was changed with a reset link, and you were signed out everywhere. "
        "If this was not you, tell an administrator at once.",
        target_type="user",
        target_id=user.id,
    )
    db.commit()
    # Earlier failed attempts should not keep the person from signing in now.
    reset_rate_limit("login", user.email)
