"""Signing in, signing out, and finding out who is making a request."""

import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import DEMO_DOMAIN, get_settings
from app.core.errors import AppError
from app.core.permissions import Permission, permissions_for
from app.core.rate_limit import check_rate_limit, reset_rate_limit
from app.core.security import hash_password, needs_rehash, verify_password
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


def login(db: Session, email: str, password: str, client: str) -> UserSession:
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

    now = utcnow()
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    user.last_login_at = now
    session = UserSession(
        user_id=user.id,
        created_at=now,
        expires_at=now + timedelta(minutes=settings.access_token_expire_minutes),
    )
    db.add(session)
    audit.record(db, "auth.login", "user", user.id, user.id)
    db.commit()
    reset_rate_limit("login", email)
    return session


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
    return CurrentUser(session.user, session.id, roles, permissions_for(roles))
