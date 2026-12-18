"""Slice 5.1: from a skill gap to progress. The rules, the API, and who can see what."""

import uuid

import pytest
from sqlalchemy import select

from app.core.db import session_scope
from app.models import AuditLog, QuizQuestion
from app.seed_learning import GIT_BASICS, GIT_QUIZ, seed_learning
from app.services.learning import rules

API = "/api/v1"


# --- The rules ---------------------------------------------------------------------------------

GIT, SQL = uuid.uuid4(), uuid.uuid4()
BASICS, ADVANCED, SQL_BASICS = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def _modules(**changes) -> list[rules.ModuleOption]:
    modules = [
        rules.ModuleOption(BASICS, "Git basics", GIT, "beginner"),
        rules.ModuleOption(ADVANCED, "Git in depth", GIT, "advanced"),
        rules.ModuleOption(SQL_BASICS, "SQL fundamentals", SQL, "beginner"),
    ]
    return [rules.ModuleOption(**{**m.__dict__, **changes.get(m.title, {})}) for m in modules]


def test_a_low_self_assessment_recommends_the_easiest_module_with_reasons():
    [found] = rules.recommend([rules.SkillState(GIT, "Git", 3, 2, None)], _modules())
    assert found.module_id == BASICS
    assert found.reasons == [
        "You rated Git as Beginner (2).",
        "The target is Working knowledge (3).",
        "Git basics teaches Git at beginner level, up to Working knowledge (3).",
    ]
    assert found.gap == 1


def test_no_recommendation_without_a_rating_or_at_the_target():
    skills = [rules.SkillState(GIT, "Git", 3, None, None), rules.SkillState(SQL, "SQL", 3, 3, None)]
    assert rules.recommend(skills, _modules()) == []


def test_completed_modules_are_skipped_and_the_next_one_is_chosen():
    [found] = rules.recommend(
        [rules.SkillState(GIT, "Git", 4, 1, None)], _modules(**{"Git basics": {"completed": True}})
    )
    assert found.module_id == ADVANCED


def test_a_passed_quiz_counts_and_is_not_lowered_by_the_self_assessment():
    state = rules.SkillState(GIT, "Git", 3, 1, 3)
    assert state.current == 3
    assert rules.recommend([state], _modules()) == []


def test_a_failed_quiz_is_a_gap_and_says_so():
    [found] = rules.recommend(
        [rules.SkillState(GIT, "Git", 3, 2, None, ("Git basics", 40))], _modules()
    )
    assert "Your last quiz in Git basics scored 40%, below the 70% pass mark." in found.reasons
    assert found.gap == 2


def test_the_biggest_gap_comes_first():
    skills = [rules.SkillState(GIT, "Git", 3, 2, None), rules.SkillState(SQL, "SQL", 3, 1, None)]
    assert [item.skill_id for item in rules.recommend(skills, _modules())] == [SQL, GIT]


def test_quiz_scoring_counts_unanswered_questions_as_wrong():
    first, second, third = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    result = rules.score_quiz({first: 1, second: 0, third: 2}, {first: 1, second: 3})
    assert (result.score, result.total, result.percent, result.passed) == (1, 3, 33, False)
    assert [item.chosen for item in result.marked] == [1, 3, None]


@pytest.mark.parametrize(("score", "passed"), [(3, False), (4, True), (5, True)])
def test_the_pass_mark_is_seventy_percent(score, passed):
    ids = [uuid.uuid4() for _ in range(5)]
    answers = {question: 0 if n < score else 1 for n, question in enumerate(ids)}
    assert rules.score_quiz(dict.fromkeys(ids, 0), answers).passed is passed


# --- The API -----------------------------------------------------------------------------------


@pytest.fixture
def git_basics() -> dict:
    with session_scope() as db:
        module = seed_learning(db)
        seed_learning(db)  # safe to run again
        return {"id": str(module.id), "skill_id": str(module.skill_id)}


