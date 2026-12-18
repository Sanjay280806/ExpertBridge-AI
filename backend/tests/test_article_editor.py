"""Slice 4.2: who an article is for, who looks after it, its tags and its related documents."""

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from sqlalchemy import event, func, select, text, update

from app.core.db import get_engine, session_scope
from app.models import (
    AuditLog,
    Category,
    Department,
    KnowledgeAccessGrant,
    KnowledgeArticle,
    Tag,
    Team,
    Ticket,
    User,
)
from app.services import article_form, articles, knowledge, registry, tags
from app.services.rag.retrieval import Viewer, retrieve
from tests.conftest import ask, escalate
from tests.test_articles import (
    BY_CODE,
    CODE,
    FORM,
    QUESTION,
    TICKETS,
    URL,
    _create,
    _decide,
    _edit,
    _error,
    _give_role,
    _row,
    _send,
    _ticket,
)
from tests.test_follow_ups import Recording

SOURCES = "/api/v1/knowledge/sources"
EVERYBODY = ("mentor1", "mentor2", "junior1", "junior2", "junior3", "reviewer", "admin")


# --- Helpers -----------------------------------------------------------------------------------


def _team(db, name: str) -> str:
    return str(db.scalar(select(Team.id).where(Team.name == name)))


def _payments(db) -> dict:
    """junior1 and mentor1 are in Payments, junior2 and mentor2 in Mobile apps, the rest in none."""
    return {"scope": "team", "team_ids": [_team(db, "Payments")], "roles": []}


def _new(client, **fields):
    """An article without a ticket."""
    return client.post(URL, json=FORM | {"source_ticket_id": None} | fields)


def _draft(client, **fields) -> dict:
    response = _new(client, **fields)
    assert response.status_code == 201, response.text
    return response.json()


def _submit(client, article: dict) -> dict:
    response = _send(client, article)
    assert response.status_code == 200, response.text
    return response.json()


def _approved(sign_in, by: str = "mentor1", **fields) -> dict:
    author = sign_in(by)
    response = _decide(sign_in("reviewer"), _submit(author, _draft(author, **fields)))
    assert response.status_code == 200, response.text
    return response.json()


def _open(client, article: dict):
    return client.get(f"{URL}/{article['id']}")


def _readers(sign_in, article: dict) -> set[str]:
    found = {name: _open(sign_in(name), article).status_code for name in EVERYBODY}
    assert set(found.values()) <= {200, 404}
    return {name for name, status in found.items() if status == 200}


def _gets_answers(sign_in, names=EVERYBODY) -> set[str]:
    """The people whose AI answers use the article. One question finds it by its meaning, the other
    one by an exact term, and both must give the same result."""
    found = set()
    for name in names:
        client, model = sign_in(name), Recording()
        with registry.override(llm=model):
            replies = [ask(client, question)["reply"] for question in (QUESTION, BY_CODE)]
        cited = [reply["sources"] != [] for reply in replies]
        assert ["<document id=" in prompt for prompt in model.prompts] == cited, name
        assert cited[0] == cited[1], name
        if cited[0]:
            found.add(name)
    return found


def _wait_until_blocked(db) -> None:
    """Until some other transaction waits for a lock."""
    for _ in range(500):
        if db.scalar(text("SELECT count(*) FROM pg_locks WHERE NOT granted")):
            return
        time.sleep(0.01)
    pytest.fail("somebody should be waiting")


def _stop_after(monkeypatch, module, name: str) -> tuple[Event, Event]:
    """Makes a function wait once its work is done, so that something else can happen meanwhile."""
    has_stopped, may_go_on, function = Event(), Event(), getattr(module, name)

    def slow(*args, **kwargs) -> None:
        function(*args, **kwargs)
        has_stopped.set()
        assert may_go_on.wait(10)

    monkeypatch.setattr(module, name, slow)
    return has_stopped, may_go_on


# --- The Done-when line ------------------------------------------------------------------------


def test_a_team_article_is_only_for_its_team(sign_in, db):
    """Done when: a team-only article is never used in an AI answer for, or opened by, someone in
    another team."""
    article = _approved(sign_in, access=_payments(db))
    assert article["search_state"] == "ready"
    assert article["access"]["scope"] == "team"
    assert [team["name"] for team in article["access"]["teams"]] == ["Payments"]

    # Reviewers and administrators look after all articles in use. They can open it, but get no
    # answers from it.
    assert _gets_answers(sign_in) == {"junior1", "mentor1"}
    assert _readers(sign_in, article) == {"junior1", "mentor1", "reviewer", "admin"}

    # Nothing tells the others that it exists.
    other = sign_in("junior2")
    closed, missing = _open(other, article), other.get(f"{URL}/{uuid.uuid4()}")
    assert closed.status_code == missing.status_code == 404
    assert closed.json()["error"]["code"] == missing.json()["error"]["code"]
    assert closed.json()["error"]["message"] == missing.json()["error"]["message"]
    reply = str(ask(other, QUESTION)["reply"]).lower()
    for secret in (FORM["title"], CODE, "runner cache clear", "Payments", article["id"]):
        assert secret.lower() not in reply
    assert other.get(URL).json() == {"items": [], "total": 0}


