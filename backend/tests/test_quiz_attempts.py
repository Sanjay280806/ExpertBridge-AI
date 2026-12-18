"""Slice 5.5: attempts are kept, numbered and reviewable; answers stay hidden until submitted."""

import uuid

import pytest
from sqlalchemy import null, select, update

from app.core.db import session_scope
from app.models import QuizAttempt, QuizQuestion
from app.seed_learning import GIT_QUIZ, seed_learning

API = "/api/v1"


@pytest.fixture
def git_basics() -> dict:
    with session_scope() as db:
        module = seed_learning(db)
        return {"id": str(module.id), "skill_id": str(module.skill_id)}


def _questions(module_id: str) -> list[dict]:
    with session_scope() as db:
        rows = db.scalars(
            select(QuizQuestion)
            .where(QuizQuestion.module_id == uuid.UUID(module_id))
            .order_by(QuizQuestion.sort_order)
        )
        return [
            {
                "id": str(q.id),
                "question": q.question,
                "options": list(q.options_json),
                "correct": q.correct_option,
            }
            for q in rows
        ]


def _answers(module_id: str, wrong: int = 0) -> dict[str, int]:
    """The correct options, except for the first `wrong` questions."""
    return {
        q["id"]: (q["correct"] + 1) % len(q["options"]) if n < wrong else q["correct"]
        for n, q in enumerate(_questions(module_id))
    }


