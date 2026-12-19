"""Slice 6.6: the audit log viewer and the read-only configuration page."""

from sqlalchemy import select

from app.models import User

URL = "/api/v1/admin/audit"


def test_an_admin_traces_who_approved_a_document_and_when(add_document, sign_in, db):
    document = add_document()
    admin = sign_in("admin")
    trace = admin.get(
        URL, params={"entity_type": "knowledge_source", "entity_id": document["id"]}
    ).json()
    actions = [entry["action"] for entry in trace["items"]]
    assert "document.approved" in actions
    assert "document.uploaded" in actions
    approved = next(e for e in trace["items"] if e["action"] == "document.approved")
    assert approved["actor"]["name"] == "Priya Raman"
    assert approved["entity_name"] == document["title"]
    assert approved["created_at"]


def test_role_changes_are_found_by_action(sign_in, db):
    admin = sign_in("admin")
    arun = db.scalar(select(User).where(User.email.startswith("junior1@")))
    response = admin.put(
        f"/api/v1/admin/users/{arun.id}/roles", json={"roles": ["junior", "mentor"]}
    )
    assert response.status_code == 200, response.text
    found = admin.get(URL, params={"action": "user.roles_changed"}).json()
    assert found["total"] == 1
    assert found["items"][0]["entity_name"] == "Arun Kumar"
    every_user_action = admin.get(URL, params={"action": "user."}).json()
    assert all(e["action"].startswith("user.") for e in every_user_action["items"])


def test_ticket_state_changes_show_no_ticket_text(sign_in):
    from tests.conftest import escalate

    escalate(sign_in("junior1"), title="Secret title", description="Private details")
    found = sign_in("admin").get(URL, params={"action": "ticket."}).json()
    assert found["total"] >= 1
    assert "Secret title" not in str(found)
    assert "Private details" not in str(found)
    assert all(entry["entity_name"] is None for entry in found["items"])


def test_filters_by_actor_and_date_and_pages(sign_in, db):
    admin = sign_in("admin")
    sign_in("junior1")
    priya = db.scalar(select(User).where(User.email.startswith("admin@")))
    mine = admin.get(URL, params={"actor_id": str(priya.id), "limit": 1}).json()
    assert len(mine["items"]) == 1
    assert mine["total"] >= 1
    assert all(entry["actor"]["id"] == str(priya.id) for entry in mine["items"])
    future = admin.get(URL, params={"since": "2999-01-01T00:00:00Z"}).json()
    assert future == {"items": [], "total": 0}
    options = admin.get(f"{URL}/filters").json()
    assert "auth.login" in options["actions"]


def test_the_configuration_never_shows_a_secret(sign_in):
    from app.core.config import get_settings

    config = sign_in("admin").get("/api/v1/admin/config").json()
    assert config["ai"]["prompt_version"]
    assert config["ai"]["provider"]
    names = {item["name"]: item["set"] for item in config["secrets"]}
    assert names["SECRET_KEY"] is True
    secret = get_settings().secret_key.get_secret_value()
    assert secret not in str(config)
    assert get_settings().database_url not in str(config)
    assert config["settings"]["escalation.unresolved_attempts"] == 3


def test_only_administrators_see_the_audit_log(sign_in):
    for name in ("junior1", "mentor1", "reviewer"):
        assert sign_in(name).get(URL).status_code == 403
        assert sign_in(name).get("/api/v1/admin/config").status_code == 403