def test_access_to_one_thing_opens_nothing_else(sign_in, add_document, db, users):
    """Every grant names one article or one document, and counts only for that one."""
    ours = _approved(sign_in, access=_payments(db))
    for_mobile = {"scope": "team", "team_ids": [_team(db, "Mobile apps")]}
    theirs = _approved(sign_in, by="mentor2", access=for_mobile, title="Article of Mobile apps")
    document = add_document(b"# Guide\n\nThe shared build cache of the runner.", "theirs.md")
    sign_in("admin").put(f"{SOURCES}/{document['id']}/access", json=for_mobile)

    def found(name: str) -> set[str]:
        viewer = Viewer(users[name].id, users[name].team_id, ("junior",))
        return {str(chunk.parent_id) for chunk in retrieve(db, QUESTION, viewer=viewer)}

    assert found("junior1") == {ours["id"]}
    assert found("junior2") == {theirs["id"], document["id"]}
    for name, expected in {"junior1": [200, 404], "junior2": [404, 200]}.items():
        client = sign_in(name)
        assert [_open(client, article).status_code for article in (ours, theirs)] == expected


def test_a_team_article_waits_for_a_reviewer_like_any_other(sign_in, db):
    meera = sign_in("mentor1")
    draft = _draft(meera, access=_payments(db))
    assert _readers(sign_in, draft) == {"mentor1"}
    _submit(meera, draft)
    assert _readers(sign_in, draft) == {"mentor1", "reviewer"}
    assert _gets_answers(sign_in, ["junior1", "mentor1", "reviewer"]) == set()


def test_moving_to_another_team_ends_access_at_once(sign_in, db, users):
    article = _approved(sign_in, access=_payments(db))
    arun = sign_in("junior1")
    assert ask(arun, QUESTION)["reply"]["sources"][0]["article_id"] == article["id"]
    db.execute(
        update(User)
        .where(User.id == users["junior1"].id)
        .values(team_id=uuid.UUID(_team(db, "Mobile apps")))
    )
    db.commit()
    assert _open(arun, article).status_code == 404
    assert ask(arun, QUESTION)["reply"]["sources"] == []


# --- Who it is for -----------------------------------------------------------------------------


def test_a_restricted_group_of_teams_and_roles(sign_in, db):
    """Anyone who matches one of them: a team, or a role."""
    group = {"scope": "restricted", "team_ids": [_team(db, "Mobile apps")], "roles": ["admin"]}
    article = _approved(sign_in, access=group)
    assert article["access"]["roles"] == ["admin"]
    allowed = {"junior2", "mentor2", "admin"}
    assert _gets_answers(sign_in) == allowed
    # Its author can always open it, and the reviewer had to read it.
    assert _readers(sign_in, article) == allowed | {"mentor1", "reviewer"}


def test_a_single_person_keeps_access_when_the_text_changes(sign_in, db, users):
    """The form shows teams and roles. A grant for one person stays as long as those do."""
    meera, access = sign_in("mentor1"), _payments(db) | {"scope": "restricted"}
    draft = _draft(meera, access=access)
    db.add(
        KnowledgeAccessGrant(
            knowledge_article_id=uuid.UUID(draft["id"]), user_id=users["junior3"].id
        )
    )
    db.commit()
    edited = _edit(meera, draft, access=access, title="Another title").json()
    assert edited["access"]["people"] == 1
    assert _decide(sign_in("reviewer"), _submit(meera, edited)).status_code == 200
    assert _gets_answers(sign_in, ["junior1", "junior2", "junior3"]) == {"junior1", "junior3"}


def test_the_scope_can_change_before_the_approval(sign_in, db):
    meera, reviewer = sign_in("mentor1"), sign_in("reviewer")
    pending = _submit(meera, _draft(meera))
    rejected = _decide(reviewer, pending, "rejected", "Only Payments may know this.").json()
    edited = _edit(meera, rejected, access=_payments(db)).json()
    assert edited["access"]["scope"] == "team"
    now = _submit(meera, edited)
    # The first version was for everybody. Nobody can approve it from a page that still shows that.
    assert _error(_decide(reviewer, pending)) == (409, "ARTICLE_CHANGED")
    assert _decide(reviewer, now).status_code == 200
    assert _gets_answers(sign_in, ["junior1", "junior2"]) == {"junior1"}


def test_another_choice_replaces_the_earlier_one(sign_in, db):
    meera = sign_in("mentor1")
    draft = _draft(meera, access=_payments(db))
    both = _payments(db) | {"team_ids": [_team(db, "Payments"), _team(db, "Mobile apps")]}
    edited = _edit(meera, draft, access=both).json()  # one team stays and one is new
    assert [team["name"] for team in edited["access"]["teams"]] == ["Mobile apps", "Payments"]
    edited = _edit(meera, edited).json()
    assert edited["access"] == {"scope": "organisation", "teams": [], "roles": [], "people": 0}
    assert db.scalar(select(func.count()).select_from(KnowledgeAccessGrant)) == 0