def _skill(client, name: str) -> dict:
    return next(item for item in client.get(f"{API}/skills").json() if item["name"] == name)


def _correct_answers(module_id: str, wrong: int = 0) -> dict[str, int]:
    with session_scope() as db:
        questions = db.scalars(
            select(QuizQuestion)
            .where(QuizQuestion.module_id == uuid.UUID(module_id))
            .order_by(QuizQuestion.sort_order)
        ).all()
        return {
            str(q.id): (q.correct_option + 1) % len(q.options_json)
            if n < wrong
            else q.correct_option
            for n, q in enumerate(questions)
        }


def test_the_skill_catalogue_has_the_demo_skills(sign_in, git_basics):
    skills = sign_in("junior1").get(f"{API}/skills").json()
    assert [s["name"] for s in skills] == [
        "Git",
        "SQL",
        "APIs",
        "Debugging",
        "Testing",
        "Security basics",
    ]
    assert skills[0]["category"] == "Git and version control"
    assert skills[0]["target_level"] == 3
    assert skills[0]["current_level"] is None


def test_rating_git_low_recommends_git_basics_with_a_reason(sign_in, git_basics):
    junior = sign_in("junior1")
    assert junior.get(f"{API}/learning/recommendations/me").json() == []

    response = junior.put(f"{API}/users/me/skills/{git_basics['skill_id']}", json={"level": 2})
    assert response.status_code == 200, response.text
    assert response.json()["self_assessed_level"] == 2

    [found] = junior.get(f"{API}/learning/recommendations/me").json()
    assert found["module"]["title"] == GIT_BASICS
    assert found["reasons"][0] == "You rated Git as Beginner (2)."
    assert junior.get(f"{API}/dashboard").json()["employee"]["learning_recommendations"] == [found]


@pytest.mark.parametrize("level", [0, 6, "high"])
def test_a_level_must_be_from_one_to_five(sign_in, git_basics, level):
    response = sign_in("junior1").put(
        f"{API}/users/me/skills/{git_basics['skill_id']}", json={"level": level}
    )
    assert response.status_code == 422


def test_answers_are_not_sent_before_the_quiz_is_submitted(sign_in, git_basics):
    junior = sign_in("junior1")
    response = junior.get(f"{API}/learning/modules/{git_basics['id']}")
    assert response.status_code == 200
    detail = response.json()
    assert len(detail["questions"]) == len(GIT_QUIZ)
    assert set(detail["questions"][0]) == {"id", "question", "options"}
    for _, _, _, explanation in GIT_QUIZ:
        assert explanation not in response.text


def test_lessons_and_quizzes_need_an_enrolment(sign_in, git_basics):
    junior = sign_in("junior1")
    detail = junior.get(f"{API}/learning/modules/{git_basics['id']}").json()
    response = junior.post(f"{API}/learning/lessons/{detail['lessons'][0]['id']}/complete")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NOT_ENROLLED"
    response = junior.post(
        f"{API}/learning/modules/{git_basics['id']}/quiz-attempts", json={"answers": {}}
    )
    assert response.json()["error"]["code"] == "NOT_ENROLLED"


