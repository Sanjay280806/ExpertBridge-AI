"""Slice 3.2: the full escalation form, drafts, and sharing only the chosen messages (D14)."""

import json

import pytest
from sqlalchemy import func, select

from app.models import Category, Tag, Team
from tests.conftest import ask, escalate

URL = "/api/v1/tickets"
FORM = {"title": "Migration fails", "description": "The migration stops halfway."}


def _ask_more(client, conversation_id: str, question: str) -> dict:
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages", json={"content": question}
    )
    assert response.status_code == 201, response.text
    return response.json()


def _options(client) -> dict:
    response = client.get(f"{URL}/form-options")
    assert response.status_code == 200, response.text
    return response.json()


# --- The fields -------------------------------------------------------------------------------


def test_every_field_is_saved_and_shown_to_the_mentor(sign_in, db):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    options = _options(junior)
    category = next(c for c in options["categories"] if c["name"] == "Databases and SQL")
    meera = next(m for m in options["mentors"] if m["name"] == "Meera Iyer")
    payments = next(t for t in options["teams"] if t["name"] == "Payments")

    ticket = escalate(
        junior,
        **FORM,
        priority="urgent",
        urgent_reason="Payments are blocked for all customers.",
        category_id=category["id"],
        tags=["#PostgreSQL", "migrations", "postgresql"],
        attempted_steps="I ran the migration twice.",
        expected_outcome="The migration finishes.",
        preferred_mentor_id=meera["id"],
        preferred_team_id=payments["id"],
    )
    seen = mentor.get(f"{URL}/{ticket['id']}").json()
    assert seen["category"]["name"] == "Databases and SQL"
    assert seen["tags"] == ["migrations", "postgresql"]
    assert seen["attempted_steps"] == "I ran the migration twice."
    assert seen["expected_outcome"] == "The migration finishes."
    assert seen["priority"] == "urgent"
    assert seen["urgent_reason"] == "Payments are blocked for all customers."
    assert seen["preferred_mentor"]["name"] == "Meera Iyer"
    assert seen["preferred_team"]["name"] == "Payments"
    assert seen["shared_context"] is None


def test_urgent_needs_a_reason_and_other_priorities_drop_it(sign_in):
    junior = sign_in("junior1")
    refused = junior.post(URL, json=FORM | {"priority": "urgent"})
    assert refused.status_code == 422
    assert "Say why this is urgent" in refused.text
    normal = escalate(junior, **FORM, priority="high", urgent_reason="Not urgent at all")
    assert normal["urgent_reason"] is None


def test_urgent_tickets_come_first_in_the_queue(sign_in):
    junior = sign_in("junior1")
    escalate(junior, title="High one", description="Soon", priority="high")
    escalate(junior, title="Urgent one", description="Now", priority="urgent", urgent_reason="Down")
    queue = sign_in("mentor1").get(URL, params={"view": "unassigned"}).json()
    assert [t["title"] for t in queue["items"]] == ["Urgent one", "High one"]


def test_tags_are_reused_and_limited(sign_in, db):
    junior = sign_in("junior1")
    escalate(junior, **FORM, tags=["docker"])
    escalate(junior, **FORM, tags=["Docker", "ci"])
    assert db.scalar(select(func.count()).select_from(Tag).where(Tag.name == "docker")) == 1
    too_many = junior.post(URL, json=FORM | {"tags": ["a", "b", "c", "d", "e", "f"]})
    assert too_many.status_code == 422
    too_long = junior.post(URL, json=FORM | {"tags": ["x" * 31]})
    assert too_long.status_code == 422


@pytest.mark.parametrize(
    ("field", "code"),
    [
        ("category_id", "UNKNOWN_CATEGORY"),
        ("preferred_team_id", "UNKNOWN_TEAM"),
        ("preferred_mentor_id", "UNKNOWN_MENTOR"),
    ],
)
def test_unknown_choices_are_refused(sign_in, users, field, code):
    # A junior is a real user, but not a mentor; random IDs are refused the same way.
    value = str(users["junior2"].id)
    response = sign_in("junior1").post(URL, json=FORM | {field: value})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["details"][0]["field"] == field


