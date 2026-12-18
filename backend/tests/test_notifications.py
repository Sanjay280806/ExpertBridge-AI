"""Slice 3.8: who is told about what, in which words, and reading your own notifications."""

import uuid

import pytest
from sqlalchemy import func, select, update

from app.models import MentorProfile, Notification, NotificationPreference, Role, User, UserRole
from app.models.notification import NOTIFICATION_TYPES
from app.services import notifications
from tests.conftest import ask, escalate

URL = "/api/v1/tickets"
INBOX = "/api/v1/notifications"
PREFERENCES = "/api/v1/notification-preferences"
TITLE = "Payment import stops"
ABOUT = f"“{TITLE}”"
SECRET = "SECRET-TEXT-THAT-STAYS-ON-THE-TICKET"
URGENT = {"priority": "urgent", "urgent_reason": f"Customers wait. {SECRET}"}


def _inbox(client, **params) -> dict:
    response = client.get(INBOX, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _types(client) -> list[str]:
    """All of them, read or not, newest first."""
    return [item["type"] for item in _inbox(client, limit=100)["items"]]


def _new(client) -> list[tuple[str, str, str]]:
    """The unread ones, newest first."""
    items = _inbox(client, unread_only=True, limit=100)["items"]
    return [(item["type"], item["title"], item["body"]) for item in items]


def _clear(*clients) -> None:
    for client in clients:
        assert client.post(f"{INBOX}/read-all").status_code == 200


def _post(client, ticket: str, action: str, **body) -> dict:
    response = client.post(f"{URL}/{ticket}/{action}", json=body)
    assert response.status_code in (200, 201), response.text
    return response.json()


def _id_of(db, name: str) -> uuid.UUID:
    return db.scalar(select(User.id).where(User.name == name))


def _count(db) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(Notification))


def _with_meera(junior, db, **fields) -> dict:
    """A ticket that goes straight to Meera Iyer (mentor1), who has not accepted it yet."""
    mentor = str(_id_of(db, "Meera Iyer"))
    return escalate(junior, title=TITLE, preferred_mentor_id=mentor, **fields)


@pytest.fixture
def people(sign_in):
    """The junior who asks, the mentor who works, and another mentor."""
    return sign_in("junior1"), sign_in("mentor1"), sign_in("mentor2")


# --- Each change and who hears of it -----------------------------------------------------------


def test_each_step_of_a_ticket_tells_the_other_side_once(people, db):
    """The Done-when line of slice 3.8, and the words of each notification."""
    junior, meera, tomas = people
    made = _with_meera(junior, db)
    ticket, number = made["id"], made["ticket_number"]

    assert _new(meera) == [
        (
            "ticket_assigned",
            f"Ticket {number} was assigned to you",
            f"Arun Kumar sent {ABOUT}. Accept or decline it.",
        )
    ]
    item = _inbox(meera)["items"][0]
    assert (item["target_type"], item["target_id"], item["read_at"]) == ("ticket", ticket, None)
    # The junior sent it, so they are not told.
    assert _new(junior) == []

    _clear(meera)
    _post(meera, ticket, "accept")
    assert _new(junior) == [
        (
            "ticket_status_changed",
            f"Ticket {number} is in progress",
            f"Meera Iyer accepted {ABOUT}.",
        )
    ]

    _clear(junior)
    _post(meera, ticket, "messages", body=SECRET)
    assert _new(junior) == [
        ("ticket_reply", f"New reply on ticket {number}", f"Meera Iyer replied on {ABOUT}.")
    ]

    # The question and the new status together are one notification, with the most specific type.
    _clear(junior)
    _post(meera, ticket, "request-information", question=SECRET)
    assert _new(junior) == [
        (
            "ticket_information_requested",
            f"Ticket {number} needs more information",
            f"Meera Iyer asked you a question about {ABOUT}.",
        )
    ]
    assert _new(meera) == []

    # The answer also sends the ticket back to in progress: still one notification.
    _clear(junior)
    _post(junior, ticket, "messages", body=SECRET)
    assert _new(meera) == [
        ("ticket_reply", f"New reply on ticket {number}", f"Arun Kumar replied on {ABOUT}.")
    ]
    assert _new(junior) == []

    _clear(meera)
    _post(meera, ticket, "resolve", summary=SECRET)
    assert _new(junior) == [
        ("ticket_resolved", f"Ticket {number} was resolved", f"Meera Iyer resolved {ABOUT}.")
    ]
    assert _new(meera) == []

    _clear(junior)
    _post(junior, ticket, "reopen", reason=SECRET)
    assert _new(meera) == [
        ("ticket_reopened", f"Ticket {number} was reopened", f"Arun Kumar reopened {ABOUT}.")
    ]
    assert _new(junior) == []

    _post(meera, ticket, "resolve", summary=SECRET)
    _clear(junior, meera)
    _post(junior, ticket, "close")
    assert _new(meera) == [
        ("ticket_status_changed", f"Ticket {number} was closed", f"Arun Kumar closed {ABOUT}.")
    ]
    assert _new(junior) == []
    _clear(meera)
    _post(meera, ticket, "reopen", reason=SECRET)
    assert _new(junior) == [
        ("ticket_reopened", f"Ticket {number} was reopened", f"Meera Iyer reopened {ABOUT}.")
    ]
    assert _new(meera) == []
    # Tomas was never part of this.
    assert _types(tomas) == []


