"""Slice 6.5: announcements on every home page and as notifications."""

from datetime import timedelta

from sqlalchemy import select, update

from app.core.db import session_scope
from app.models import Announcement, AuditLog, Notification, utcnow
from app.services import announcements

URL = "/api/v1/admin/announcements"
EVERYONE = ("junior1", "mentor1", "reviewer", "admin")


def _post(admin, **fields) -> dict:
    body = {"title": "Office closed on Friday", "body": "The office is closed for maintenance."}
    response = admin.post(URL, json=body | fields)
    assert response.status_code == 201, response.text
    return response.json()


def test_an_announcement_reaches_every_role(sign_in, db):
    admin = sign_in("admin")
    created = _post(admin)
    assert created["status"] == "showing"
    assert created["notified_at"] is not None
    assert created["author"]["name"] == "Priya Raman"

    for name in EVERYONE:
        client = sign_in(name)
        home = client.get("/api/v1/dashboard").json()
        assert [item["title"] for item in home["announcements"]] == ["Office closed on Friday"]
        assert client.get("/api/v1/announcements").json()[0]["body"] == (
            "The office is closed for maintenance."
        )
    # A notification for everyone active except the author.
    recipients = db.scalars(
        select(Notification.recipient_user_id).where(Notification.type == "announcement")
    ).all()
    assert len(recipients) == 7
    notice = sign_in("junior1").get("/api/v1/notifications").json()["items"][0]
    assert notice["type"] == "announcement"
    assert notice["target_type"] == "announcement"
    assert db.scalar(select(AuditLog).where(AuditLog.action == "announcement.created"))


def test_a_later_start_is_shown_and_sent_only_when_it_comes(sign_in, db):
    admin = sign_in("admin")
    later = (utcnow() + timedelta(hours=2)).isoformat()
    created = _post(admin, starts_at=later)
    assert created["status"] == "scheduled"
    assert created["notified_at"] is None
    junior = sign_in("junior1")
    assert junior.get("/api/v1/announcements").json() == []
    with session_scope() as session:
        assert announcements.publish_due(session) == 0

    db.execute(update(Announcement).values(starts_at=utcnow() - timedelta(minutes=1)))
    db.commit()
    with session_scope() as session:
        assert announcements.publish_due(session) == 1
    with session_scope() as session:
        assert announcements.publish_due(session) == 0
    assert len(junior.get("/api/v1/announcements").json()) == 1
    assert db.scalar(select(Notification).where(Notification.type == "announcement")) is not None


def test_an_ended_or_withdrawn_announcement_is_no_longer_shown(sign_in, db):
    admin = sign_in("admin")
    first = _post(admin, title="First", ends_at=(utcnow() + timedelta(days=1)).isoformat())
    second = _post(admin, title="Second")
    withdrawn = admin.post(f"{URL}/{second['id']}/withdraw").json()
    assert withdrawn["status"] == "withdrawn"
    assert [a["title"] for a in sign_in("mentor1").get("/api/v1/announcements").json()] == ["First"]
    db.execute(
        update(Announcement)
        .where(Announcement.title == "First")
        .values(starts_at=utcnow() - timedelta(days=3), ends_at=utcnow() - timedelta(days=1))
    )
    db.commit()
    assert sign_in("mentor1").get("/api/v1/announcements").json() == []
    statuses = {a["title"]: a["status"] for a in admin.get(URL).json()}
    assert statuses == {"First": "ended", "Second": "withdrawn"}
    assert admin.patch(f"{URL}/{second['id']}", json={"title": "Again"}).status_code == 409
    assert first["id"]


def test_dates_are_checked(sign_in):
    admin = sign_in("admin")
    past = (utcnow() - timedelta(hours=1)).isoformat()
    assert admin.post(URL, json={"title": "T", "body": "B", "ends_at": past}).status_code == 422
    start = utcnow() + timedelta(days=2)
    response = admin.post(
        URL,
        json={
            "title": "T",
            "body": "B",
            "starts_at": start.isoformat(),
            "ends_at": (start - timedelta(hours=1)).isoformat(),
        },
    )
    assert response.status_code == 422
    assert admin.post(URL, json={"title": "", "body": "B"}).status_code == 422


def test_an_announcement_is_edited_and_a_started_one_keeps_its_start(sign_in):
    admin = sign_in("admin")
    created = _post(admin)
    changed = admin.patch(f"{URL}/{created['id']}", json={"title": "Office closed on Monday"})
    assert changed.json()["title"] == "Office closed on Monday"
    moved = admin.patch(
        f"{URL}/{created['id']}",
        json={"starts_at": (utcnow() + timedelta(days=1)).isoformat()},
    )
    assert moved.status_code == 422


def test_switching_off_announcement_notifications_keeps_the_home_page(sign_in, db):
    junior = sign_in("junior1")
    response = junior.patch(
        "/api/v1/notification-preferences", json={"preferences": {"announcement": False}}
    )
    assert response.status_code == 200, response.text
    _post(sign_in("admin"))
    assert junior.get("/api/v1/notifications").json()["items"] == []
    assert len(junior.get("/api/v1/dashboard").json()["announcements"]) == 1


def test_only_administrators_write_announcements(sign_in):
    for name in ("junior1", "mentor1", "reviewer"):
        assert sign_in(name).post(URL, json={"title": "T", "body": "B"}).status_code == 403
