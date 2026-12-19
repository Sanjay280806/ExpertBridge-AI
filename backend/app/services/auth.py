"""Signing in, signing out, and finding out who is making a request."""

import hmac
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import DEMO_DOMAIN, get_settings
from app.core.errors import AppError
from app.core.permissions import Permission, RoleName, permissions_for
from app.core.rate_limit import check_rate_limit, reset_rate_limit
from app.core.security import (
    hash_password,
    needs_rehash,
    new_refresh_secret,
    read_refresh_token,
    refresh_hash,
    verify_password,
)
from app.models import User, UserSession, utcnow
from app.services import audit


@dataclass(frozen=True)
class CurrentUser:
    """The signed-in user, as passed to every service."""

    user: User
    session_id: uuid.UUID
    roles: list[str]
    permissions: set[Permission]

    @property
    def id(self) -> uuid.UUID:
        return self.user.id

    def can(self, permission: Permission) -> bool:
        return permission in self.permissions


def is_demo_account(email: str) -> bool:
    return email.endswith(f"@{DEMO_DOMAIN}")


def _may_enter(user: User) -> bool:
    """The password of the demo accounts is public, so they are refused in production."""
    return user.is_active and not (get_settings().is_production and is_demo_account(user.email))


@dataclass(frozen=True)
class Tokens:
    """What the browser receives after signing in or refreshing.

    `refresh_secret` is None when the browser already holds the newest refresh token.
    """

    session: UserSession
    access_expires_at: datetime
    refresh_secret: str | None


# A second tab may refresh with the token that the first tab has just replaced.
_REFRESH_GRACE = timedelta(seconds=60)


def _access_until(session: UserSession) -> datetime:
    minutes = get_settings().access_token_expire_minutes
    return min(utcnow() + timedelta(minutes=minutes), session.expires_at)


def _new_refresh(session: UserSession) -> str:
    """Rotate: a new refresh token replaces the old one, and the session lasts longer."""
    settings = get_settings()
    now = utcnow()
    secret = new_refresh_secret()
    session.previous_refresh_hash = session.refresh_token_hash
    session.refresh_token_hash = refresh_hash(secret)
    session.refreshed_at = now
    session.expires_at = min(
        now + timedelta(minutes=settings.refresh_token_expire_minutes),
        session.created_at + timedelta(hours=settings.session_max_hours),
    )
    return secret


def login(db: Session, email: str, password: str, client: str) -> Tokens:
    settings = get_settings()
    email = email.strip().lower()
    limit = settings.rate_limit_login_per_minute
    check_rate_limit("login", email, limit)
    # A wider limit per network address slows down guessing across many accounts.
    check_rate_limit("login-client", client, limit * 12)

    user = db.scalar(select(User).where(User.email == email))
    password_ok = verify_password(password, user.password_hash if user else None)
    if user is None or not password_ok or not _may_enter(user):
        audit.record(db, "auth.login_failed", "user", user.id if user else None, None)
        db.commit()
        # One message for every reason, so it does not reveal which accounts exist.
        raise AppError(401, "INVALID_CREDENTIALS", "The email or password is not correct.")

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    tokens = start_session(db, user)
    audit.record(db, "auth.login", "user", user.id, user.id)
    db.commit()
    reset_rate_limit("login", email)
    return tokens


def start_session(db: Session, user: User) -> Tokens:
    """A new session for a user who has just proved who they are. The caller commits."""
    now = utcnow()
    user.last_login_at = now
    session = UserSession(user_id=user.id, created_at=now, expires_at=now)
    secret = _new_refresh(session)
    db.add(session)
    return Tokens(session, _access_until(session), secret)


def _ended() -> AppError:
    return AppError(401, "NOT_AUTHENTICATED", "Your session has ended. Please sign in again.")


def refresh(db: Session, token: str | None) -> Tokens:
    """Give an active user a new login cookie, and a new refresh token.

    A refresh token that was already replaced, used again later, means that someone else may have
    a copy. The session is then ended for everyone who holds it.
    """
    parsed = read_refresh_token(token) if token else None
    if parsed is None:
        raise _ended()
    session_id, secret = parsed
    # Locked, so that two tabs refreshing at once do not both rotate the token.
    session = db.scalar(select(UserSession).where(UserSession.id == session_id).with_for_update())
    now = utcnow()
    if session is None or session.revoked_at or session.expires_at <= now:
        raise _ended()
    sent = refresh_hash(secret)
    if session.refresh_token_hash and hmac.compare_digest(sent, session.refresh_token_hash):
        if load_session(db, session.id) is None:  # for example a deactivated account
            raise _ended()
        new_secret = _new_refresh(session)
        db.commit()
        return Tokens(session, _access_until(session), new_secret)
    if session.previous_refresh_hash and hmac.compare_digest(sent, session.previous_refresh_hash):
        if session.refreshed_at and now - session.refreshed_at <= _REFRESH_GRACE:
            db.commit()
            return Tokens(session, _access_until(session), None)
        session.revoked_at = now
        audit.record(db, "auth.refresh_reused", "user", session.user_id, None)
        db.commit()
    raise _ended()


def logout(db: Session, current: CurrentUser) -> None:
    session = db.get(UserSession, current.session_id)
    if session and session.revoked_at is None:
        session.revoked_at = utcnow()
        audit.record(db, "auth.logout", "user", current.id, current.id)
        db.commit()


def load_session(db: Session, session_id: uuid.UUID) -> CurrentUser | None:
    """Return the user only if the session is still valid and the account is active."""
    session = db.scalar(
        select(UserSession)
        .where(UserSession.id == session_id)
        .options(joinedload(UserSession.user).options(selectinload(User.roles)))
    )
    if session is None or session.revoked_at or session.expires_at <= utcnow():
        return None
    if not _may_enter(session.user):
        return None
    roles = [role.name for role in session.user.roles]
    permissions = permissions_for(roles)
    if RoleName.REVIEWER in roles and session.user.team_id and _team_leads_may(db):
        permissions.add(Permission.LEAD_TEAM)
    return CurrentUser(session.user, session.id, roles, permissions)


def _team_leads_may(db: Session) -> bool:
    from app.services import settings

    return bool(settings.get(db, settings.TEAM_LEADS_MANAGE))
