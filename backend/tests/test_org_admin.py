"""Slice 6.3: roles, teams, departments, mentor assignments and expertise tags."""

import uuid

import pytest
from sqlalchemy import select, update

from app.core.errors import AppError
from app.core.permissions import permissions_for
from app.models import AuditLog, MentorAssignment, Notification, Ticket, User
from app.services import org_admin
from app.services.auth import CurrentUser
from tests.conftest import escalate
from tests.test_team_access import _reply, team_document  # noqa: F401 - a fixture

API = "/api/v1"
QUEUE = f"{API}/tickets?view=unassigned"


def _options(admin) -> dict:
    return admin.get(f"{API}/admin/users/options").json()


def _team_id(admin, name: str) -> str:
    return next(team["id"] for team in _options(admin)["teams"] if team["name"] == name)


def _person(admin, user_id) -> dict:
    found = admin.get(f"{API}/admin/users", params={"limit": 100}).json()["items"]
    return next(item for item in found if item["id"] == str(user_id))


# --- The slice's "done when" ------------------------------------------------------------------


def test_a_new_mentor_sees_the_queue_at_once_and_the_change_is_audited(sign_in, users, db):
    admin, junior = sign_in("admin"), sign_in("junior3")
    assert junior.get(QUEUE).status_code == 403
    user_id = users["junior3"].id

    response = admin.put(f"{API}/admin/users/{user_id}/roles", json={"roles": ["junior", "mentor"]})
    assert response.status_code == 200, response.text
    assert sorted(response.json()["roles"]) == ["junior", "mentor"]
    # The same session, without signing in again.
    assert junior.get(QUEUE).status_code == 200
    assert "tickets.work" in junior.get(f"{API}/users/me").json()["permissions"]

    record = db.scalar(select(AuditLog).where(AuditLog.action == "user.roles_changed"))
    assert record.entity_id == user_id
    assert record.actor_user_id == users["admin"].id
    assert record.metadata_json["added"] == ["mentor"]
    assert record.metadata_json["removed"] == []

    admin.put(f"{API}/admin/users/{user_id}/roles", json={"roles": ["junior"]})
    assert junior.get(QUEUE).status_code == 403


# --- Roles ------------------------------------------------------------------------------------


@pytest.mark.parametrize("roles", [[], ["owner"]])
def test_roles_must_be_known_and_at_least_one(sign_in, users, roles):
    response = sign_in("admin").put(
        f"{API}/admin/users/{users['junior1'].id}/roles", json={"roles": roles}
    )
    assert response.status_code == 422


