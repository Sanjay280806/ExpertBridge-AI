"""Roles, departments, teams, mentor assignments and expertise (slice 6.3, spec §5.4, §7.14).

Every change is explicit and audited. Permissions and team access are worked out on every
request from the stored roles and team, so a change takes effect at the next request: a new
mentor sees the queue at once, and a team move changes what the AI can retrieve at once.
"""

import uuid

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.errors import AppError, conflict, not_found
from app.core.permissions import RoleName
from app.models import (
    Department,
    LearningShare,
    MentorAssignment,
    MentorProfile,
    Role,
    Team,
    Ticket,
    User,
    UserRole,
    utcnow,
)
from app.services import audit, notifications
from app.services.auth import CurrentUser
from app.services.people_admin import ensure_another_admin

# A mentor still working on these cannot lose the mentor role: pass the tickets on first.
_OPEN_TICKET_STATUSES = ("assigned", "in_progress", "waiting_for_employee", "reopened")


def _invalid(field: str, message: str) -> AppError:
    return AppError(422, "VALIDATION_ERROR", message, [{"field": field, "message": message}])


def _user(db: Session, user_id: uuid.UUID) -> User:
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise not_found("person")
    return user


def _role_names(db: Session, user_id: uuid.UUID) -> set[str]:
    return set(
        db.scalars(
            select(Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user_id)
        )
    )


def _end_mentoring(db: Session, *, junior_id=None, mentor_id=None, keep_mentor=None) -> int:
    """Ends active mentor relationships, and the consent to share progress that came with them."""
    query = update(MentorAssignment).where(MentorAssignment.active)
    shares = update(LearningShare).where(LearningShare.withdrawn_at.is_(None))
    if junior_id is not None:
        query = query.where(MentorAssignment.junior_user_id == junior_id)
        shares = shares.where(LearningShare.user_id == junior_id)
    if mentor_id is not None:
        query = query.where(MentorAssignment.mentor_user_id == mentor_id)
        shares = shares.where(LearningShare.mentor_user_id == mentor_id)
    if keep_mentor is not None:
        shares = shares.where(LearningShare.mentor_user_id != keep_mentor)
    now = utcnow()
    ended = db.execute(query.values(active=False, end_at=now)).rowcount or 0
    db.execute(shares.values(withdrawn_at=now))
    return ended


# --- Roles ------------------------------------------------------------------------------------


def set_roles(db: Session, current: CurrentUser, user_id: uuid.UUID, roles: list[str]) -> User:
    wanted = set(roles)
    if not wanted:
        raise _invalid("roles", "Choose at least one role.")
    if not wanted <= {role.value for role in RoleName}:
        raise _invalid("roles", "Choose from the four roles.")
    user = _user(db, user_id)
    before = _role_names(db, user.id)
    added, removed = wanted - before, before - wanted
    if not added and not removed:
        return user
    if RoleName.ADMIN in removed:
        if user.id == current.id:
            raise conflict(
                "CANNOT_REMOVE_OWN_ADMIN",
                "You cannot remove your own administrator role. Ask another administrator.",
            )
        if user.is_active:
            ensure_another_admin(
                db, user.id, "This is the last active administrator, so the role stays."
            )
    ended = 0
    if RoleName.MENTOR in removed:
        open_tickets = db.scalar(
            select(func.count()).where(
                Ticket.assigned_to_user_id == user.id,
                Ticket.status.in_(_OPEN_TICKET_STATUSES),
            )
        )
        if open_tickets:
            raise conflict(
                "MENTOR_HAS_OPEN_TICKETS",
                f"{user.name} still has {open_tickets} open ticket(s). Pass them on to another "
                "mentor first.",
            )
        # Their mentees are told on Find a mentor that they have no mentor now.
        ended = _end_mentoring(db, mentor_id=user.id)
    ids = dict(db.execute(select(Role.name, Role.id).where(Role.name.in_(added | removed))).all())
    if removed:
        db.execute(
            UserRole.__table__.delete().where(
                UserRole.user_id == user.id, UserRole.role_id.in_([ids[name] for name in removed])
            )
        )
    for name in sorted(added):
        db.add(UserRole(user_id=user.id, role_id=ids[name], assigned_by=current.id))
    audit.record(
        db,
        "user.roles_changed",
        "user",
        user.id,
        current.id,
        added=sorted(added),
        removed=sorted(removed),
        mentoring_ended=ended,
    )
    db.commit()
    db.refresh(user)
    return user


# --- Team and department of a person ----------------------------------------------------------