@pytest.mark.parametrize(
    "access",
    [
        {"scope": "team"},
        {"scope": "team", "roles": ["mentor"]},
        {"scope": "restricted"},
        {"scope": "organisation", "roles": ["mentor"]},
        {"scope": "restricted", "roles": ["owner"]},
        {"scope": "team", "team_ids": [str(uuid.uuid4())]},
    ],
)
def test_wrong_access_choices_are_refused(sign_in, db, access):
    meera = sign_in("mentor1")
    draft = _draft(meera, access=_payments(db))
    for refused in (_new(meera, access=access), _edit(meera, draft, access=access)):
        assert _error(refused) == (422, "ACCESS_INVALID")
        assert refused.json()["error"]["details"][0]["field"] == "access"
        assert "document" not in refused.json()["error"]["message"]
    assert _open(meera, draft).json()["access"] == draft["access"]


def test_no_field_can_be_left_out(sign_in, db):
    """A field that was forgotten must not open a team article to everybody or change its owner."""
    meera = sign_in("mentor1")
    draft = _draft(meera, access=_payments(db))
    created = FORM | {"source_ticket_id": None}
    for field in created:
        response = meera.post(URL, json={k: v for k, v in created.items() if k != field})
        assert response.status_code == 422
        assert [d["field"] for d in response.json()["error"]["details"]] == [field]
    edited = FORM | {"seen_updated_at": draft["updated_at"], "seen_source_ids": []}
    for field in edited:
        form = {k: v for k, v in edited.items() if k != field}
        response = meera.patch(f"{URL}/{draft['id']}", json=form)
        assert response.status_code == 422
        assert [d["field"] for d in response.json()["error"]["details"]] == [field]
    assert _open(meera, draft).json() == draft


def test_scope_and_category_both_filter_the_search(sign_in, db, users):
    """The AI part of the slice: a category narrows the search and never widens who may read."""
    sql, frontend = (
        db.scalar(select(Category.id).where(Category.name == name))
        for name in ("Databases and SQL", "Frontend development")
    )
    _approved(sign_in, access=_payments(db), category_id=str(sql))
    inside, outside = (
        Viewer(users[name].id, users[name].team_id, ("junior",)) for name in ("junior1", "junior2")
    )

    def found(viewer: Viewer, **more) -> bool:
        return retrieve(db, QUESTION, viewer=viewer, **more) != []

    assert found(inside)
    assert found(inside, categories=[sql])
    assert not found(inside, categories=[frontend])
    assert not found(outside)
    assert not found(outside, categories=[sql])


# --- Without a ticket --------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["mentor1", "reviewer", "admin"])
def test_an_article_without_a_ticket(sign_in, name):
    client = sign_in(name)
    first, second = _draft(client), _draft(client)
    assert first["id"] != second["id"], "only a ticket is limited to one article"
    assert first["source_ticket"] is None
    assert first["allowed_actions"] == ["edit", "submit"]
    assert first["author"] == first["owner"]
    pending = _submit(client, _edit(client, first, title="A better title").json())
    assert (pending["title"], pending["status"]) == ("A better title", "pending_review")


def test_juniors_do_not_write_articles(sign_in):
    junior = sign_in("junior1")
    assert _new(junior).status_code == 403
    assert "articles.propose" not in junior.get("/api/v1/users/me").json()["permissions"]


def test_a_reviewer_does_not_approve_their_own_article(sign_in, db, users):
    reviewer = sign_in("reviewer")
    pending = _submit(reviewer, _draft(reviewer))
    assert pending["allowed_actions"] == []
    assert _error(_decide(reviewer, pending)) == (403, "PERMISSION_DENIED")
    _give_role(db, users["mentor2"], "reviewer")
    assert _decide(sign_in("mentor2"), pending).status_code == 200


# --- Author and owner --------------------------------------------------------------------------


def test_the_owner_looks_after_the_article_like_its_author(sign_in, users):
    meera, tomas = sign_in("mentor1"), sign_in("mentor2")
    owner = str(users["mentor2"].id)
    draft = _draft(meera, owner_user_id=owner)
    assert (draft["author"]["name"], draft["owner"]["name"]) == ("Meera Iyer", "Tomas Silva")
    mine = {"view": "mine"}
    listed = tomas.get(URL, params=mine).json()["items"]
    assert [item["id"] for item in listed] == [draft["id"]]

    seen = _open(tomas, draft).json()
    assert seen["allowed_actions"] == ["edit", "submit"]
    edited = _edit(tomas, seen, owner_user_id=owner, title="By the owner").json()
    assert (edited["title"], edited["author"]["name"]) == ("By the owner", "Meera Iyer")
    rejected = _decide(sign_in("reviewer"), _submit(tomas, edited), "rejected", "Too short.")
    assert rejected.status_code == 200
    assert _open(tomas, draft).json()["reviews"][0]["comments"] == "Too short."

    # The author can still work on it, and can become the owner again.
    back = _edit(meera, _open(meera, draft).json(), owner_user_id=None).json()
    assert back["owner"] == back["author"]
    assert _open(tomas, draft).status_code == 404
    assert tomas.get(URL, params=mine).json()["total"] == 0


def test_an_owner_can_pass_the_article_on(sign_in, users):
    """The answer is the saved article, although from then on it is closed to the former owner."""
    meera, tomas, daniel = sign_in("mentor1"), sign_in("mentor2"), sign_in("reviewer")
    draft = _draft(meera, owner_user_id=str(users["mentor2"].id))
    given = _edit(tomas, draft, owner_user_id=str(users["reviewer"].id), title="Passed on")
    assert given.status_code == 200, given.text
    assert (given.json()["title"], given.json()["owner"]["name"]) == ("Passed on", "Daniel Okafor")
    assert given.json()["allowed_actions"] == []
    assert _open(tomas, draft).status_code == 404
    assert _edit(tomas, given.json()).status_code == 404
    for client in (meera, daniel):
        assert _open(client, draft).json()["allowed_actions"] == ["edit", "submit"]


