"""Bringing in and managing people (slice 6.1, spec §7.1 and §7.14).

Administrators invite people with a single-use link that expires (decision D22). The application
does not send email yet, so the administrator passes the link on. Self-registration is off until
the organisation switches it on, and then only creates junior accounts.

Deactivating someone ends all of their sessions at once. The last active administrator cannot be
deactivated, so the organisation never locks itself out.
"""

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.errors import AppError, conflict, not_found
from app.core.permissions import RoleName
from app.core.rate_limit import check_rate_limit
from app.core.security import hash_password, invitation_hash
from app.models import Invitation, Role, Team, User, UserRole, UserSession, utcnow
from app.services import audit, settings
from app.services.auth import CurrentUser, Tokens, is_demo_account, start_session

INVITE_PATH = "/invite/"
STATUSES = ("active", "inactive")


def _invalid(field: str, message: str) -> AppError:
    return AppError(422, "VALIDATION_ERROR", message, [{"field": field, "message": message}])


def _like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


# --- The list of people ---------------------------------------------------------------------


@dataclass(frozen=True)
class UserFilter:
    q: str | None = None
    role: str | None = None
    team_id: uuid.UUID | None = None
    status: str | None = None


def list_users(db: Session, filters: UserFilter, limit: int, offset: int) -> tuple[list[User], int]:
    query = select(User)
    if filters.q:
        pattern = _like(filters.q.strip())
        query = query.where(or_(User.name.ilike(pattern), User.email.ilike(pattern)))
    if filters.role:
        query = query.where(
            exists().where(
                UserRole.user_id == User.id,
                UserRole.role_id == Role.id,
                Role.name == filters.role,
            )
        )
    if filters.team_id:
        query = query.where(User.team_id == filters.team_id)
    if filters.status in STATUSES:
        query = query.where(User.is_active.is_(filters.status == "active"))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    users = db.scalars(
        query.options(
            selectinload(User.roles),
            selectinload(User.team).joinedload(Team.department),
            selectinload(User.department),
        )
        .order_by(func.lower(User.name), User.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return list(users), total


def roles(db: Session) -> list[Role]:
    return list(db.scalars(select(Role).order_by(Role.name)))


def teams(db: Session) -> list[Team]:
    return list(db.scalars(select(Team).options(selectinload(Team.department)).order_by(Team.name)))


def _user(db: Session, user_id: uuid.UUID, *, lock: bool = False) -> User:
    query = select(User).where(User.id == user_id)
    if lock:
        query = query.with_for_update()
    user = db.scalar(query)
    if user is None:
        raise not_found("person")
    return user


def _email_taken(db: Session, email: str, other_than: uuid.UUID | None = None) -> bool:
    query = select(func.count()).where(User.email == email)
    if other_than is not None:
        query = query.where(User.id != other_than)
    return bool(db.scalar(query))


def _check_email(db: Session, email: str, other_than: uuid.UUID | None = None) -> None:
    if is_demo_account(email):
        raise _invalid("email", "This address is reserved for demo accounts.")
    if _email_taken(db, email, other_than):
        raise conflict("EMAIL_TAKEN", "Another account already uses this email.")


# --- Editing, deactivating and reactivating ---------------------------------------------------

EDITABLE = ("name", "email", "job_title", "experience_level")


def update_user(
    db: Session, current: CurrentUser, user_id: uuid.UUID, changes: dict[str, str | None]
) -> User:
    user = _user(db, user_id, lock=True)
    if "email" in changes and changes["email"] is not None:
        email = changes["email"].strip().lower()
        changes = {**changes, "email": email}
        if email != user.email:
            if is_demo_account(user.email):
                raise AppError(
                    403,
                    "DEMO_EMAIL_FIXED",
                    "Demo accounts keep their email, so that the sign-in details stay correct.",
                )
            _check_email(db, email, user.id)
    changed = sorted(
        name for name in EDITABLE if name in changes and getattr(user, name) != changes[name]
    )
    for name in changed:
        setattr(user, name, changes[name])
    if changed:
        # Field names only: the values may be private.
        audit.record(db, "user.updated", "user", user.id, current.id, fields=changed)
    db.commit()
    db.refresh(user)
    return user


def ensure_another_admin(db: Session, user_id: uuid.UUID, message: str) -> None:
    """Refuses with `409 LAST_ADMIN` unless another active administrator remains.

    Locks every active administrator, so two administrators removing each other at the same
    moment cannot both succeed.
    """
    admins = db.scalars(
        select(User.id)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(Role.name == RoleName.ADMIN, User.is_active.is_(True))
        .with_for_update(of=User)
    ).all()
    if not set(admins) - {user_id}:
        raise conflict("LAST_ADMIN", message)


def is_admin(db: Session, user_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(
            select(func.count())
            .select_from(UserRole)
            .join(Role, Role.id == UserRole.role_id)
            .where(UserRole.user_id == user_id, Role.name == RoleName.ADMIN)
        )
    )


def end_sessions(db: Session, user_id: uuid.UUID) -> int:
    """Signs the person out everywhere at once. The caller commits."""
    result = db.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    return result.rowcount or 0


def deactivate(db: Session, current: CurrentUser, user_id: uuid.UUID) -> User:
    if user_id == current.id:
        raise conflict(
            "CANNOT_DEACTIVATE_SELF",
            "You cannot deactivate your own account. Ask another administrator.",
        )
    if is_admin(db, user_id):
        ensure_another_admin(
            db, user_id, "This is the last active administrator, so the account stays active."
        )
    user = _user(db, user_id, lock=True)
    if user.is_active:
        user.is_active = False
        ended = end_sessions(db, user.id)
        audit.record(db, "user.deactivated", "user", user.id, current.id, sessions_ended=ended)
    db.commit()
    db.refresh(user)
    return user


def reactivate(db: Session, current: CurrentUser, user_id: uuid.UUID) -> User:
    user = _user(db, user_id, lock=True)
    if not user.is_active:
        user.is_active = True
        audit.record(db, "user.reactivated", "user", user.id, current.id)
    db.commit()
    db.refresh(user)
    return user


# --- Invitations ------------------------------------------------------------------------------


def invitation_status(invitation: Invitation, now: datetime | None = None) -> str:
    now = now or utcnow()
    if invitation.accepted_at:
        return "accepted"
    if invitation.revoked_at:
        return "revoked"
    if invitation.expires_at <= now:
        return "expired"
    return "pending"


def _open(query, now: datetime):
    return query.where(
        Invitation.accepted_at.is_(None),
        Invitation.revoked_at.is_(None),
        Invitation.expires_at > now,
    )


@dataclass(frozen=True)
class NewInvitation:
    email: str
    name: str
    role: str
    team_id: uuid.UUID | None
    job_title: str | None


def invite(db: Session, current: CurrentUser, new: NewInvitation) -> tuple[Invitation, str]:
    """Returns the invitation and its link. The link is shown once and never stored."""
    email = new.email.strip().lower()
    _check_email(db, email)
    if new.role not in {role.value for role in RoleName}:
        raise _invalid("role", "Choose one of the roles.")
    if new.team_id is not None and db.get(Team, new.team_id) is None:
        raise _invalid("team_id", "This team does not exist.")
    now = utcnow()
    # A new invitation replaces an open one for the same address, so only the newest link works.
    replaced = db.scalars(
        _open(select(Invitation).where(Invitation.email == email), now).with_for_update()
    ).all()
    for old in replaced:
        old.revoked_at = now
        audit.record(db, "invitation.replaced", "invitation", old.id, current.id)
    token = secrets.token_urlsafe(32)
    invitation = Invitation(
        email=email,
        name=new.name,
        role=new.role,
        team_id=new.team_id,
        job_title=new.job_title,
        token_hash=invitation_hash(token),
        invited_by_user_id=current.id,
        created_at=now,
        expires_at=now + timedelta(hours=get_settings().invitation_expire_hours),
    )
    db.add(invitation)
    db.flush()
    audit.record(db, "invitation.created", "invitation", invitation.id, current.id, role=new.role)
    db.commit()
    db.refresh(invitation)
    return invitation, f"{INVITE_PATH}{token}"


def invitations(db: Session) -> list[Invitation]:
    """Open invitations, newest first. Accepted and withdrawn ones stay in the audit data."""
    return list(
        db.scalars(
            select(Invitation)
            .where(Invitation.accepted_at.is_(None), Invitation.revoked_at.is_(None))
            .options(
                selectinload(Invitation.team).joinedload(Team.department),
                selectinload(Invitation.invited_by),
            )
            .order_by(Invitation.created_at.desc())
        )
    )


def revoke(db: Session, current: CurrentUser, invitation_id: uuid.UUID) -> None:
    invitation = db.scalar(
        select(Invitation).where(Invitation.id == invitation_id).with_for_update()
    )
    if invitation is None or invitation.accepted_at or invitation.revoked_at:
        raise not_found("invitation")
    invitation.revoked_at = utcnow()
    audit.record(db, "invitation.revoked", "invitation", invitation.id, current.id)
    db.commit()


def _no_invitation() -> AppError:
    # One message for every reason, so a guessed link reveals nothing.
    return AppError(
        404,
        "INVITATION_INVALID",
        "This invitation link does not work. It may have expired, been used or been withdrawn. "
        "Ask an administrator for a new one.",
    )


def find_invitation(db: Session, token: str, *, lock: bool = False) -> Invitation:
    query = _open(
        select(Invitation).where(Invitation.token_hash == invitation_hash(token)), utcnow()
    )
    if lock:
        query = query.with_for_update()
    invitation = db.scalar(query)
    if invitation is None:
        raise _no_invitation()
    return invitation


def _limit(client: str) -> None:
    """The same per-address limit as signing in, which slows down guessing links."""
    check_rate_limit("login-client", client, get_settings().rate_limit_login_per_minute * 12)


def _new_user(
    db: Session,
    *,
    name: str,
    email: str,
    password: str,
    role: str,
    assigned_by: uuid.UUID | None,
    team: Team | None = None,
    job_title: str | None = None,
) -> User:
    user = User(
        name=name,
        email=email,
        password_hash=hash_password(password),
        job_title=job_title,
        team_id=team.id if team else None,
        department_id=team.department_id if team else None,
        onboarding_completed=False,
    )
    db.add(user)
    db.flush()
    role_row = db.scalar(select(Role).where(Role.name == role))
    if role_row is None:  # the roles are seeded with the first migration run
        raise AppError(500, "ROLE_MISSING", "This role is not set up yet.")
    db.add(UserRole(user_id=user.id, role_id=role_row.id, assigned_by=assigned_by))
    return user


def _commit_new_account(db: Session) -> None:
    """Two requests for the same email at once: the second is refused, not an error."""
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict("EMAIL_TAKEN", "Another account already uses this email.") from None


def accept(db: Session, token: str, password: str, client: str) -> Tokens:
    """Creates the account, uses up the link and signs the new person in."""
    _limit(client)
    invitation = find_invitation(db, token, lock=True)
    if _email_taken(db, invitation.email):
        raise conflict(
            "EMAIL_TAKEN",
            "An account with this email already exists. Sign in, or ask an administrator.",
        )
    user = _new_user(
        db,
        name=invitation.name,
        email=invitation.email,
        password=password,
        role=invitation.role,
        assigned_by=invitation.invited_by_user_id,
        team=invitation.team,
        job_title=invitation.job_title,
    )
    invitation.accepted_at = utcnow()
    invitation.accepted_user_id = user.id
    audit.record(db, "invitation.accepted", "invitation", invitation.id, user.id)
    audit.record(
        db, "user.created", "user", user.id, invitation.invited_by_user_id, role=invitation.role
    )
    tokens = start_session(db, user)
    audit.record(db, "auth.login", "user", user.id, user.id)
    _commit_new_account(db)
    return tokens


# --- Self-registration ------------------------------------------------------------------------


def registration_open(db: Session) -> bool:
    return bool(settings.get(db, settings.SELF_REGISTRATION))


def set_registration(db: Session, current: CurrentUser, enabled: bool) -> None:
    settings.put(db, current, settings.SELF_REGISTRATION, enabled)


def register(db: Session, name: str, email: str, password: str, client: str) -> Tokens:
    """Only while the organisation allows it, and only ever as a junior."""
    _limit(client)
    if not registration_open(db):
        raise AppError(
            403,
            "REGISTRATION_CLOSED",
            "Creating an account yourself is switched off. Ask an administrator for an invitation.",
        )
    email = email.strip().lower()
    _check_email(db, email)
    user = _new_user(
        db, name=name, email=email, password=password, role=RoleName.JUNIOR, assigned_by=None
    )
    audit.record(db, "user.registered", "user", user.id, user.id, role=RoleName.JUNIOR.value)
    tokens = start_session(db, user)
    audit.record(db, "auth.login", "user", user.id, user.id)
    _commit_new_account(db)
    return tokens