def test_inactive_category_cannot_be_chosen(sign_in, db):
    category = db.scalar(select(Category).limit(1))
    category.active = False
    db.commit()
    response = sign_in("junior1").post(URL, json=FORM | {"category_id": str(category.id)})
    assert response.json()["error"]["code"] == "UNKNOWN_CATEGORY"


# --- Choosing a mentor ------------------------------------------------------------------------


def test_the_two_demo_mentors_have_different_expertise(sign_in):
    mentors = {m["name"]: m for m in sign_in("junior1").get("/api/v1/mentors").json()}
    assert set(mentors) == {"Meera Iyer", "Tomas Silva"}
    assert "Databases and SQL" in mentors["Meera Iyer"]["expertise_tags"]
    assert "Frontend development" in mentors["Tomas Silva"]["expertise_tags"]
    assert mentors["Meera Iyer"]["team"] == "Payments"
    assert mentors["Meera Iyer"]["availability_status"] == "available"
    # Only what is needed to choose: no email, no workload. The directory (slice 5.8) adds the
    # mentor's own description and working hours.
    assert set(mentors["Meera Iyer"]) == {
        "id",
        "name",
        "job_title",
        "team",
        "expertise_tags",
        "availability_status",
        "accepting_requests",
        "bio",
        "working_hours",
    }


def test_form_options_offer_categories_teams_and_mentors_but_not_yourself(sign_in, db):
    options = _options(sign_in("mentor1"))
    assert [m["name"] for m in options["mentors"]] == ["Tomas Silva"]
    assert len(options["categories"]) == db.scalar(
        select(func.count()).select_from(Category).where(Category.active)
    )
    assert {t["name"] for t in options["teams"]} == set(db.scalars(select(Team.name)))
    me = options["mentors"][0]["id"]
    own = sign_in("mentor2").post(URL, json=FORM | {"preferred_mentor_id": me})
    assert own.json()["error"]["code"] == "UNKNOWN_MENTOR"


# --- Sharing exactly the chosen messages -------------------------------------------------------


def test_mentor_sees_exactly_the_chosen_messages_and_nothing_else(sign_in):
    """Done when of slice 3.2: the mentor sees what the preview showed, and nothing more."""
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    first = ask(junior, "How do I name a branch?")
    conversation = first["conversation_id"]
    second = _ask_more(junior, conversation, "Where do I store the database password?")
    third = _ask_more(junior, conversation, "Private: my salary question")

    chosen = [first["question"]["id"], second["reply"]["id"]]
    ticket = escalate(junior, **FORM, message_ids=chosen)
    seen = mentor.get(f"{URL}/{ticket['id']}")
    shared = seen.json()["shared_context"]["messages"]
    assert [(m["sender_type"], m["content"]) for m in shared] == [
        ("user", "How do I name a branch?"),
        ("assistant", second["reply"]["content"]),
    ]
    raw = seen.text
    for hidden in (second["question"]["content"], third["question"]["content"]):
        assert hidden not in raw
    assert first["reply"]["content"] not in raw
    # No way into the conversation itself.
    assert conversation not in raw
    assert mentor.get(f"/api/v1/conversations/{conversation}").status_code == 404


def test_messages_are_shared_in_conversation_order(sign_in):
    junior = sign_in("junior1")
    first = ask(junior, "How do I name a branch?")
    second = _ask_more(junior, first["conversation_id"], "And for a hotfix?")
    ticket = escalate(
        junior, **FORM, message_ids=[second["question"]["id"], first["question"]["id"]]
    )
    shared = ticket["shared_context"]["messages"]
    assert [m["content"] for m in shared] == ["How do I name a branch?", "And for a hotfix?"]