def test_only_people_who_write_articles_can_own_one(sign_in, db, users):
    meera = sign_in("mentor1")
    db.execute(update(User).where(User.id == users["mentor2"].id).values(is_active=False))
    db.commit()
    for owner in (users["junior1"].id, users["mentor2"].id, uuid.uuid4()):
        refused = _new(meera, owner_user_id=str(owner))
        assert _error(refused) == (422, "UNKNOWN_OWNER")
        assert refused.json()["error"]["details"][0]["field"] == "owner_user_id"
    offered = [person["name"] for person in _options(meera)["owners"]]
    assert offered == ["Daniel Okafor", "Meera Iyer", "Priya Raman"]


def test_choices_that_are_no_longer_offered_do_not_block_saving(sign_in, db, users):
    """An owner who left, or a closed category, can stay. They cannot be chosen again."""
    meera = sign_in("mentor1")
    category = db.scalar(select(Category.id).where(Category.name == "Databases and SQL"))
    choice = {"owner_user_id": str(users["mentor2"].id), "category_id": str(category)}
    draft = _draft(meera, **choice)
    db.execute(update(User).where(User.id == users["mentor2"].id).values(is_active=False))
    db.execute(update(Category).where(Category.id == category).values(active=False))
    db.commit()
    assert "Databases and SQL" not in [c["name"] for c in _options(meera)["categories"]]
    edited = _edit(meera, draft, **choice, title="Still saved")
    assert edited.status_code == 200, edited.text
    assert edited.json()["category"]["name"] == "Databases and SQL"
    changed = _edit(meera, edited.json()).json()
    assert changed["category"] is None
    for field, code in {
        "owner_user_id": "UNKNOWN_OWNER",
        "category_id": "UNKNOWN_CATEGORY",
    }.items():
        assert _error(_edit(meera, changed, **{field: choice[field]})) == (422, code)


def test_an_article_can_keep_the_category_of_its_ticket(sign_in, db):
    """The form starts with it, also when it was closed after the ticket was written."""
    category = db.scalar(select(Category.id).where(Category.name == "Databases and SQL"))
    ticket = _ticket(sign_in)
    db.execute(update(Ticket).where(Ticket.id == uuid.UUID(ticket)).values(category_id=category))
    db.execute(update(Category).where(Category.id == category).values(active=False))
    db.commit()
    meera = sign_in("mentor1")
    assert _error(_new(meera, category_id=str(category))) == (422, "UNKNOWN_CATEGORY")
    written = _create(meera, ticket, category_id=str(category))
    assert written.status_code == 201, written.text
    assert written.json()["category"]["name"] == "Databases and SQL"


def test_nobody_decides_on_an_article_they_own_or_changed(sign_in, db, users):
    """D16: a reviewer could otherwise rewrite an article, pass it on and approve it."""
    daniel = {"owner_user_id": str(users["reviewer"].id)}
    meera, reviewer = sign_in("mentor1"), sign_in("reviewer")
    pending = _submit(meera, _draft(meera, **daniel))
    assert _open(reviewer, pending).json()["allowed_actions"] == []
    assert _error(_decide(reviewer, pending)) == (403, "PERMISSION_DENIED")

    _give_role(db, users["mentor2"], "reviewer")
    tomas = sign_in("mentor2")
    rejected = _decide(tomas, pending, "rejected", "Say which machine.").json()
    words = {"summary": "Daniel wrote this summary."}
    changed = _edit(reviewer, rejected, **daniel, **words)
    assert changed.status_code == 200, changed.text
    # Passed on to the author, who sends it without another look.
    passed = _edit(meera, changed.json(), **words).json()
    assert passed["owner"]["name"] == "Meera Iyer"
    again = _submit(meera, passed)
    assert _open(reviewer, again).json()["allowed_actions"] == []
    for decision in ("approved", "rejected"):
        refused = _decide(reviewer, again, decision, "My own words.")
        assert _error(refused) == (403, "PERMISSION_DENIED")
    assert _row(db, again).status == "pending_review"
    assert _decide(tomas, again).status_code == 200, "Tomas never changed it"


def test_a_stale_form_does_not_undo_the_work_of_someone_else(sign_in, users):
    owner = {"owner_user_id": str(users["mentor2"].id)}
    meera, tomas = sign_in("mentor1"), sign_in("mentor2")
    draft = _draft(meera, **owner)
    first = _edit(meera, draft, **owner, title="Saved by Meera")
    assert first.status_code == 200
    refused = _edit(tomas, draft, **owner, title="Saved by Tomas")
    assert _error(refused) == (409, "ARTICLE_CHANGED")
    assert _open(tomas, draft).json()["title"] == "Saved by Meera"
    assert _edit(tomas, first.json(), **owner, title="Saved by Tomas").status_code == 200