def test_claiming_resuming_and_closing_tell_the_junior(people):
    junior, meera, tomas = people
    ticket = escalate(junior, title=TITLE)["id"]
    # Not urgent, so a ticket in the queue alerts nobody.
    assert _types(meera) == _types(tomas) == []

    _post(meera, ticket, "claim")
    # Claiming assigns and accepts in one request, and is still one notification.
    assert [(kind, body) for kind, _, body in _new(junior)] == [
        ("ticket_status_changed", f"Meera Iyer claimed {ABOUT}.")
    ]
    _post(meera, ticket, "request-information", question="Which import?")
    _clear(junior)
    _post(meera, ticket, "resume")
    assert [kind for kind, *_ in _new(junior)] == ["ticket_status_changed"]
    _post(meera, ticket, "resolve", summary="Done.")
    _clear(junior)
    _post(meera, ticket, "close")
    assert [(kind, body) for kind, _, body in _new(junior)] == [
        ("ticket_status_changed", f"Meera Iyer closed {ABOUT}.")
    ]
    assert _types(meera) == []


def test_declining_and_assigning_to_another_mentor(people, db):
    junior, meera, tomas = people
    ticket = _with_meera(junior, db)["id"]
    _post(meera, ticket, "decline", reason=SECRET)
    assert [(kind, body) for kind, _, body in _new(junior)] == [
        ("ticket_status_changed", f"Meera Iyer declined {ABOUT}.")
    ]
    assert _types(tomas) == []

    _clear(junior)
    silva = str(_id_of(db, "Tomas Silva"))
    _post(meera, ticket, "assign", mentor_id=silva, reason=SECRET)
    assert [(kind, body) for kind, _, body in _new(tomas)] == [
        ("ticket_assigned", f"Meera Iyer gave you {ABOUT}. Accept or decline it.")
    ]
    assert [(kind, body) for kind, _, body in _new(junior)] == [
        ("ticket_status_changed", f"Meera Iyer assigned {ABOUT} to Tomas Silva.")
    ]
    assert _types(meera) == ["ticket_assigned"]  # only the one from the start

    # Passing on your own ticket works the same way.
    _post(tomas, ticket, "accept")
    _clear(junior, meera, tomas)
    _post(tomas, ticket, "assign", mentor_id=str(_id_of(db, "Meera Iyer")))
    assert [kind for kind, *_ in _new(meera)] == ["ticket_assigned"]
    assert [kind for kind, *_ in _new(junior)] == ["ticket_status_changed"]
    assert _new(tomas) == []


