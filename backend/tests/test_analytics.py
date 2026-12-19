"""Slices 6.8 and 6.9: personal, mentor and organisation figures."""

from datetime import timedelta

from sqlalchemy import select, update

from app.models import Team, Ticket, TicketEvent, User, utcnow
from tests.conftest import ask, escalate

TICKETS = "/api/v1/tickets"
ME = "/api/v1/analytics/me"
ORG = "/api/v1/analytics/organisation"


def _claim_and_resolve(mentor, ticket_id: str) -> None:
    assert mentor.post(f"{TICKETS}/{ticket_id}/claim").status_code == 200
    reply = mentor.post(f"{TICKETS}/{ticket_id}/messages", json={"body": "Try a restart."})
    assert reply.status_code == 201, reply.text
    done = mentor.post(f"{TICKETS}/{ticket_id}/resolve", json={"summary": "Restarted."})
    assert done.status_code == 200, done.text


def _times(
    db, ticket_id: str, *, submitted_hours_ago: float, response_after: float, resolved_after: float
):
    sent = utcnow() - timedelta(hours=submitted_hours_ago)
    db.execute(
        update(TicketEvent)
        .where(TicketEvent.ticket_id == ticket_id, TicketEvent.event_type == "status_changed")
        .values(created_at=sent)
    )
    db.execute(
        update(Ticket)
        .where(Ticket.id == ticket_id)
        .values(
            first_response_at=sent + timedelta(hours=response_after),
            resolved_at=sent + timedelta(hours=resolved_after),
        )
    )
    db.commit()


# --- Personal (6.8) ----------------------------------------------------------------------------


def test_a_junior_sees_only_their_own_figures(sign_in, db):
    junior, other, mentor = sign_in("junior1"), sign_in("junior2"), sign_in("mentor1")
    first = escalate(junior, title="One")
    escalate(junior, title="Two")
    escalate(other, title="Someone else's")
    _claim_and_resolve(mentor, first["id"])
    asked = ask(junior, "How do I undo the last commit?")
    junior.post(f"/api/v1/messages/{asked['reply']['id']}/feedback", json={"rating": "helpful"})

    mine = junior.get(ME).json()
    assert mine["mentor"] is None
    tickets = mine["employee"]["tickets"]
    assert tickets["resolved"] == 1
    assert tickets["open"] == 1
    assert sum(tickets["by_status"].values()) == 2
    feedback = mine["employee"]["feedback"]
    assert feedback["helpful"] == 1
    assert feedback["not_helpful"] == 0
    assert feedback["recent"][0]["rating"] == "helpful"
    assert mine["employee"]["learning"]["enrolled"] == 0

    theirs = other.get(ME).json()["employee"]
    assert theirs["tickets"]["open"] == 1
    assert theirs["feedback"]["helpful"] == 0


def test_a_mentor_sees_their_tickets_times_and_categories(sign_in, db):
    junior, mentor = sign_in("junior1"), sign_in("mentor1")
    first = escalate(junior, title="One")
    second = escalate(junior, title="Two")
    _claim_and_resolve(mentor, first["id"])
    _claim_and_resolve(mentor, second["id"])
    _times(db, first["id"], submitted_hours_ago=50, response_after=2, resolved_after=10)
    _times(db, second["id"], submitted_hours_ago=40, response_after=4, resolved_after=20)
    escalate(junior, title="Waiting")  # not theirs

    figures = mentor.get(ME).json()["mentor"]
    assert figures["tickets"]["resolved"] == 2
    assert figures["tickets"]["open"] == 0
    assert figures["average_first_response_hours"] == 3.0
    assert figures["average_resolution_hours"] == 15.0
    assert figures["mentoring"]["active_mentees"] >= 0
    # The other mentor has none of these.
    assert sign_in("mentor2").get(ME).json()["mentor"]["tickets"]["resolved"] == 0


# --- Organisation (6.9) ------------------------------------------------------------------------


def test_an_admin_sees_all_eight_measures(sign_in):
    admin = sign_in("admin")
    figures = admin.get(ORG, params={"period": "90d"}).json()
    assert [m["key"] for m in figures["measures"]] == [
        "resolved_without_escalation",
        "rated_helpful",
        "escalations_answered",
        "time_to_first_response",
        "reopen_rate",
        "verified_articles",
        "learning_results",
        "confidence_change",
    ]
    assert figures["team"] is None
    assert figures["min_group"] == 5
    assert figures["ingestion"] is not None
    assert {"weekly", "unresolved", "articles", "ai_quality"} <= set(figures)


def test_small_groups_are_hidden_and_larger_ones_counted(sign_in, db):
    admin, junior = sign_in("admin"), sign_in("junior1")
    for n in range(4):
        escalate(junior, title=f"Ticket {n}")
    measures = {m["key"]: m for m in admin.get(ORG).json()["measures"]}
    assert measures["escalations_answered"]["hidden"] is True
    assert measures["escalations_answered"]["value"] is None
    escalate(junior, title="Ticket 5")
    measures = {m["key"]: m for m in admin.get(ORG).json()["measures"]}
    assert measures["escalations_answered"]["hidden"] is False
    assert measures["escalations_answered"]["value"] == 0.0
    assert measures["escalations_answered"]["denominator"] == 5


def test_resolved_without_escalation_follows_its_definition(sign_in, db):
    admin = sign_in("admin")
    junior = sign_in("junior1")
    replies = [ask(junior, f"Question {n} about git commits?") for n in range(6)]
    escalate(junior, replies[0]["reply"]["id"])
    junior.post(
        f"/api/v1/messages/{replies[1]['reply']['id']}/feedback", json={"rating": "not_helpful"}
    )
    measure = next(
        m for m in admin.get(ORG).json()["measures"] if m["key"] == "resolved_without_escalation"
    )
    assert measure["denominator"] == 6
    assert measure["numerator"] == 4
    assert measure["value"] == round(4 * 100 / 6, 1)


def test_a_team_lead_sees_only_their_team(sign_in, db):
    payments = db.scalar(select(Team).where(Team.name == "Payments"))
    mobile = db.scalar(select(Team).where(Team.name == "Mobile apps"))
    db.execute(update(User).where(User.email.startswith("reviewer@")).values(team_id=payments.id))
    db.commit()
    for n in range(5):
        escalate(sign_in("junior2"), title=f"Mobile {n}")  # Lena, Mobile apps
    reviewer = sign_in("reviewer")
    figures = reviewer.get(ORG, params={"team_id": str(mobile.id)}).json()
    assert figures["team"]["name"] == "Payments"
    assert figures["ingestion"] is None
    answered = next(m for m in figures["measures"] if m["key"] == "escalations_answered")
    assert answered["hidden"] is True  # no Payments tickets: Mobile's are not counted
    everyone = sign_in("admin").get(ORG).json()
    answered = next(m for m in everyone["measures"] if m["key"] == "escalations_answered")
    assert answered["denominator"] == 5


def test_no_ranking_or_names_of_people(sign_in):
    junior = sign_in("junior1")
    for n in range(5):
        escalate(junior, title=f"Ticket {n}")
    text = sign_in("admin").get(ORG).text
    for name in ("Arun Kumar", "Meera Iyer", "Tomas Silva"):
        assert name not in text


def test_who_may_see_organisation_figures(sign_in):
    for name in ("junior1", "mentor1", "reviewer"):  # the demo reviewer has no team
        assert sign_in(name).get(ORG).status_code == 403
    assert sign_in("admin").get(ORG, params={"period": "7d"}).status_code == 422