def test_nobody_sends_a_text_that_they_have_not_seen(sign_in, users):
    """The author still has the first text on the screen when the owner saves another one."""
    owner = {"owner_user_id": str(users["mentor2"].id)}
    meera, tomas = sign_in("mentor1"), sign_in("mentor2")
    draft = _draft(meera, **owner)
    changed = _edit(tomas, draft, **owner, title="Half of a new text").json()
    assert _error(_send(meera, draft)) == (409, "ARTICLE_CHANGED")
    assert _open(meera, draft).json()["status"] == "draft"
    assert meera.post(f"{URL}/{draft['id']}/submit-review").status_code == 422, "it has to say"
    assert _send(meera, changed).status_code == 200


def test_two_people_saving_at_once(sign_in, users):
    owner = {"owner_user_id": str(users["mentor2"].id)}
    both = [sign_in("mentor1"), sign_in("mentor2")]
    draft = _draft(both[0], **owner)
    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(lambda client: _edit(client, draft, **owner), both))
    assert sorted(r.status_code for r in answers) == [200, 409]


def test_a_new_mentor_learns_whom_to_ask_for_the_article(sign_in, users):
    """Reopened and solved by someone else. A ticket has one article, and Meera still has it."""
    meera, tomas, junior = sign_in("mentor1"), sign_in("mentor2"), sign_in("junior1")
    ticket = _ticket(sign_in)
    url, draft = f"{TICKETS}/{ticket}", _create(meera, ticket).json()
    assert meera.get(url).json()["article_owner"] is None, "it is open to her"
    for client, step, body in (
        (junior, "reopen", {"reason": "It is back."}),
        (meera, "assign", {"mentor_id": str(users["mentor2"].id)}),
        (tomas, "accept", None),
        (tomas, "resolve", {"summary": "Replace the disk."}),
    ):
        response = client.post(f"{url}/{step}", json=body)
        assert response.status_code == 200, response.text

    seen = tomas.get(url).json()
    assert "propose_article" not in seen["allowed_actions"]
    assert seen["article"] is None, "the draft of somebody else"
    assert seen["article_owner"]["name"] == "Meera Iyer"
    assert _error(_create(tomas, ticket)) == (409, "ARTICLE_EXISTS")
    # The employee who asked gets no sign of a draft.
    asked = junior.get(url).json()
    assert (asked["article"], asked["article_owner"]) == (None, None)

    # Meera passes it on. She can no longer open the ticket, so the article does not name it to her.
    given = _edit(meera, draft, owner_user_id=str(users["mentor2"].id)).json()
    assert given["source_ticket"] is None
    seen = tomas.get(url).json()
    assert (seen["article"]["id"], seen["article_owner"]) == (draft["id"], None)
    assert _open(tomas, draft).json()["source_ticket"]["id"] == ticket
    assert _submit(tomas, given)["status"] == "pending_review"


def test_a_ticket_says_nothing_about_an_article_for_another_team(sign_in, db):
    """junior1 asked, and can open the ticket. For them, the article does not exist."""
    meera, junior = sign_in("mentor1"), sign_in("junior1")
    for_mobile = {"scope": "team", "team_ids": [_team(db, "Mobile apps")]}
    ticket = _ticket(sign_in)
    article = _submit(meera, _create(meera, ticket, access=for_mobile).json())
    assert _decide(sign_in("reviewer"), article).status_code == 200
    team, look_after = {"junior2", "mentor2"}, {"mentor1", "reviewer", "admin"}
    assert _readers(sign_in, article) == team | look_after
    asked = junior.get(f"{TICKETS}/{ticket}").json()
    assert (asked["article"], asked["article_owner"]) == (None, None)
    assert meera.get(f"{TICKETS}/{ticket}").json()["article"]["id"] == article["id"]


# --- Tags --------------------------------------------------------------------------------------


def test_tags_are_cleaned_replaced_and_shared_with_tickets(sign_in, db):
    escalate(sign_in("junior1"), tags=["docker"])
    meera = sign_in("mentor1")
    draft = _draft(meera, tags=[" #Docker ", "CI", "ci", "#"])
    assert draft["tags"] == ["ci", "docker"]
    assert db.scalars(select(Tag.name).order_by(Tag.name)).all() == ["ci", "docker"]
    assert _edit(meera, draft, tags=["runner"]).json()["tags"] == ["runner"]
    mine = meera.get(URL, params={"view": "mine"}).json()
    assert mine["items"][0]["tags"] == ["runner"]


# A lower-case "İ" has two characters, so thirty of them are too long.
@pytest.mark.parametrize("tags", [["a", "b", "c", "d", "e", "f"], ["x" * 31], [""], ["İ" * 30]])
def test_tags_have_limits(sign_in, tags):
    refused = _new(sign_in("mentor1"), tags=tags)
    assert refused.status_code == 422
    assert refused.json()["error"]["details"][0]["field"].split(".")[0] == "tags"


def test_the_same_new_tags_at_once(sign_in, db):
    names, both = ["brand-new", "ci"], [sign_in("mentor1"), sign_in("mentor2")]
    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(lambda client: _new(client, tags=names), both))
    assert [(r.status_code, r.json()["tags"]) for r in answers] == [(201, names)] * 2
    assert db.scalar(select(func.count()).select_from(Tag)) == 2