def test_cancelling_tells_the_mentor_and_rejecting_tells_the_junior(people, db):
    junior, meera, tomas = people
    cancelled = _with_meera(junior, db)["id"]
    _clear(meera)
    _post(junior, cancelled, "cancel", reason=SECRET)
    assert [(kind, body) for kind, _, body in _new(meera)] == [
        ("ticket_status_changed", f"Arun Kumar cancelled {ABOUT}.")
    ]
    assert _types(junior) == []

    # In the queue there is no mentor to tell.
    queued = escalate(junior)["id"]
    _clear(meera)
    _post(junior, queued, "cancel")
    assert _new(meera) == _new(tomas) == []

    rejected = escalate(junior, title=TITLE)["id"]
    _post(tomas, rejected, "reject", reason=SECRET)
    assert [(kind, body) for kind, _, body in _new(junior)] == [
        ("ticket_status_changed", f"Tomas Silva rejected {ABOUT}.")
    ]


def test_a_draft_tells_nobody_until_it_is_sent(people, db):
    junior, meera, tomas = people
    draft = _with_meera(junior, db, submit=False, **URGENT)["id"]
    form = {
        "title": TITLE,
        "description": "Still a draft",
        "preferred_mentor_id": str(_id_of(db, "Meera Iyer")),
        "submit": False,
    }
    assert junior.patch(f"{URL}/{draft}", json=form).status_code == 200
    file = {"file": ("log.md", b"# Log\n\nNothing to see.\n")}
    assert junior.post(f"{URL}/{draft}/attachments", files=file).status_code == 201
    unsent = escalate(junior, submit=False, **URGENT)["id"]
    _post(junior, unsent, "cancel")
    assert _count(db) == 0

    _post(junior, draft, "submit")
    assert _types(meera) == ["ticket_assigned"]
    assert _types(junior) == _types(tomas) == []


# --- Urgent tickets ----------------------------------------------------------------------------


def _make_mentor(db, name: str) -> None:
    role = db.scalar(select(Role.id).where(Role.name == "mentor"))
    db.add(UserRole(user_id=_id_of(db, name), role_id=role))
    db.commit()


def test_an_urgent_ticket_in_the_queue_alerts_every_mentor_who_can_take_it(people, sign_in, db):
    junior, meera, tomas = people
    _make_mentor(db, "Sam Carter")
    _make_mentor(db, "Arun Kumar")  # asks the question, so is never alerted about it
    made = escalate(junior, title=TITLE, **URGENT)
    assert made["status"] == "open"
    expected = [
        (
            "ticket_urgent",
            f"Urgent ticket {made['ticket_number']} waits in the queue",
            f"{ABOUT} needs a mentor. You can claim it.",
        )
    ]
    for client in (meera, tomas, sign_in("junior3")):
        assert _new(client) == expected
    for client in (junior, sign_in("junior2"), sign_in("reviewer"), sign_in("admin")):
        assert _types(client) == []

    # A reply on a ticket that already waits in the queue alerts nobody again.
    _clear(meera)
    _post(junior, made["id"], "messages", body="More details.")
    assert _new(meera) == []


@pytest.mark.parametrize(
    "unable", [{"availability_status": "away"}, {"accepting_requests": False}, None]
)
def test_mentors_who_cannot_take_requests_are_not_alerted(people, db, unable):
    """The same rule as routing. `None`: the account is switched off."""
    junior, meera, _ = people
    silva = _id_of(db, "Tomas Silva")
    if unable is None:
        db.execute(update(User).where(User.id == silva).values(is_active=False))
    else:
        db.execute(update(MentorProfile).where(MentorProfile.user_id == silva).values(**unable))
    db.commit()
    escalate(junior, **URGENT)
    assert _types(meera) == ["ticket_urgent"]
    assert _id_of(db, "Meera Iyer") in db.scalars(select(Notification.recipient_user_id)).all()
    assert silva not in db.scalars(select(Notification.recipient_user_id)).all()


