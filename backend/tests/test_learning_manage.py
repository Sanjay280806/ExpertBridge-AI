"""Slice 5.4: the catalogue with search and filters, and learning content for managers only."""

import pytest
from sqlalchemy import select

from app.core.db import session_scope
from app.models import AuditLog
from app.seed_learning import MODULES, seed_learning

API = "/api/v1"


@pytest.fixture
def demo_modules():
    with session_scope() as db:
        seed_learning(db)


def _skill_id(client, name: str) -> str:
    return next(item["id"] for item in client.get(f"{API}/skills").json() if item["name"] == name)


def _titles(client, query: str = "") -> list[str]:
    response = client.get(f"{API}/learning/modules{query}")
    assert response.status_code == 200, response.text
    return [item["title"] for item in response.json()]


# --- The catalogue -----------------------------------------------------------------------------


def test_the_catalogue_has_the_four_demo_modules_and_can_be_searched_and_filtered(
    sign_in, demo_modules
):
    junior = sign_in("junior1")
    assert _titles(junior) == ["API debugging", "Git basics", "SQL fundamentals", "Unit testing"]
    assert _titles(junior, "?search=join") == ["SQL fundamentals"]  # found in the description
    assert _titles(junior, "?search=SQL") == ["SQL fundamentals"]
    assert _titles(junior, "?search=testing") == ["Unit testing"]
    assert _titles(junior, f"?skill_id={_skill_id(junior, 'APIs')}") == ["API debugging"]
    assert _titles(junior, "?difficulty=intermediate") == ["API debugging"]
    assert _titles(junior, "?search=100%25") == []  # a % is searched for, not a wildcard
    assert junior.get(f"{API}/learning/modules?difficulty=expert").status_code == 422


def test_every_demo_module_has_lessons_and_a_quiz_with_valid_answers():
    for title, _, _, _, _, lessons, quiz in MODULES:
        assert len(lessons) >= 3, title
        assert len(quiz) >= 3, title
        for question, options, correct, explanation in quiz:
            assert 2 <= len(options) <= 6 and 0 <= correct < len(options), question
            assert explanation


# --- Managing content --------------------------------------------------------------------------


def test_an_admin_creates_and_publishes_a_module_and_a_junior_finds_and_completes_it(
    sign_in, demo_modules
):
    admin = sign_in("admin")
    response = admin.post(
        f"{API}/learning/modules",
        json={
            "title": "Docker for developers",
            "description": "Images, containers and logs.",
            "skill_id": _skill_id(admin, "Debugging"),
            "difficulty": "beginner",
            "estimated_minutes": 20,
        },
    )
    assert response.status_code == 201, response.text
    module = response.json()
    assert module["status"] == "draft"
    url = f"{API}/learning/modules/{module['id']}"

    junior = sign_in("junior1")
    assert "Docker for developers" not in _titles(junior)
    assert junior.get(url).status_code == 404  # a draft is invisible to learners

    refused = admin.patch(url, json={"status": "published"})
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "MODULE_EMPTY"

    for title in ("Images", "Containers"):
        admin.post(f"{url}/lessons", json={"title": title, "content_markdown": f"About {title}."})
    module = admin.post(
        f"{url}/questions",
        json={
            "question": "Which command shows a container's output?",
            "options": ["docker logs", "docker build"],
            "correct_option": 0,
            "explanation": "docker logs prints what the container wrote.",
        },
    ).json()
    assert [lesson["title"] for lesson in module["lessons"]] == ["Images", "Containers"]
    assert module["questions"][0]["correct_option"] == 0  # managers see the answer

    published = admin.patch(url, json={"status": "published"})
    assert published.status_code == 200, published.text

    # The junior finds it with a search and completes it.
    assert _titles(junior, "?search=docker") == ["Docker for developers"]
    detail = junior.post(f"{url}/enroll").json()
    assert "correct_option" not in detail["questions"][0]
    for lesson in detail["lessons"]:
        junior.post(f"{API}/learning/lessons/{lesson['id']}/complete")
    result = junior.post(
        f"{url}/quiz-attempts", json={"answers": {detail["questions"][0]["id"]: 0}}
    ).json()
    assert result["module"]["enrollment"]["status"] == "completed"

    counts = admin.get(f"{API}/learning/manage/modules/{module['id']}").json()
    assert (counts["enrolled"], counts["completed"]) == (1, 1)
    assert "user" not in str(counts).lower()  # counts only, never who

    with session_scope() as db:
        actions = set(db.scalars(select(AuditLog.action).where(AuditLog.actor_user_id.isnot(None))))
    assert {"learning.module_created", "learning.lesson_added", "learning.module_published"} <= (
        actions
    )