def test_new_tags_are_always_added_in_the_same_order(db):
    """Otherwise two people could each hold the tag that the other one waits for."""

    def somebody_else() -> None:
        with session_scope() as other:
            tags.named(other, ["b", "a"])
            other.commit()

    with ThreadPoolExecutor(1) as pool:
        tags.named(db, ["a"])  # halfway through adding "a" and "b"
        waiting = pool.submit(somebody_else)
        _wait_until_blocked(db)  # by the tag "a"
        tags.named(db, ["b"])
        db.commit()
        waiting.result(timeout=10)
    assert db.scalars(select(Tag.name).order_by(Tag.name)).all() == ["a", "b"]


# --- Related documents -------------------------------------------------------------------------


@pytest.fixture
def documents(sign_in, add_document, db) -> dict[str, str]:
    """One for everybody, one for Payments only, and one that nobody has approved."""
    guide = add_document(b"# Guide\n\nHow the runner works.", "runner.md")
    team = add_document(b"# Guide\n\nThe runner of one team.", "payments.md")
    shared = sign_in("admin").put(f"{SOURCES}/{team['id']}/access", json=_payments(db))
    assert shared.status_code == 200, shared.text
    waiting = add_document(b"# Guide\n\nNot decided yet.", "plans.md", approve=False)
    return {"all": guide["id"], "payments": team["id"], "waiting": waiting["id"]}


def _related(client, article: dict) -> list[str]:
    return [item["id"] for item in _open(client, article).json()["related_documents"]]


def _links(db, article: dict) -> list[str]:
    """Also those that nobody sees, for example to an archived version."""
    return [str(source.id) for source in _row(db, article).related_sources]


def _new_version(admin, id_: str, words: str) -> str:
    """A new version of a document, which waits for approval."""
    file = ("runner.md", f"# Guide\n\n{words}".encode())
    response = admin.post(f"{SOURCES}/{id_}/replace", files={"file": file})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _approve(admin, id_: str):
    response = admin.post(f"{SOURCES}/{id_}/approve")
    assert response.status_code == 200, response.text
    return response


def test_each_reader_sees_only_documents_that_are_open_to_them(sign_in, documents):
    chosen = [documents["all"], documents["payments"], documents["all"]]
    article = _approved(sign_in, related_source_ids=chosen)
    both = {documents["all"], documents["payments"]}
    junior = sign_in("junior1")
    assert set(_related(junior, article)) == both
    for id_ in both:  # what is listed can also be opened
        assert junior.get(f"{SOURCES}/{id_}/file").status_code == 200
    for name in ("junior2", "junior3", "reviewer", "admin"):
        opened = _open(sign_in(name), article)
        assert [d["id"] for d in opened.json()["related_documents"]] == [documents["all"]], name
        assert "payments" not in opened.text.lower(), name


def test_writers_choose_only_documents_that_are_open_to_them(sign_in, documents):
    tomas = sign_in("mentor2")
    draft = _draft(tomas, related_source_ids=[documents["all"]])
    for id_ in (documents["payments"], documents["waiting"], str(uuid.uuid4())):
        for refused in (
            _new(tomas, related_source_ids=[id_]),
            _edit(tomas, draft, related_source_ids=[documents["all"], id_]),
        ):
            assert _error(refused) == (422, "UNKNOWN_DOCUMENT")
            assert refused.json()["error"]["details"][0]["field"] == "related_source_ids"
            assert "payments" not in refused.text.lower()
    too_many = _new(tomas, related_source_ids=[str(uuid.uuid4()) for _ in range(11)])
    assert _error(too_many) == (422, "TOO_MANY_DOCUMENTS")
    assert too_many.json()["error"]["details"][0]["field"] == "related_source_ids"
    assert _related(tomas, draft) == [documents["all"]]


def test_documents_that_the_writer_cannot_see_are_not_lost(sign_in, documents, users, db):
    """Tomas owns the article, but is not in Payments. His form cannot show that document."""
    owner = {"owner_user_id": str(users["mentor2"].id)}
    meera, tomas = sign_in("mentor1"), sign_in("mentor2")
    draft = _draft(meera, **owner, related_source_ids=[documents["all"], documents["payments"]])
    seen = _open(tomas, draft).json()
    assert [item["id"] for item in seen["related_documents"]] == [documents["all"]]
    edited = _edit(tomas, seen, **owner, related_source_ids=[]).json()
    assert edited["related_documents"] == []
    assert _related(meera, draft) == [documents["payments"]], "only what Tomas saw is gone"
    _edit(meera, _open(meera, draft).json(), related_source_ids=[])
    assert _row(db, draft).related_sources == []


def test_the_limit_counts_only_when_documents_are_added(
    sign_in, documents, add_document, users, monkeypatch
):
    """Tomas does not see the document of Payments, so he may add as many as the limit allows. Meera
    then sees more than that, and must still be able to save."""
    monkeypatch.setattr(article_form, "MAX_RELATED_DOCUMENTS", 1)
    owner = {"owner_user_id": str(users["mentor2"].id)}
    meera, tomas = sign_in("mentor1"), sign_in("mentor2")
    draft = _draft(meera, **owner, related_source_ids=[documents["payments"]])
    seen = _open(tomas, draft).json()
    added = _edit(tomas, seen, **owner, related_source_ids=[documents["all"]])
    assert added.status_code == 200, added.text

    both = [documents["all"], documents["payments"]]
    shown = _open(meera, draft).json()
    saved = _edit(meera, shown, **owner, related_source_ids=both, title="Another title")
    assert saved.status_code == 200, saved.text
    more = add_document(b"# Guide\n\nOne more.", "more.md")["id"]
    for chosen in ([*both, more], [documents["all"], more]):
        refused = _edit(meera, saved.json(), **owner, related_source_ids=chosen)
        assert _error(refused) == (422, "TOO_MANY_DOCUMENTS")
    assert _edit(meera, saved.json(), related_source_ids=[more]).status_code == 200


