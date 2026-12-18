"""Slice 3.9: the home page shows only what the signed-in user may see, all from the database."""

import pytest
from sqlalchemy import event, select

from app.core.db import get_engine
from app.models import User
from app.services.excerpts import plain_excerpt
from tests.conftest import ask, escalate

URL = "/api/v1/tickets"
QUESTION = "How do I undo the last commit and keep the changes?"
NOTE = "PRIVATE-NOTE-BETWEEN-MENTORS"
NOTHING = {"items": [], "total": 0}


def _home(client) -> dict:
    response = client.get("/api/v1/dashboard")
    assert response.status_code == 200, response.text
    return response.json()


def _post(client, ticket: str, action: str, **body) -> dict:
    response = client.post(f"{URL}/{ticket}/{action}", json=body)
    assert response.status_code in (200, 201), response.text
    return response.json()


def _prefer(db, name: str) -> dict:
    """Sends a ticket straight to this mentor."""
    return {"preferred_mentor_id": str(db.scalar(select(User.id).where(User.name == name)))}


def test_an_empty_system_gives_empty_parts(sign_in):
    home = _home(sign_in("mentor1"))
    assert home["employee"] == {
        "recent_conversations": [],
        "open_tickets": NOTHING,
        "recent_mentor_feedback": [],
        "notifications": {"unread": 0, "latest": []},
        "learning_recommendations": [],
        "learning_assignments": [],
        "learning_counts": {
            "in_progress_modules": 0,
            "completed_modules": 0,
            "open_assignments": 0,
        },
        "my_mentor": None,
        "mentor_request": None,
    }
    nothing_to_count = {"total": 0, "by_status": {}, "by_priority": {}}
    no_work = {
        "active": 0,
        "resolved_last_30_days": 0,
        "average_first_response_minutes": None,
    }
    assert home["mentor"] == {
        "unassigned": NOTHING,
        "assigned": NOTHING,
        "awaiting_acceptance": NOTHING,
        "waiting_for_employee": 0,
        "queue_counts": nothing_to_count | {"workload": None},
        "own_counts": nothing_to_count | {"workload": no_work},
    }
    assert home["knowledge"] is None
    reviewer = _home(sign_in("reviewer"))
    assert reviewer["mentor"] is None
    assert reviewer["knowledge"] == {"in_use": 0, "awaiting_approval": NOTHING, "failed": 0}


def test_recent_mentor_feedback_has_replies_reviews_and_resolutions(add_document, sign_in):
    add_document()
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    answer = ask(junior, QUESTION)["reply"]["id"]
    made = escalate(junior, answer, title="Undo a commit")
    ticket = made["id"]
    _post(meera, ticket, "claim")
    _post(junior, ticket, "messages", body="MY-OWN-REPLY")
    _post(meera, ticket, "internal-notes", body=NOTE)
    _post(meera, ticket, "messages", body="## Try this\n\nUse `git reset --soft HEAD~1` **now**.")
    review = {
        "ticket_id": ticket,
        "verdict": "partially_correct",
        "corrected_answer": "Use *git revert* on a shared branch.",
        "explanation": "Missing.",
    }
    assert meera.post(f"/api/v1/messages/{answer}/review", json=review).status_code == 201
    _post(meera, ticket, "resolve", summary="Reset it, " + "then push again " * 30)

    response = junior.get("/api/v1/dashboard")
    assert NOTE not in response.text
    assert "MY-OWN-REPLY" not in response.text
    resolution, reviewed, reply = response.json()["employee"]["recent_mentor_feedback"]
    for entry in (resolution, reviewed, reply):
        assert entry["ticket_id"] == ticket
        assert entry["ticket_number"] == made["ticket_number"]
        assert entry["ticket_title"] == "Undo a commit"
        assert entry["mentor"]["name"] == "Meera Iyer"
    assert (reply["kind"], reply["verdict"], reply["label"]) == ("reply", None, None)
    assert reply["excerpt"] == "Try this Use git reset --soft HEAD~1 now."
    assert (reviewed["kind"], reviewed["verdict"]) == ("review", "partially_correct")
    assert reviewed["label"] == "human_corrected"
    assert reviewed["excerpt"] == "Use git revert on a shared branch."
    assert (resolution["kind"], resolution["verdict"]) == ("resolution", None)
    assert resolution["excerpt"].startswith("Reset it, then push again")
    assert resolution["excerpt"].endswith("…")
    assert len(resolution["excerpt"]) <= 200

    # A mentor's own replies are not feedback for that mentor.
    assert _home(meera)["employee"]["recent_mentor_feedback"] == []
    # After reopening, the resolution no longer holds.
    _post(junior, ticket, "reopen", reason="Still broken.")
    kinds = [entry["kind"] for entry in _home(junior)["employee"]["recent_mentor_feedback"]]
    assert kinds == ["review", "reply"]


