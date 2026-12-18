"""Slice 5.2: your own profile. Permitted fields only, a safe picture, the same data everywhere."""

import struct
import zlib
from datetime import date, timedelta

import pymupdf
import pytest
from sqlalchemy import select

from app.core.db import session_scope
from app.core.security import CSRF_COOKIE, CSRF_HEADER
from app.models import AuditLog, User
from app.seed import DEMO_PASSWORD
from app.services import profile
from tests.conftest import escalate

API = "/api/v1"


def _picture(width: int = 800, height: int = 600, kind: str = "png") -> bytes:
    picture = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height), False)
    picture.clear_with(180)
    return picture.tobytes(kind)


def _with_location(jpeg: bytes) -> bytes:
    """A JPEG with an extra metadata block, like the place where a photo was taken."""
    secret = b"Exif\x00\x00GPS 51.5007 N 0.1246 W"
    return jpeg[:2] + b"\xff\xe1" + struct.pack(">H", len(secret) + 2) + secret + jpeg[2:]


def _png_header(width: int, height: int) -> bytes:
    """Only the start of a PNG: enough to claim a size without the pixels."""
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunk = b"IHDR" + header
    return (
        b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + chunk + struct.pack(">I", zlib.crc32(chunk))
    )


# --- Editing -----------------------------------------------------------------------------------


def test_permitted_fields_are_saved_and_shown_everywhere(sign_in):
    junior = sign_in("junior1")
    response = junior.patch(
        f"{API}/users/me",
        json={
            "name": "Arun K. Kumar",
            "job_title": "Backend Developer",
            "experience_level": "Six months",
            "onboarding_date": "2026-09-01",
        },
    )
    assert response.status_code == 200, response.text
    me = junior.get(f"{API}/users/me").json()
    assert (me["name"], me["job_title"], me["experience_level"], me["onboarding_date"]) == (
        "Arun K. Kumar",
        "Backend Developer",
        "Six months",
        "2026-09-01",
    )
    assert me["department"] == "Engineering"
    assert me["team"]["name"] == "Payments"

    # Other people see the new name too, for example a mentor on the ticket.
    ticket = escalate(junior)
    shown = sign_in("mentor1").get(f"{API}/tickets/{ticket['id']}").json()
    assert shown["created_by"]["name"] == "Arun K. Kumar"

    with session_scope() as db:
        entry = db.scalar(select(AuditLog).where(AuditLog.action == "user.profile_updated"))
        # Only the names of the fields, never the values.
        assert entry.metadata_json == {
            "fields": ["experience_level", "job_title", "name", "onboarding_date"]
        }


def test_only_the_fields_sent_change_and_empty_optional_fields_are_cleared(sign_in):
    junior = sign_in("junior1")
    before = junior.get(f"{API}/users/me").json()
    me = junior.patch(f"{API}/users/me", json={"job_title": "  "}).json()
    assert me["job_title"] is None
    assert me["name"] == before["name"]
    assert me["experience_level"] == before["experience_level"]


@pytest.mark.parametrize(
    "change",
    [
        {"roles": ["admin"]},
        {"role": "admin"},
        {"team_id": "00000000-0000-0000-0000-000000000000"},
        {"department_id": "00000000-0000-0000-0000-000000000000"},
        {"is_active": False},
        {"permissions": ["users.manage"]},
    ],
)
def test_changing_ones_own_role_team_or_department_is_refused(sign_in, change):
    junior = sign_in("junior1")
    response = junior.patch(f"{API}/users/me", json={**change, "name": "Arun"})
    assert response.status_code == 422
    assert "set by an administrator" in response.json()["error"]["details"][0]["message"]
    me = junior.get(f"{API}/users/me").json()
    assert me["roles"] == ["junior"]
    assert me["name"] == "Arun Kumar"
    assert me["team"]["name"] == "Payments"


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"name": ""}, "name"),
        ({"name": None}, "name"),
        ({"name": "x" * 201}, "name"),
        ({"job_title": "x" * 201}, "job_title"),
        ({"experience_level": "x" * 51}, "experience_level"),
        ({"email": "not-an-email"}, "email"),
        ({"onboarding_date": "1985-01-01"}, "onboarding_date"),
        ({"onboarding_date": str(date.today() + timedelta(days=400))}, "onboarding_date"),
        ({"nickname": "Aru"}, "nickname"),
    ],
)
def test_invalid_values_are_refused_with_the_field(sign_in, change, field):
    response = sign_in("junior1").patch(f"{API}/users/me", json=change)
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == field


def _real_account(email: str = "casey@example.org") -> None:
    """Demo accounts keep their email, so these tests use an account outside the demo domain."""
    with session_scope() as db:
        user = db.scalar(select(User).where(User.email.like("junior3@%")))
        user.email = email
        db.commit()


