"""People administration (slice 6.1): the user list, invitations and self-registration."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.api.deps import Db, Paging, require
from app.core.permissions import Permission
from app.schemas import (
    AdminUserIn,
    AdminUserOut,
    InvitationCreatedOut,
    InvitationIn,
    InvitationOut,
    PageOf,
    PeopleOptionsOut,
    RegistrationIn,
    RegistrationOut,
    ResetLinkOut,
    RoleOut,
    TeamOut,
)
from app.services import password_reset, people_admin
from app.services.auth import CurrentUser

router = APIRouter(prefix="/admin", tags=["people"])
Manager = Annotated[CurrentUser, Depends(require(Permission.MANAGE_USERS))]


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
    return PageOf(items=[AdminUserOut.of(user) for user in users], total=total)


@router.get("/users/options")
def options(db: Db, _: Manager) -> PeopleOptionsOut:
    """The roles and teams to choose from."""
    return PeopleOptionsOut(
        roles=[RoleOut.of(role) for role in people_admin.roles(db)],
        teams=[TeamOut.of(team) for team in people_admin.teams(db)],
    )


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, body: AdminUserIn, db: Db, current: Manager) -> AdminUserOut:
    """Name, email, job title and experience level. Demo accounts keep their email."""
    changes = body.model_dump(include=body.model_fields_set)
    return AdminUserOut.of(people_admin.update_user(db, current, user_id, changes))


@router.post("/users/{user_id}/deactivate")
def deactivate(user_id: uuid.UUID, db: Db, current: Manager) -> AdminUserOut:
    """Ends every session at once. Not your own account, nor the last active administrator."""
    return AdminUserOut.of(people_admin.deactivate(db, current, user_id))


@router.post("/users/{user_id}/reactivate")
def reactivate(user_id: uuid.UUID, db: Db, current: Manager) -> AdminUserOut:
    return AdminUserOut.of(people_admin.reactivate(db, current, user_id))


@router.post("/users/{user_id}/reset-link", status_code=201)
def reset_link(user_id: uuid.UUID, db: Db, current: Manager) -> ResetLinkOut:
    """A single-use link to choose a new password, shown only here (D22). Audited. Earlier
    links for the same person stop working. Not for demo accounts or deactivated people."""
    reset, link = password_reset.issue(db, current, user_id)
    return ResetLinkOut(link=link, expires_at=reset.expires_at)


@router.get("/invitations")
def list_invitations(db: Db, _: Manager) -> list[InvitationOut]:
    """Invitations not yet accepted or withdrawn, including expired ones."""
    return [
        InvitationOut.of(item, people_admin.invitation_status(item))
        for item in people_admin.invitations(db)
    ]


@router.post("/invitations", status_code=201)
def invite(body: InvitationIn, db: Db, current: Manager) -> InvitationCreatedOut:
    """The link works once and expires. It is returned only here, so pass it on now."""
    new = people_admin.NewInvitation(
        email=body.email,
        name=body.name,
        role=body.role,
        team_id=body.team_id,
        job_title=body.job_title,
    )
    invitation, link = people_admin.invite(db, current, new)
    shown = InvitationOut.of(invitation, people_admin.invitation_status(invitation))
    return InvitationCreatedOut(**shown.model_dump(), link=link)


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
