"""Slice 5.8: find a mentor, ask them, and see the accepted mentor on the home page.

Done when: a junior finds a SQL mentor, sends a request, and sees the accepted mentor on the
dashboard.
"""

import uuid

import pytest
from sqlalchemy import select

from app.core.db import session_scope
from app.models import Category, MentorAssignment, Notification, Skill, User
from app.seed_learning import seed_learning

API = "/api/v1"

DIRECTORY_FIELDS = {
    "id",
    "name",
    "job_title",
    "team",
    "expertise_tags",
    "availability_status",
    "accepting_requests",
    "bio",
    "working_hours",
    "schedule",
}


@pytest.fixture(autouse=True)
def skills() -> None:
    with session_scope() as db:
        seed_learning(db)


def _id(model, **where) -> str:
    with session_scope() as db:
        query = select(model.id)
        for field, value in where.items():
            query = query.where(getattr(model, field) == value)
        return str(db.scalar(query))


def _user(name: str) -> str:
    with session_scope() as db:
        return str(db.scalar(select(User.id).where(User.email.startswith(f"{name}@"))))


def _names(client, **params) -> list[str]:
    response = client.get(f"{API}/mentors", params=params)
    assert response.status_code == 200, response.text
    return [mentor["name"] for mentor in response.json()]


def _ask(client, mentor: str, message: str = "I would like help with SQL."):
    return client.post(
        f"{API}/mentor-requests", json={"mentor_id": _user(mentor), "message": message}
    )


def _notices(user: str) -> list[tuple[str, str, str]]:
    with session_scope() as db:
        rows = db.scalars(
            select(Notification)
            .where(Notification.recipient_user_id == uuid.UUID(_user(user)))
            .order_by(Notification.created_at)
        )
        return [(n.type, n.title, n.body) for n in rows]


# --- Done when ---------------------------------------------------------------------------------


def test_a_junior_finds_a_sql_mentor_asks_and_sees_them_on_the_home_page(sign_in):
    sam, meera = sign_in("junior3"), sign_in("mentor1")
    assert sam.get(f"{API}/dashboard").json()["employee"]["my_mentor"] is None

    assert _names(sam, skill_id=_id(Skill, name="SQL")) == ["Meera Iyer"]
    response = _ask(sam, "mentor1")
    assert response.status_code == 201, response.text
    request = response.json()
    assert (request["status"], request["mentor"]["name"]) == ("pending", "Meera Iyer")
    assert sam.get(f"{API}/dashboard").json()["employee"]["mentor_request"]["id"] == request["id"]
    assert _notices("mentor1") == [
        (
            "mentor_request_received",
            "Sam Carter asks you to be their mentor",
            "Accept or decline the request on the Mentoring page.",
        )
    ]

    [incoming] = meera.get(f"{API}/mentor-requests/incoming").json()
    assert (incoming["junior"]["name"], incoming["message"]) == (
        "Sam Carter",
        "I would like help with SQL.",
    )
    accepted = meera.post(f"{API}/mentor-requests/{request['id']}/accept")
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "accepted"

    home = sam.get(f"{API}/dashboard").json()["employee"]
    assert home["my_mentor"]["name"] == "Meera Iyer"
    assert home["mentor_request"] is None
    assert _notices("junior3")[-1][:2] == (
        "mentor_request_accepted",
        "Meera Iyer is now your mentor",
    )
    # She can now see him among her mentees and send him learning (slices 5.6 and 5.7).
    names = [m["learner"]["name"] for m in meera.get(f"{API}/learning/mentees").json()]
    assert "Sam Carter" in names


# --- Directory ---------------------------------------------------------------------------------