def set_team(
    db: Session,
    current: CurrentUser,
    user_id: uuid.UUID,
    team_id: uuid.UUID | None,
    department_id: uuid.UUID | None,
) -> User:
    """A team brings its department. Without a team, a department may be chosen on its own."""
    user = _user(db, user_id)
    if team_id is not None:
        team = db.get(Team, team_id)
        if team is None:
            raise _invalid("team_id", "This team does not exist.")
        department_id = team.department_id
    elif department_id is not None and db.get(Department, department_id) is None:
        raise _invalid("department_id", "This department does not exist.")
    if (user.team_id, user.department_id) == (team_id, department_id):
        return user
    before = user.team_id
    user.team_id, user.department_id = team_id, department_id
    audit.record(
        db,
        "user.team_changed",
        "user",
        user.id,
        current.id,
        from_team=str(before) if before else None,
        to_team=str(team_id) if team_id else None,
    )
    db.commit()
    db.refresh(user)
    return user


# --- Departments and teams --------------------------------------------------------------------


def departments(db: Session) -> list[tuple[Department, int, int]]:
    """Each department with its number of teams and people."""
    teams = (
        select(Team.department_id, func.count().label("n")).group_by(Team.department_id).subquery()
    )
    people = (
        select(User.department_id, func.count().label("n"))
        .where(User.is_active)
        .group_by(User.department_id)
        .subquery()
    )
    rows = db.execute(
        select(Department, func.coalesce(teams.c.n, 0), func.coalesce(people.c.n, 0))
        .outerjoin(teams, teams.c.department_id == Department.id)
        .outerjoin(people, people.c.department_id == Department.id)
        .order_by(Department.name)
    ).all()
    return [(department, n_teams, n_people) for department, n_teams, n_people in rows]


def teams(db: Session) -> list[tuple[Team, int]]:
    """Each team with its number of active members."""
    members = (
        select(User.team_id, func.count().label("n"))
        .where(User.is_active)
        .group_by(User.team_id)
        .subquery()
    )
    rows = db.execute(
        select(Team, func.coalesce(members.c.n, 0))
        .outerjoin(members, members.c.team_id == Team.id)
        .options(selectinload(Team.department))
        .order_by(Team.name)
    ).all()
    return [(team, n) for team, n in rows]


