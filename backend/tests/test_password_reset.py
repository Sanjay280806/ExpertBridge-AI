"""Slice 6.2: forgetting a password, and single-use reset links issued by an administrator."""

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.core.security import CSRF_COOKIE, CSRF_HEADER, REFRESH_COOKIE
from app.main import app
from app.models import AuditLog, Notification, PasswordReset, User, utcnow
from tests.test_people_admin import PASSWORD, _accept, _invite, _token

API = "/api/v1"
NEW_PASSWORD = "a-different-long-password"
EMAIL = "ravi@example.com"


def _new_person(sign_in) -> str:
    """A person who joined by invitation: demo accounts keep their password."""
    _, response = _accept(_token(_invite(sign_in("admin"), email=EMAIL)))
    assert response.status_code == 200, response.text
    return response.json()["id"]


def _sign_in(password: str = PASSWORD) -> tuple[TestClient, int]:
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post(f"{API}/auth/login", json={"email": EMAIL, "password": password})
    if response.status_code == 200:
        client.headers[CSRF_HEADER] = client.cookies[CSRF_COOKIE]
    return client, response.status_code


def _issue(admin: TestClient, user_id: str) -> str:
    response = admin.post(f"{API}/admin/users/{user_id}/reset-link")
    assert response.status_code == 201, response.text
    link = response.json()["link"]
    assert link.startswith("/reset-password/")
    return link.removeprefix("/reset-password/")


def _reset(token: str, password: str = NEW_PASSWORD) -> int:
    with TestClient(app) as client:
        return client.post(
            f"{API}/auth/password-resets/{token}", json={"password": password}
        ).status_code


# --- The slice's "done when" ------------------------------------------------------------------


def test_a_reset_ends_old_sessions_and_tokens(sign_in, db):
    user_id = _new_person(sign_in)
    browser, status = _sign_in()
    assert status == 200
    old_refresh = browser.cookies[REFRESH_COOKIE]

    token = _issue(sign_in("admin"), user_id)
    lookup = TestClient(app).get(f"{API}/auth/password-resets/{token}")
    assert lookup.status_code == 200
    assert lookup.json()["email"] == EMAIL
    assert _reset(token) == 204

    # The open session and its refresh token stop working.
    assert browser.get(f"{API}/users/me").status_code == 401
    with TestClient(app, cookies={REFRESH_COOKIE: old_refresh}) as copy:
        copy.headers[CSRF_HEADER] = browser.headers[CSRF_HEADER]
        assert copy.post(f"{API}/auth/refresh").status_code == 401
    # The old password no longer works, the new one does.
    assert _sign_in(PASSWORD)[1] == 401
    assert _sign_in(NEW_PASSWORD)[1] == 200
    # The link works once.
    assert _reset(token, "yet-another-long-password") == 404

    actions = list(db.scalars(select(AuditLog.action).where(AuditLog.entity_id == user_id)))
    assert "password_reset.issued" in actions
    assert "password_reset.used" in actions
    told = db.scalars(select(Notification).where(Notification.recipient_user_id == user_id)).all()
    assert [item.type for item in told] == ["password_changed"]


# --- Links ------------------------------------------------------------------------------------


def test_only_the_newest_link_works(sign_in):
    user_id = _new_person(sign_in)
    admin = sign_in("admin")
    first = _issue(admin, user_id)
    second = _issue(admin, user_id)
    assert _reset(first) == 404
    assert _reset(second) == 204


def test_an_expired_link_does_not_work(sign_in, db):
    token = _issue(sign_in("admin"), _new_person(sign_in))
    db.execute(update(PasswordReset).values(expires_at=utcnow() - timedelta(minutes=1)))
    db.commit()
    with TestClient(app) as client:
        response = client.get(f"{API}/auth/password-resets/{token}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESET_LINK_INVALID"
    assert _reset(token) == 404


def test_a_link_stops_working_when_the_person_is_deactivated(sign_in):
    user_id = _new_person(sign_in)
    admin = sign_in("admin")
    token = _issue(admin, user_id)
    admin.post(f"{API}/admin/users/{user_id}/deactivate")
    assert _reset(token) == 404
    response = admin.post(f"{API}/admin/users/{user_id}/reset-link")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "USER_INACTIVE"


def test_the_link_is_stored_only_as_a_hash(sign_in, db):
    token = _issue(sign_in("admin"), _new_person(sign_in))
    stored = db.scalar(select(PasswordReset))
    assert token not in stored.token_hash
    assert len(stored.token_hash) == 64


def test_a_guessed_link_is_refused():
    with TestClient(app) as client:
        assert client.get(f"{API}/auth/password-resets/guess").status_code == 404
        response = client.post(f"{API}/auth/password-resets/guess", json={"password": NEW_PASSWORD})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RESET_LINK_INVALID"


def test_a_short_password_is_refused_and_the_link_still_works(sign_in):
    token = _issue(sign_in("admin"), _new_person(sign_in))
    assert _reset(token, "too-short") == 422
    assert _reset(token) == 204


def test_demo_accounts_keep_their_password(sign_in, users):
    response = sign_in("admin").post(f"{API}/admin/users/{users['junior1'].id}/reset-link")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "DEMO_PASSWORD_FIXED"


def test_using_a_link_from_another_website_is_refused(sign_in):
    token = _issue(sign_in("admin"), _new_person(sign_in))
    with TestClient(app) as client:
        response = client.post(
            f"{API}/auth/password-resets/{token}",
            json={"password": NEW_PASSWORD},
            headers={"Origin": "https://evil.example"},
        )
    assert response.status_code == 403
    assert _reset(token) == 204


# --- Asking for a reset -----------------------------------------------------------------------


def _forgot(email: str) -> dict:
    with TestClient(app) as client:
        response = client.post(f"{API}/auth/forgot-password", json={"email": email})
    assert response.status_code == 202, response.text
    return response.json()


def test_the_answer_is_the_same_whether_or_not_the_account_exists(sign_in):
    _new_person(sign_in)
    assert (
        _forgot(EMAIL)
        == _forgot("nobody@example.com")
        == _forgot("junior1@demo.expertbridge.example")
    )


def test_a_request_tells_administrators_once_an_hour(sign_in, users, db):
    user_id = _new_person(sign_in)
    _forgot(EMAIL.upper())
    _forgot(EMAIL)
    rows = db.scalars(
        select(Notification).where(Notification.type == "password_reset_requested")
    ).all()
    assert [row.recipient_user_id for row in rows] == [users["admin"].id]
    assert str(rows[0].target_id) == user_id
    assert rows[0].target_type == "user"
    # The administrator sees it among their notifications.
    found = sign_in("admin").get(f"{API}/notifications").json()["items"]
    assert any(item["type"] == "password_reset_requested" for item in found)


def test_unknown_deactivated_and_demo_accounts_tell_nobody(sign_in, db):
    user_id = _new_person(sign_in)
    db.execute(update(User).where(User.id == user_id).values(is_active=False))
    db.commit()
    for email in (EMAIL, "nobody@example.com", "junior1@demo.expertbridge.example"):
        _forgot(email)
    assert (
        db.scalars(
            select(Notification).where(Notification.type == "password_reset_requested")
        ).all()
        == []
    )


def test_requests_are_rate_limited(sign_in):
    _new_person(sign_in)
    with TestClient(app) as client:
        statuses = [
            client.post(f"{API}/auth/forgot-password", json={"email": EMAIL}).status_code
            for _ in range(7)
        ]
    assert statuses[:5] == [202] * 5
    assert statuses[-1] == 429