def test_only_the_latest_review_of_an_answer_is_feedback(add_document, sign_in):
    add_document()
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    tickets = []
    for title in ("First", "Second"):
        answer = ask(junior, QUESTION)["reply"]["id"]
        ticket = escalate(junior, answer, title=title)["id"]
        _post(meera, ticket, "claim")
        tickets.append((ticket, answer))

    def review(number: int, **fields) -> None:
        ticket, answer = tickets[number]
        response = meera.post(
            f"/api/v1/messages/{answer}/review", json={"ticket_id": ticket, **fields}
        )
        assert response.status_code == 201, response.text

    wrong = {"corrected_answer": "WITHDRAWN", "explanation": "Wrong."}
    review(0, verdict="incorrect", **wrong)
    review(1, verdict="incorrect", corrected_answer="Use git revert.", explanation="Wrong.")
    for _ in range(5):  # more than fit, so older reviews must not take the places
        review(0, verdict="incorrect", **wrong)
    review(0, verdict="correct", explanation="It was right after all.")

    response = junior.get("/api/v1/dashboard")
    assert "WITHDRAWN" not in response.text
    found = [
        (entry["ticket_title"], entry["verdict"], entry["label"], entry["excerpt"])
        for entry in response.json()["employee"]["recent_mentor_feedback"]
    ]
    assert found == [
        ("First", "correct", "human_reviewed", "It was right after all."),
        ("Second", "incorrect", "human_corrected", "Use git revert."),
    ]


def test_recent_conversations_are_the_same_as_in_the_list(add_document, sign_in):
    add_document()
    junior = sign_in("junior1")
    answer = ask(junior, QUESTION)["reply"]["id"]
    escalate(junior, answer)
    ask(junior, "How do I name a branch?")
    recent = _home(junior)["employee"]["recent_conversations"]
    assert [item["escalated"] for item in recent] == [False, True]
    assert recent == junior.get("/api/v1/conversations").json()["items"]


def test_an_internal_note_changes_nothing_on_the_juniors_home_page(sign_in):
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)["id"]
    _post(meera, ticket, "claim")
    _post(meera, ticket, "messages", body="A public reply.")
    before = junior.get("/api/v1/dashboard").text
    _post(meera, ticket, "internal-notes", body=NOTE)
    assert junior.get("/api/v1/dashboard").text == before


def test_only_the_newest_five_and_the_unread_count(sign_in):
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)["id"]
    _post(meera, ticket, "claim")
    for number in range(1, 8):
        _post(meera, ticket, "messages", body=f"Reply {number}")
    part = _home(junior)["employee"]
    excerpts = [entry["excerpt"] for entry in part["recent_mentor_feedback"]]
    assert excerpts == ["Reply 7", "Reply 6", "Reply 5", "Reply 4", "Reply 3"]
    assert part["notifications"]["unread"] == 8  # the claim and seven replies
    latest = part["notifications"]["latest"]
    assert latest == junior.get("/api/v1/notifications", params={"limit": 5}).json()["items"]
    # Read ones stay in the list, and no longer count.
    junior.post("/api/v1/notifications/read-all")
    after = _home(junior)["employee"]["notifications"]
    assert after["unread"] == 0
    assert [item["id"] for item in after["latest"]] == [item["id"] for item in latest]


def test_nobody_sees_anything_of_another_employee(sign_in):
    arun, meera = sign_in("junior1"), sign_in("mentor1")
    ask(arun, "ARUN-PRIVATE question about the cafeteria")
    ticket = escalate(arun, title="ARUN-PRIVATE ticket")["id"]
    _post(meera, ticket, "claim")
    _post(meera, ticket, "messages", body="ARUN-PRIVATE reply")
    assert "ARUN-PRIVATE reply" in arun.get("/api/v1/dashboard").text
    for name in ("junior2", "reviewer", "admin", "mentor2"):
        response = sign_in(name).get("/api/v1/dashboard")
        assert "ARUN-PRIVATE" not in response.text
        assert response.json()["employee"]["recent_mentor_feedback"] == []
        assert response.json()["employee"]["notifications"] == {"unread": 0, "latest": []}


