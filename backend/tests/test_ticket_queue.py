"""Slice 3.5: filters, sorting, search and counts for ticket lists, and first response time.

Every list and count works only inside what the user may see.
"""

from datetime import timedelta

from sqlalchemy import select, update

from app.models import Category, Ticket, utcnow
from tests.conftest import escalate

URL = "/api/v1/tickets"


def _category(db, name):
    return str(db.scalar(select(Category.id).where(Category.name == name)))


def _age(db, ticket, days):
    """Make a ticket look older, as if it had been created `days` ago."""
    db.execute(
        update(Ticket)
        .where(Ticket.id == ticket["id"])
        .values(created_at=utcnow() - timedelta(days=days))
    )
    db.commit()


def _numbers(response):
    assert response.status_code == 200, response.text
    return [item["ticket_number"] for item in response.json()["items"]]


def test_a_mentor_finds_the_oldest_urgent_ticket(sign_in, db):
    junior, mentor = sign_in("junior1"), sign_in("mentor2")
    urgent = {"priority": "urgent", "urgent_reason": "Payments are blocked."}
    new_urgent = escalate(junior, title="New urgent", **urgent)
    old_urgent = escalate(junior, title="Old urgent", **urgent)
    old_normal = escalate(junior, title="Old normal")
    _age(db, old_urgent, 5)
    _age(db, old_normal, 9)

    found = mentor.get(URL, params={"view": "unassigned", "priority": "urgent", "sort": "oldest"})
    assert _numbers(found) == [old_urgent["ticket_number"], new_urgent["ticket_number"]]
    # The default order of the queue: most important first, then the oldest.
    queue = _numbers(mentor.get(URL, params={"view": "unassigned"}))
    assert queue == [
        old_urgent["ticket_number"],
        new_urgent["ticket_number"],
        old_normal["ticket_number"],
    ]
    older = mentor.get(URL, params={"view": "unassigned", "min_age_days": 3, "sort": "newest"})
    assert _numbers(older) == [old_urgent["ticket_number"], old_normal["ticket_number"]]


def test_filters_by_status_category_and_search(sign_in, db):
    junior = sign_in("junior1")
    database = escalate(junior, title="Slow query", category_id=_category(db, "Databases and SQL"))
    queued = escalate(junior, title="Build is red", description="Error E1234 in CI")
    draft = escalate(junior, title="Not sent yet", submit=False)

    def mine(**params):
        return _numbers(junior.get(URL, params={"view": "mine", **params}))

    assert mine(status="draft") == [draft["ticket_number"]]
    assert set(mine(status=["open", "assigned"])) == {
        database["ticket_number"],
        queued["ticket_number"],
    }
    assert mine(category_id=_category(db, "Databases and SQL")) == [database["ticket_number"]]
    assert mine(search="e1234") == [queued["ticket_number"]]
    assert mine(search="slow QUERY") == [database["ticket_number"]]
    assert mine(search=database["ticket_number"]) == [database["ticket_number"]]
    # Wildcards are searched as text, not as patterns.
    assert mine(search="%") == []
    assert mine(search="_") == []


def test_bad_filters_are_refused(sign_in):
    junior = sign_in("junior1")
    for params in ({"status": "lost"}, {"priority": "huge"}, {"min_age_days": 0}, {"sort": "x"}):
        assert junior.get(URL, params=params).status_code == 422, params


def test_filters_never_reach_beyond_what_you_may_see(sign_in, db):
    junior1, junior2 = sign_in("junior1"), sign_in("junior2")
    hidden = escalate(junior2, title="Secret plan", submit=False)
    routed = escalate(junior2, title="Secret query", category_id=_category(db, "Databases and SQL"))
    assert _numbers(junior1.get(URL, params={"view": "mine", "search": "Secret"})) == []
    # Tomas sees neither the draft nor the ticket routed to Meera.
    tomas = sign_in("mentor2")
    for view in ("unassigned", "assigned"):
        found = _numbers(tomas.get(URL, params={"view": view, "search": "Secret"}))
        assert hidden["ticket_number"] not in found
        assert routed["ticket_number"] not in found
    assert junior1.get(URL, params={"view": "unassigned"}).status_code == 403


def test_counts_include_only_visible_tickets(sign_in, db):
    junior1, junior2 = sign_in("junior1"), sign_in("junior2")
    escalate(junior1, title="Queued", priority="high")
    escalate(junior1, title="Draft", submit=False)
    escalate(junior2, title="Database", category_id=_category(db, "Databases and SQL"))
    escalate(junior2, title="Other draft", submit=False)

    mine = junior1.get(f"{URL}/summary", params={"view": "mine"}).json()
    assert mine == {
        "total": 2,
        "by_status": {"open": 1, "draft": 1},
        "by_priority": {"high": 1, "normal": 1},
        "workload": None,
    }
    tomas = sign_in("mentor2")
    queue = tomas.get(f"{URL}/summary", params={"view": "unassigned"}).json()
    assert queue["total"] == 1 and queue["by_status"] == {"open": 1}
    assigned = tomas.get(f"{URL}/summary", params={"view": "assigned"}).json()
    assert assigned["total"] == 0
    assert assigned["workload"] == {
        "active": 0,
        "resolved_last_30_days": 0,
        "average_first_response_minutes": None,
    }
    meera = sign_in("mentor1").get(f"{URL}/summary", params={"view": "assigned"}).json()
    assert meera["by_status"] == {"assigned": 1}
    assert meera["workload"]["active"] == 1
    assert junior1.get(f"{URL}/summary", params={"view": "assigned"}).status_code == 403


def test_first_response_time_is_recorded_once(sign_in, db):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)
    _age(db, ticket, 0)
    db.execute(
        update(Ticket)
        .where(Ticket.id == ticket["id"])
        .values(created_at=utcnow() - timedelta(minutes=90))
    )
    db.commit()
    mentor.post(f"{URL}/{ticket['id']}/claim")
    junior.post(f"{URL}/{ticket['id']}/messages", json={"body": "Any news?"})
    assert junior.get(f"{URL}/{ticket['id']}").json()["first_response_at"] is None

    mentor.post(f"{URL}/{ticket['id']}/messages", json={"body": "Looking at it."})
    first = junior.get(f"{URL}/{ticket['id']}").json()["first_response_at"]
    assert first
    mentor.post(f"{URL}/{ticket['id']}/messages", json={"body": "Found it."})
    assert junior.get(f"{URL}/{ticket['id']}").json()["first_response_at"] == first

    workload = mentor.get(f"{URL}/summary", params={"view": "assigned"}).json()["workload"]
    assert workload["active"] == 1
    assert 89 <= workload["average_first_response_minutes"] <= 91


def test_a_resolution_without_replies_is_the_first_response(sign_in):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    ticket = escalate(junior)
    mentor.post(f"{URL}/{ticket['id']}/claim")
    resolved = mentor.post(f"{URL}/{ticket['id']}/resolve", json={"summary": "Restart it."})
    assert resolved.json()["first_response_at"] == resolved.json()["resolved_at"]
    workload = mentor.get(f"{URL}/summary", params={"view": "assigned"}).json()["workload"]
    assert workload["resolved_last_30_days"] == 1
