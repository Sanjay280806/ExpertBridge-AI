"""People administration (slice 6.1): the user list, invitations and self-registration."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import Db, Paging, require
from app.core.permissions import Permission
from app.models import User
from app.schemas import (
    AdminUserIn,
    AdminUserOut,
    DepartmentIn,
    DepartmentOut,
    DepartmentPatch,
    DepartmentRef,
    ExpertiseIn,
    InvitationCreatedOut,
    InvitationIn,
    InvitationOut,
    MentorIn,
    PageOf,
    PeopleOptionsOut,
    Person,
    PersonTeamIn,
    RegistrationIn,
    RegistrationOut,
    ResetLinkOut,
    RoleOut,
    RolesIn,
    TeamAdminOut,
    TeamIn,
    TeamOut,
    TeamPatch,
)
from app.services import email, org_admin, password_reset, people_admin
from app.services.auth import CurrentUser
from app.services.people import who_may

router = APIRouter(prefix="/admin", tags=["people"])
Manager = Annotated[CurrentUser, Depends(require(Permission.MANAGE_USERS))]


def _present(db: Session, users: list[User]) -> list[AdminUserOut]:
    """With each junior's mentor and each mentor's expertise."""
    ids = [user.id for user in users]
    mentors = org_admin.mentor_of(db, ids)
    tags = org_admin.expertise(db, ids)
    return [AdminUserOut.of(user, mentors.get(user.id), tags.get(user.id)) for user in users]


def _one(db: Session, user_id: uuid.UUID) -> AdminUserOut:
    db.expire_all()
    user = db.get(User, user_id)
    return _present(db, [user])[0]


@router.get("/users")
def list_users(
    db: Db,
    _: Manager,
    page: Paging,
    q: Annotated[str | None, Query(max_length=200)] = None,
    role: Literal["junior", "mentor", "reviewer", "admin"] | None = None,
    team_id: uuid.UUID | None = None,
    status: Literal["active", "inactive"] | None = None,
) -> PageOf[AdminUserOut]:
    """Everyone, by name. Search matches the name or email."""
    filters = people_admin.UserFilter(q=q, role=role, team_id=team_id, status=status)
    users, total = people_admin.list_users(db, filters, page.limit, page.offset)
    return PageOf(items=_present(db, users), total=total)


@router.get("/users/options")
def options(db: Db, _: Manager) -> PeopleOptionsOut:
    """The roles and teams to choose from."""
    mentors = db.scalars(who_may(Permission.PROVIDE_MENTORING).order_by(User.name)).all()
    return PeopleOptionsOut(
        roles=[RoleOut.of(role) for role in people_admin.roles(db)],
        teams=[TeamOut.of(team) for team in people_admin.teams(db)],
        departments=[
            DepartmentRef(id=department.id, name=department.name)
            for department, _, _ in org_admin.departments(db)
        ],
        mentors=[Person.model_validate(mentor) for mentor in mentors],
    )


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, body: AdminUserIn, db: Db, current: Manager) -> AdminUserOut:
    """Name, email, job title and experience level. Demo accounts keep their email."""
    changes = body.model_dump(include=body.model_fields_set)
    people_admin.update_user(db, current, user_id, changes)
    return _one(db, user_id)


@router.post("/users/{user_id}/deactivate")
def deactivate(user_id: uuid.UUID, db: Db, current: Manager) -> AdminUserOut:
    """Ends every session at once. Not your own account, nor the last active administrator."""
    people_admin.deactivate(db, current, user_id)
    return _one(db, user_id)


@router.post("/users/{user_id}/reactivate")
def reactivate(user_id: uuid.UUID, db: Db, current: Manager) -> AdminUserOut:
    people_admin.reactivate(db, current, user_id)
    return _one(db, user_id)


@router.post("/users/{user_id}/reset-link", status_code=201)
def reset_link(user_id: uuid.UUID, db: Db, current: Manager) -> ResetLinkOut:
    """A single-use link to choose a new password, shown only here (D22). Audited. Earlier
    links for the same person stop working. Not for demo accounts or deactivated people.

    `emailed` says whether the person also got it by email (slice 7.7)."""
    reset, link = password_reset.issue(db, current, user_id)
    emailed = email.send_reset_link(reset.user.email, reset.user.name, link)
    return ResetLinkOut(link=link, expires_at=reset.expires_at, emailed=emailed)


@router.get("/invitations")
def list_invitations(db: Db, _: Manager) -> list[InvitationOut]:
    """Invitations not yet accepted or withdrawn, including expired ones."""
    return [
        InvitationOut.of(item, people_admin.invitation_status(item))
        for item in people_admin.invitations(db)
    ]


@router.post("/invitations", status_code=201)
def invite(body: InvitationIn, db: Db, current: Manager) -> InvitationCreatedOut:
    """The link works once and expires. It is returned only here, so pass it on now, unless
    `emailed` says that the person got it by email (slice 7.7)."""
    new = people_admin.NewInvitation(
        email=body.email,
        name=body.name,
        role=body.role,
        team_id=body.team_id,
        job_title=body.job_title,
    )
    invitation, link = people_admin.invite(db, current, new)
    shown = InvitationOut.of(invitation, people_admin.invitation_status(invitation))
    emailed = email.send_invitation(invitation.email, invitation.name, current.user.name, link)
    return InvitationCreatedOut(**shown.model_dump(), link=link, emailed=emailed)


@router.delete("/invitations/{invitation_id}", status_code=204)
def revoke_invitation(invitation_id: uuid.UUID, db: Db, current: Manager) -> None:
    people_admin.revoke(db, current, invitation_id)


@router.get("/registration")
def get_registration(db: Db, _: Manager) -> RegistrationOut:
    return RegistrationOut(enabled=people_admin.registration_open(db))


@router.put("/registration")
def put_registration(body: RegistrationIn, db: Db, current: Manager) -> RegistrationOut:
    """Whether anyone may create a junior account themselves. Off by default."""
    people_admin.set_registration(db, current, body.enabled)
    return RegistrationOut(enabled=people_admin.registration_open(db))


# --- Roles, teams and mentors (slice 6.3) ------------------------------------------------------


@router.put("/users/{user_id}/roles")
def set_roles(user_id: uuid.UUID, body: RolesIn, db: Db, current: Manager) -> AdminUserOut:
    """The complete set of roles. Takes effect at the person's next request, and is audited.

    Not your own administrator role, nor the last active administrator's (`409`). A mentor with
    open tickets keeps the role until they are passed on; losing it ends their mentorships.
    """
    org_admin.set_roles(db, current, user_id, body.roles)
    return _one(db, user_id)


@router.put("/users/{user_id}/team")
def set_team(user_id: uuid.UUID, body: PersonTeamIn, db: Db, current: Manager) -> AdminUserOut:
    """Team documents and articles follow the team at once, also for the AI."""
    org_admin.set_team(db, current, user_id, body.team_id, body.department_id)
    return _one(db, user_id)


@router.put("/users/{user_id}/mentor")
def set_mentor(user_id: uuid.UUID, body: MentorIn, db: Db, current: Manager) -> AdminUserOut:
    """Chooses a junior's mentor, replacing an earlier one, or ends it with `null`. Both people
    are notified, and consent to share progress with an earlier mentor ends."""
    org_admin.assign_mentor(db, current, user_id, body.mentor_user_id)
    return _one(db, user_id)


@router.put("/users/{user_id}/expertise")
def set_expertise(user_id: uuid.UUID, body: ExpertiseIn, db: Db, current: Manager) -> AdminUserOut:
    """A mentor's expertise tags, as on Find a mentor and for routing."""
    org_admin.set_expertise(db, current, user_id, body.expertise_tags)
    return _one(db, user_id)