def test_the_directory_shows_only_permitted_fields(sign_in):
    junior = sign_in("junior2")
    for mentor in junior.get(f"{API}/mentors").json():
        assert set(mentor) == DIRECTORY_FIELDS
    one = junior.get(f"{API}/mentors/{_user('mentor2')}").json()
    assert set(one) == DIRECTORY_FIELDS
    assert "demo.expertbridge.example" not in str(one)
    # Anyone who is not an active mentor is not in the directory.
    assert junior.get(f"{API}/mentors/{_user('junior1')}").status_code == 404
    assert junior.get(f"{API}/mentors/{uuid.uuid4()}").status_code == 404


def test_search_by_word_category_and_team(sign_in):
    junior = sign_in("junior2")
    assert _names(junior) == ["Meera Iyer", "Tomas Silva"]
    assert _names(junior, search="react") == ["Tomas Silva"]
    assert _names(junior, search="backend") == ["Meera Iyer"]
    git = _id(Category, name="Git and version control")
    assert _names(junior, category_id=git) == ["Tomas Silva"]
    assert _names(junior, skill_id=_id(Skill, name="Git")) == ["Tomas Silva"]
    assert _names(junior, skill_id=_id(Skill, name="Security basics")) == []
    with session_scope() as db:
        team = db.scalar(select(User.team_id).where(User.name == "Tomas Silva"))
    found = _names(junior, team_id=str(team))
    assert "Tomas Silva" in found
    options = junior.get(f"{API}/mentors/filter-options").json()
    assert {"SQL", "Git"} <= {skill["name"] for skill in options["skills"]}
    assert options["categories"] and options["teams"]


# --- Requests ----------------------------------------------------------------------------------


def test_a_declined_request_gives_the_reason_to_the_junior_only(sign_in):
    sam, meera = sign_in("junior3"), sign_in("mentor1")
    request = _ask(sam, "mentor1").json()
    url = f"{API}/mentor-requests/{request['id']}/decline"
    assert meera.post(url, json={"reason": "  "}).status_code == 422

    reason = "I have no time this quarter; Tomas knows SQL too."
    declined = meera.post(url, json={"reason": reason})
    assert declined.status_code == 200, declined.text
    [mine] = sam.get(f"{API}/mentor-requests/me").json()
    assert (mine["status"], mine["decision_reason"]) == ("declined", reason)
    kind, _, body = _notices("junior3")[-1]
    assert kind == "mentor_request_declined"
    assert reason not in body
    # Answered once only.
    again = meera.post(f"{API}/mentor-requests/{request['id']}/accept")
    assert (again.status_code, again.json()["error"]["code"]) == (409, "REQUEST_DECIDED")
    # Nobody has a mentor now, and a new request can be sent.
    assert sam.get(f"{API}/dashboard").json()["employee"]["my_mentor"] is None
    assert _ask(sam, "mentor2").status_code == 201


def test_one_open_request_at_a_time_and_it_can_be_cancelled(sign_in):
    sam = sign_in("junior3")
    first = _ask(sam, "mentor1").json()
    second = _ask(sam, "mentor2")
    assert (second.status_code, second.json()["error"]["code"]) == (409, "REQUEST_PENDING")

    # Only the junior who sent it can cancel it.
    assert sign_in("junior2").delete(f"{API}/mentor-requests/{first['id']}").status_code == 404
    cancelled = sam.delete(f"{API}/mentor-requests/{first['id']}")
    assert cancelled.json()["status"] == "cancelled"
    assert sign_in("mentor1").get(f"{API}/mentor-requests/incoming").json() == []
    assert _ask(sam, "mentor2").status_code == 201


def test_requests_that_cannot_be_sent(sign_in):
    arun = sign_in("junior1")
    mine = _ask(arun, "mentor1")
    assert (mine.status_code, mine.json()["error"]["code"]) == (409, "ALREADY_YOUR_MENTOR")
    assert _ask(arun, "junior2").status_code == 404
    response = arun.post(f"{API}/mentor-requests", json={"mentor_id": str(uuid.uuid4())})
    assert response.status_code == 404

    tomas = sign_in("mentor2")
    profile = tomas.get(f"{API}/mentors/me/profile").json()
    fields = {k: profile[k] for k in ("bio", "expertise_tags", "availability_status")}
    tomas.put(
        f"{API}/mentors/me/profile",
        json=fields | {"working_hours": None, "accepting_requests": False},
    )
    closed = _ask(arun, "mentor2")
    assert (closed.status_code, closed.json()["error"]["code"]) == (409, "MENTOR_NOT_ACCEPTING")