def test_messages_from_two_conversations_or_other_people_are_refused(sign_in):
    junior = sign_in("junior1")
    one = ask(junior, "How do I name a branch?")["question"]["id"]
    two = ask(junior, "How do I undo a commit?")["question"]["id"]
    mixed = junior.post(URL, json=FORM | {"message_ids": [one, two]})
    assert mixed.json()["error"]["code"] == "SHARE_ONE_CONVERSATION"

    other = sign_in("junior2").post(URL, json=FORM | {"message_ids": [one]})
    assert other.status_code == 404
    both = junior.post(URL, json=FORM | {"message_ids": [one], "message_id": one})
    assert both.status_code == 422
    too_many = junior.post(URL, json=FORM | {"message_ids": [one] * 21})
    assert too_many.status_code == 422


def test_the_snapshot_does_not_change_when_the_conversation_does(sign_in):
    junior = sign_in("junior1")
    first = ask(junior, "How do I name a branch?")
    ticket = escalate(junior, **FORM, message_ids=[first["question"]["id"]])
    junior.patch(f"/api/v1/conversations/{first['conversation_id']}", json={"status": "archived"})
    again = junior.get(f"{URL}/{ticket['id']}").json()
    assert again["shared_context"] == ticket["shared_context"]


# --- Drafts -----------------------------------------------------------------------------------


def test_draft_is_private_until_it_is_submitted(sign_in):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    draft = escalate(junior, **FORM, submit=False)
    assert draft["status"] == "draft"
    assert draft["allowed_actions"] == ["attach", "edit", "submit", "cancel"]
    assert mentor.get(f"{URL}/{draft['id']}").status_code == 404
    assert mentor.get(URL, params={"view": "unassigned"}).json()["total"] == 0

    edited = junior.patch(
        f"{URL}/{draft['id']}",
        json=FORM | {"title": "Migration still fails", "tags": ["alembic"], "submit": False},
    ).json()
    assert edited["status"] == "draft"
    assert edited["title"] == "Migration still fails"
    assert edited["tags"] == ["alembic"]

    sent = junior.post(f"{URL}/{draft['id']}/submit").json()
    assert sent["status"] == "open"
    queue = mentor.get(URL, params={"view": "unassigned"}).json()
    assert [t["title"] for t in queue["items"]] == ["Migration still fails"]
    events = [
        (e["from_status"], e["to_status"]) for e in junior.get(f"{URL}/{draft['id']}/events").json()
    ]
    assert events == [(None, "draft"), ("draft", "submitted"), ("submitted", "open")]


def test_saving_a_draft_can_also_send_it(sign_in):
    junior = sign_in("junior1")
    draft = escalate(junior, **FORM, submit=False)
    sent = junior.patch(f"{URL}/{draft['id']}", json=FORM).json()
    assert sent["status"] == "open"


def test_sent_tickets_and_other_peoples_drafts_cannot_be_edited(sign_in):
    junior = sign_in("junior1")
    sent = escalate(junior, **FORM)
    edit = junior.patch(f"{URL}/{sent['id']}", json=FORM)
    assert edit.status_code == 409
    assert junior.post(f"{URL}/{sent['id']}/submit").status_code == 409

    draft = escalate(junior, **FORM, submit=False)
    for name in ("junior2", "mentor1"):
        assert sign_in(name).patch(f"{URL}/{draft['id']}", json=FORM).status_code == 404


def test_a_draft_can_be_cancelled(sign_in):
    junior = sign_in("junior1")
    draft = escalate(junior, **FORM, submit=False)
    cancelled = junior.post(f"{URL}/{draft['id']}/cancel", json={}).json()
    assert cancelled["status"] == "cancelled"


def test_editing_a_draft_replaces_the_shared_messages(sign_in):
    junior = sign_in("junior1")
    first = ask(junior, "How do I name a branch?")
    second = _ask_more(junior, first["conversation_id"], "And for a hotfix?")
    draft = escalate(junior, **FORM, submit=False, message_ids=[first["question"]["id"]])
    edited = junior.patch(
        f"{URL}/{draft['id']}",
        json=FORM | {"message_ids": [second["question"]["id"]], "submit": False},
    ).json()
    assert [m["content"] for m in edited["shared_context"]["messages"]] == ["And for a hotfix?"]
    assert "How do I name a branch?" not in json.dumps(edited)
