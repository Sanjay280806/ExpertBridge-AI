"""The last two "Verify Phase 3" lines of the plan, where the tests of the single slices left gaps.

- A ticket is created, worked on and resolved while the AI provider is down.
- Every ticket transition of slice 3.1 and every routing rule of slice 3.4 has a test.

`test_tickets.py` checks the state machine on its own. Here every action is tried through the API,
from every status and by both people on the ticket. `test_routing.py` holds the basic rules.
"""

import uuid

import pytest
from sqlalchemy import select, update

from app.models import MentorProfile, Ticket, User
from app.models.ticket import TICKET_STATUSES
from app.services import registry
from app.services.ai.provider import AIUnavailable
from app.services.tickets.routing import Candidate, Request, choose
from tests.conftest import ask, escalate

URL = "/api/v1/tickets"


# --- A ticket while the AI is down -------------------------------------------------------------


class Down:
    name, model, mode = "local", "test", "live"

    def __init__(self) -> None:
        self.calls = 0

    def generate(self, *_args, **_kwargs):
        self.calls += 1
        raise AIUnavailable("The AI assistant is not available right now.")

    stream = generate

    def is_reachable(self) -> bool:
        return False


def test_a_ticket_is_created_and_resolved_while_the_ai_is_down(add_document, sign_in, users):
    add_document()
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    model = Down()
    with registry.override(llm=model):
        asked = ask(junior, "How do I undo the last commit and keep the changes?")
        assert asked["reply"]["kind"] == "ai_unavailable"
        calls = model.calls
        assert calls > 0

        ticket = escalate(
            junior, asked["reply"]["id"], preferred_mentor_id=str(users["mentor1"].id)
        )
        assert ticket["status"] == "assigned"
        url = f"{URL}/{ticket['id']}"

        def done(client, path, **body):
            response = client.post(f"{url}/{path}", json=body)
            assert response.is_success, (path, response.text)
            return response.json()

        done(mentor, "accept")
        done(mentor, "internal-notes", body="Check the version of Git.")
        waiting = done(mentor, "request-information", question="Was it pushed already?")
        assert waiting["status"] == "waiting_for_employee"
        done(junior, "messages", body="No, not yet.")
        done(mentor, "messages", body="Good, then it is safe.")
        assert done(mentor, "resolve", summary="Use a soft reset.")["status"] == "resolved"

        seen = junior.get(url).json()
        assert (seen["status"], seen["resolution_summary"]) == ("resolved", "Use a soft reset.")
        chat = junior.get(f"/api/v1/conversations/{asked['conversation_id']}/messages").json()
        assert "Use a soft reset." in [m["content"] for m in chat["items"]]
        news = junior.get("/api/v1/notifications").json()["items"]
        assert news[0]["type"] == "ticket_resolved"
        # No step of the ticket asked the model for anything.
        assert model.calls == calls


# --- Every transition, through the API ---------------------------------------------------------

BEFORE_WORK_ENDS = (
    "draft",
    "submitted",
    "open",
    "assigned",
    "in_progress",
    "waiting_for_employee",
)

# The table of slice 3.1: who does what, from which status, and the status that follows. Two rows
# are not actions of a person: routing is tested in test_routing.py, and a reply below.
CHANGES: dict[tuple[str, str], dict[str, str]] = {
    ("creator", "submit"): {"draft": "open"},  # nothing in this ticket matches a mentor
    ("creator", "cancel"): dict.fromkeys(BEFORE_WORK_ENDS, "cancelled"),
    ("creator", "close"): {"resolved": "closed"},
    ("creator", "reopen"): {"resolved": "in_progress", "closed": "in_progress"},
    ("mentor", "claim"): {"open": "in_progress"},
    ("mentor", "assign"): {"open": "assigned", "assigned": "assigned", "in_progress": "assigned"},
    ("mentor", "accept"): {"assigned": "in_progress"},
    ("mentor", "decline"): {"assigned": "open"},
    ("mentor", "request-information"): {"in_progress": "waiting_for_employee"},
    ("mentor", "resume"): {"waiting_for_employee": "in_progress"},
    ("mentor", "resolve"): {"in_progress": "resolved", "waiting_for_employee": "resolved"},
    ("mentor", "close"): {"resolved": "closed"},
    ("mentor", "reopen"): {"resolved": "in_progress", "closed": "in_progress"},
    # Also allowed from "submitted", but a sent ticket is routed at once, so no mentor sees it.
    ("mentor", "reject"): {"open": "rejected", "assigned": "rejected"},
}
ACTIONS = sorted({action for _, action in CHANGES})
IN_QUEUE = ("claim", "assign", "reject")


