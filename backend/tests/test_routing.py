"""Slice 3.4: rule-based routing, accept, decline, and assigning to another mentor.

Demo mentors: Meera Iyer (mentor1, Payments team) knows databases, backend work and APIs. Tomas
Silva (mentor2, Mobile apps team) knows frontend work, Git and deployment.
"""

import uuid

import pytest
from sqlalchemy import select, update

from app.models import Category, MentorProfile, User
from app.services.tickets.routing import Candidate, Request, Route, choose
from tests.conftest import escalate

URL = "/api/v1/tickets"


# --- The rules on their own --------------------------------------------------------------------

A, B, C = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
TEAM = uuid.uuid4()


def _mentor(id_, name, expertise=(), availability="available", accepting=True, workload=0):
    return Candidate(
        id_, name, TEAM if id_ == C else None, expertise, availability, accepting, workload
    )


def _request(category=None, tags=(), mentor=None, team=None):
    return Request(category, tags, mentor, team, "Payments" if team else None)


def test_the_category_decides_first():
    mentors = [_mentor(A, "Ada", ("Databases and SQL",)), _mentor(B, "Ben", ("React",))]
    route = choose(_request("Databases and SQL", ("react",)), mentors)
    assert route == Route(A, "Ada knows Databases and SQL.")


def test_tags_and_team_also_count():
    mentors = [_mentor(A, "Ada", ("postgresql",)), _mentor(C, "Cleo")]
    assert choose(_request(tags=("PostgreSQL",)), mentors).mentor_id == A
    assert choose(_request(team=TEAM), mentors) == Route(C, "Cleo is in the Payments team.")


def test_the_preferred_mentor_wins_when_they_take_requests():
    mentors = [_mentor(A, "Ada", ("Databases and SQL",)), _mentor(B, "Ben")]
    assert choose(_request("Databases and SQL", mentor=B), mentors) == Route(
        B, "The employee asked for Ben."
    )


@pytest.mark.parametrize(("availability", "accepting"), [("away", True), ("available", False)])
def test_mentors_who_are_away_or_not_taking_requests_are_skipped(availability, accepting):
    mentors = [
        _mentor(A, "Ada", ("Databases and SQL",), availability, accepting),
        _mentor(B, "Ben", ("Databases and SQL",)),
    ]
    assert choose(_request("Databases and SQL"), mentors).mentor_id == B
    route = choose(_request("Databases and SQL", mentor=A), mentors[:1])
    assert route.mentor_id is None
    assert route.reason.startswith("Ada is not taking requests now, so no available mentor")


def test_at_equal_points_available_and_less_busy_mentors_come_first():
    db = ("Databases and SQL",)
    busy = [_mentor(A, "Ada", db, "busy"), _mentor(B, "Ben", db, workload=5)]
    assert choose(_request("Databases and SQL"), busy).mentor_id == B
    loaded = [_mentor(A, "Ada", db, workload=3), _mentor(B, "Ben", db, workload=1)]
    assert choose(_request("Databases and SQL"), loaded).mentor_id == B


def test_no_match_waits_in_the_queue():
    route = choose(_request("Security best practices"), [_mentor(A, "Ada", ("React",))])
    assert route == Route(
        None,
        "No available mentor matches the category, tags or team. "
        "It waits in the queue for any mentor.",
    )


# --- Routing a new ticket ----------------------------------------------------------------------


def _category(db, name):
    return str(db.scalar(select(Category.id).where(Category.name == name)))


def _user(db, key):
    return db.scalar(select(User).where(User.email.startswith(f"{key}@")))