def test_a_declined_urgent_ticket_alerts_the_other_mentors(people, db):
    junior, meera, tomas = people
    made = _with_meera(junior, db, **URGENT)
    # It went to one mentor, so only she is told, and the title says that it is urgent.
    assert [title for _, title, _ in _new(meera)] == [
        f"Urgent ticket {made['ticket_number']} was assigned to you"
    ]
    assert _types(tomas) == []
    _post(meera, made["id"], "decline", reason="On leave from tomorrow.")
    assert _types(tomas) == ["ticket_urgent"]
    assert _types(meera) == ["ticket_assigned"]  # she declined it herself
    assert _types(junior) == ["ticket_status_changed"]


def test_an_urgent_ticket_reopened_to_the_queue_alerts_mentors(people, db):
    junior, meera, tomas = people
    ticket = escalate(junior, **URGENT)["id"]
    _post(meera, ticket, "claim")
    _post(meera, ticket, "resolve", summary="Done.")
    iyer = _id_of(db, "Meera Iyer")
    db.execute(update(User).where(User.id == iyer).values(is_active=False))
    db.commit()
    _clear(tomas)
    assert _post(junior, ticket, "reopen", reason="Again.")["status"] == "open"
    assert [kind for kind, *_ in _new(tomas)] == ["ticket_urgent"]
    # The mentor whose account is off has only the one from before.
    types = select(Notification.type).where(Notification.recipient_user_id == iyer)
    assert db.scalars(types).all() == ["ticket_urgent"]


def test_a_ticket_reopened_after_its_mentor_lost_the_role_waits_in_the_queue(people, db):
    """She could not open it any more, so without this nobody would see it or hear of it."""
    junior, meera, tomas = people
    ticket = escalate(junior, **URGENT)["id"]
    _post(meera, ticket, "claim")
    _post(meera, ticket, "resolve", summary="Done.")
    iyer = _id_of(db, "Meera Iyer")
    db.execute(UserRole.__table__.delete().where(UserRole.user_id == iyer))
    db.commit()
    _clear(tomas)
    reopened = _post(junior, ticket, "reopen", reason="Again.")
    assert (reopened["status"], reopened["assigned_to"]) == ("open", None)
    assert [kind for kind, *_ in _new(tomas)] == ["ticket_urgent"]
    assert _post(tomas, ticket, "claim")["status"] == "in_progress"


# --- Who is never told -------------------------------------------------------------------------


def test_an_internal_note_creates_no_notification(people, db):
    junior, meera, tomas = people
    ticket = escalate(junior, title=TITLE, **URGENT)["id"]
    before = _count(db)
    _post(tomas, ticket, "internal-notes", body=SECRET)  # in the queue
    assert _count(db) == before
    _post(meera, ticket, "claim")
    before = _count(db)
    seen = junior.get(INBOX).text
    _post(meera, ticket, "internal-notes", body=SECRET)
    assert _count(db) == before
    assert junior.get(INBOX).text == seen


def test_people_who_cannot_open_the_ticket_are_not_told(people, db):
    junior, meera, _ = people
    ticket = _with_meera(junior, db)["id"]
    _post(meera, ticket, "accept")
    # No longer a mentor: she cannot open the ticket, so she does not hear of the reply.
    iyer = _id_of(db, "Meera Iyer")
    db.execute(UserRole.__table__.delete().where(UserRole.user_id == iyer))
    db.commit()
    _post(junior, ticket, "messages", body="Are you there?")
    assert _types(meera) == ["ticket_assigned"]

    # The employee's account is switched off.
    _make_mentor(db, "Meera Iyer")
    db.execute(update(User).where(User.name == "Arun Kumar").values(is_active=False))
    db.commit()
    before = _count(db)
    _post(meera, ticket, "resolve", summary="Done.")
    assert _count(db) == before