def test_the_whole_loop_from_gap_to_progress(sign_in, git_basics):
    junior = sign_in("junior1")
    junior.put(f"{API}/users/me/skills/{git_basics['skill_id']}", json={"level": 1})

    first = junior.post(f"{API}/learning/modules/{git_basics['id']}/enroll")
    again = junior.post(f"{API}/learning/modules/{git_basics['id']}/enroll")
    assert first.status_code == again.status_code == 200
    assert again.json()["enrollment"]["enrolled_at"] == first.json()["enrollment"]["enrolled_at"]

    for lesson in first.json()["lessons"]:
        detail = junior.post(f"{API}/learning/lessons/{lesson['id']}/complete").json()
    # Every lesson done, but the quiz is not passed yet.
    assert detail["enrollment"]["status"] == "enrolled"
    assert detail["enrollment"]["completed_lessons"] == len(detail["lessons"])

    failed = junior.post(
        f"{API}/learning/modules/{git_basics['id']}/quiz-attempts",
        json={"answers": _correct_answers(git_basics["id"], wrong=2)},
    ).json()
    assert (failed["attempt"]["score"], failed["attempt"]["passed"]) == (3, False)
    assert failed["skill"]["assessed_level"] is None
    [found] = junior.get(f"{API}/learning/recommendations/me").json()
    assert "Your last quiz in Git basics scored 60%, below the 70% pass mark." in found["reasons"]

    passed = junior.post(
        f"{API}/learning/modules/{git_basics['id']}/quiz-attempts",
        json={"answers": _correct_answers(git_basics["id"])},
    ).json()
    assert passed["attempt"]["passed"] is True
    assert passed["results"][0]["explanation"] == GIT_QUIZ[0][3]
    assert passed["results"][0]["correct_option"] == GIT_QUIZ[0][2]
    assert passed["module"]["enrollment"]["status"] == "completed"
    assert passed["skill"]["assessed_level"] == 3
    assert passed["skill"]["current_level"] == 3

    progress = junior.get(f"{API}/learning/progress/me").json()
    assert progress["completed_modules"] == 1
    assert progress["completed_lessons"] == len(detail["lessons"])
    assert [a["percent"] for a in progress["attempts"]] == [100, 60]
    assert junior.get(f"{API}/learning/recommendations/me").json() == []

    with session_scope() as db:
        actions = set(db.scalars(select(AuditLog.action).where(AuditLog.action.like("learning.%"))))
    assert actions == {
        "learning.self_assessed",
        "learning.enrolled",
        "learning.quiz_attempted",
        "learning.module_completed",
    }


def test_a_quiz_answer_must_belong_to_the_quiz(sign_in, git_basics):
    junior = sign_in("junior1")
    junior.post(f"{API}/learning/modules/{git_basics['id']}/enroll")
    url = f"{API}/learning/modules/{git_basics['id']}/quiz-attempts"
    response = junior.post(url, json={"answers": {str(uuid.uuid4()): 0}})
    assert response.status_code == 422
    answers = _correct_answers(git_basics["id"])
    answers[next(iter(answers))] = 9
    assert junior.post(url, json={"answers": answers}).status_code == 422


def test_one_junior_never_sees_another_juniors_learning(sign_in, git_basics):
    first = sign_in("junior1")
    first.put(f"{API}/users/me/skills/{git_basics['skill_id']}", json={"level": 1})
    first.post(f"{API}/learning/modules/{git_basics['id']}/enroll")
    first.post(
        f"{API}/learning/modules/{git_basics['id']}/quiz-attempts",
        json={"answers": _correct_answers(git_basics["id"])},
    )

    other = sign_in("junior2")
    assert _skill(other, "Git")["self_assessed_level"] is None
    assert _skill(other, "Git")["assessed_level"] is None
    assert other.get(f"{API}/learning/modules/{git_basics['id']}").json()["enrollment"] is None
    assert other.get(f"{API}/learning/modules/{git_basics['id']}").json()["attempts"] == []
    progress = other.get(f"{API}/learning/progress/me").json()
    assert (progress["modules"], progress["attempts"]) == ([], [])


def test_unknown_skills_and_modules_are_not_found(sign_in, git_basics):
    junior = sign_in("junior1")
    missing = uuid.uuid4()
    assert junior.put(f"{API}/users/me/skills/{missing}", json={"level": 2}).status_code == 404
    assert junior.get(f"{API}/learning/modules/{missing}").status_code == 404
    assert junior.post(f"{API}/learning/modules/{missing}/enroll").status_code == 404
    assert junior.post(f"{API}/learning/lessons/{missing}/complete").status_code == 404
