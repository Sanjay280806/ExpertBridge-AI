from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app import seed
from app.core.security import CSRF_HEADER, SESSION_COOKIE
from app.main import app
from app.models import AuditLog, User, UserSession, utcnow

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/users/me"


def _login(client: TestClient, email: str, password: str = seed.DEMO_PASSWORD, **kwargs):
    return client.post(LOGIN, json={"email": email, "password": password}, **kwargs)


@pytest.mark.parametrize(
    ("name", "role"),
    [("admin", "admin"), ("reviewer", "reviewer"), ("mentor1", "mentor"), ("junior1", "junior")],
)
def test_each_role_can_sign_in(sign_in, name, role):
    me = sign_in(name).get(ME).json()
    assert me["roles"] == [role]
    assert me["is_demo"] is True
    assert "password_hash" not in me


def test_email_is_not_case_sensitive():
    with TestClient(app) as client:
        assert _login(client, f"  ADMIN@{seed.DEMO_DOMAIN.upper()} ").status_code == 200


def test_session_cookie_cannot_be_read_by_scripts():
    with TestClient(app) as client:
        cookies = _login(client, f"junior1@{seed.DEMO_DOMAIN}").headers.get_list("set-cookie")
    session = next(c for c in cookies if c.startswith(SESSION_COOKIE))
    assert "HttpOnly" in session
    assert "samesite=lax" in session.lower()


def test_wrong_password_and_unknown_account_look_the_same():
    with TestClient(app) as client:
        wrong = _login(client, f"junior1@{seed.DEMO_DOMAIN}", "wrong-password")
        unknown = _login(client, "nobody@example.com", "wrong-password")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_inactive_account_cannot_sign_in(db, users):
    db.execute(update(User).where(User.id == users["junior1"].id).values(is_active=False))
    db.commit()
    with TestClient(app) as client:
        assert _login(client, f"junior1@{seed.DEMO_DOMAIN}").status_code == 401


def test_deactivating_an_account_ends_open_sessions(sign_in, db, users):
    client = sign_in("junior1")
    db.execute(update(User).where(User.id == users["junior1"].id).values(is_active=False))
    db.commit()
    assert client.get(ME).status_code == 401


def test_logout_ends_access_even_with_a_copied_cookie(sign_in):
    client = sign_in("junior1")
    copied = client.cookies[SESSION_COOKIE]
    assert client.post("/api/v1/auth/logout").status_code == 204
    with TestClient(app, cookies={SESSION_COOKIE: copied}) as thief:
        assert thief.get(ME).status_code == 401


def test_expired_session_is_refused(sign_in, db):
    client = sign_in("junior1")
    db.execute(update(UserSession).values(expires_at=utcnow() - timedelta(seconds=1)))
    db.commit()
    response = client.get(ME)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_AUTHENTICATED"


def test_forged_cookie_is_refused():
    with TestClient(app, cookies={SESSION_COOKIE: "not-a-real-token"}) as client:
        assert client.get(ME).status_code == 401


def test_login_attempts_are_limited():
    email = f"junior1@{seed.DEMO_DOMAIN}"
    with TestClient(app) as client:
        codes = [_login(client, email, "wrong-password").status_code for _ in range(6)]
        blocked = _login(client, email)  # even the right password has to wait
    assert codes == [401] * 5 + [429]
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"] == "60"


def test_changes_need_the_csrf_header(sign_in):
    client = sign_in("junior1")
    del client.headers[CSRF_HEADER]
    response = client.post("/api/v1/conversations")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_csrf_token_of_another_session_is_refused(sign_in):
    first, second = sign_in("junior1"), sign_in("junior2")
    first.headers[CSRF_HEADER] = second.headers[CSRF_HEADER]
    assert first.post("/api/v1/conversations").status_code == 403


def test_login_from_another_website_is_refused():
    email = f"junior1@{seed.DEMO_DOMAIN}"
    with TestClient(app) as client:
        bad = _login(client, email, headers={"Origin": "https://evil.example"})
        good = _login(client, email, headers={"Origin": "http://localhost:3000"})
    assert bad.status_code == 403
    assert good.status_code == 200


def test_sign_in_and_out_are_audited(sign_in, db, users):
    sign_in("junior1").post("/api/v1/auth/logout")
    actions = db.scalars(
        select(AuditLog.action).where(AuditLog.actor_user_id == users["junior1"].id)
    ).all()
    assert sorted(actions) == ["auth.login", "auth.logout"]
