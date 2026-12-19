"""Slice 6.4: categories, tags, routing rules and escalation settings.

Demo mentors: Meera Iyer (mentor1, Payments team) knows databases; Tomas Silva (mentor2, Mobile
apps team) knows frontend work. The reviewer, Daniel Okafor, leads a team when given one.
"""

import pytest
from sqlalchemy import select, update

from app.models import AuditLog, Category, MentorProfile, RoutingRule, Team, Ticket, User
from app.services import settings as app_settings
from tests.conftest import ask, escalate
from tests.test_follow_ups import Unsure, _ask, _start

ADMIN = "/api/v1/admin"
RULES = "/api/v1/routing-rules"
TICKETS = "/api/v1/tickets"


def _user(db, key: str) -> User:
    return db.scalar(select(User).where(User.email.startswith(f"{key}@")))


def _category_id(db, name: str) -> str:
    return str(db.scalar(select(Category.id).where(Category.name == name)))


def _new_category(admin, name="Payroll systems", keywords=("payslip", "salary run")) -> dict:
    response = admin.post(
        f"{ADMIN}/categories",
        json={"name": name, "description": "Pay and payslips", "keywords": list(keywords)},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _rule(client, mentor: User, **fields) -> dict:
    response = client.post(RULES, json={"mentor_user_id": str(mentor.id)} | fields)
    assert response.status_code == 201, response.text
    return response.json()


def _settings(admin, **changes) -> dict:
    response = admin.put(f"{ADMIN}/escalation-settings", json=changes)
    assert response.status_code == 200, response.text
    return response.json()


# --- Done when: a new category and routing rule send the next matching ticket ------------------


def test_a_new_category_and_rule_send_the_next_matching_ticket_to_the_chosen_mentor(sign_in, db):
    admin, junior = sign_in("admin"), sign_in("junior1")
    category = _new_category(admin)
    assert category["keywords"] == ["payslip", "salary run"]
    assert category["active"] is True
    tomas = _user(db, "mentor2")
    rule = _rule(admin, tomas, category_id=category["id"])
    assert rule["position"] == 1
    assert rule["category"]["name"] == "Payroll systems"
    assert rule["mentor"]["name"] == "Tomas Silva"

    options = junior.get(f"{TICKETS}/form-options").json()
    assert "Payroll systems" in [item["name"] for item in options["categories"]]
    ticket = escalate(junior, category_id=category["id"])
    assert ticket["assigned_to"]["name"] == "Tomas Silva"
    assert ticket["routing_reason"] == (
        "A routing rule sends tickets with the Payroll systems category to Tomas Silva."
    )
    actions = set(db.scalars(select(AuditLog.action)))
    assert {"category.created", "routing_rule.created"} <= actions


def test_a_rule_comes_before_the_built_in_expertise_rules(sign_in, db):
    admin = sign_in("admin")
    _rule(admin, _user(db, "mentor2"), category_id=_category_id(db, "Databases and SQL"))
    ticket = escalate(sign_in("junior1"), category_id=_category_id(db, "Databases and SQL"))
    assert ticket["assigned_to"]["name"] == "Tomas Silva"


def test_a_tag_rule_and_a_rule_needing_both(sign_in, db):
    admin, junior = sign_in("admin"), sign_in("junior1")
    tomas, meera = _user(db, "mentor2"), _user(db, "mentor1")
    category = _new_category(admin)
    _rule(admin, meera, category_id=category["id"], tag="Bonus")
    _rule(admin, tomas, tag="#payslips")
    assert escalate(junior, tags=["payslips"])["assigned_to"]["name"] == "Tomas Silva"
    both = escalate(junior, category_id=category["id"], tags=["bonus"])
    assert both["assigned_to"]["name"] == "Meera Iyer"
    assert both["routing_reason"] == (
        "A routing rule sends tickets with the Payroll systems category and the tag bonus "
        "to Meera Iyer."
    )


def test_the_employees_own_choice_still_wins(sign_in, db):
    admin = sign_in("admin")
    category = _new_category(admin)
    _rule(admin, _user(db, "mentor2"), category_id=category["id"])
    meera = _user(db, "mentor1")
    ticket = escalate(
        sign_in("junior1"), category_id=category["id"], preferred_mentor_id=str(meera.id)
    )
    assert ticket["assigned_to"]["name"] == "Meera Iyer"


def test_a_rule_whose_mentor_is_away_or_inactive_is_skipped(sign_in, db):
    admin = sign_in("admin")
    tomas, meera = _user(db, "mentor2"), _user(db, "mentor1")
    category = _new_category(admin)
    _rule(admin, tomas, category_id=category["id"])
    _rule(admin, meera, category_id=category["id"])
    db.execute(
        update(MentorProfile)
        .where(MentorProfile.user_id == tomas.id)
        .values(availability_status="away")
    )
    db.commit()
    assert escalate(sign_in("junior1"), category_id=category["id"])["assigned_to"]["name"] == (
        "Meera Iyer"
    )
    rules = admin.get(RULES).json()
    admin.patch(f"{RULES}/{rules[1]['id']}", json={"active": False})
    assert escalate(sign_in("junior1"), category_id=category["id"])["assigned_to"] is None


def test_rules_can_be_reordered_switched_off_and_deleted(sign_in, db):
    admin = sign_in("admin")
    category = _new_category(admin)
    first = _rule(admin, _user(db, "mentor2"), category_id=category["id"])
    second = _rule(admin, _user(db, "mentor1"), category_id=category["id"])
    moved = admin.patch(f"{RULES}/{second['id']}", json={"position": 0})
    assert moved.status_code == 422
    admin.patch(f"{RULES}/{first['id']}", json={"position": 5})
    assert [rule["id"] for rule in admin.get(RULES).json()] == [second["id"], first["id"]]
    assert admin.delete(f"{RULES}/{second['id']}").status_code == 204
    assert [rule["id"] for rule in admin.get(RULES).json()] == [first["id"]]
    assert admin.delete(f"{RULES}/{second['id']}").status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"tag": "   "},
    ],
)
def test_a_rule_needs_a_category_or_a_tag(sign_in, db, body):
    response = sign_in("admin").post(
        RULES, json={"mentor_user_id": str(_user(db, "mentor1").id)} | body
    )
    assert response.status_code == 422