def _body(action: str, users) -> dict:
    return {
        "assign": {"mentor_id": str(users["mentor2"].id)},
        "decline": {"reason": "Not my subject."},
        "reject": {"reason": "Ask the help desk."},
        "reopen": {"reason": "It happened again."},
        "request-information": {"question": "Which version?"},
        "resolve": {"summary": "Restart the service."},
    }.get(action, {})


def _refusal(person: str, action: str, status: str) -> int:
    """Not visible: 404. Not for this person: 403. Not in this status: 409."""
    if person == "mentor" and status in ("draft", "submitted"):
        return 404
    if (person, action) not in CHANGES:
        return 403
    if person == "mentor" and status == "open" and action not in IN_QUEUE:
        return 403  # nobody has the ticket yet
    return 409


def _put(db, ticket_id: str, status: str, mentor_id: uuid.UUID) -> None:
    """Puts the ticket in a status directly, so that each case starts from a known state."""
    has_mentor = status not in ("draft", "submitted", "open")
    db.execute(
        update(Ticket)
        .where(Ticket.id == uuid.UUID(ticket_id))
        .values(status=status, assigned_to_user_id=mentor_id if has_mentor else None)
    )
    db.commit()


def _status(db, ticket_id: str) -> str:
    db.rollback()  # end the read transaction, so that the next look sees the change
    return db.scalar(select(Ticket.status).where(Ticket.id == uuid.UUID(ticket_id)))


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("person", ["creator", "mentor"])
def test_every_action_works_only_from_its_listed_statuses(sign_in, db, users, person, action):
    ticket = escalate(sign_in("junior1"))["id"]
    client = sign_in("junior1" if person == "creator" else "mentor1")
    allowed = CHANGES.get((person, action), {})
    for status in TICKET_STATUSES:
        _put(db, ticket, status, users["mentor1"].id)
        response = client.post(f"{URL}/{ticket}/{action}", json=_body(action, users))
        case = f"{person} {action} from {status}: {response.text}"
        if status in allowed:
            assert response.status_code == 200, case
            assert _status(db, ticket) == allowed[status], case
        else:
            assert response.status_code == _refusal(person, action, status), case
            assert _status(db, ticket) == status, case


@pytest.mark.parametrize("person", ["creator", "mentor"])
def test_only_the_answer_of_the_employee_changes_the_status(sign_in, db, users, person):
    ticket = escalate(sign_in("junior1"))["id"]
    client = sign_in("junior1" if person == "creator" else "mentor1")
    for status in TICKET_STATUSES:
        _put(db, ticket, status, users["mentor1"].id)
        client.post(f"{URL}/{ticket}/messages", json={"body": "More about it."})
        resumes = person == "creator" and status == "waiting_for_employee"
        assert _status(db, ticket) == ("in_progress" if resumes else status)


def test_a_reopened_ticket_waits_in_the_queue_without_its_mentor(sign_in, db, users):
    """The other half of "back to the same mentor, or to the queue if unavailable"."""
    junior = sign_in("junior1")
    ticket = escalate(junior)["id"]
    for status in ("resolved", "closed"):
        _put(db, ticket, status, users["mentor1"].id)
        db.execute(update(User).where(User.id == users["mentor1"].id).values(is_active=False))
        db.commit()
        reopened = junior.post(f"{URL}/{ticket}/reopen", json={"reason": "It happened again."})
        assert reopened.json()["status"] == "open"
        assert reopened.json()["assigned_to"] is None


def test_claiming_a_draft_does_not_show_that_it_exists(sign_in, db):
    draft = escalate(sign_in("junior1"), submit=False)["id"]
    mentor = sign_in("mentor1")
    assert mentor.get(f"{URL}/{draft}").status_code == 404
    assert mentor.post(f"{URL}/{draft}/claim").status_code == 404
    assert _status(db, draft) == "draft"


# --- Every routing rule ------------------------------------------------------------------------

A, B, C = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
TEAM = uuid.uuid4()
SQL = "Databases and SQL"


def _mentor(id_, name, *expertise, team=None, availability="available", accepting=True, load=0):
    return Candidate(id_, name, team, expertise, availability, accepting, load)


def _chosen(candidates, category=None, tags=(), mentor=None, team=None):
    return choose(Request(category, tags, mentor, team, "Payments" if team else None), candidates)


