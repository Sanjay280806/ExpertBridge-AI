"""Slice 5.7: progress over time, sharing it with a mentor, and optional confidence checks.

Done when: a mentor sees a junior's progress only while it is shared, and other juniors never do.
"""

import uuid

import pytest
from sqlalchemy import select, update

from app.core.db import session_scope
from app.models import AuditLog, MentorAssignment, User
from app.seed_learning import seed_learning
from tests.conftest import escalate
from tests.test_quiz_attempts import _answers

API = "/api/v1"


@pytest.fixture
def git_basics() -> dict:
    with session_scope() as db:
        module = seed_learning(db)
        return {"id": str(module.id), "skill_id": str(module.skill_id)}


def _id(name: str) -> str:
    with session_scope() as db:
        return str(db.scalar(select(User.id).where(User.email.startswith(f"{name}@"))))


def _learn_a_little(junior, module: dict) -> None:
    junior.put(f"{API}/users/me/skills/{module['skill_id']}", json={"level": 2})
    detail = junior.post(f"{API}/learning/modules/{module['id']}/enroll").json()
    junior.post(f"{API}/learning/lessons/{detail['lessons'][0]['id']}/complete")


# --- Progress over time ------------------------------------------------------------------------


def test_my_history_lists_what_i_did_newest_first(sign_in, git_basics):
    junior = sign_in("junior1")
    _learn_a_little(junior, git_basics)
    events = junior.get(f"{API}/learning/progress/me/history").json()
    assert [e["kind"] for e in events] == ["lesson", "enrolled", "rating"]
    assert events[0]["text"].startswith("Finished the lesson ")
    assert events[0]["text"].endswith(" in Git basics")
    assert events[1]["module_id"] == git_basics["id"]
    assert events[2]["text"] == "Rated Git as Beginner (2)"
    assert sign_in("junior2").get(f"{API}/learning/progress/me/history").json() == []


# --- Done when: shared only while consent is given ---------------------------------------------


def test_a_mentor_sees_progress_only_while_it_is_shared(sign_in, git_basics):
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    _learn_a_little(junior, git_basics)
    url = f"{API}/learning/progress/{_id('junior1')}"

    assert meera.get(url).status_code == 404
    mentees = meera.get(f"{API}/learning/mentees").json()
    assert [(m["learner"]["name"], m["shared"]) for m in mentees] == [
        ("Arun Kumar", False),
        ("Nora Patel", False),
    ]

    sharing = junior.get(f"{API}/learning/sharing").json()
    assert (sharing["mentor"]["name"], sharing["shared"]) == ("Meera Iyer", False)
    response = junior.put(f"{API}/learning/sharing", json={"shared": True})
    assert response.status_code == 200, response.text
    assert response.json()["shared"] is True

    seen = meera.get(url)
    assert seen.status_code == 200, seen.text
    body = seen.json()
    assert body["learner"]["name"] == "Arun Kumar"
    assert body["progress"]["in_progress_modules"] == 1
    assert body["progress"]["completed_lessons"] == 1
    assert [e["kind"] for e in body["history"]] == ["lesson", "enrolled", "rating"]
    assert "confidence" not in seen.text
    assert meera.get(f"{API}/learning/mentees").json()[0]["shared"] is True

    # Nobody else: another mentor, another junior, or an administrator.
    for name in ("mentor2", "junior2", "admin", "reviewer"):
        assert sign_in(name).get(url).status_code == 404, name

    junior.put(f"{API}/learning/sharing", json={"shared": False})
    assert meera.get(url).status_code == 404
    assert meera.get(f"{API}/learning/mentees").json()[0]["shared"] is False

    with session_scope() as db:
        actions = list(
            db.scalars(
                select(AuditLog.action)
                .where(
                    AuditLog.action.like("learning.%share%")
                    | (AuditLog.action == "learning.progress_viewed")
                )
                .order_by(AuditLog.created_at)
            )
        )
    assert actions == ["learning.shared", "learning.progress_viewed", "learning.share_withdrawn"]


def test_a_new_mentor_does_not_inherit_the_consent(sign_in, git_basics):
    junior = sign_in("junior1")
    junior.put(f"{API}/learning/sharing", json={"shared": True})
    url = f"{API}/learning/progress/{_id('junior1')}"
    assert sign_in("mentor1").get(url).status_code == 200

    with session_scope() as db:
        db.execute(
            update(MentorAssignment)
            .where(MentorAssignment.junior_user_id == uuid.UUID(_id("junior1")))
            .values(active=False)
        )
        db.add(
            MentorAssignment(
                junior_user_id=uuid.UUID(_id("junior1")), mentor_user_id=uuid.UUID(_id("mentor2"))
            )
        )
        db.commit()

    # The old mentor no longer mentors Arun; the new one was never given consent.
    assert sign_in("mentor1").get(url).status_code == 404
    assert sign_in("mentor2").get(url).status_code == 404
    sharing = junior.get(f"{API}/learning/sharing").json()
    assert (sharing["mentor"]["name"], sharing["shared"]) == ("Tomas Silva", False)


