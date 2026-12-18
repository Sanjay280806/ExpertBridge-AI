"""Slice 5.3: first-login onboarding. Once, all optional, and the first recommendations follow."""

import uuid

import pytest

from app.core.db import session_scope
from app.seed_learning import seed_learning
from app.services.learning import rules

API = "/api/v1"


# --- The rules with goals and interests ----------------------------------------------------------

GIT, SQL = uuid.uuid4(), uuid.uuid4()
BASICS, SQL_BASICS = uuid.uuid4(), uuid.uuid4()
MODULES = [
    rules.ModuleOption(BASICS, "Git basics", GIT, "beginner"),
    rules.ModuleOption(SQL_BASICS, "SQL fundamentals", SQL, "beginner"),
]


def test_a_skill_to_develop_is_recommended_before_it_is_rated():
    [found] = rules.recommend([rules.SkillState(GIT, "Git", 3, None, None, goal=True)], MODULES)
    assert found.module_id == BASICS
    assert found.reasons == [
        "You chose Git as a skill to develop.",
        "Git basics teaches Git at beginner level, up to Working knowledge (3).",
    ]


def test_an_interest_counts_only_while_the_skill_is_not_rated():
    interested = rules.SkillState(SQL, "SQL", 3, None, None, interest="Databases and SQL")
    [found] = rules.recommend([interested], MODULES)
    assert found.reasons[0] == "You are interested in Databases and SQL, which includes SQL."
    rated = rules.SkillState(SQL, "SQL", 3, 3, None, interest="Databases and SQL")
    assert rules.recommend([rated], MODULES) == []


def test_a_skill_to_develop_comes_before_an_interest_and_keeps_the_rating():
    skills = [
        rules.SkillState(SQL, "SQL", 3, None, None, interest="Databases and SQL"),
        rules.SkillState(GIT, "Git", 3, 2, None, goal=True),
    ]
    first, second = rules.recommend(skills, MODULES)
    assert (first.skill_id, second.skill_id) == (GIT, SQL)
    assert first.reasons[:3] == [
        "You rated Git as Beginner (2).",
        "You chose Git as a skill to develop.",
        "The target is Working knowledge (3).",
    ]


def test_a_skill_to_develop_at_the_target_still_gets_the_next_module():
    advanced = rules.ModuleOption(uuid.uuid4(), "Git in depth", GIT, "advanced")
    [found] = rules.recommend(
        [rules.SkillState(GIT, "Git", 3, 3, None, goal=True)], [*MODULES, advanced]
    )
    assert found.module_id == advanced.module_id


# --- The API -----------------------------------------------------------------------------------


@pytest.fixture
def git_basics():
    with session_scope() as db:
        seed_learning(db)


def _options(client) -> dict:
    response = client.get(f"{API}/users/me/onboarding")
    assert response.status_code == 200, response.text
    return response.json()


def _id(items: list[dict], name: str) -> str:
    return next(item["id"] for item in items if item["name"] == name)


def test_only_the_new_junior_has_not_onboarded(sign_in):
    assert sign_in("junior4").get(f"{API}/users/me").json()["onboarding_completed"] is False
    for name in ("junior1", "junior3", "mentor1", "admin"):
        assert sign_in(name).get(f"{API}/users/me").json()["onboarding_completed"] is True


def test_the_assigned_mentor_is_shown_and_juniors_without_one_see_none(sign_in):
    options = _options(sign_in("junior4"))
    mentor = options["mentor"]
    assert (mentor["name"], mentor["team"]) == ("Meera Iyer", "Payments")
    assert mentor["bio"].startswith("Backend and database work")
    assert "email" not in mentor
    assert _options(sign_in("junior2"))["mentor"]["name"] == "Tomas Silva"
    assert _options(sign_in("junior3"))["mentor"] is None


def test_choosing_git_completes_onboarding_once_and_the_dashboard_recommends_git_basics(
    sign_in, git_basics
):
    junior = sign_in("junior4")
    options = _options(junior)
    assert options["completed"] is False
    git = _id(options["skills"], "Git")
    databases = _id(options["categories"], "Databases and SQL")

    response = junior.post(
        f"{API}/users/me/complete-onboarding",
        json={
            "job_title": "Backend Graduate",
            "interests": [databases],
            "learning_goals": [git],
        },
    )
    assert response.status_code == 200, response.text
    me = response.json()
    assert me["onboarding_completed"] is True
    assert me["job_title"] == "Backend Graduate"
    assert me["experience_level"] == "New graduate"  # not sent, so kept

    # The skill to develop comes first, then the module for the area of interest.
    found, interest = junior.get(f"{API}/dashboard").json()["employee"]["learning_recommendations"]
    assert found["module"]["title"] == "Git basics"
    assert found["reasons"][0] == "You chose Git as a skill to develop."
    assert interest["module"]["title"] == "SQL fundamentals"
    assert interest["reasons"][0] == (
        "You are interested in Databases and SQL, which includes SQL."
    )

    again = _options(junior)
    assert again["completed"] is True
    assert again["learning_goals"] == [git]
    assert again["interests"] == [databases]
    assert next(s for s in again["skills"] if s["id"] == git)["is_learning_goal"] is True

    second = junior.post(f"{API}/users/me/complete-onboarding", json={})
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "ONBOARDING_DONE"


def test_everything_can_be_skipped(sign_in, git_basics):
    junior = sign_in("junior4")
    response = junior.post(f"{API}/users/me/complete-onboarding", json={})
    assert response.status_code == 200
    assert response.json()["job_title"] == "Graduate Developer"
    assert junior.get(f"{API}/learning/recommendations/me").json() == []


@pytest.mark.parametrize(
    "body",
    [
        {"interests": [str(uuid.uuid4())]},
        {"learning_goals": [str(uuid.uuid4())]},
        {"learning_goals": [str(uuid.uuid4()) for _ in range(21)]},
        {"roles": ["admin"]},
        {"job_title": "x" * 201},
    ],
)
def test_unknown_or_too_many_choices_and_other_fields_are_refused(sign_in, body):
    junior = sign_in("junior4")
    response = junior.post(f"{API}/users/me/complete-onboarding", json=body)
    assert response.status_code == 422
    assert junior.get(f"{API}/users/me").json()["onboarding_completed"] is False


def test_choices_stay_private(sign_in, git_basics):
    junior = sign_in("junior4")
    git = _id(_options(junior)["skills"], "Git")
    junior.post(f"{API}/users/me/complete-onboarding", json={"learning_goals": [git]})
    other = _options(sign_in("junior1"))
    assert other["learning_goals"] == []
    assert sign_in("junior1").get(f"{API}/learning/recommendations/me").json() == []
