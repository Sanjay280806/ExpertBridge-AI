"""Slice 5.6: goals, ratings over time, and what mentors recommend or assign.

Mentors act only for juniors they mentor. Nobody who assigns learning sees the learner's progress.
"""

import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.core.db import session_scope
from app.models import LearningModule, Notification, User
from app.seed_learning import seed_learning
from app.services.learning import rules

API = "/api/v1"


@pytest.fixture
def catalogue() -> dict[str, dict]:
    with session_scope() as db:
        seed_learning(db)
        return {
            module.title: {"id": str(module.id), "skill_id": str(module.skill_id)}
            for module in db.scalars(select(LearningModule))
        }


def _user_id(name: str) -> str:
    with session_scope() as db:
        return str(db.scalar(select(User.id).where(User.email.startswith(f"{name}@"))))


def _recommendations(client) -> list[tuple[str, list[str]]]:
    found = client.get(f"{API}/learning/recommendations/me").json()
    return [(item["module"]["title"], item["reasons"]) for item in found]


# --- The rules ---------------------------------------------------------------------------------

GIT, SQL = uuid.uuid4(), uuid.uuid4()
BASICS, FUNDAMENTALS = uuid.uuid4(), uuid.uuid4()


def _state(skill_id, name, level=None):
    return rules.SkillState(skill_id, name, 3, level, None)


def test_a_mentors_recommendation_comes_first_with_its_reason():
    skills = [_state(GIT, "Git", 1), _state(SQL, "SQL")]
    modules = [
        rules.ModuleOption(BASICS, "Git basics", GIT, "beginner"),
        rules.ModuleOption(FUNDAMENTALS, "SQL fundamentals", SQL, "beginner"),
    ]
    found = rules.recommend(
        skills, modules, [rules.Endorsement(FUNDAMENTALS, "Your mentor Meera Iyer")]
    )
    assert [item.module_id for item in found] == [FUNDAMENTALS, BASICS]
    assert found[0].reasons == [
        "Your mentor Meera Iyer recommended this module.",
        "SQL fundamentals teaches SQL at beginner level, up to Working knowledge (3).",
    ]


def test_a_mentors_reason_joins_a_module_already_recommended():
    modules = [rules.ModuleOption(BASICS, "Git basics", GIT, "beginner")]
    found = rules.recommend(
        [_state(GIT, "Git", 1)], modules, [rules.Endorsement(BASICS, "Your mentor Meera Iyer")]
    )
    [item] = found
    assert item.reasons[0] == "Your mentor Meera Iyer recommended this module."
    assert item.reasons[1] == "You rated Git as New to it (1)."


def test_a_completed_or_hidden_module_is_not_recommended_by_a_mentor_either():
    done = [rules.ModuleOption(BASICS, "Git basics", GIT, "beginner", completed=True)]
    endorsed = [rules.Endorsement(BASICS, "Your mentor"), rules.Endorsement(SQL, "Your mentor")]
    assert rules.recommend([_state(GIT, "Git")], done, endorsed) == []


# --- Done when: a rating or a goal visibly changes the recommendations -------------------------


def test_changing_a_rating_or_a_goal_changes_the_recommendations_and_reasons(sign_in, catalogue):
    junior = sign_in("junior3")
    git, sql = catalogue["Git basics"], catalogue["SQL fundamentals"]
    assert _recommendations(junior) == []

    junior.put(f"{API}/users/me/skills/{git['skill_id']}", json={"level": 2})
    [(title, reasons)] = _recommendations(junior)
    assert (title, reasons[0]) == ("Git basics", "You rated Git as Beginner (2).")

    # At the target, Git basics is no longer needed.
    junior.put(f"{API}/users/me/skills/{git['skill_id']}", json={"level": 3})
    assert _recommendations(junior) == []

    response = junior.put(
        f"{API}/users/me/skills/{sql['skill_id']}/goal", json={"is_learning_goal": True}
    )
    assert response.status_code == 200, response.text
    assert response.json()["is_learning_goal"] is True
    [(title, reasons)] = _recommendations(junior)
    assert title == "SQL fundamentals"
    assert "You chose SQL as a skill to develop." in reasons

    junior.put(f"{API}/users/me/skills/{sql['skill_id']}/goal", json={"is_learning_goal": False})
    assert _recommendations(junior) == []

    history = junior.get(f"{API}/users/me/skill-history").json()
    assert [(item["skill_name"], item["level"]) for item in history] == [("Git", 3), ("Git", 2)]
    # Only one's own.
    assert sign_in("junior2").get(f"{API}/users/me/skill-history").json() == []


def test_interests_can_be_changed_after_the_welcome_steps(sign_in, catalogue):
    junior = sign_in("junior3")
    choices = junior.get(f"{API}/users/me/interests").json()
    assert choices["selected"] == []
    databases = next(c for c in choices["categories"] if c["name"] == "Databases and SQL")

    response = junior.put(f"{API}/users/me/interests", json={"category_ids": [databases["id"]]})
    assert response.status_code == 200, response.text
    assert response.json()["selected"] == [databases["id"]]
    [(title, reasons)] = _recommendations(junior)
    assert title == "SQL fundamentals"
    assert reasons[0] == "You are interested in Databases and SQL, which includes SQL."

    bad = junior.put(f"{API}/users/me/interests", json={"category_ids": [str(uuid.uuid4())]})
    assert bad.status_code == 422
    junior.put(f"{API}/users/me/interests", json={"category_ids": []})
    assert _recommendations(junior) == []


def test_a_goal_for_an_unknown_skill_is_not_found(sign_in):
    response = sign_in("junior1").put(
        f"{API}/users/me/skills/{uuid.uuid4()}/goal", json={"is_learning_goal": True}
    )
    assert response.status_code == 404