def test_without_a_mentor_there_is_nobody_to_share_with(sign_in):
    junior = sign_in("junior3")
    assert junior.get(f"{API}/learning/sharing").json() == {
        "mentor": None,
        "shared": False,
        "shared_since": None,
    }
    response = junior.put(f"{API}/learning/sharing", json={"shared": True})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "NO_MENTOR"


def test_unknown_people_look_the_same_as_unshared_ones(sign_in):
    meera = sign_in("mentor1")
    assert meera.get(f"{API}/learning/progress/{uuid.uuid4()}").status_code == 404
    assert meera.get(f"{API}/learning/progress/{_id('junior2')}").status_code == 404


# --- Confidence checks (D19) -------------------------------------------------------------------


def _check(client, subject_type: str, subject_id: str, stage: str, rating: int = 2):
    return client.post(
        f"{API}/confidence-checks",
        json={
            "subject_type": subject_type,
            "subject_id": subject_id,
            "stage": stage,
            "rating": rating,
        },
    )


def test_confidence_checks_are_off_until_an_admin_switches_them_on(sign_in, git_basics):
    junior = sign_in("junior1")
    junior.post(f"{API}/learning/modules/{git_basics['id']}/enroll")
    assert junior.get(f"{API}/learning/settings").json() == {"confidence_checks": False}
    response = _check(junior, "module", git_basics["id"], "before")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFIDENCE_CHECKS_OFF"

    assert (
        junior.put(f"{API}/learning/settings", json={"confidence_checks": True}).status_code == 403
    )
    admin = sign_in("admin")
    response = admin.put(f"{API}/learning/settings", json={"confidence_checks": True})
    assert response.json() == {"confidence_checks": True}
    assert _check(junior, "module", git_basics["id"], "before").status_code == 201


def test_a_module_is_checked_before_and_after_once_each(sign_in, git_basics):
    sign_in("admin").put(f"{API}/learning/settings", json={"confidence_checks": True})
    junior = sign_in("junior1")
    module = git_basics["id"]
    assert _check(junior, "module", module, "before").status_code == 404  # not enrolled

    junior.post(f"{API}/learning/modules/{module}/enroll")
    assert _check(junior, "module", module, "before", 2).status_code == 201
    again = _check(junior, "module", module, "before", 4)
    assert (again.status_code, again.json()["error"]["code"]) == (409, "ALREADY_ANSWERED")
    early = _check(junior, "module", module, "after")
    assert (early.status_code, early.json()["error"]["code"]) == (409, "NOT_FINISHED")

    detail = junior.get(f"{API}/learning/modules/{module}").json()
    for lesson in detail["lessons"]:
        junior.post(f"{API}/learning/lessons/{lesson['id']}/complete")
    junior.post(
        f"{API}/learning/modules/{module}/quiz-attempts", json={"answers": _answers(module)}
    )
    assert _check(junior, "module", module, "after", 4).status_code == 201

    mine = junior.get(f"{API}/confidence-checks/me").json()
    assert [(c["stage"], c["rating"], c["subject_title"]) for c in mine] == [
        ("after", 4, "Git basics"),
        ("before", 2, "Git basics"),
    ]
    assert sign_in("junior2").get(f"{API}/confidence-checks/me").json() == []


def test_a_ticket_is_checked_only_by_its_asker_once_resolved(sign_in):
    sign_in("admin").put(f"{API}/learning/settings", json={"confidence_checks": True})
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)["id"]

    early = _check(junior, "ticket", ticket, "before")
    assert (early.status_code, early.json()["error"]["code"]) == (409, "NOT_FINISHED")
    meera.post(f"{API}/tickets/{ticket}/claim")
    response = meera.post(f"{API}/tickets/{ticket}/resolve", json={"summary": "Use git revert."})
    assert response.status_code == 200, response.text

    assert _check(meera, "ticket", ticket, "after").status_code == 404
    assert _check(sign_in("junior2"), "ticket", ticket, "after").status_code == 404
    made = _check(junior, "ticket", ticket, "before", 1)
    assert made.status_code == 201
    assert made.json()["subject_title"].endswith(" Need help")
    assert _check(junior, "ticket", ticket, "after", 4).status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        {"subject_type": "conversation", "stage": "before", "rating": 3},
        {"subject_type": "module", "stage": "during", "rating": 3},
        {"subject_type": "module", "stage": "before", "rating": 6},
    ],
)
def test_confidence_checks_are_validated(sign_in, body):
    response = sign_in("junior1").post(
        f"{API}/confidence-checks", json=body | {"subject_id": str(uuid.uuid4())}
    )
    assert response.status_code == 422