def _save(db: Session, what: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict("NAME_TAKEN", f"Another {what} already has this name.") from None


def create_department(db: Session, current: CurrentUser, name: str, description: str) -> Department:
    _name_free(db, Department, name)
    department = Department(name=name, description=description)
    db.add(department)
    db.flush()
    audit.record(db, "department.created", "department", department.id, current.id)
    _save(db, "department")
    db.refresh(department)
    return department


def update_department(
    db: Session, current: CurrentUser, department_id: uuid.UUID, changes: dict
) -> Department:
    department = db.get(Department, department_id)
    if department is None:
        raise not_found("department")
    if changes.get("name") and changes["name"].lower() != department.name.lower():
        _name_free(db, Department, changes["name"])
    changed = sorted(k for k, v in changes.items() if getattr(department, k) != v)
    for key in changed:
        setattr(department, key, changes[key])
    if changed:
        audit.record(
            db, "department.updated", "department", department.id, current.id, fields=changed
        )
    _save(db, "department")
    db.refresh(department)
    return department


def _name_free(db: Session, model, name: str, **scope) -> None:
    """A clear `409 NAME_TAKEN`, also for a name that differs only in capitals."""
    query = select(func.count()).select_from(model).where(func.lower(model.name) == name.lower())
    for column, value in scope.items():
        query = query.where(getattr(model, column) == value)
    if db.scalar(query):
        raise conflict("NAME_TAKEN", "Another one already has this name.")


def create_team(
    db: Session, current: CurrentUser, name: str, department_id: uuid.UUID, description: str
) -> Team:
    if db.get(Department, department_id) is None:
        raise _invalid("department_id", "This department does not exist.")
    _name_free(db, Team, name, department_id=department_id)
    team = Team(name=name, department_id=department_id, description=description)
    db.add(team)
    db.flush()
    audit.record(db, "team.created", "team", team.id, current.id)
    _save(db, "team in this department")
    db.refresh(team)
    return team


def update_team(db: Session, current: CurrentUser, team_id: uuid.UUID, changes: dict) -> Team:
    """Renaming keeps every grant. Moving a team moves its members' department with it."""
    team = db.get(Team, team_id)
    if team is None:
        raise not_found("team")
    if "department_id" in changes and db.get(Department, changes["department_id"]) is None:
        raise _invalid("department_id", "This department does not exist.")
    name = changes.get("name", team.name)
    department_id = changes.get("department_id", team.department_id)
    if (name.lower(), department_id) != (team.name.lower(), team.department_id):
        _name_free(db, Team, name, department_id=department_id)
    changed = sorted(k for k, v in changes.items() if getattr(team, k) != v)
    for key in changed:
        setattr(team, key, changes[key])
    if "department_id" in changed:
        db.execute(
            update(User).where(User.team_id == team.id).values(department_id=team.department_id)
        )
    if changed:
        audit.record(db, "team.updated", "team", team.id, current.id, fields=changed)
    _save(db, "team in this department")
    db.refresh(team)
    return team


# --- Mentor assignments and expertise ---------------------------------------------------------


def mentor_of(db: Session, junior_ids: list[uuid.UUID]) -> dict[uuid.UUID, User]:
    rows = db.execute(
        select(MentorAssignment.junior_user_id, User)
        .join(User, User.id == MentorAssignment.mentor_user_id)
        .where(MentorAssignment.active, MentorAssignment.junior_user_id.in_(junior_ids))
    ).all()
    return dict(rows)


def assign_mentor(
    db: Session, current: CurrentUser, junior_id: uuid.UUID, mentor_id: uuid.UUID | None
) -> User | None:
    """Replaces the junior's mentor, or ends the relationship with `None`. Both are told."""
    junior = _user(db, junior_id)
    if RoleName.JUNIOR not in _role_names(db, junior.id):
        raise _invalid("junior", "Only junior employees have a mentor.")
    if not junior.is_active:
        raise conflict("USER_INACTIVE", "This account is deactivated.")
    current_mentor = mentor_of(db, [junior.id]).get(junior.id)
    if mentor_id is not None and current_mentor is not None and current_mentor.id == mentor_id:
        return current_mentor
    mentor = None
    if mentor_id is not None:
        mentor = db.get(User, mentor_id)
        if (
            mentor is None
            or not mentor.is_active
            or mentor.id == junior.id
            or RoleName.MENTOR not in _role_names(db, mentor.id)
        ):
            raise _invalid("mentor_user_id", "Choose an active person with the mentor role.")
    if mentor is None and current_mentor is None:
        return None
    _end_mentoring(db, junior_id=junior.id, keep_mentor=mentor.id if mentor else None)
    db.flush()
    if mentor is not None:
        db.add(
            MentorAssignment(
                junior_user_id=junior.id,
                mentor_user_id=mentor.id,
                assigned_by_user_id=current.id,
                start_at=utcnow(),
            )
        )
        notifications.create(
            db,
            actor_id=current.id,
            recipients=[junior.id],
            type_="mentor_assigned",
            title=f"{mentor.name} is now your mentor",
            body=f"{current.user.name} made {mentor.name} your mentor.",
            target_type="user",
            target_id=mentor.id,
        )
        notifications.create(
            db,
            actor_id=current.id,
            recipients=[mentor.id],
            type_="mentee_assigned",
            title=f"You now mentor {junior.name}",
            body=f"{current.user.name} made you the mentor of {junior.name}.",
            target_type="user",
            target_id=junior.id,
        )
    audit.record(
        db,
        "mentoring.assigned" if mentor else "mentoring.ended",
        "user",
        junior.id,
        current.id,
        mentor=str(mentor.id) if mentor else None,
        previous=str(current_mentor.id) if current_mentor else None,
    )
    db.commit()
    return mentor


def set_expertise(
    db: Session, current: CurrentUser, user_id: uuid.UUID, tags: list[str]
) -> MentorProfile:
    user = _user(db, user_id)
    if RoleName.MENTOR not in _role_names(db, user.id):
        raise _invalid("expertise_tags", "Only mentors have expertise tags.")
    clean: list[str] = []
    for tag in tags:
        if tag.casefold() not in {t.casefold() for t in clean}:
            clean.append(tag)
    profile = db.get(MentorProfile, user.id)
    if profile is None:
        profile = MentorProfile(
            user_id=user.id,
            bio="",
            expertise_tags=[],
            availability_status="available",
            accepting_requests=True,
        )
        db.add(profile)
    if profile.expertise_tags != clean:
        profile.expertise_tags = clean
        audit.record(db, "mentoring.expertise_changed", "user", user.id, current.id, tags=clean)
    db.commit()
    return profile


def expertise(db: Session, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
    rows = db.execute(
        select(MentorProfile.user_id, MentorProfile.expertise_tags).where(
            MentorProfile.user_id.in_(user_ids)
        )
    ).all()
    return {user_id: list(tags or []) for user_id, tags in rows}