def _sign_in_as(client, email: str):
    response = client.post(f"{API}/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert response.status_code == 200, response.text
    client.headers[CSRF_HEADER] = client.cookies[CSRF_COOKIE]
    return client


@pytest.fixture
def casey(sign_in):
    _real_account()
    client = sign_in("junior1")
    client.post(f"{API}/auth/logout")
    client.cookies.clear()
    return _sign_in_as(client, "casey@example.org")


def test_a_new_email_needs_the_current_password_and_is_used_to_sign_in(casey):
    response = casey.patch(f"{API}/users/me", json={"email": "Casey.New@Example.org"})
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "current_password"
    response = casey.patch(
        f"{API}/users/me", json={"email": "casey.new@example.org", "current_password": "wrong"}
    )
    assert response.status_code == 422

    response = casey.patch(
        f"{API}/users/me",
        json={"email": "Casey.New@Example.org", "current_password": DEMO_PASSWORD},
    )
    assert response.status_code == 200, response.text
    assert response.json()["email"] == "casey.new@example.org"
    assert (
        casey.post(
            f"{API}/auth/login", json={"email": "casey.new@example.org", "password": DEMO_PASSWORD}
        ).status_code
        == 200
    )


def test_an_email_in_use_or_reserved_for_demos_is_refused(casey):
    taken = casey.patch(
        f"{API}/users/me",
        json={"email": "junior1@demo.expertbridge.example", "current_password": DEMO_PASSWORD},
    )
    assert taken.status_code == 422  # the demo domain is reserved
    with session_scope() as db:
        db.add(User(name="Other", email="other@example.org", password_hash="x"))
        db.commit()
    taken = casey.patch(
        f"{API}/users/me", json={"email": "other@example.org", "current_password": DEMO_PASSWORD}
    )
    assert taken.status_code == 409
    assert taken.json()["error"]["code"] == "EMAIL_TAKEN"


def test_demo_accounts_keep_their_email(sign_in):
    response = sign_in("junior1").patch(
        f"{API}/users/me", json={"email": "arun@example.org", "current_password": DEMO_PASSWORD}
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "DEMO_EMAIL_FIXED"


# --- Picture -----------------------------------------------------------------------------------


def test_a_picture_is_made_small_stripped_and_shown_only_to_its_owner(sign_in):
    junior = sign_in("junior1")
    jpeg = _with_location(_picture(1600, 1200, "jpg"))
    response = junior.put(f"{API}/users/me/avatar", files={"file": ("me.jpg", jpeg)})
    assert response.status_code == 200, response.text
    url = response.json()["avatar_url"]
    assert url.startswith("/api/v1/users/me/avatar?v=")

    picture = junior.get(url)
    assert picture.status_code == 200
    assert picture.headers["content-type"] == "image/png"
    assert b"GPS" not in picture.content
    assert profile.image_size(picture.content) == (400, 300)

    # Another person asking for "my picture" gets their own: none.
    assert sign_in("junior2").get(url).status_code == 404

    second = junior.put(f"{API}/users/me/avatar", files={"file": ("me.png", _picture())}).json()
    assert second["avatar_url"] != url
    assert junior.delete(f"{API}/users/me/avatar").json()["avatar_url"] is None
    assert junior.get(url).status_code == 404


@pytest.mark.parametrize(
    ("content", "status"),
    [
        (b"%PDF-1.7 renamed", 415),
        (b"GIF89a" + b"0" * 20, 415),
        (_png_header(50_000, 50_000), 422),  # refused before decoding
        (b"\x89PNG\r\n\x1a\n" + b"damaged" * 10, 422),
        (b"\xff\xd8\xff" + b"\x00" * 50, 422),
    ],
)
def test_other_files_and_damaged_or_huge_pictures_are_refused(sign_in, content, status):
    response = sign_in("junior1").put(f"{API}/users/me/avatar", files={"file": ("me.png", content)})
    assert response.status_code == status


def test_a_picture_over_one_megabyte_is_refused(sign_in, monkeypatch):
    monkeypatch.setattr(profile, "AVATAR_MAX_BYTES", 1000)
    response = sign_in("junior1").put(
        f"{API}/users/me/avatar", files={"file": ("me.png", _picture())}
    )
    assert response.status_code == 413


def test_image_size_reads_png_and_jpeg_headers():
    assert profile.image_size(_picture(30, 20)) == (30, 20)
    assert profile.image_size(_picture(30, 20, "jpg")) == (30, 20)
    assert profile.image_size(b"\xff\xd8\xff\xe0") is None


# --- Skills on the profile ---------------------------------------------------------------------


def test_the_profile_lists_only_rated_skills(sign_in):
    from app.seed_learning import seed_learning

    with session_scope() as db:
        skill_id = str(seed_learning(db).skill_id)
    junior = sign_in("junior1")
    assert junior.get(f"{API}/users/me/skills").json() == []
    junior.put(f"{API}/users/me/skills/{skill_id}", json={"level": 4})
    [git] = junior.get(f"{API}/users/me/skills").json()
    assert (git["name"], git["self_assessed_level"]) == ("Git", 4)
    assert sign_in("junior2").get(f"{API}/users/me/skills").json() == []