# --- Mentors and administrators ----------------------------------------------------------------


def test_a_mentor_sees_only_the_juniors_they_mentor(sign_in, catalogue):
    names = [p["name"] for p in sign_in("mentor1").get(f"{API}/learning/learners").json()]
    assert names == ["Arun Kumar", "Nora Patel"]
    everyone = [p["name"] for p in sign_in("admin").get(f"{API}/learning/learners").json()]
    assert "Arun Kumar" in everyone and "Priya Raman" not in everyone


def test_a_mentors_recommendation_reaches_the_junior_with_a_reason(sign_in, catalogue):
    mentor, junior = sign_in("mentor1"), sign_in("junior1")
    sql = catalogue["SQL fundamentals"]
    response = mentor.post(
        f"{API}/learning/assignments",
        json={
            "user_id": _user_id("junior1"),
            "module_id": sql["id"],
            "kind": "recommended",
            "note": "Useful for the reporting tasks.",
        },
    )
    assert response.status_code == 201, response.text
    given = response.json()
    assert (given["learner"]["name"], given["module_title"]) == ("Arun Kumar", "SQL fundamentals")
    assert "enrollment" not in response.text and "progress" not in response.text

    [(title, reasons)] = _recommendations(junior)
    assert title == "SQL fundamentals"
    assert reasons[0] == "Your mentor Meera Iyer recommended this module."
    [mine] = junior.get(f"{API}/learning/assignments/me").json()
    assert (mine["by"], mine["kind"], mine["note"]) == (
        "Your mentor Meera Iyer",
        "recommended",
        "Useful for the reporting tasks.",
    )
    assert mine["module"]["enrollment"] is None

    with session_scope() as db:
        notice = db.scalar(select(Notification).where(Notification.type == "learning_assigned"))
    assert (notice.title, notice.target_type) == (
        "Recommended: SQL fundamentals",
        "learning_module",
    )
    assert notice.body == "Your mentor Meera Iyer recommended it to you."

    again = mentor.post(
        f"{API}/learning/assignments",
        json={"user_id": _user_id("junior1"), "module_id": sql["id"], "kind": "assigned"},
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "ALREADY_ASSIGNED"

    # Only the person who made it, or an administrator, can withdraw it.
    assert sign_in("mentor2").delete(f"{API}/learning/assignments/{given['id']}").status_code == 404
    assert mentor.delete(f"{API}/learning/assignments/{given['id']}").status_code == 204
    assert _recommendations(junior) == []
    assert junior.get(f"{API}/learning/assignments/me").json() == []
    assert mentor.get(f"{API}/learning/assignments").json() == []


def test_a_mentor_cannot_act_for_someone_else_s_junior(sign_in, catalogue):
    response = sign_in("mentor1").post(
        f"{API}/learning/assignments",
        json={
            "user_id": _user_id("junior2"),
            "module_id": catalogue["Git basics"]["id"],
            "kind": "assigned",
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "NOT_YOUR_MENTEE"
    junior = sign_in("junior1")
    response = junior.post(
        f"{API}/learning/assignments",
        json={"user_id": _user_id("junior2"), "module_id": catalogue["Git basics"]["id"]},
    )
    assert response.status_code == 403


def test_an_admin_assigns_with_a_due_date_and_it_has_its_own_place(sign_in, catalogue):
    admin, junior = sign_in("admin"), sign_in("junior2")
    testing = catalogue["Unit testing"]
    due = (date.today() + timedelta(days=14)).isoformat()
    response = admin.post(
        f"{API}/learning/assignments",
        json={
            "user_id": _user_id("junior2"),
            "module_id": testing["id"],
            "kind": "assigned",
            "due_date": due,
        },
    )
    assert response.status_code == 201, response.text

    [mine] = junior.get(f"{API}/learning/assignments/me").json()
    assert (mine["by"], mine["due_date"], mine["kind"]) == ("Priya Raman", due, "assigned")
    # Shown as assigned, so not repeated as a recommendation.
    junior.put(f"{API}/users/me/skills/{testing['skill_id']}", json={"level": 1})
    assert "Unit testing" not in [title for title, _ in _recommendations(junior)]

    home = junior.get(f"{API}/dashboard").json()["employee"]
    assert [a["module"]["title"] for a in home["learning_assignments"]] == ["Unit testing"]
    assert home["learning_counts"]["open_assignments"] == 1

    # Every open one for an administrator, but a mentor sees only their own.
    assert [a["module_title"] for a in admin.get(f"{API}/learning/assignments").json()] == [
        "Unit testing"
    ]
    assert sign_in("mentor2").get(f"{API}/learning/assignments").json() == []


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"due_date": "2020-01-01"}, 422),
        ({"kind": "ordered"}, 422),
        ({"note": "x" * 501}, 422),
        ({"module_id": str(uuid.uuid4())}, 404),
        ({"user_id": "self"}, 422),
    ],
)
def test_assignments_are_checked(sign_in, catalogue, change, status):
    body = {
        "user_id": _user_id("junior1"),
        "module_id": catalogue["Git basics"]["id"],
        "kind": "recommended",
    } | change
    if body["user_id"] == "self":
        body["user_id"] = _user_id("admin")
    assert sign_in("admin").post(f"{API}/learning/assignments", json=body).status_code == status


def test_a_draft_module_cannot_be_assigned(sign_in, catalogue):
    admin = sign_in("admin")
    draft = admin.post(
        f"{API}/learning/modules",
        json={"title": "Draft module", "skill_id": catalogue["Git basics"]["skill_id"]},
    ).json()
    response = admin.post(
        f"{API}/learning/assignments",
        json={"user_id": _user_id("junior1"), "module_id": draft["id"], "kind": "assigned"},
    )
    assert response.status_code == 404