@router.get("/departments")
def list_departments(db: Db, _: Manager) -> list[DepartmentOut]:
    return [
        DepartmentOut(
            id=department.id,
            name=department.name,
            description=department.description,
            teams=n_teams,
            people=n_people,
        )
        for department, n_teams, n_people in org_admin.departments(db)
    ]


def _department(db: Session, department_id: uuid.UUID) -> DepartmentOut:
    return next(item for item in list_departments(db, None) if item.id == department_id)


@router.post("/departments", status_code=201)
def create_department(body: DepartmentIn, db: Db, current: Manager) -> DepartmentOut:
    department = org_admin.create_department(db, current, body.name, body.description)
    return _department(db, department.id)


@router.patch("/departments/{department_id}")
def update_department(
    department_id: uuid.UUID, body: DepartmentPatch, db: Db, current: Manager
) -> DepartmentOut:
    org_admin.update_department(
        db, current, department_id, body.model_dump(include=body.model_fields_set)
    )
    return _department(db, department_id)


@router.get("/teams")
def list_teams(db: Db, _: Manager) -> list[TeamAdminOut]:
    return [
        TeamAdminOut(
            id=team.id,
            name=team.name,
            description=team.description,
            department=DepartmentRef(id=team.department.id, name=team.department.name),
            members=members,
        )
        for team, members in org_admin.teams(db)
    ]


def _team(db: Session, team_id: uuid.UUID) -> TeamAdminOut:
    db.expire_all()
    return next(item for item in list_teams(db, None) if item.id == team_id)


@router.post("/teams", status_code=201)
def create_team(body: TeamIn, db: Db, current: Manager) -> TeamAdminOut:
    team = org_admin.create_team(db, current, body.name, body.department_id, body.description)
    return _team(db, team.id)


@router.patch("/teams/{team_id}")
def update_team(team_id: uuid.UUID, body: TeamPatch, db: Db, current: Manager) -> TeamAdminOut:
    """Renaming keeps every document grant. Moving it to another department moves its members."""
    org_admin.update_team(db, current, team_id, body.model_dump(include=body.model_fields_set))
    return _team(db, team_id)