def test_one_notification_each_however_often_a_person_is_named(users, db):
    arun, meera = users["junior1"].id, users["mentor1"].id
    notifications.create(
        db,
        actor_id=meera,
        recipients=[arun, arun, meera],
        type_="ticket_reply",
        title="New reply",
        body="Meera Iyer replied.",
        target_type="ticket",
        target_id=uuid.uuid4(),
    )
    db.commit()
    assert db.scalars(select(Notification.recipient_user_id)).all() == [arun]


def test_no_text_from_the_ticket_is_in_any_notification(people, db):
    """No reply, note, reason, resolution, description or urgent reason."""
    junior, meera, tomas = people
    ticket = _with_meera(junior, db, description=SECRET, attempted_steps=SECRET, **URGENT)["id"]
    _post(meera, ticket, "decline", reason=SECRET)
    _post(tomas, ticket, "internal-notes", body=SECRET)
    _post(tomas, ticket, "claim")
    _post(tomas, ticket, "messages", body=SECRET)
    _post(tomas, ticket, "request-information", question=SECRET)
    _post(junior, ticket, "messages", body=SECRET)
    _post(tomas, ticket, "resolve", summary=SECRET)
    _post(junior, ticket, "reopen", reason=SECRET)
    _post(junior, ticket, "cancel", reason=SECRET)
    rows = db.scalars(select(Notification)).all()
    # Those about articles and reviews are tested where they are sent.
    others = {"article_submitted", "article_reviewed", "article_assigned", "article_flagged"}
    others.add("answer_reviewed")
    assert {row.type for row in rows} == set(NOTIFICATION_TYPES) - others
    assert not [row for row in rows if SECRET in row.title + row.body]


# --- Reading your own --------------------------------------------------------------------------


def test_review_stored_notification_and_read_state(add_document, people):
    """Spec section 16: the review is stored, the junior is notified and reads it."""
    add_document()
    junior, meera, _ = people
    asked = ask(junior, "How do I undo the last commit and keep the changes?")
    answer = asked["reply"]["id"]
    ticket = escalate(junior, answer, title=TITLE)["id"]
    _post(meera, ticket, "claim")
    _clear(junior)

    review = {
        "ticket_id": ticket,
        "verdict": "partially_correct",
        "corrected_answer": "Use git revert on a shared branch.",
        "explanation": "The shared branch was missing.",
    }
    response = meera.post(f"/api/v1/messages/{answer}/review", json=review)
    assert response.status_code == 201, response.text
    # The review shows on the ticket. The junior is told about the resolution that follows.
    assert _new(junior) == []
    _post(meera, ticket, "resolve", summary="Revert it on a shared branch.")

    page = _inbox(junior, unread_only=True)
    assert (page["total"], page["unread"]) == (1, 1)
    item = page["items"][0]
    assert item["type"] == "ticket_resolved"
    opened = junior.get(f"{URL}/{item['target_id']}").json()
    assert opened["status"] == "resolved"
    assert opened["answer_reviews"][0]["label"] == "human_corrected"

    read = junior.post(f"{INBOX}/{item['id']}/read")
    assert read.status_code == 200, read.text
    assert read.json()["read_at"] is not None
    assert junior.get(f"{INBOX}/unread-count").json() == {"unread": 0}
    # Reading again keeps the first time.
    assert junior.post(f"{INBOX}/{item['id']}/read").json() == read.json()
    assert _inbox(junior, unread_only=True) == {"items": [], "total": 0, "unread": 0}
    assert _inbox(junior)["total"] == 2  # the claim and the resolution, both read