def test_a_form_removes_only_documents_that_it_showed(sign_in, documents):
    """A document can go out of use, or come back, while a form is open."""
    admin, meera = sign_in("admin"), sign_in("mentor1")
    one, both = [documents["all"]], [documents["all"], documents["payments"]]
    draft = _draft(meera, related_source_ids=both)

    def withdraw() -> None:
        reason = {"reason": "Rejected by mistake."}
        url = f"{SOURCES}/{documents['payments']}/reject"
        assert admin.post(url, json=reason).status_code == 200

    withdraw()
    form = _open(meera, draft).json()
    assert [item["id"] for item in form["related_documents"]] == one
    _approve(admin, documents["payments"])
    assert _edit(meera, form, related_source_ids=one).status_code == 200
    assert set(_related(meera, draft)) == set(both), "the form did not show it"

    for chosen in (both, one):  # kept, and then taken out, while it is out of use
        form = _open(meera, draft).json()
        withdraw()
        saved = _edit(meera, form, related_source_ids=chosen)
        assert saved.status_code == 200, saved.text
        _approve(admin, documents["payments"])
        assert set(_related(meera, draft)) == set(chosen)


def test_a_removed_document_does_not_come_back_as_a_new_version(sign_in, documents, db):
    """Both versions were approved while the form was open."""
    admin, meera = sign_in("admin"), sign_in("mentor1")
    draft = _draft(meera, related_source_ids=[documents["all"]])
    second = _new_version(admin, documents["all"], "The second edition.")
    _approve(admin, second)
    third = _new_version(admin, second, "The third edition.")
    _approve(admin, third)
    assert _related(meera, draft) == [third]
    assert _edit(meera, draft, related_source_ids=[]).status_code == 200
    assert _links(db, draft) == []


@pytest.mark.parametrize("step", ["_archive", "_relate_to_newer"])
@pytest.mark.parametrize("was_named", [True, False])
def test_an_article_is_saved_while_a_new_version_is_approved(
    sign_in, documents, db, monkeypatch, step, was_named
):
    """The form names the first version. The article must not be left with it, because nobody sees
    an archived version, and the two must not wait for each other."""
    admin, meera, first = sign_in("admin"), sign_in("mentor1"), [documents["all"]]
    draft = _draft(meera, related_source_ids=first if was_named else [])
    second = _new_version(admin, documents["all"], "The second edition.")
    has_stopped, may_go_on = _stop_after(monkeypatch, knowledge, step)
    with ThreadPoolExecutor(2) as pool:
        approval = pool.submit(_approve, admin, second)
        assert has_stopped.wait(10)
        saving = pool.submit(_edit, meera, draft, related_source_ids=first)
        _wait_until_blocked(db)
        may_go_on.set()
    approval.result()
    assert _error(saving.result()) == (422, "UNKNOWN_DOCUMENT")
    assert _links(db, draft) == ([second] if was_named else [])


def test_a_document_is_taken_out_while_its_new_version_is_approved(
    sign_in, documents, db, monkeypatch
):
    admin, meera = sign_in("admin"), sign_in("mentor1")
    draft = _draft(meera, related_source_ids=[documents["all"]])
    second = _new_version(admin, documents["all"], "The second edition.")
    has_stopped, may_go_on = _stop_after(monkeypatch, knowledge, "_relate_to_newer")
    with ThreadPoolExecutor(2) as pool:
        approval = pool.submit(_approve, admin, second)
        assert has_stopped.wait(10)
        saving = pool.submit(_edit, meera, draft, related_source_ids=[])
        _wait_until_blocked(db)
        may_go_on.set()
    approval.result()
    assert saving.result().status_code == 200, saving.result().text
    assert _links(db, draft) == []


@pytest.mark.parametrize("adds", [True, False])
def test_a_new_version_is_approved_while_an_article_is_saved(
    sign_in, documents, db, monkeypatch, adds
):
    """The other way round: the approval waits, and then sees what was saved."""
    admin, meera, first = sign_in("admin"), sign_in("mentor1"), [documents["all"]]
    draft = _draft(meera, related_source_ids=[] if adds else first)
    second = _new_version(admin, documents["all"], "The second edition.")
    has_stopped, may_go_on = _stop_after(monkeypatch, articles, "_record")
    with ThreadPoolExecutor(2) as pool:
        saving = pool.submit(_edit, meera, draft, related_source_ids=first if adds else [])
        assert has_stopped.wait(10)
        approval = pool.submit(_approve, admin, second)
        _wait_until_blocked(db)
        may_go_on.set()
    assert saving.result().status_code == 200, saving.result().text
    approval.result()
    assert _links(db, draft) == ([second] if adds else [])