def test_only_the_asked_mentor_can_answer(sign_in):
    request = _ask(sign_in("junior3"), "mentor1").json()
    tomas = sign_in("mentor2")
    assert tomas.post(f"{API}/mentor-requests/{request['id']}/accept").status_code == 404
    response = tomas.post(f"{API}/mentor-requests/{request['id']}/decline", json={"reason": "x"})
    assert response.status_code == 404
    assert tomas.get(f"{API}/mentor-requests/incoming").json() == []


def test_a_new_mentor_replaces_the_old_one_and_ends_the_old_consent(sign_in):
    arun, meera, tomas = sign_in("junior1"), sign_in("mentor1"), sign_in("mentor2")
    arun.put(f"{API}/learning/sharing", json={"shared": True})
    progress = f"{API}/learning/progress/{_user('junior1')}"
    assert meera.get(progress).status_code == 200

    request = _ask(arun, "mentor2", "I am moving to frontend work.").json()
    assert tomas.post(f"{API}/mentor-requests/{request['id']}/accept").status_code == 200

    assert arun.get(f"{API}/dashboard").json()["employee"]["my_mentor"]["name"] == "Tomas Silva"
    assert meera.get(progress).status_code == 404
    assert tomas.get(progress).status_code == 404
    sharing = arun.get(f"{API}/learning/sharing").json()
    assert (sharing["mentor"]["name"], sharing["shared"]) == ("Tomas Silva", False)
    with session_scope() as db:
        rows = db.execute(
            select(
                MentorAssignment.mentor_user_id, MentorAssignment.active, MentorAssignment.end_at
            ).where(MentorAssignment.junior_user_id == uuid.UUID(_user("junior1")))
        ).all()
    assert sorted((str(m), active, end is None) for m, active, end in rows) == sorted(
        [(_user("mentor1"), False, False), (_user("mentor2"), True, True)]
    )


# --- Your own profile as a mentor --------------------------------------------------------------


def test_a_mentor_edits_their_profile_and_the_directory_shows_it(sign_in):
    tomas = sign_in("mentor2")
    response = tomas.put(
        f"{API}/mentors/me/profile",
        json={
            "bio": "  Frontend, accessibility and releases.  ",
            "expertise_tags": ["React", "Accessibility", "react"],
            "availability_status": "busy",
            "working_hours": "Mon–Thu, 9:00–16:00",
            "accepting_requests": True,
        },
    )
    assert response.status_code == 200, response.text
    seen = sign_in("junior2").get(f"{API}/mentors/{_user('mentor2')}").json()
    assert seen["bio"] == "Frontend, accessibility and releases."
    assert seen["expertise_tags"] == ["React", "Accessibility"]
    assert (seen["availability_status"], seen["working_hours"]) == ("busy", "Mon–Thu, 9:00–16:00")


@pytest.mark.parametrize(
    "change",
    [
        {"expertise_tags": [f"tag {n}" for n in range(16)]},
        {"expertise_tags": ["x" * 51]},
        {"availability_status": "on holiday"},
        {"bio": "x" * 1001},
        {"email": "new@example.com"},
    ],
)
def test_a_profile_is_validated(sign_in, change):
    body = {
        "bio": "",
        "expertise_tags": [],
        "availability_status": "available",
        "working_hours": None,
        "accepting_requests": True,
    }
    response = sign_in("mentor1").put(f"{API}/mentors/me/profile", json=body | change)
    assert response.status_code == 422