def test_the_category_outweighs_the_team_and_the_team_outweighs_one_tag():
    knows = _mentor(A, "Ada", SQL)
    colleague = _mentor(B, "Ben", team=TEAM)
    tagged = _mentor(C, "Cleo", "docker")
    people = [tagged, colleague, knows]
    assert _chosen(people, SQL, ("docker",), team=TEAM).mentor_id == A
    assert _chosen(people, None, ("docker",), team=TEAM).mentor_id == B
    assert _chosen(people, None, ("docker",)).mentor_id == C


def test_matches_add_up_and_every_one_is_named():
    both = _mentor(B, "Ben", "docker", "Linux", team=TEAM)
    route = _chosen([_mentor(A, "Ada", SQL), both], SQL, ("docker", "linux"), team=TEAM)
    assert route.mentor_id == B  # 2 + 1 + 1 points against 3
    assert route.reason == "Ben knows docker, linux and is in the Payments team."


def test_expertise_matches_whatever_the_capital_letters():
    assert _chosen([_mentor(A, "Ada", "DATABASES and sql")], SQL).mentor_id == A


def test_a_better_match_comes_before_availability_and_workload():
    busy_expert = _mentor(A, "Ada", SQL, availability="busy", load=9)
    free_colleague = _mentor(B, "Ben", team=TEAM)
    assert _chosen([free_colleague, busy_expert], SQL, team=TEAM).mentor_id == A


def test_the_name_decides_when_everything_else_is_equal():
    people = [_mentor(B, "Ben", SQL, load=1), _mentor(A, "Ada", SQL, load=1)]
    assert _chosen(people, SQL).mentor_id == A
    assert _chosen(people[::-1], SQL).mentor_id == A


def test_a_busy_preferred_mentor_still_gets_the_ticket():
    people = [_mentor(A, "Ada", SQL), _mentor(B, "Ben", availability="busy", load=9)]
    assert _chosen(people, SQL, mentor=B).mentor_id == B


def test_without_the_preferred_mentor_the_other_rules_decide():
    people = [_mentor(A, "Ada", SQL, accepting=False), _mentor(B, "Ben", SQL)]
    route = _chosen(people, SQL, mentor=A)
    assert route.mentor_id == B
    assert route.reason == f"Ada is not taking requests now, so Ben knows {SQL}."
    # Someone who is no longer a mentor is not named, because they are not on the list.
    assert _chosen(people, SQL, mentor=C).reason == f"Ben knows {SQL}."


@pytest.mark.parametrize("wish", [{}, {"category": SQL}, {"tags": ("docker",)}, {"team": TEAM}])
def test_without_anyone_who_can_take_it_the_ticket_waits(wish):
    away = _mentor(A, "Ada", SQL, "docker", team=TEAM, availability="away")
    closed = _mentor(B, "Ben", SQL, "docker", team=TEAM, accepting=False)
    for people in ([], [away, closed]):
        route = _chosen(people, **wish)
        assert route.mentor_id is None
        assert route.reason.endswith("It waits in the queue for any mentor.")


def test_routing_reads_accounts_profiles_and_workloads(sign_in, db, users):
    """The rules above, with what the service reads from the database."""
    junior = sign_in("junior1")
    meera, tomas = users["mentor1"].id, users["mentor2"].id

    def routed(**fields) -> str | None:
        ticket = escalate(junior, **fields)
        return (ticket["assigned_to"] or {}).get("name")

    for mentor in (meera, tomas):
        db.execute(
            update(MentorProfile)
            .where(MentorProfile.user_id == mentor)
            .values(expertise_tags=["docker"])
        )
    db.commit()
    # Equal points: first by name, then the one with fewer unfinished tickets, then by name again.
    assert [routed(tags=["docker"]) for _ in range(3)] == [
        "Meera Iyer",
        "Tomas Silva",
        "Meera Iyer",
    ]
    db.execute(
        update(MentorProfile)
        .where(MentorProfile.user_id == tomas)
        .values(availability_status="busy")
    )
    db.commit()
    assert routed(tags=["docker"]) == "Meera Iyer"  # available, although she has more tickets
    db.execute(
        update(MentorProfile).where(MentorProfile.user_id == meera).values(accepting_requests=False)
    )
    db.commit()
    assert routed(tags=["docker"]) == "Tomas Silva"
    db.execute(update(User).where(User.id == tomas).values(is_active=False))
    db.commit()
    assert routed(tags=["docker"]) is None