def test_a_database_question_reaches_the_database_mentor(sign_in, db):
    junior, meera, tomas = sign_in("junior1"), sign_in("mentor1"), sign_in("mentor2")
    ticket = escalate(junior, category_id=_category(db, "Databases and SQL"))
    assert ticket["status"] == "assigned"
    assert ticket["assigned_to"]["name"] == "Meera Iyer"
    assert ticket["routing_reason"] == "Meera Iyer knows Databases and SQL."

    seen = meera.get(f"{URL}/{ticket['id']}").json()
    assert seen["allowed_actions"] == ["accept", "decline", "assign", "reject", "note"]
    # Not in the queue for other mentors.
    assert tomas.get(f"{URL}/{ticket['id']}").status_code == 404
    events = junior.get(f"{URL}/{ticket['id']}/events").json()
    assert [(e["kind"], e["actor"]) for e in events[-2:]] == [
        ("status_changed", None),
        ("assigned", None),
    ]
    assert events[-1]["mentor"]["name"] == "Meera Iyer"
    assert events[-1]["reason"] == "Meera Iyer knows Databases and SQL."


def test_a_frontend_question_reaches_the_frontend_mentor(sign_in, db):
    ticket = escalate(sign_in("junior1"), category_id=_category(db, "Frontend development"))
    assert ticket["assigned_to"]["name"] == "Tomas Silva"


def test_tags_and_the_preferred_team_route_too(sign_in, db):
    junior = sign_in("junior1")
    assert escalate(junior, tags=["postgresql"])["assigned_to"]["name"] == "Meera Iyer"
    mobile = sign_in("junior2").get(f"{URL}/form-options").json()["teams"]
    team = next(item["id"] for item in mobile if item["name"] == "Mobile apps")
    routed = escalate(junior, preferred_team_id=team)
    assert routed["assigned_to"]["name"] == "Tomas Silva"
    assert routed["routing_reason"] == "Tomas Silva is in the Mobile apps team."


def test_the_preferred_mentor_gets_the_ticket(sign_in, db):
    tomas = _user(db, "mentor2")
    ticket = escalate(
        sign_in("junior1"),
        category_id=_category(db, "Databases and SQL"),
        preferred_mentor_id=str(tomas.id),
    )
    assert ticket["assigned_to"]["name"] == "Tomas Silva"
    assert ticket["routing_reason"] == "The employee asked for Tomas Silva."


def test_a_question_with_no_match_waits_in_the_queue(sign_in, db):
    junior = sign_in("junior1")
    for ticket in (
        escalate(junior),
        escalate(junior, category_id=_category(db, "Security best practices")),
    ):
        assert ticket["status"] == "open"
        assert ticket["assigned_to"] is None
        assert ticket["routing_reason"].endswith("It waits in the queue for any mentor.")
        for mentor in ("mentor1", "mentor2"):
            assert "claim" in sign_in(mentor).get(f"{URL}/{ticket['id']}").json()["allowed_actions"]


def test_a_mentor_who_is_away_is_not_chosen(sign_in, db):
    meera = _user(db, "mentor1")
    db.execute(
        update(MentorProfile)
        .where(MentorProfile.user_id == meera.id)
        .values(availability_status="away")
    )
    db.commit()
    ticket = escalate(sign_in("junior1"), category_id=_category(db, "Databases and SQL"))
    assert ticket["status"] == "open"


def test_a_mentor_is_never_routed_their_own_ticket(sign_in, db):
    ticket = escalate(sign_in("mentor1"), category_id=_category(db, "Databases and SQL"))
    assert ticket["status"] == "open"


def test_a_draft_is_routed_when_it_is_sent(sign_in, db):
    junior = sign_in("junior1")
    draft = escalate(junior, category_id=_category(db, "Databases and SQL"), submit=False)
    assert draft["status"] == "draft" and draft["assigned_to"] is None
    sent = junior.post(f"{URL}/{draft['id']}/submit").json()
    assert sent["assigned_to"]["name"] == "Meera Iyer"


# --- Accept and decline ------------------------------------------------------------------------


def _routed(sign_in, db):
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior, category_id=_category(db, "Databases and SQL"))
    return junior, meera, ticket["id"]


def test_the_mentor_accepts(sign_in, db):
    _, meera, ticket = _routed(sign_in, db)
    accepted = meera.post(f"{URL}/{ticket}/accept")
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "in_progress"
    assert "reply" in accepted.json()["allowed_actions"]
    assert meera.post(f"{URL}/{ticket}/accept").status_code == 409