def test_documents_out_of_use_disappear_and_new_versions_take_over(sign_in, documents):
    admin, meera = sign_in("admin"), sign_in("mentor1")
    both = [documents["all"], documents["payments"]]
    draft = _draft(meera, related_source_ids=both)

    second = _new_version(admin, documents["all"], "The second edition.")
    assert set(_related(meera, draft)) == set(both), "the new version is not approved yet"
    _approve(admin, second)
    assert set(_related(meera, draft)) == {second, documents["payments"]}
    # The form still names the version before, for example because it was open the whole time.
    stale = _edit(meera, draft, related_source_ids=both)
    assert _error(stale) == (422, "UNKNOWN_DOCUMENT")

    assert admin.delete(f"{SOURCES}/{documents['payments']}").status_code == 200
    assert _related(meera, draft) == [second]
    third = _new_version(admin, second, "The third edition.")
    _approve(admin, third)
    assert _related(meera, draft) == [third]


def test_searching_documents(sign_in, documents):
    meera, tomas = sign_in("mentor1"), sign_in("mentor2")

    def found(client, **params) -> tuple[list[str], int]:
        page = client.get(f"{URL}/documents", params=params).json()
        return [item["id"] for item in page["items"]], page["total"]

    both = [documents["payments"], documents["all"]]  # by title: payments, runner
    assert found(meera) == (both, 2)
    assert found(meera, search="  RUNNER ") == ([documents["all"]], 1)
    assert found(meera, search="payments") == ([documents["payments"]], 1)
    assert found(meera, limit=1) == (both[:1], 2)
    assert found(meera, limit=1, offset=1) == (both[1:], 2)
    for plain in ("%", "_", "\\"):  # not wildcards
        assert found(meera, search=plain) == ([], 0)
    assert found(meera, search="\x00") == (both, 2)
    assert found(tomas) == ([documents["all"]], 1)
    assert found(tomas, search="payments") == ([], 0)
    assert meera.get(f"{URL}/documents", params={"search": "x" * 201}).status_code == 422


# --- The form, the list and the audit log ------------------------------------------------------


def _options(client) -> dict:
    response = client.get(f"{URL}/form-options")
    assert response.status_code == 200, response.text
    return response.json()


def test_the_choices_of_the_form(sign_in):
    options = _options(sign_in("mentor1"))
    assert [team["name"] for team in options["teams"]] == ["Mobile apps", "Payments"]
    assert options["roles"] == ["admin", "junior", "mentor", "reviewer"]
    names = ["Daniel Okafor", "Meera Iyer", "Priya Raman", "Tomas Silva"]
    assert [person["name"] for person in options["owners"]] == names
    assert set(options["owners"][0]) == {"id", "name", "job_title"}, "no email address"
    assert "Databases and SQL" in [category["name"] for category in options["categories"]]


def test_a_refused_form_changes_nothing(sign_in, db):
    """Every choice is checked before anything is saved, so no half of a form is kept."""
    meera = sign_in("mentor1")
    draft = _draft(meera, access=_payments(db), tags=["first"])
    group = {"scope": "restricted", "roles": ["nobody"]}
    refused = _edit(meera, draft, title="Not saved", tags=["second"], access=group)
    assert refused.status_code == 422
    assert _open(meera, draft).json() == draft
    assert _new(meera, related_source_ids=[str(uuid.uuid4())]).status_code == 422
    assert db.scalar(select(func.count()).select_from(KnowledgeArticle)) == 1


def test_the_audit_log_names_the_owner_and_the_scope(sign_in, db, users):
    meera = sign_in("mentor1")
    draft = _draft(meera, access=_payments(db), tags=["confidential-name"])
    _edit(meera, draft, owner_user_id=str(users["mentor2"].id))
    entries = db.scalars(
        select(AuditLog).where(AuditLog.action.like("article.%")).order_by(AuditLog.created_at)
    )
    both = [(entry.action, entry.metadata_json) for entry in entries]
    changed = {"old": "draft", "new": "draft"}
    assert both == [
        ("article.created", {"owner": str(users["mentor1"].id), "scope": "team"}),
        (
            "article.updated",
            changed | {"owner": str(users["mentor2"].id), "scope": "organisation"},
        ),
    ]


def test_a_longer_list_needs_no_more_queries(sign_in, db, users):
    meera, mine = sign_in("mentor1"), {"view": "mine"}

    def queries() -> int:
        seen = []

        def note(_connection, _cursor, statement, *_):
            seen.append(statement)

        event.listen(get_engine(), "before_cursor_execute", note)
        try:
            assert meera.get(URL, params=mine).status_code == 200
        finally:
            event.remove(get_engine(), "before_cursor_execute", note)
        return len(seen)

    _draft(meera, access=_payments(db), tags=["one"])
    before = queries()
    # Other people, departments, roles and categories than those of the first article.
    helpdesk = Team(name="Helpdesk", department=Department(name="Support"))
    db.add(helpdesk)
    db.commit()
    access = {"scope": "restricted", "team_ids": [str(helpdesk.id)], "roles": ["admin"]}
    categories = db.scalars(select(Category.id).limit(3)).all()
    people = [("mentor2", "mentor1"), ("reviewer", "mentor1"), ("mentor1", "admin")]
    for (author, owner), category in zip(people, categories, strict=True):
        choice = {"owner_user_id": str(users[owner].id), "category_id": str(category)}
        _draft(sign_in(author), **choice, access=access, tags=[f"by-{author}"])
    assert meera.get(URL, params=mine).json()["total"] == 4
    assert queries() == before