def test_the_mentor_part_counts_only_tickets_the_mentor_may_see(sign_in, db):
    junior, meera, tomas = sign_in("junior1"), sign_in("mentor1"), sign_in("mentor2")
    to_meera, to_tomas = _prefer(db, "Meera Iyer"), _prefer(db, "Tomas Silva")
    waiting = escalate(junior, title="Waits for Meera to accept", **to_meera)["id"]
    asked = escalate(junior, title="Waits for the employee", **to_meera)["id"]
    _post(meera, asked, "accept")
    _post(meera, asked, "request-information", question="Which version?")
    done = escalate(junior, title="Resolved", **to_meera)["id"]
    _post(meera, done, "accept")
    _post(meera, done, "resolve", summary="Done.")
    escalate(junior, title="HIDDEN from Meera", **to_tomas)
    escalate(junior, title="HIDDEN draft", submit=False)
    queued = escalate(junior, title="In the queue", priority="high")["id"]

    response = meera.get("/api/v1/dashboard")
    assert "HIDDEN" not in response.text
    part = response.json()["mentor"]
    assert [item["id"] for item in part["awaiting_acceptance"]["items"]] == [waiting]
    assert part["awaiting_acceptance"]["total"] == 1
    assert part["waiting_for_employee"] == 1
    assert {item["id"] for item in part["assigned"]["items"]} == {waiting, asked}
    assert part["assigned"]["total"] == 2
    assert [item["id"] for item in part["unassigned"]["items"]] == [queued]
    # The same numbers as on the queue page.
    queue = meera.get(f"{URL}/summary", params={"view": "unassigned"}).json()
    own = meera.get(f"{URL}/summary", params={"view": "assigned"}).json()
    assert part["queue_counts"] == queue
    assert part["own_counts"] == own
    assert queue["total"] == 1
    assert queue["by_priority"] == {"high": 1}
    assert own["by_status"] == {"assigned": 1, "waiting_for_employee": 1, "resolved": 1}
    assert own["workload"]["active"] == 2

    other = _home(tomas)["mentor"]
    assert other["awaiting_acceptance"]["total"] == 1
    assert other["waiting_for_employee"] == 0
    assert other["own_counts"]["total"] == 1


def test_the_number_of_queries_does_not_grow(sign_in, db):
    junior, meera = sign_in("junior1"), sign_in("mentor1")
    to_meera = _prefer(db, "Meera Iyer")

    def more(count: int) -> None:
        for _ in range(count):
            ticket = escalate(junior, **to_meera)["id"]
            _post(meera, ticket, "accept")
            _post(meera, ticket, "messages", body="A reply")
            escalate(junior)

    def queries(client) -> int:
        seen = []

        def note(_connection, _cursor, statement, *_):
            seen.append(statement)

        event.listen(get_engine(), "before_cursor_execute", note)
        try:
            _home(client)
        finally:
            event.remove(get_engine(), "before_cursor_execute", note)
        return len(seen)

    more(1)
    before = queries(junior), queries(meera)
    more(4)
    assert (queries(junior), queries(meera)) == before


@pytest.mark.parametrize(
    ("markdown", "plain"),
    [
        ("", ""),
        ("2 * 3 * 4 in snake_case_name", "2 * 3 * 4 in snake_case_name"),
        ("# Title\n\n**Bold** and *soft* and ~~old~~", "Title Bold and soft and old"),
        ("- [x] one\n- two\n> quoted", "one two quoted"),
        ("**Bold `__init__` inside**", "Bold __init__ inside"),
        ("```python\nx = a * b * c\n```\nafter", "x = a * b * c after"),
        ('[the docs](https://example.test/a "Docs") ![shot](a.png)', "the docs shot"),
        ("| a | b |\n|---|---|\n| 1 | 2 |", "a | b 1 | 2"),
    ],
)
def test_an_excerpt_has_no_markdown_marks(markdown, plain):
    assert plain_excerpt(markdown) == plain


def test_an_excerpt_is_cut_between_words():
    assert plain_excerpt("one two three four", 12) == "one two…"
    assert plain_excerpt("x" * 500) == "x" * 199 + "…"
    long = plain_excerpt("word " * 5000)
    assert long.endswith("word…")
    assert len(long) <= 200