def _attempt(client, module_id: str, answers: dict[str, int]) -> dict:
    response = client.post(
        f"{API}/learning/modules/{module_id}/quiz-attempts", json={"answers": answers}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _no_answers_in(text: str) -> None:
    """Neither the fields nor the explanation texts of the seeded quiz."""
    assert "correct_option" not in text
    assert "explanation" not in text
    for _, _, _, explanation in GIT_QUIZ:
        assert explanation not in text


def test_no_learner_response_contains_the_answers_before_submission(sign_in, git_basics):
    junior = sign_in("junior1")
    module_id = git_basics["id"]
    junior.put(f"{API}/users/me/skills/{git_basics['skill_id']}", json={"level": 1})

    responses = [
        junior.get(f"{API}/learning/modules"),
        junior.get(f"{API}/learning/modules?search=git"),
        junior.get(f"{API}/learning/modules/{module_id}"),
        junior.post(f"{API}/learning/modules/{module_id}/enroll"),
        junior.get(f"{API}/learning/recommendations/me"),
        junior.get(f"{API}/learning/progress/me"),
        junior.get(f"{API}/dashboard"),
    ]
    lesson = responses[3].json()["lessons"][0]["id"]
    responses.append(junior.post(f"{API}/learning/lessons/{lesson}/complete"))
    for response in responses:
        assert response.status_code == 200, response.text
        _no_answers_in(response.text)

    # Nor through the managers' routes, which a learner cannot use.
    assert junior.get(f"{API}/learning/manage/modules/{module_id}").status_code == 403


def test_a_second_attempt_is_kept_beside_the_first_and_both_can_be_reviewed(sign_in, git_basics):
    junior = sign_in("junior1")
    module_id = git_basics["id"]
    junior.post(f"{API}/learning/modules/{module_id}/enroll")

    first_answers = _answers(module_id, wrong=2)
    first = _attempt(junior, module_id, first_answers)
    second = _attempt(junior, module_id, _answers(module_id))
    assert (first["attempt"]["number"], first["attempt"]["passed"]) == (1, False)
    assert (second["attempt"]["number"], second["attempt"]["passed"]) == (2, True)
    assert first["attempt"]["can_review"] is True

    detail = junior.get(f"{API}/learning/modules/{module_id}")
    assert [(a["number"], a["percent"]) for a in detail.json()["attempts"]] == [(2, 100), (1, 60)]
    # The list of attempts has the scores, not the answers.
    _no_answers_in(detail.text)
    progress = junior.get(f"{API}/learning/progress/me").json()
    assert [a["number"] for a in progress["attempts"]] == [2, 1]

    review = junior.get(f"{API}/learning/quiz-attempts/{first['attempt']['id']}")
    assert review.status_code == 200
    body = review.json()
    assert body["attempt"] == first["attempt"]
    assert body["results"] == first["results"]
    assert [r["chosen"] for r in body["results"]] == list(first_answers.values())
    assert [r["correct"] for r in body["results"]] == [False, False, True, True, True]
    assert body["results"][0]["explanation"] == GIT_QUIZ[0][3]


def test_unanswered_questions_are_reviewed_as_not_answered(sign_in, git_basics):
    junior = sign_in("junior1")
    module_id = git_basics["id"]
    junior.post(f"{API}/learning/modules/{module_id}/enroll")
    first_question = next(iter(_answers(module_id)))
    result = _attempt(junior, module_id, {first_question: _answers(module_id)[first_question]})
    review = junior.get(f"{API}/learning/quiz-attempts/{result['attempt']['id']}").json()
    assert [r["chosen"] for r in review["results"]][:2] == [GIT_QUIZ[0][2], None]
    assert review["attempt"]["score"] == 1


def test_a_review_shows_the_quiz_as_it_was_answered(sign_in, git_basics):
    """A later edit by a learning manager does not change a past attempt."""
    junior = sign_in("junior1")
    module_id = git_basics["id"]
    junior.post(f"{API}/learning/modules/{module_id}/enroll")
    result = _attempt(junior, module_id, _answers(module_id))
    first = _questions(module_id)[0]

    admin = sign_in("admin")
    response = admin.patch(
        f"{API}/learning/questions/{first['id']}",
        json={
            "question": "A different question?",
            "options": ["One", "Two"],
            "correct_option": 1,
            "explanation": "Changed later.",
        },
    )
    assert response.status_code == 200, response.text

    review = junior.get(f"{API}/learning/quiz-attempts/{result['attempt']['id']}").json()
    assert review["results"][0]["question"] == first["question"]
    assert review["results"][0]["options"] == first["options"]
    assert review["results"][0]["explanation"] == GIT_QUIZ[0][3]
    assert review["attempt"]["score"] == len(GIT_QUIZ)


def test_nobody_else_can_review_an_attempt(sign_in, git_basics):
    junior = sign_in("junior1")
    module_id = git_basics["id"]
    junior.post(f"{API}/learning/modules/{module_id}/enroll")
    attempt_id = _attempt(junior, module_id, _answers(module_id))["attempt"]["id"]

    for name in ("junior2", "mentor1", "admin"):
        response = sign_in(name).get(f"{API}/learning/quiz-attempts/{attempt_id}")
        assert response.status_code == 404, name
        assert "correct_option" not in response.text
    assert junior.get(f"{API}/learning/quiz-attempts/{uuid.uuid4()}").status_code == 404
    assert junior.get(f"{API}/learning/quiz-attempts/not-an-id").status_code == 422


def test_attempts_from_before_this_version_say_they_cannot_be_reviewed(sign_in, git_basics):
    junior = sign_in("junior1")
    module_id = git_basics["id"]
    junior.post(f"{API}/learning/modules/{module_id}/enroll")
    attempt_id = _attempt(junior, module_id, _answers(module_id))["attempt"]["id"]
    with session_scope() as db:
        db.execute(
            update(QuizAttempt)
            .where(QuizAttempt.id == uuid.UUID(attempt_id))
            .values(review_json=null())
        )
        db.commit()

    review = junior.get(f"{API}/learning/quiz-attempts/{attempt_id}").json()
    assert review["results"] is None
    assert review["attempt"]["can_review"] is False
    assert review["attempt"]["percent"] == 100


def test_numbers_count_per_quiz(sign_in, git_basics):
    junior = sign_in("junior1")
    with session_scope() as db:
        seed_learning(db)
    modules = {m["title"]: m["id"] for m in junior.get(f"{API}/learning/modules").json()}
    for title in ("Git basics", "SQL fundamentals", "Git basics"):
        junior.post(f"{API}/learning/modules/{modules[title]}/enroll")
        _attempt(junior, modules[title], _answers(modules[title], wrong=1))
    progress = junior.get(f"{API}/learning/progress/me").json()
    assert [(a["module_title"], a["number"]) for a in progress["attempts"]] == [
        ("Git basics", 2),
        ("SQL fundamentals", 1),
        ("Git basics", 1),
    ]
