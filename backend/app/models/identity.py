import uuid
from datetime import date, datetime

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created, one_of, short_text, updated, uuid_pk


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[uuid_pk]
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_at: Mapped[created]


class Team(Base):
    """Team documents are shared with the members of a team (slice 2.4)."""

    __tablename__ = "teams"
    __table_args__ = (UniqueConstraint("department_id", "name"),)

    id: Mapped[uuid_pk]
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT")
    )
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_at: Mapped[created]

    department: Mapped[Department] = relationship()


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid_pk]
    name: Mapped[short_text]
    email: Mapped[str] = mapped_column(String(320), unique=True)  # always stored in lower case
    password_hash: Mapped[str] = mapped_column(String(255))
    avatar_url: Mapped[str | None] = mapped_column(String(500))
    # The private storage key of the uploaded picture (slice 5.2). It is served by the API, never
    # by address; `avatar_url` from the specification stays unused, so no outside address is loaded.
    avatar_key: Mapped[str | None] = mapped_column(String(300))
    job_title: Mapped[str | None] = mapped_column(String(200))
    experience_level: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    onboarding_completed: Mapped[bool] = mapped_column(default=False, server_default="false")
    # The day the person started, which they may correct (spec §7.1).
    onboarding_date: Mapped[date | None]
    # An IANA name such as "Asia/Kolkata" (slice 7.1). Empty: the browser's own time zone.
    time_zone: Mapped[str | None] = mapped_column(String(64))
    # The language of the interface, and of AI answers (slice 7.6). "auto": as the question.
    language: Mapped[str] = mapped_column(String(10), default="en", server_default="en")
    answer_language: Mapped[str] = mapped_column(String(10), default="auto", server_default="auto")
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("departments.id", ondelete="SET NULL"), index=True
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("teams.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[created]
    updated_at: Mapped[updated]
    last_login_at: Mapped[datetime | None]

    roles: Mapped[list["Role"]] = relationship(
        secondary="user_roles",
        primaryjoin="User.id == UserRole.user_id",
        secondaryjoin="Role.id == UserRole.role_id",
        order_by="Role.name",
        viewonly=True,
    )
    team: Mapped[Team | None] = relationship()
    department: Mapped[Department | None] = relationship()


class Role(Base):
    __tablename__ = "roles"

    id: Mapped[uuid_pk]
    name: Mapped[str] = mapped_column(String(50), unique=True)
    description: Mapped[str] = mapped_column(Text)


class UserRole(Base):
    """Every role is assigned explicitly. A user may have several."""

    __tablename__ = "user_roles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("roles.id", ondelete="RESTRICT"), primary_key=True
    )
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[created]


class UserSession(Base):
    """Checked on every request, so signing out ends access at once."""

    __tablename__ = "user_sessions"

    id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[created]
    # Ends after a time without activity. Each refresh moves it on, up to SESSION_MAX_HOURS.
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    # Only hashes are stored. The previous one is accepted for a moment, for a second open tab.
    refresh_token_hash: Mapped[str | None] = mapped_column(String(64))
    previous_refresh_hash: Mapped[str | None] = mapped_column(String(64))
    refreshed_at: Mapped[datetime | None]

    user: Mapped[User] = relationship()


class AuditLog(Base):
    """Who did what and when. Holds IDs and small facts, never message text."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index(None, "created_at"),
        Index(None, "actor_user_id", "created_at"),
        Index(None, "entity_type", "entity_id"),
    )

    id: Mapped[uuid_pk]
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    action: Mapped[str] = mapped_column(String(100))
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[uuid.UUID | None]
    metadata_json: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    created_at: Mapped[created]


INVITATION_ROLES = ("junior", "mentor", "reviewer", "admin")


class Invitation(Base):
    """A single-use, expiring link that lets a new person set a password (slice 6.1, D22).

    Only a keyed hash of the token is stored. The admin passes the link on, since the
    application does not send email yet.
    """

    __tablename__ = "invitations"
    __table_args__ = (one_of("role", INVITATION_ROLES), Index(None, "email"))

    id: Mapped[uuid_pk]
    email: Mapped[str] = mapped_column(String(320))  # always stored in lower case
    name: Mapped[short_text]
    role: Mapped[str] = mapped_column(String(50))
    team_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("teams.id", ondelete="SET NULL"))
    job_title: Mapped[str | None] = mapped_column(String(200))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[created]
    expires_at: Mapped[datetime]
    accepted_at: Mapped[datetime | None]
    accepted_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    revoked_at: Mapped[datetime | None]

    team: Mapped[Team | None] = relationship()
    invited_by: Mapped[User | None] = relationship(foreign_keys=[invited_by_user_id])


class PasswordReset(Base):
    """A single-use, expiring link to choose a new password (slice 6.2, D22).

    An administrator issues it, or the person asks for it by email when email is set up (slice 7.7).
    Only a keyed hash of the token is stored. Using it ends every session of the person.
    """

    __tablename__ = "password_resets"

    id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    issued_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[created]
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]

    user: Mapped[User] = relationship(foreign_keys=[user_id])