def test_archiving_hides_a_module_but_keeps_it_for_people_enrolled(sign_in, demo_modules):
    admin, junior, other = sign_in("admin"), sign_in("junior1"), sign_in("junior2")
    module = next(
        m
        for m in admin.get(f"{API}/learning/manage/modules").json()
        if m["title"] == "Unit testing"
    )
    url = f"{API}/learning/modules/{module['id']}"
    junior.post(f"{url}/enroll")
    assert admin.patch(url, json={"status": "archived"}).status_code == 200
    assert "Unit testing" not in _titles(other)
    assert other.get(url).status_code == 404
    assert other.post(f"{url}/enroll").status_code == 404
    assert junior.get(url).status_code == 200


def test_lessons_and_questions_can_be_edited_reordered_and_deleted(sign_in, demo_modules):
    admin = sign_in("admin")
    module = next(
        m
        for m in admin.get(f"{API}/learning/manage/modules").json()
        if m["title"] == "SQL fundamentals"
    )
    full = admin.get(f"{API}/learning/manage/modules/{module['id']}").json()
    lessons = [lesson["id"] for lesson in full["lessons"]]

    reordered = admin.put(
        f"{API}/learning/modules/{module['id']}/lesson-order", json={"ids": lessons[::-1]}
    ).json()
    assert [lesson["id"] for lesson in reordered["lessons"]] == lessons[::-1]
    assert [lesson["sort_order"] for lesson in reordered["lessons"]] == [0, 1, 2, 3]
    bad = admin.put(
        f"{API}/learning/modules/{module['id']}/lesson-order", json={"ids": lessons[:2]}
    )
    assert bad.status_code == 422

    edited = admin.patch(f"{API}/learning/lessons/{lessons[0]}", json={"title": "SELECT basics"})
    assert edited.json()["lessons"][-1]["title"] == "SELECT basics"
    after = admin.delete(f"{API}/learning/lessons/{lessons[1]}").json()
    assert [lesson["sort_order"] for lesson in after["lessons"]] == [0, 1, 2]

    question = full["questions"][0]["id"]
    changed = admin.patch(
        f"{API}/learning/questions/{question}", json={"options": ["A", "B"], "correct_option": 1}
    )
    assert changed.status_code == 200
    assert admin.delete(f"{API}/learning/questions/{question}").json()["question_count"] == 3


def test_a_completed_lesson_cannot_be_deleted(sign_in, demo_modules):
    admin, junior = sign_in("admin"), sign_in("junior1")
    module = next(
        m for m in admin.get(f"{API}/learning/manage/modules").json() if m["title"] == "Git basics"
    )
    url = f"{API}/learning/modules/{module['id']}"
    lesson = junior.post(f"{url}/enroll").json()["lessons"][0]["id"]
    junior.post(f"{API}/learning/lessons/{lesson}/complete")
    response = admin.delete(f"{API}/learning/lessons/{lesson}")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "LESSON_IN_USE"


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"options": ["Only one"], "correct_option": 0}, "options"),
        ({"options": ["Same", "same"], "correct_option": 0}, "options"),
        ({"options": ["A", "B"], "correct_option": 2}, "correct_option"),
    ],
)
def test_a_question_needs_distinct_options_and_a_correct_one(sign_in, demo_modules, body, field):
    admin = sign_in("admin")
    module = admin.get(f"{API}/learning/manage/modules").json()[0]
    response = admin.post(
        f"{API}/learning/modules/{module['id']}/questions", json={"question": "Which one?", **body}
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == field


def test_names_are_unique_and_required_fields_cannot_be_cleared(sign_in, demo_modules):
    admin = sign_in("admin")
    skill = _skill_id(admin, "Git")
    taken = admin.post(f"{API}/learning/modules", json={"title": "Git basics", "skill_id": skill})
    assert taken.status_code == 409
    assert admin.post(f"{API}/skills", json={"name": "SQL"}).status_code == 409
    module = admin.get(f"{API}/learning/manage/modules").json()[0]
    cleared = admin.patch(f"{API}/learning/modules/{module['id']}", json={"title": None})
    assert cleared.status_code == 422


def test_an_admin_adds_a_skill_and_changes_a_target(sign_in, demo_modules):
    admin = sign_in("admin")
    created = admin.post(f"{API}/skills", json={"name": "Docker", "target_level": 2})
    assert created.status_code == 201, created.text
    changed = admin.patch(f"{API}/skills/{_skill_id(admin, 'Git')}", json={"target_level": 4})
    assert changed.json()["target_level"] == 4
    assert sign_in("junior1").get(f"{API}/users/me/skills").json() == []
    git = next(s for s in sign_in("junior1").get(f"{API}/skills").json() if s["name"] == "Git")
    assert git["target_level"] == 4


@pytest.mark.parametrize("name", ["junior1", "mentor1", "reviewer"])
def test_only_learning_managers_see_drafts_and_answers(sign_in, demo_modules, name):
    client = sign_in(name)
    assert client.get(f"{API}/learning/manage/modules").status_code == 403
    assert "learning.manage" not in client.get(f"{API}/users/me").json()["permissions"]