def test_an_administrator_cannot_remove_their_own_admin_role(sign_in, users):
    response = sign_in("admin").put(
        f"{API}/admin/users/{users['admin'].id}/roles", json={"roles": ["mentor"]}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CANNOT_REMOVE_OWN_ADMIN"


def test_the_last_active_administrator_keeps_the_role(users, db):
    someone_else = db.get(User, users["reviewer"].id)
    acting = CurrentUser(someone_else, uuid.uuid4(), ["admin"], permissions_for(["admin"]))
    with pytest.raises(AppError) as refused:
        org_admin.set_roles(db, acting, users["admin"].id, ["reviewer"])
    assert refused.value.code == "LAST_ADMIN"


def test_another_administrator_can_be_made_and_removed(sign_in, users):
    admin = sign_in("admin")
    reviewer_id = users["reviewer"].id
    made = admin.put(
        f"{API}/admin/users/{reviewer_id}/roles", json={"roles": ["reviewer", "admin"]}
    )
    assert sorted(made.json()["roles"]) == ["admin", "reviewer"]
    assert sign_in("reviewer").get(f"{API}/admin/users").status_code == 200
    removed = admin.put(f"{API}/admin/users/{reviewer_id}/roles", json={"roles": ["reviewer"]})
    assert removed.json()["roles"] == ["reviewer"]


def test_a_mentor_with_open_tickets_keeps_the_role(sign_in, users, db):
    ticket = escalate(sign_in("junior1"))
    db.execute(
        update(Ticket)
        .where(Ticket.id == ticket["id"])
        .values(assigned_to_user_id=users["mentor2"].id, status="in_progress")
    )
    db.commit()
    response = sign_in("admin").put(
        f"{API}/admin/users/{users['mentor2'].id}/roles", json={"roles": ["junior"]}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "MENTOR_HAS_OPEN_TICKETS"


def test_losing_the_mentor_role_ends_their_mentorships(sign_in, users, db):
    response = sign_in("admin").put(
        f"{API}/admin/users/{users['mentor1'].id}/roles", json={"roles": ["reviewer"]}
    )
    assert response.status_code == 200, response.text
    active = db.scalars(
        select(MentorAssignment).where(
            MentorAssignment.mentor_user_id == users["mentor1"].id, MentorAssignment.active
        )
    ).all()
    assert active == []
    assert sign_in("junior1").get(f"{API}/users/me/onboarding").json()["mentor"] is None


# --- Teams and the AI -------------------------------------------------------------------------


def test_a_team_move_changes_what_the_ai_can_use_at_once(sign_in, users, team_document):  # noqa: F811
    admin, junior = sign_in("admin"), sign_in("junior2")
    assert _reply(junior)["evidence_status"] == "insufficient"

    payments = _team_id(admin, "Payments")
    moved = admin.put(f"{API}/admin/users/{users['junior2'].id}/team", json={"team_id": payments})
    assert moved.status_code == 200, moved.text
    assert moved.json()["team"]["name"] == "Payments"
    assert moved.json()["department"]["name"] == "Engineering"
    # The same session: the next question already uses the Payments document.
    allowed = _reply(junior)
    assert allowed["evidence_status"] == "supported"
    assert allowed["sources"][0]["source_id"] == team_document["id"]

    admin.put(
        f"{API}/admin/users/{users['junior2'].id}/team",
        json={"team_id": _team_id(admin, "Mobile apps")},
    )
    assert _reply(junior)["evidence_status"] == "insufficient"


def test_without_a_team_a_department_can_be_chosen(sign_in, users, db):
    admin = sign_in("admin")
    department = _options(admin)["departments"][0]
    response = admin.put(
        f"{API}/admin/users/{users['junior1'].id}/team",
        json={"team_id": None, "department_id": department["id"]},
    )
    assert response.json()["team"] is None
    assert response.json()["department"] == department
    record = db.scalar(select(AuditLog).where(AuditLog.action == "user.team_changed"))
    assert record.metadata_json["to_team"] is None


def test_an_unknown_team_is_refused(sign_in, users):
    response = sign_in("admin").put(
        f"{API}/admin/users/{users['junior1'].id}/team", json={"team_id": str(uuid.uuid4())}
    )
    assert response.status_code == 422


# --- Departments and teams --------------------------------------------------------------------


def test_departments_and_teams_are_created_and_renamed(sign_in, users, db):
    admin = sign_in("admin")
    created = admin.post(f"{API}/admin/departments", json={"name": "Operations"})
    assert created.status_code == 201, created.text
    department = created.json()
    assert department | {"id": None} == {
        "id": None,
        "name": "Operations",
        "description": "",
        "teams": 0,
        "people": 0,
    }
    assert admin.post(f"{API}/admin/departments", json={"name": "operations"}).status_code == 409

    team = admin.post(
        f"{API}/admin/teams", json={"name": "Support", "department_id": department["id"]}
    )
    assert team.status_code == 201, team.text
    assert team.json()["department"]["name"] == "Operations"
    same = admin.post(
        f"{API}/admin/teams", json={"name": "support", "department_id": department["id"]}
    )
    assert same.status_code == 409

    renamed = admin.patch(
        f"{API}/admin/teams/{team.json()['id']}", json={"name": "Customer support"}
    )
    assert renamed.json()["name"] == "Customer support"
    renamed = admin.patch(f"{API}/admin/departments/{department['id']}", json={"name": "Ops"})
    assert renamed.json()["name"] == "Ops"
    actions = set(db.scalars(select(AuditLog.action)))
    assert {"department.created", "team.created", "team.updated", "department.updated"} <= actions


def test_moving_a_team_moves_its_members_department(sign_in, users, db):
    admin = sign_in("admin")
    department = admin.post(f"{API}/admin/departments", json={"name": "Finance"}).json()
    payments = _team_id(admin, "Payments")
    moved = admin.patch(f"{API}/admin/teams/{payments}", json={"department_id": department["id"]})
    assert moved.status_code == 200, moved.text
    assert moved.json()["department"]["name"] == "Finance"
    assert moved.json()["members"] >= 1
    db.expire_all()
    assert str(db.get(User, users["junior1"].id).department_id) == department["id"]
    assert _person(admin, users["junior1"].id)["department"]["name"] == "Finance"


def test_team_lists_count_members(sign_in):
    teams = sign_in("admin").get(f"{API}/admin/teams").json()
    payments = next(team for team in teams if team["name"] == "Payments")
    assert payments["members"] >= 1
    departments = sign_in("admin").get(f"{API}/admin/departments").json()
    assert all(item["teams"] >= 1 for item in departments)


# --- Mentor assignments -----------------------------------------------------------------------


def test_an_administrator_assigns_a_mentor_and_both_are_told(sign_in, users, db):
    admin = sign_in("admin")
    junior_id = users["junior3"].id
    response = admin.put(
        f"{API}/admin/users/{junior_id}/mentor", json={"mentor_user_id": str(users["mentor2"].id)}
    )
    assert response.status_code == 200, response.text
    assert response.json()["mentor"]["name"] == "Tomas Silva"
    assert sign_in("junior3").get(f"{API}/users/me/onboarding").json()["mentor"]["name"] == (
        "Tomas Silva"
    )
    told = {
        row.recipient_user_id: row.type
        for row in db.scalars(select(Notification).where(Notification.type.like("ment%_assigned")))
    }
    assert told == {junior_id: "mentor_assigned", users["mentor2"].id: "mentee_assigned"}
    assert db.scalar(select(AuditLog).where(AuditLog.action == "mentoring.assigned")) is not None


def test_a_new_mentor_replaces_the_old_one_and_none_ends_it(sign_in, users, db):
    admin = sign_in("admin")
    junior_id = users["junior1"].id  # Meera Iyer's mentee in the demo data
    admin.put(
        f"{API}/admin/users/{junior_id}/mentor", json={"mentor_user_id": str(users["mentor2"].id)}
    )
    rows = db.scalars(
        select(MentorAssignment).where(MentorAssignment.junior_user_id == junior_id)
    ).all()
    assert sorted((row.mentor_user_id == users["mentor2"].id, row.active) for row in rows) == [
        (False, False),
        (True, True),
    ]
    ended = admin.put(f"{API}/admin/users/{junior_id}/mentor", json={"mentor_user_id": None})
    assert ended.json()["mentor"] is None
    assert db.scalar(select(AuditLog).where(AuditLog.action == "mentoring.ended")) is not None


def test_only_juniors_get_a_mentor_and_only_mentors_can_be_one(sign_in, users):
    admin = sign_in("admin")
    not_a_junior = admin.put(
        f"{API}/admin/users/{users['reviewer'].id}/mentor",
        json={"mentor_user_id": str(users["mentor1"].id)},
    )
    assert not_a_junior.status_code == 422
    not_a_mentor = admin.put(
        f"{API}/admin/users/{users['junior3'].id}/mentor",
        json={"mentor_user_id": str(users["reviewer"].id)},
    )
    assert not_a_mentor.status_code == 422


def test_the_options_list_the_mentors(sign_in):
    mentors = {person["name"] for person in _options(sign_in("admin"))["mentors"]}
    assert mentors == {"Meera Iyer", "Tomas Silva"}


# --- Expertise --------------------------------------------------------------------------------


def test_an_administrator_sets_a_mentors_expertise(sign_in, users, db):
    admin = sign_in("admin")
    response = admin.put(
        f"{API}/admin/users/{users['mentor2'].id}/expertise",
        json={"expertise_tags": ["Kubernetes", "kubernetes", "Go"]},
    )
    assert response.status_code == 200, response.text
    assert response.json()["expertise_tags"] == ["Kubernetes", "Go"]
    profile = sign_in("junior1").get(f"{API}/mentors/{users['mentor2'].id}").json()
    assert profile["expertise_tags"] == ["Kubernetes", "Go"]
    refused = admin.put(
        f"{API}/admin/users/{users['junior1'].id}/expertise", json={"expertise_tags": ["Go"]}
    )
    assert refused.status_code == 422
