"""Slice 6.1: inviting, editing and deactivating people, and optional self-registration."""

import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.errors import AppError
from app.core.permissions import permissions_for
from app.core.security import CSRF_COOKIE, CSRF_HEADER
from app.main import app
from app.models import AuditLog, Invitation, User, UserSession, utcnow
from app.services import people_admin
from app.services.auth import CurrentUser
from tests.conftest import ask

API = "/api/v1"
PASSWORD = "a-long-enough-password"


def _invite(admin: TestClient, **fields) -> dict:
    body = {"email": "new.joiner@example.com", "name": "Ravi Menon", "role": "junior"} | fields
    response = admin.post(f"{API}/admin/invitations", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _token(invitation: dict) -> str:
    assert invitation["link"].startswith("/invite/")
    return invitation["link"].removeprefix("/invite/")


def _accept(token: str, password: str = PASSWORD) -> tuple[TestClient, object]:
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(f"{API}/auth/invitations/{token}/accept", json={"password": password})
    if response.status_code == 200:
        client.headers[CSRF_HEADER] = client.cookies[CSRF_COOKIE]
    return client, response


def _team(admin: TestClient, name: str) -> dict:
    options = admin.get(f"{API}/admin/users/options").json()
    return next(team for team in options["teams"] if team["name"] == name)


# --- The slice's "done when" ------------------------------------------------------------------


def test_an_invited_person_joins_onboards_asks_and_is_refused_after_deactivation(sign_in, db):
    admin = sign_in("admin")
    payments = _team(admin, "Payments")
    invitation = _invite(admin, role="junior", team_id=payments["id"], job_title="Graduate")
    assert invitation["status"] == "pending"
    token = _token(invitation)

    # The person sees who the link is for before choosing a password.
    lookup = TestClient(app).get(f"{API}/auth/invitations/{token}")
    assert lookup.status_code == 200
    assert lookup.json() | {"expires_at": None} == {
        "name": "Ravi Menon",
        "email": "new.joiner@example.com",
        "role": "junior",
        "team": "Payments",
        "expires_at": None,
    }

    newcomer, response = _accept(token)
    assert response.status_code == 200, response.text
    me = response.json()
    assert me["roles"] == ["junior"]
    assert me["team"]["name"] == "Payments"
    assert me["job_title"] == "Graduate"
    assert me["onboarding_completed"] is False

    done = newcomer.post(f"{API}/users/me/complete-onboarding", json={})
    assert done.status_code == 200, done.text
    assert done.json()["onboarding_completed"] is True

    answer = ask(newcomer, "How do I name a branch for a bug fix?")
    assert answer["conversation_id"]

    # The new person can sign in again with the password they chose.
    again = TestClient(app).post(
        f"{API}/auth/login", json={"email": "new.joiner@example.com", "password": PASSWORD}
    )
    assert again.status_code == 200

    user_id = me["id"]
    deactivated = admin.post(f"{API}/admin/users/{user_id}/deactivate")
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["is_active"] is False
    assert newcomer.get(f"{API}/users/me").status_code == 401
    open_sessions = db.scalars(
        select(UserSession).where(UserSession.user_id == me["id"], UserSession.revoked_at.is_(None))
    ).all()
    assert open_sessions == []
    refused = TestClient(app).post(
        f"{API}/auth/login", json={"email": "new.joiner@example.com", "password": PASSWORD}
    )
    assert refused.status_code == 401

    actions = set(db.scalars(select(AuditLog.action)))
    assert {"invitation.created", "invitation.accepted", "user.created", "user.deactivated"} <= (
        actions
    )


# --- Invitations ------------------------------------------------------------------------------


def test_an_invitation_link_works_once(sign_in):
    token = _token(_invite(sign_in("admin")))
    _, first = _accept(token)
    assert first.status_code == 200
    _, second = _accept(token)
    assert second.status_code == 404
    assert second.json()["error"]["code"] == "INVITATION_INVALID"
    assert TestClient(app).get(f"{API}/auth/invitations/{token}").status_code == 404


def test_an_expired_or_withdrawn_invitation_does_not_work(sign_in, db):
    admin = sign_in("admin")
    expired = _invite(admin, email="late@example.com")
    db.execute(
        update(Invitation)
        .where(Invitation.id == expired["id"])
        .values(expires_at=utcnow() - timedelta(minutes=1))
    )
    db.commit()
    _, response = _accept(_token(expired))
    assert response.status_code == 404
    listed = {item["id"]: item["status"] for item in admin.get(f"{API}/admin/invitations").json()}
    assert listed[expired["id"]] == "expired"

    withdrawn = _invite(admin, email="withdrawn@example.com")
    assert admin.delete(f"{API}/admin/invitations/{withdrawn['id']}").status_code == 204
    _, response = _accept(_token(withdrawn))
    assert response.status_code == 404
    assert withdrawn["id"] not in {
        item["id"] for item in admin.get(f"{API}/admin/invitations").json()
    }
    # Withdrawing twice: the invitation is no longer open.
    assert admin.delete(f"{API}/admin/invitations/{withdrawn['id']}").status_code == 404


def test_a_guessed_link_gets_the_same_answer_as_a_used_one():
    with TestClient(app) as client:
        response = client.get(f"{API}/auth/invitations/not-a-real-token")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "INVITATION_INVALID"


def test_a_new_invitation_replaces_the_open_one(sign_in):
    admin = sign_in("admin")
    first = _invite(admin)
    second = _invite(admin, role="mentor")
    _, response = _accept(_token(first))
    assert response.status_code == 404
    _, response = _accept(_token(second))
    assert response.status_code == 200
    assert response.json()["roles"] == ["mentor"]


def test_the_link_is_stored_only_as_a_hash(sign_in, db):
    invitation = _invite(sign_in("admin"))
    stored = db.get(Invitation, invitation["id"])
    assert _token(invitation) not in stored.token_hash
    assert len(stored.token_hash) == 64
    assert "link" not in sign_in("admin").get(f"{API}/admin/invitations").json()[0]


@pytest.mark.parametrize(
    ("email", "status", "code"),
    [
        ("mentor1@demo.expertbridge.example", 422, "VALIDATION_ERROR"),
        ("not-an-email", 422, "VALIDATION_ERROR"),
    ],
)
def test_invitations_refuse_reserved_or_invalid_addresses(sign_in, email, status, code):
    response = sign_in("admin").post(
        f"{API}/admin/invitations", json={"email": email, "name": "Someone"}
    )
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_an_address_already_in_use_cannot_be_invited(sign_in, db):
    admin = sign_in("admin")
    _, accepted = _accept(_token(_invite(admin, email="taken@example.com")))
    assert accepted.status_code == 200
    response = admin.post(
        f"{API}/admin/invitations", json={"email": "Taken@Example.com", "name": "Again"}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_TAKEN"


def test_an_unknown_team_or_role_is_refused(sign_in):
    admin = sign_in("admin")
    response = admin.post(
        f"{API}/admin/invitations",
        json={
            "email": "x@example.com",
            "name": "X",
            "team_id": "6f1c7a52-0000-4000-8000-000000000000",
        },
    )
    assert response.status_code == 422
    response = admin.post(
        f"{API}/admin/invitations", json={"email": "x@example.com", "name": "X", "role": "owner"}
    )
    assert response.status_code == 422


def test_a_short_password_is_refused_and_the_link_still_works(sign_in):
    token = _token(_invite(sign_in("admin")))
    _, response = _accept(token, "too-short")
    assert response.status_code == 422
    _, response = _accept(token)
    assert response.status_code == 200


def test_accepting_from_another_website_is_refused(sign_in):
    token = _token(_invite(sign_in("admin")))
    with TestClient(app) as client:
        response = client.post(
            f"{API}/auth/invitations/{token}/accept",
            json={"password": PASSWORD},
            headers={"Origin": "https://evil.example"},
        )
    assert response.status_code == 403


# --- The user list and editing ----------------------------------------------------------------


def test_the_list_searches_and_filters(sign_in, users):
    admin = sign_in("admin")
    everyone = admin.get(f"{API}/admin/users").json()
    assert everyone["total"] == len(users)
    item = everyone["items"][0]
    assert set(item) == {
        "id",
        "name",
        "email",
        "job_title",
        "experience_level",
        "roles",
        "team",
        "department",
        "mentor",
        "expertise_tags",
        "is_active",
        "is_demo",
        "onboarding_completed",
        "created_at",
        "last_login_at",
    }

    found = admin.get(f"{API}/admin/users", params={"q": "meera"}).json()
    assert [person["name"] for person in found["items"]] == ["Meera Iyer"]
    mentors = admin.get(f"{API}/admin/users", params={"role": "mentor"}).json()
    assert {person["name"] for person in mentors["items"]} == {"Meera Iyer", "Tomas Silva"}
    payments = _team(admin, "Payments")
    in_team = admin.get(f"{API}/admin/users", params={"team_id": payments["id"]}).json()
    assert in_team["total"] >= 1
    assert all(person["team"]["id"] == payments["id"] for person in in_team["items"])

    admin.post(f"{API}/admin/users/{users['junior3'].id}/deactivate")
    inactive = admin.get(f"{API}/admin/users", params={"status": "inactive"}).json()
    assert [person["name"] for person in inactive["items"]] == ["Sam Carter"]
    active = admin.get(f"{API}/admin/users", params={"status": "active"}).json()
    assert active["total"] == len(users) - 1
    # A percent sign is searched for, not used as a wildcard.
    assert admin.get(f"{API}/admin/users", params={"q": "%"}).json()["total"] == 0


def test_editing_a_person_is_audited_by_field_name(sign_in, users, db):
    admin = sign_in("admin")
    user_id = users["junior2"].id
    response = admin.patch(
        f"{API}/admin/users/{user_id}", json={"job_title": "Data Analyst", "name": "Lena F."}
    )
    assert response.status_code == 200, response.text
    assert response.json()["job_title"] == "Data Analyst"
    record = db.scalar(select(AuditLog).where(AuditLog.action == "user.updated"))
    assert record.metadata_json == {"fields": ["job_title", "name"]}
    assert record.actor_user_id == users["admin"].id


def test_demo_accounts_keep_their_email(sign_in, users):
    response = sign_in("admin").patch(
        f"{API}/admin/users/{users['junior2'].id}", json={"email": "lena@example.com"}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "DEMO_EMAIL_FIXED"


def test_an_invited_persons_email_can_change_but_not_to_one_in_use(sign_in):
    admin = sign_in("admin")
    _, response = _accept(_token(_invite(admin, email="first@example.com")))
    user_id = response.json()["id"]
    changed = admin.patch(f"{API}/admin/users/{user_id}", json={"email": "Second@Example.com"})
    assert changed.status_code == 200
    assert changed.json()["email"] == "second@example.com"
    _, other = _accept(_token(_invite(admin, email="third@example.com")))
    taken = admin.patch(
        f"{API}/admin/users/{other.json()['id']}", json={"email": "second@example.com"}
    )
    assert taken.status_code == 409


def test_roles_and_teams_cannot_be_changed_through_editing(sign_in, users):
    response = sign_in("admin").patch(
        f"{API}/admin/users/{users['junior1'].id}", json={"roles": ["admin"]}
    )
    assert response.status_code == 422


# --- Deactivation -----------------------------------------------------------------------------


def test_deactivation_ends_every_session_and_reactivation_lets_them_back(sign_in, users):
    admin = sign_in("admin")
    first, second = sign_in("junior1"), sign_in("junior1")
    user_id = users["junior1"].id
    assert admin.post(f"{API}/admin/users/{user_id}/deactivate").status_code == 200
    assert first.get(f"{API}/users/me").status_code == 401
    assert second.get(f"{API}/users/me").status_code == 401

    reactivated = admin.post(f"{API}/admin/users/{user_id}/reactivate")
    assert reactivated.json()["is_active"] is True
    # The old sessions stay ended; signing in again works.
    assert first.get(f"{API}/users/me").status_code == 401
    assert sign_in("junior1").get(f"{API}/users/me").status_code == 200


def test_an_administrator_cannot_deactivate_themselves(sign_in, users):
    response = sign_in("admin").post(f"{API}/admin/users/{users['admin'].id}/deactivate")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CANNOT_DEACTIVATE_SELF"


def _signed_in(email: str) -> TestClient:
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    client.headers[CSRF_HEADER] = client.cookies[CSRF_COOKIE]
    return client


def test_one_administrator_may_deactivate_another(sign_in, users):
    admin = sign_in("admin")
    _, response = _accept(_token(_invite(admin, email="second.admin@example.com", role="admin")))
    second_id = response.json()["id"]
    second = _signed_in("second.admin@example.com")
    assert second.post(f"{API}/admin/users/{users['admin'].id}/deactivate").status_code == 200
    assert admin.get(f"{API}/users/me").status_code == 401
    assert second.post(f"{API}/admin/users/{users['admin'].id}/reactivate").status_code == 200
    assert sign_in("admin").post(f"{API}/admin/users/{second_id}/deactivate").status_code == 200
    assert second.get(f"{API}/users/me").status_code == 401


def test_the_last_active_administrator_stays_active(users, db):
    """Through the API another active administrator is always present, so the rule guards
    against two administrators deactivating each other at once. It is checked directly here."""
    # Another account acts with administrator rights, as a second administrator would.
    someone_else = db.get(User, users["reviewer"].id)
    acting = CurrentUser(someone_else, uuid.uuid4(), ["admin"], permissions_for(["admin"]))
    with pytest.raises(AppError) as refused:
        people_admin.deactivate(db, acting, users["admin"].id)
    assert refused.value.code == "LAST_ADMIN"
    db.rollback()
    assert db.get(User, users["admin"].id).is_active is True
    # Deactivating someone who is not an administrator is not affected by the rule.
    assert people_admin.deactivate(db, acting, users["junior1"].id).is_active is False


# --- Self-registration ------------------------------------------------------------------------


def test_registration_is_off_by_default(sign_in):
    with TestClient(app) as client:
        assert client.get(f"{API}/auth/registration").json() == {"enabled": False}
        response = client.post(
            f"{API}/auth/register",
            json={"name": "Visitor", "email": "visitor@example.com", "password": PASSWORD},
        )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "REGISTRATION_CLOSED"


def test_registration_creates_only_juniors_when_switched_on(sign_in, db):
    admin = sign_in("admin")
    switched = admin.put(f"{API}/admin/registration", json={"enabled": True})
    assert switched.json() == {"enabled": True}
    with TestClient(app) as client:
        assert client.get(f"{API}/auth/registration").json() == {"enabled": True}
        # Asking for another role is refused, not ignored.
        refused = client.post(
            f"{API}/auth/register",
            json={
                "name": "Visitor",
                "email": "visitor@example.com",
                "password": PASSWORD,
                "role": "admin",
            },
        )
        assert refused.status_code == 422
        response = client.post(
            f"{API}/auth/register",
            json={"name": "Visitor", "email": "Visitor@Example.com", "password": PASSWORD},
        )
        assert response.status_code == 201, response.text
        assert response.json()["roles"] == ["junior"]
        assert response.json()["email"] == "visitor@example.com"
        assert response.json()["onboarding_completed"] is False
        again = client.post(
            f"{API}/auth/register",
            json={"name": "Visitor", "email": "visitor@example.com", "password": PASSWORD},
        )
        assert again.status_code == 409
        demo = client.post(
            f"{API}/auth/register",
            json={"name": "Demo", "email": "x@demo.expertbridge.example", "password": PASSWORD},
        )
        assert demo.status_code == 422
    assert admin.put(f"{API}/admin/registration", json={"enabled": False}).status_code == 200
    record = db.scalar(select(AuditLog).where(AuditLog.action == "user.registered"))
    assert record is not None