def test_a_rule_needs_an_active_category_and_a_mentor(sign_in, db):
    admin = sign_in("admin")
    category = _new_category(admin)
    admin.patch(f"{ADMIN}/categories/{category['id']}", json={"active": False})
    meera = _user(db, "mentor1")
    refused = admin.post(
        RULES, json={"category_id": category["id"], "mentor_user_id": str(meera.id)}
    )
    assert refused.status_code == 422
    junior = _user(db, "junior1")
    refused = admin.post(RULES, json={"tag": "pay", "mentor_user_id": str(junior.id)})
    assert refused.status_code == 422


# --- Categories --------------------------------------------------------------------------------


def test_category_names_are_unique_ignoring_case(sign_in):
    admin = sign_in("admin")
    response = admin.post(f"{ADMIN}/categories", json={"name": "databases and sql"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NAME_TAKEN"


def test_keywords_are_cleaned_and_limited(sign_in):
    admin = sign_in("admin")
    category = _new_category(admin, keywords=["payslip", "  Payslip ", "salary   run"])
    assert category["keywords"] == ["payslip", "salary run"]
    too_many = admin.post(
        f"{ADMIN}/categories", json={"name": "Many", "keywords": [f"w{i}" for i in range(31)]}
    )
    assert too_many.status_code == 422


def test_a_deactivated_category_keeps_its_records_but_leaves_the_lists(sign_in, db):
    admin, junior = sign_in("admin"), sign_in("junior1")
    category = _new_category(admin)
    _rule(admin, _user(db, "mentor2"), category_id=category["id"])
    ticket = escalate(junior, category_id=category["id"])

    changed = admin.patch(f"{ADMIN}/categories/{category['id']}", json={"active": False})
    assert changed.status_code == 200, changed.text
    assert changed.json() | {"id": None} == {
        "id": None,
        "name": "Payroll systems",
        "description": "Pay and payslips",
        "keywords": ["payslip", "salary run"],
        "active": False,
        "tickets": 1,
        "rules": 1,
    }
    assert junior.get(f"{TICKETS}/{ticket['id']}").json()["category"]["name"] == "Payroll systems"
    options = junior.get(f"{TICKETS}/form-options").json()
    assert "Payroll systems" not in [item["name"] for item in options["categories"]]
    assert db.scalar(select(Ticket.category_id).where(Ticket.id == ticket["id"])) is not None
    assert len(admin.get(RULES).json()) == 1


def test_renaming_a_category_keeps_its_tickets(sign_in, db):
    admin, junior = sign_in("admin"), sign_in("junior1")
    category = _new_category(admin)
    ticket = escalate(junior, category_id=category["id"])
    admin.patch(f"{ADMIN}/categories/{category['id']}", json={"name": "Payroll"})
    assert junior.get(f"{TICKETS}/{ticket['id']}").json()["category"]["name"] == "Payroll"
    assert admin.patch(f"{ADMIN}/categories/{category['id']}", json={"name": None}).status_code == (
        422
    )


# --- The AI uses the organisation's categories and limit ---------------------------------------


def test_the_ai_suggests_a_new_category_from_its_keywords(sign_in):
    admin, junior = sign_in("admin"), sign_in("junior1")
    _new_category(admin)
    with_keyword = "Why is my payslip missing the salary run from March?"
    assert ask(junior, with_keyword)["reply"]["category"] == "Payroll systems"


def test_the_ai_never_suggests_an_inactive_category(sign_in, db):
    admin, junior = sign_in("admin"), sign_in("junior1")
    question = "How do I write a SQL query with a join in PostgreSQL?"
    assert ask(junior, question)["reply"]["category"] == "Databases and SQL"
    admin.patch(
        f"{ADMIN}/categories/{_category_id(db, 'Databases and SQL')}", json={"active": False}
    )
    assert ask(junior, question)["reply"]["category"] != "Databases and SQL"


def test_the_unresolved_attempts_limit_is_a_setting(sign_in):
    from app.services import registry

    admin, junior = sign_in("admin"), sign_in("junior1")
    _settings(admin, unresolved_attempts=2)
    conversation = _start(junior)
    with registry.override(llm=Unsure()):
        first = _ask(junior, conversation, "Question one?")["reply"]
        second = _ask(junior, conversation, "Question two?")["reply"]
    assert not any("times in a row" in reason for reason in first["escalation_reasons"])
    assert (
        "You have asked 2 times in a row without a clear answer." in (second["escalation_reasons"])
    )


def test_without_a_saved_setting_the_built_in_limit_applies(sign_in, db):
    assert app_settings.get(db, app_settings.UNRESOLVED_ATTEMPTS) == 3
    assert sign_in("admin").get(f"{ADMIN}/escalation-settings").json() == {
        "unresolved_attempts": 3,
        "default_priority": "normal",
        "team_leads_manage": False,
        "mentor_ticket_limit": 0,
        "respect_working_hours": False,
        "suggest_after_hours": 24,
    }


# --- Default priority --------------------------------------------------------------------------


def test_the_default_priority_applies_when_none_is_chosen(sign_in):
    admin, junior = sign_in("admin"), sign_in("junior1")
    assert escalate(junior)["priority"] == "normal"
    _settings(admin, default_priority="high")
    assert junior.get(f"{TICKETS}/form-options").json()["default_priority"] == "high"
    assert escalate(junior)["priority"] == "high"
    assert escalate(junior, priority="low")["priority"] == "low"


@pytest.mark.parametrize(
    "body",
    [
        {"unresolved_attempts": 1},
        {"unresolved_attempts": 11},
        {"default_priority": "urgent"},
        {"team_leads_manage": "yes"},
        {"default_priority": None},
        {"other": 1},
    ],
)
def test_settings_are_checked(sign_in, body):
    assert sign_in("admin").put(f"{ADMIN}/escalation-settings", json=body).status_code == 422


def test_a_settings_change_is_audited(sign_in, db):
    _settings(sign_in("admin"), unresolved_attempts=4)
    assert db.scalar(select(AuditLog).where(AuditLog.action == "settings.changed")) is not None


# --- Tags --------------------------------------------------------------------------------------


def test_a_tag_is_renamed_everywhere_including_rules(sign_in, db):
    admin, junior = sign_in("admin"), sign_in("junior1")
    _rule(admin, _user(db, "mentor2"), tag="pg")
    ticket = escalate(junior, tags=["pg"])
    tag = next(item for item in admin.get(f"{ADMIN}/tags").json() if item["name"] == "pg")
    assert tag["tickets"] == 1
    renamed = admin.patch(f"{ADMIN}/tags/{tag['id']}", json={"name": "Postgres"})
    assert renamed.json()["name"] == "postgres"
    assert junior.get(f"{TICKETS}/{ticket['id']}").json()["tags"] == ["postgres"]
    assert admin.get(RULES).json()[0]["tag"] == "postgres"


def test_renaming_to_an_existing_tag_asks_to_merge(sign_in):
    admin, junior = sign_in("admin"), sign_in("junior1")
    escalate(junior, tags=["pg", "postgres"])
    tags = {item["name"]: item["id"] for item in admin.get(f"{ADMIN}/tags").json()}
    response = admin.patch(f"{ADMIN}/tags/{tags['pg']}", json={"name": "postgres"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "TAG_EXISTS"


def test_merging_tags_moves_tickets_without_duplicates(sign_in, db):
    admin, junior = sign_in("admin"), sign_in("junior1")
    both = escalate(junior, tags=["pg", "postgres"])
    one = escalate(junior, tags=["pg"])
    _rule(admin, _user(db, "mentor2"), tag="pg")
    tags = {item["name"]: item["id"] for item in admin.get(f"{ADMIN}/tags").json()}
    merged = admin.post(f"{ADMIN}/tags/{tags['pg']}/merge", json={"into_id": tags["postgres"]})
    assert merged.status_code == 200, merged.text
    assert merged.json()["tickets"] == 2
    assert [item["name"] for item in admin.get(f"{ADMIN}/tags").json()] == ["postgres"]
    for ticket in (both, one):
        assert junior.get(f"{TICKETS}/{ticket['id']}").json()["tags"] == ["postgres"]
    assert admin.get(RULES).json()[0]["tag"] == "postgres"
    same = admin.post(f"{ADMIN}/tags/{tags['postgres']}/merge", json={"into_id": tags["postgres"]})
    assert same.status_code == 422


# --- Team leads (reviewers) --------------------------------------------------------------------


def _lead_payments(db) -> None:
    payments = db.scalar(select(Team).where(Team.name == "Payments"))
    db.execute(update(User).where(User.email.startswith("reviewer@")).values(team_id=payments.id))
    db.commit()


def test_team_leads_may_do_nothing_while_the_setting_is_off(sign_in, db):
    _lead_payments(db)
    reviewer = sign_in("reviewer")
    assert "team.lead" not in reviewer.get("/api/v1/users/me").json()["permissions"]
    assert reviewer.get("/api/v1/team").status_code == 403
    assert reviewer.get(RULES).status_code == 403
    meera = _user(db, "mentor1")
    response = reviewer.post(RULES, json={"tag": "pay", "mentor_user_id": str(meera.id)})
    assert response.status_code == 403
    junior = _user(db, "junior1")
    response = reviewer.put(
        f"/api/v1/team/members/{junior.id}/mentor", json={"mentor_user_id": str(meera.id)}
    )
    assert response.status_code == 403


def test_a_team_lead_manages_only_their_own_team(sign_in, db):
    _lead_payments(db)
    _settings(sign_in("admin"), team_leads_manage=True)
    reviewer = sign_in("reviewer")
    assert "team.lead" in reviewer.get("/api/v1/users/me").json()["permissions"]
    meera, tomas = _user(db, "mentor1"), _user(db, "mentor2")
    arun, lena = _user(db, "junior1"), _user(db, "junior2")

    team = reviewer.get("/api/v1/team").json()
    assert team["team"]["name"] == "Payments"
    assert "Arun Kumar" in [member["name"] for member in team["members"]]
    assert "Lena Fischer" not in [member["name"] for member in team["members"]]
    in_team = {mentor["name"]: mentor["in_team"] for mentor in team["mentors"]}
    assert in_team == {"Meera Iyer": True, "Tomas Silva": False}

    changed = reviewer.put(
        f"/api/v1/team/members/{arun.id}/mentor", json={"mentor_user_id": str(tomas.id)}
    )
    assert changed.status_code == 200, changed.text
    arun_row = next(m for m in changed.json()["members"] if m["name"] == "Arun Kumar")
    assert arun_row["mentor"]["name"] == "Tomas Silva"
    other_team = reviewer.put(
        f"/api/v1/team/members/{lena.id}/mentor", json={"mentor_user_id": str(meera.id)}
    )
    assert other_team.status_code == 403

    own = _rule(reviewer, meera, tag="pay")
    refused = reviewer.post(RULES, json={"tag": "pay", "mentor_user_id": str(tomas.id)})
    assert refused.status_code == 422
    admins_rule = _rule(sign_in("admin"), tomas, tag="mobile")
    assert [rule["id"] for rule in reviewer.get(RULES).json()] == [own["id"]]
    assert reviewer.patch(f"{RULES}/{admins_rule['id']}", json={"active": False}).status_code == 404
    assert reviewer.delete(f"{RULES}/{own['id']}").status_code == 204
    # Categories and settings stay with administrators.
    assert reviewer.get(f"{ADMIN}/categories").status_code == 403
    assert reviewer.get(f"{ADMIN}/escalation-settings").status_code == 403


def test_a_reviewer_without_a_team_is_no_team_lead(sign_in, db):
    _settings(sign_in("admin"), team_leads_manage=True)
    reviewer = sign_in("reviewer")
    assert _user(db, "reviewer").team_id is None
    assert reviewer.get("/api/v1/team").status_code == 403


def test_turning_the_setting_off_applies_at_once(sign_in, db):
    _lead_payments(db)
    admin = sign_in("admin")
    _settings(admin, team_leads_manage=True)
    reviewer = sign_in("reviewer")
    assert reviewer.get("/api/v1/team").status_code == 200
    _settings(admin, team_leads_manage=False)
    assert reviewer.get("/api/v1/team").status_code == 403
    assert db.scalar(select(RoutingRule.id)) is None