def test_a_declined_ticket_returns_to_the_queue(sign_in, db):
    junior, meera, ticket = _routed(sign_in, db)
    assert meera.post(f"{URL}/{ticket}/decline", json={}).status_code == 422
    declined = meera.post(f"{URL}/{ticket}/decline", json={"reason": "On leave this week."})
    assert declined.status_code == 200, declined.text
    body = declined.json()
    assert body["status"] == "open" and body["assigned_to"] is None
    assert body["routing_reason"] == "Meera Iyer declined it, so it waits in the queue."

    tomas = sign_in("mentor2")
    assert "claim" in tomas.get(f"{URL}/{ticket}").json()["allowed_actions"]
    events = junior.get(f"{URL}/{ticket}/events").json()
    assert (events[-2]["to_status"], events[-2]["reason"]) == ("open", "On leave this week.")
    assert events[-1]["kind"] == "assigned" and events[-1]["mentor"] is None


def test_only_the_routed_mentor_accepts_or_declines(sign_in, db):
    junior, _, ticket = _routed(sign_in, db)
    tomas = sign_in("mentor2")
    assert tomas.post(f"{URL}/{ticket}/accept").status_code == 404
    assert tomas.post(f"{URL}/{ticket}/decline", json={"reason": "Not me."}).status_code == 404
    assert junior.post(f"{URL}/{ticket}/accept").status_code == 403


# --- Assigning to another mentor ---------------------------------------------------------------


def test_a_mentor_passes_their_ticket_on(sign_in, db):
    junior, meera, ticket = _routed(sign_in, db)
    meera.post(f"{URL}/{ticket}/accept")
    tomas_id = str(_user(db, "mentor2").id)
    passed = meera.post(
        f"{URL}/{ticket}/assign", json={"mentor_id": tomas_id, "reason": "It is a React problem."}
    )
    assert passed.status_code == 200, passed.text
    assert passed.json()["status"] == "assigned"
    assert passed.json()["assigned_to"]["name"] == "Tomas Silva"
    assert passed.json()["routing_reason"] == "Meera Iyer assigned it to Tomas Silva."
    # Meera no longer sees it; Tomas accepts or declines it.
    assert meera.get(f"{URL}/{ticket}").status_code == 404
    tomas = sign_in("mentor2")
    assert tomas.get(f"{URL}/{ticket}").json()["allowed_actions"][:2] == ["accept", "decline"]
    assert junior.get(f"{URL}/{ticket}/events").json()[-1]["reason"] == "It is a React problem."


def test_a_ticket_in_the_queue_can_be_given_to_a_mentor(sign_in, db):
    ticket = escalate(sign_in("junior1"))
    meera_id = str(_user(db, "mentor1").id)
    given = sign_in("mentor2").post(f"{URL}/{ticket['id']}/assign", json={"mentor_id": meera_id})
    assert given.status_code == 200, given.text
    assert given.json()["assigned_to"]["name"] == "Meera Iyer"


def test_assigning_refuses_wrong_people(sign_in, db):
    _, meera, ticket = _routed(sign_in, db)
    ids = {key: str(_user(db, key).id) for key in ("mentor1", "junior1", "admin")}
    for target in (ids["mentor1"], ids["junior1"], ids["admin"], str(uuid.uuid4())):
        response = meera.post(f"{URL}/{ticket}/assign", json={"mentor_id": target})
        assert response.status_code == 422, target
        assert response.json()["error"]["code"] == "UNKNOWN_MENTOR"
    other = sign_in("mentor2").post(f"{URL}/{ticket}/assign", json={"mentor_id": ids["mentor1"]})
    assert other.status_code == 404
    own = escalate(sign_in("mentor2"))
    mine = sign_in("mentor2").post(f"{URL}/{own['id']}/assign", json={"mentor_id": ids["mentor1"]})
    assert mine.status_code == 403
