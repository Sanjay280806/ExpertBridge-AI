"""The command that creates the first administrator of a new installation (slice 6.12)."""

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import create_admin
from app.main import app
from app.models import AuditLog, User

EMAIL = "first.admin@example.org"
PASSWORD = "a-long-fictional-password"


def test_refused_while_an_admin_exists(capsys):
    assert create_admin.create(EMAIL, "Ada Admin", PASSWORD) == 1
    assert "exists already" in capsys.readouterr().err


def test_another_admin_can_sign_in_and_is_audited(db, tmp_path):
    secret = tmp_path / "password"
    secret.write_text(PASSWORD + "\n", encoding="utf-8")
    argv = ["--email", EMAIL, "--name", "Ada Admin", "--password-file", str(secret), "--another"]
    assert create_admin.main(argv) == 0

    user = db.scalar(select(User).where(User.email == EMAIL))
    assert user is not None and user.onboarding_completed
    entry = db.scalar(select(AuditLog).where(AuditLog.entity_id == user.id))
    assert entry.action == "user.created_by_command"

    with TestClient(app) as client:
        response = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
        assert response.status_code == 200
        assert "admin" in client.get("/api/v1/users/me").json()["roles"]

    # The same email cannot be used twice.
    assert create_admin.create(EMAIL, "Ada Again", PASSWORD, allow_more=True) == 1


def test_short_passwords_are_refused(db):
    assert create_admin.create(EMAIL, "Ada Admin", "short", allow_more=True) == 1
    assert db.scalar(select(User).where(User.email == EMAIL)) is None