def test_the_list_is_newest_first_in_pages_with_the_unread_count(people):
    junior, meera, _ = people
    ticket = escalate(junior, title=TITLE)["id"]
    _post(meera, ticket, "claim")
    _post(meera, ticket, "messages", body="One.")
    _post(meera, ticket, "resolve", summary="Done.")
    everything = _inbox(junior)
    assert [item["type"] for item in everything["items"]] == [
        "ticket_resolved",
        "ticket_reply",
        "ticket_status_changed",
    ]
    assert (everything["total"], everything["unread"]) == (3, 3)
    second = _inbox(junior, limit=1, offset=1)
    assert second["items"] == everything["items"][1:2]
    assert (second["total"], second["unread"]) == (3, 3)

    assert junior.post(f"{INBOX}/{second['items'][0]['id']}/read").status_code == 200
    page = _inbox(junior, limit=1)
    assert (page["total"], page["unread"]) == (3, 2)
    assert _inbox(junior, unread_only=True)["total"] == 2
    assert junior.get(f"{INBOX}/unread-count").json() == {"unread": 2}

    assert junior.post(f"{INBOX}/read-all").json() == {"updated": 2}
    assert junior.post(f"{INBOX}/read-all").json() == {"updated": 0}
    assert junior.get(f"{INBOX}/unread-count").json() == {"unread": 0}
    assert all(item["read_at"] for item in _inbox(junior)["items"])


def test_other_peoples_notifications_do_not_exist_for_you(people, sign_in, db):
    junior, meera, _ = people
    ticket = _with_meera(junior, db)["id"]
    _post(meera, ticket, "accept")
    item = _inbox(junior)["items"][0]
    for name in ("junior2", "mentor1", "reviewer", "admin"):
        other = sign_in(name)
        assert other.post(f"{INBOX}/{item['id']}/read").status_code == 404
        assert item["id"] not in other.get(INBOX).text
        _clear(other)
    assert junior.post(f"{INBOX}/{uuid.uuid4()}/read").status_code == 404
    assert junior.get(f"{INBOX}/unread-count").json() == {"unread": 1}


# --- Preferences -------------------------------------------------------------------------------


def test_every_type_is_on_by_default_and_has_a_label(sign_in):
    found = sign_in("junior1").get(PREFERENCES).json()
    assert [item["key"] for item in found] == list(NOTIFICATION_TYPES)
    assert all(item["enabled"] and item["label"] and item["description"] for item in found)


def test_a_switched_off_type_is_not_created(people, sign_in, db):
    junior, meera, _ = people
    changed = junior.patch(PREFERENCES, json={"preferences": {"ticket_reply": False}})
    assert changed.status_code == 200, changed.text
    states = {item["key"]: item["enabled"] for item in changed.json()}
    assert states == {key: key != "ticket_reply" for key in NOTIFICATION_TYPES}
    assert junior.get(PREFERENCES).json() == changed.json()
    # Only for the person who chose it.
    assert all(item["enabled"] for item in sign_in("junior2").get(PREFERENCES).json())

    ticket = escalate(junior, title=TITLE)["id"]
    _post(meera, ticket, "claim")
    _post(meera, ticket, "messages", body="One.")
    assert _types(junior) == ["ticket_status_changed"]

    # On again: for replies from now on.
    junior.patch(PREFERENCES, json={"preferences": {"ticket_reply": True}})
    _post(meera, ticket, "messages", body="Two.")
    assert _types(junior) == ["ticket_reply", "ticket_status_changed"]
    assert db.scalar(select(func.count()).select_from(NotificationPreference)) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"preferences": {"ticket_reply": False, "everything": False}},
        {"preferences": {"ticket_reply": "maybe"}},
        {"preferences": None},
        {},
    ],
)
def test_unknown_preferences_are_refused_and_nothing_changes(sign_in, body):
    junior = sign_in("junior1")
    assert junior.patch(PREFERENCES, json=body).status_code == 422
    assert all(item["enabled"] for item in junior.get(PREFERENCES).json())
