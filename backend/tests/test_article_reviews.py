"""Slices 4.3 and 4.4: requests for changes, who is told about an article, and new versions of
approved articles.

Approving and rejecting a first text is tested in test_articles.py and test_article_editor.py.
Ratings, reports and archiving are tested in test_article_quality.py.
"""

import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from sqlalchemy import event, select, text, update
from sqlalchemy.exc import IntegrityError

from app.core.db import get_engine
from app.models import (
    AuditLog,
    Category,
    KnowledgeAccessGrant,
    KnowledgeArticle,
    KnowledgeArticleReview,
    KnowledgeChunk,
    Notification,
    User,
)
from app.services import article_form, articles, knowledge, registry
from app.services.ingestion.articles import index_article
from app.services.rag.embeddings import EmbeddingError
from app.services.rag.retrieval import ANYONE, retrieve
from app.workers import queue
from tests.conftest import WordEmbeddings, ask
from tests.test_article_editor import (
    _approve,
    _approved,
    _draft,
    _gets_answers,
    _links,
    _open,
    _payments,
    _readers,
    _stop_after,
    _submit,
    _wait_until_blocked,
    documents,  # noqa: F401
)
from tests.test_article_editor import _new_version as _new_edition
from tests.test_article_quality import _new_version
from tests.test_articles import (
    CODE,
    FORM,
    QUESTION,
    TICKETS,
    URL,
    Broken,
    _article,
    _count,
    _decide,
    _edit,
    _error,
    _give_role,
    _never_used,
    _passages,
    _send,
    _set,
)
from tests.test_migrations import _ADD, _move, empty_database  # noqa: F401
from tests.test_notifications import PREFERENCES, _clear, _inbox
from tests.test_notifications import _new as _unread

NEW_CODE = "ZX-4410"
# Another text for the same question.
SECOND = {
    "title": "Emptying the runner cache",
    "summary": "Empty the shared runner cache while other builds are still running.",
    "body_markdown": f"The shared build cache of the runner is full. The log shows {NEW_CODE}.",
    "change_summary": "The command has a new name.",
}


# --- Helpers -----------------------------------------------------------------------------------


def _revise(client, article: dict, **fields) -> dict:
    """The draft of a new version, from the approved article that was read."""
    response = _new_version(client, article, **fields)
    assert response.status_code == 201, response.text
    return response.json()


def _revised(sign_in, article: dict, **fields) -> dict:
    """The article after Daniel approved a new version by Meera."""
    meera = sign_in("mentor1")
    response = _decide(sign_in("reviewer"), _submit(meera, _revise(meera, article, **fields)))
    assert response.status_code == 200, response.text
    return response.json()


def _queue(client) -> list[dict]:
    """The articles that wait for a reviewer."""
    response = client.get(URL, params={"view": "review"})
    assert response.status_code == 200, response.text
    return response.json()["items"]


def _versions(client, article: dict):
    return client.get(f"{URL}/{article['id']}/versions")


def _owner(users, name: str) -> dict:
    return {"owner_user_id": str(users[name].id)}


def _at_once(monkeypatch, db, stop: tuple, first: Callable, second: Callable) -> tuple:
    """Two requests that need the same rows. The first one stops after the function `stop`, until
    the second one waits for it. Returns both answers."""
    has_stopped, may_go_on = _stop_after(monkeypatch, *stop)
    with ThreadPoolExecutor(2) as pool:
        running = pool.submit(first)
        assert has_stopped.wait(10)
        waiting = pool.submit(second)
        _wait_until_blocked(db)
        may_go_on.set()
    return running.result(), waiting.result()


# --- Slice 4.3: requests for changes -----------------------------------------------------------


def test_an_article_is_sent_back_corrected_and_approved(sign_in, db):
    """Done when: an article is sent back, corrected, resubmitted and approved, with every decision
    and comment kept."""
    meera, reviewer = sign_in("mentor1"), sign_in("reviewer")
    pending = _submit(meera, _draft(meera))
    for comment in ("Name the machine.", "Say how long it takes."):
        back = _decide(reviewer, pending, "changes_requested", comment)
        assert back.status_code == 200, back.text
        assert _open(reviewer, pending).status_code == 404, "the draft of somebody else"
        assert _queue(reviewer) == []

        seen = _open(meera, pending).json()
        assert (seen["status"], seen["changes_requested"]) == ("draft", True)
        assert seen["reviews"][0]["comments"] == comment
        assert seen["allowed_actions"] == ["edit"]
        assert _error(_send(meera, seen)) == (409, "INVALID_ARTICLE_STATUS"), "the same text again"
        assert meera.get(URL, params={"view": "mine"}).json()["items"][0]["changes_requested"]

        edited = _edit(meera, seen, title=f"Corrected: {comment}").json()
        assert edited["changes_requested"] is False
        assert edited["allowed_actions"] == ["edit", "submit"]
        pending = _submit(meera, edited)
        assert [article["id"] for article in _queue(reviewer)] == [pending["id"]]
    _never_used(sign_in, db)

    approved = _decide(reviewer, pending, comments="Thank you.").json()
    assert (approved["status"], approved["id"]) == ("approved", pending["id"])
    kept = [(r["decision"], r["comments"], r["reviewer"]["name"]) for r in approved["reviews"]]
    assert kept == [
        ("approved", "Thank you.", "Daniel Okafor"),
        ("changes_requested", "Say how long it takes.", "Daniel Okafor"),
        ("changes_requested", "Name the machine.", "Daniel Okafor"),
    ]
    assert _open(meera, pending).json()["reviews"] == approved["reviews"]
    assert _gets_answers(sign_in, ["junior2"]) == {"junior2"}


def test_a_request_for_changes_needs_a_comment_and_the_text_that_was_read(sign_in):
    meera, reviewer = sign_in("mentor1"), sign_in("reviewer")
    first = _submit(meera, _draft(meera))
    for comments in (None, "", "   "):
        assert _decide(reviewer, first, "changes_requested", comments).status_code == 422
    words = ("changes_requested", "Name the machine.")
    back = _decide(reviewer, first, *words).json()
    now = _submit(meera, _edit(meera, back, title="On the build machine").json())
    # Another window still shows the first text. What it asks for is already done.
    assert _error(_decide(reviewer, first, *words)) == (409, "ARTICLE_CHANGED")
    assert _open(reviewer, now).json()["status"] == "pending_review"


def test_the_queue_says_on_which_articles_a_reviewer_may_decide(sign_in, db, users):
    """D16: not on those that they wrote, own or changed. Sending one back is a decision too."""
    meera, daniel = sign_in("mentor1"), sign_in("reviewer")
    owned_by_daniel = _owner(users, "reviewer")
    changed = _draft(meera, title="Changed", **owned_by_daniel)
    waiting = [
        _submit(daniel, _draft(daniel, title="Written")),
        _submit(meera, _draft(meera, title="Owned", **owned_by_daniel)),
        _submit(meera, _edit(daniel, changed, title="Changed").json()),  # and given to Meera
        _submit(meera, _draft(meera, title="By others")),
    ]
    may = {article["title"]: article["can_review"] for article in _queue(daniel)}
    assert may == {"Written": False, "Owned": False, "Changed": False, "By others": True}
    for article in waiting:
        answer = _decide(daniel, article, "changes_requested", "Make it shorter.")
        assert answer.status_code == (200 if may[article["title"]] else 403), article["title"]
    _give_role(db, users["mentor2"], "reviewer")
    assert [article["can_review"] for article in _queue(sign_in("mentor2"))] == [True] * 3


@pytest.mark.parametrize(
    ("first", "second", "answer"),
    [
        ("approved", "changes_requested", (409, "INVALID_ARTICLE_STATUS")),
        ("changes_requested", "approved", (404, "NOT_FOUND")),  # a draft again
    ],
)
def test_two_reviewers_at_once_and_one_wants_changes(
    sign_in, db, users, monkeypatch, first, second, answer
):
    _give_role(db, users["mentor2"], "reviewer")
    meera, daniel, tomas = sign_in("mentor1"), sign_in("reviewer"), sign_in("mentor2")
    pending = _submit(meera, _draft(meera))
    won, lost = _at_once(
        monkeypatch,
        db,
        (articles, "_record"),
        lambda: _decide(daniel, pending, first, "The first one."),
        lambda: _decide(tomas, pending, second, "The second one."),
    )
    assert won.status_code == 200, won.text
    assert _error(lost) == answer
    kept = db.scalars(select(KnowledgeArticleReview)).all()
    assert [(review.decision, review.comments) for review in kept] == [(first, "The first one.")]


def test_a_longer_queue_needs_no_more_queries(sign_in, users):
    """Who may decide depends on everybody who ever changed an article."""
    meera, reviewer = sign_in("mentor1"), sign_in("reviewer")

    def queries() -> int:
        seen = []

        def note(_connection, _cursor, statement, *_):
            seen.append(statement)

        event.listen(get_engine(), "before_cursor_execute", note)
        try:
            _queue(reviewer)
        finally:
            event.remove(get_engine(), "before_cursor_execute", note)
        return len(seen)

    _submit(meera, _draft(meera))
    before = queries()
    for name in ("mentor2", "admin"):
        draft = _draft(meera, **_owner(users, name))
        _submit(meera, _edit(sign_in(name), draft).json())
    assert len(_queue(reviewer)) == 3
    assert queries() == before


# --- Slice 4.3: who is told --------------------------------------------------------------------


def test_only_reviewers_who_may_decide_hear_of_a_submission(sign_in, db, users):
    """Not the author, a former owner who changed the text, or the owner who sends it. Not somebody
    who left or switched this off either, and nobody who is not a reviewer."""
    for name in ("mentor1", "mentor2", "admin", "junior2", "junior3"):
        _give_role(db, users[name], "reviewer")
    off = {"preferences": {"article_submitted": False}}
    assert sign_in("junior2").patch(PREFERENCES, json=off).status_code == 200
    db.execute(update(User).where(User.id == users["junior3"].id).values(is_active=False))
    db.commit()

    draft = _draft(sign_in("mentor1"), **_owner(users, "admin"))
    given = _edit(sign_in("admin"), draft, **_owner(users, "mentor2")).json()
    _submit(sign_in("mentor2"), given)

    sent = select(Notification.recipient_user_id).where(Notification.type == "article_submitted")
    assert db.scalars(sent).all() == [users["reviewer"].id]
    reviewer = sign_in("reviewer")
    words = f"Tomas Silva sent “{FORM['title']}”."
    assert _unread(reviewer) == [("article_submitted", "An article waits for a review", words)]
    item = _inbox(reviewer)["items"][0]
    assert (item["target_type"], item["target_id"]) == ("article", draft["id"])


@pytest.mark.parametrize(
    ("decision", "title", "verb"),
    [
        ("approved", "Your article was approved", "approved"),
        ("changes_requested", "Your article needs changes", "asked for changes to"),
        ("rejected", "Your article was rejected", "rejected"),
    ],
)
def test_the_author_and_the_owner_hear_of_every_decision(sign_in, users, decision, title, verb):
    """In these words only. The comment is on the page, which checks who may open it."""
    meera, tomas = sign_in("mentor1"), sign_in("mentor2")
    article = _submit(meera, _draft(meera, **_owner(users, "mentor2")))
    _clear(meera, tomas)
    decided = _decide(sign_in("reviewer"), article, decision, "A secret remark.")
    assert decided.status_code == 200, decided.text
    words = f"Daniel Okafor {verb} “{FORM['title']}”."
    for client in (meera, tomas):
        assert _unread(client) == [("article_reviewed", title, words)]
        assert _inbox(client)["items"][0]["target_id"] == article["id"]


def test_a_new_owner_is_told_who_gave_them_the_article(sign_in, users):
    meera, tomas, daniel = sign_in("mentor1"), sign_in("mentor2"), sign_in("reviewer")
    to_tomas, to_daniel = _owner(users, "mentor2"), _owner(users, "reviewer")

    def given(by: str, title: str = FORM["title"]) -> tuple[str, str, str]:
        words = f"{by} made you the owner of “{title}”."
        return "article_assigned", "An article was given to you", words

    draft = _draft(meera, **to_tomas)
    assert _unread(tomas) == [given("Meera Iyer")]
    edited = _edit(meera, draft, **to_tomas).json()
    assert len(_unread(tomas)) == 1, "nothing changed for the owner"
    passed_on = _edit(tomas, edited, **to_daniel).json()
    assert _unread(daniel) == [given("Tomas Silva")]
    back = _edit(meera, passed_on).json()
    assert _unread(meera) == [], "the author took it back"

    # A new version can have another owner than its article.
    live = _decide(daniel, _submit(meera, back)).json()
    _clear(tomas)
    version = _revise(meera, live, **SECOND, **to_tomas)
    assert _unread(tomas) == [given("Meera Iyer", SECOND["title"])]
    assert _inbox(tomas)["items"][0]["target_id"] == version["id"]
    assert _open(tomas, version).json()["allowed_actions"] == ["edit", "submit"]


# --- Slice 4.4: the approved text stays until the next one is approved -------------------------


def test_an_edit_changes_nothing_for_readers_or_the_ai_until_it_is_approved(sign_in, db):
    """Done when: editing a live article changes nothing for readers or the AI until the edit is
    approved."""
    meera, reviewer, junior = sign_in("mentor1"), sign_in("reviewer"), sign_in("junior2")
    article = _approved(sign_in)

    def read() -> dict:
        """Everything that a reader gets."""
        reply = ask(junior, QUESTION)["reply"]
        sources = [(s["article_id"], s["source_title"], s["excerpt"]) for s in reply["sources"]]
        return {
            "page": _open(junior, article).json(),
            "list": junior.get(URL).json(),
            "topics": junior.get(f"{URL}/topics").json(),
            "search": junior.get(URL, params={"search": NEW_CODE}).json(),
            "versions": _versions(junior, article).json(),
            "answer": (reply["content"], sources),
            "passages": _passages(db),
        }

    before = read()
    assert before["search"]["total"] == 0
    version = _revise(meera, article, **SECOND)
    assert (version["status"], version["version"]) == ("draft", 2)
    assert read() == before
    sent = _submit(meera, version)
    assert read() == before
    for decision in ("changes_requested", "rejected"):
        back = _decide(reviewer, sent, decision, "Name the machine.")
        assert back.status_code == 200, back.text
        assert read() == before, decision
        sent = _submit(meera, _edit(meera, back.json(), **SECOND).json())
    assert read() == before

    assert _decide(reviewer, sent).status_code == 200
    after = read()
    assert after["page"]["id"] == article["id"]
    assert after["page"]["body_markdown"] == SECOND["body_markdown"]
    assert [item["title"] for item in after["list"]["items"]] == [SECOND["title"]]
    assert after["search"]["total"] == 1
    assert [item["version"] for item in after["versions"]] == [2, 1]
    content, sources = after["answer"]
    assert NEW_CODE in content
    assert {(id_, title) for id_, title, _ in sources} == {(article["id"], SECOND["title"])}
    assert CODE not in str(after)


def test_an_approved_version_replaces_every_field_of_its_article(sign_in, documents, db, users):  # noqa: F811
    meera = sign_in("mentor1")
    article = _approved(sign_in, tags=["old"], related_source_ids=[documents["all"]])
    category = db.scalar(select(Category.id).where(Category.name == "Databases and SQL"))
    version = _revise(
        meera,
        article,
        **SECOND,
        **_owner(users, "mentor2"),
        tags=["cache", "runner"],
        category_id=str(category),
        related_source_ids=[documents["payments"]],
        access=_payments(db),
    )
    fields = ["title", "summary", "body_markdown", "tags", "category", "owner", "version"]
    fields += ["access", "related_documents"]
    live = _open(meera, article).json()
    assert [field for field in fields if live[field] == version[field]] == [], "not approved yet"

    assert _decide(sign_in("reviewer"), _submit(meera, version)).status_code == 200
    live = _open(meera, article).json()
    assert [field for field in fields if live[field] != version[field]] == []
    assert (live["id"], live["author"]) == (article["id"], article["author"])
    assert live["published_at"] > article["published_at"]
    assert (live["next_version"], live["change_summary"]) == (None, None)
    # Payments, the author, the new owner, and the people who look after all articles.
    assert _readers(sign_in, article) == {"junior1", "mentor1", "mentor2", "reviewer", "admin"}


def test_decisions_and_notifications_of_a_new_version_move_to_its_article(sign_in, db, users):
    """Its draft is deleted, so nothing may lead there any more."""
    tomas, reviewer, owner = sign_in("mentor2"), sign_in("reviewer"), _owner(users, "mentor2")
    article = _approved(sign_in)
    version = _revise(sign_in("mentor1"), article, **owner)
    back = _decide(reviewer, _submit(tomas, version), "changes_requested", "Too long.").json()
    sent = _submit(tomas, _edit(tomas, back, **SECOND, **owner).json())
    # Given to Tomas, sent twice, and what was decided for the author and the owner.
    draft_id = uuid.UUID(version["id"])
    assert _count(db, Notification, Notification.target_id == draft_id) == 5

    approved = _decide(reviewer, sent, comments="Good.").json()
    assert [(item["decision"], item["comments"]) for item in approved["reviews"]] == [
        ("approved", "Good."),
        ("changes_requested", "Too long."),
        ("approved", None),
    ]
    numbers = select(KnowledgeArticleReview.article_version)
    assert db.scalars(numbers.order_by(KnowledgeArticleReview.created_at)).all() == [1, 2, 2]
    assert _open(tomas, version).status_code == 404
    assert _count(db, KnowledgeArticle) == 1
    assert set(db.scalars(select(Notification.target_id))) == {uuid.UUID(article["id"])}


def test_the_ai_never_falls_back_to_the_old_text(sign_in, db, monkeypatch):
    """While the new text is prepared, and also after that failed, the article is not used."""
    article, reviewer = _approved(sign_in), sign_in("reviewer")
    with monkeypatch.context() as patch:
        patch.setattr(queue, "enqueue_article", lambda _: None)
        approved = _revised(sign_in, article, **SECOND)
    assert approved["search_state"] == "preparing"
    _never_used(sign_in, db)
    with registry.override(embeddings=Broken()):
        index_article(db, uuid.UUID(article["id"]))
    assert _open(reviewer, article).json()["search_state"] == "failed"
    assert _passages(db) > 0, "the old passages are still there"
    _never_used(sign_in, db)

    retried = reviewer.post(f"{URL}/{article['id']}/retry-indexing").json()
    assert retried["search_state"] == "ready"
    passages = db.scalars(select(KnowledgeChunk)).all()
    assert {passage.article_version for passage in passages} == {2}
    assert CODE not in " ".join(passage.content for passage in passages)
    assert NEW_CODE in retrieve(db, f"What is {NEW_CODE}?", viewer=ANYONE)[0].text


def test_a_late_worker_does_not_bring_the_old_text_back(sign_in, db, monkeypatch):
    """The second text is approved while the worker still prepares the first one."""
    monkeypatch.setattr(queue, "enqueue_article", lambda _: None)
    meera, reviewer = sign_in("mentor1"), sign_in("reviewer")
    article = _approved(sign_in)
    version = _submit(meera, _revise(meera, article, **SECOND))

    class Slow(WordEmbeddings):
        def embed_documents(self, texts):
            assert _decide(reviewer, version).status_code == 200
            return super().embed_documents(texts)

    with registry.override(embeddings=Slow()):
        index_article(db, uuid.UUID(article["id"]))
    assert _open(reviewer, article).json()["version"] == 2
    assert _passages(db) == 0
    index_article(db, uuid.UUID(article["id"]))  # the job of the second approval
    assert set(db.scalars(select(KnowledgeChunk.article_version))) == {2}


def test_a_late_failure_does_not_stop_the_next_version(sign_in, db, monkeypatch):
    """The worker fails on the first text, just after the second one was approved."""
    monkeypatch.setattr(queue, "enqueue_article", lambda _: None)
    meera, reviewer = sign_in("mentor1"), sign_in("reviewer")
    article = _approved(sign_in)
    version = _submit(meera, _revise(meera, article, **SECOND))

    class Fails(WordEmbeddings):
        def embed_documents(self, texts):
            assert _decide(reviewer, version).status_code == 200
            raise EmbeddingError("no memory left")

    with registry.override(embeddings=Fails()):
        index_article(db, uuid.UUID(article["id"]))
    index_article(db, uuid.UUID(article["id"]))  # the job of the second approval
    assert _open(reviewer, article).json()["search_state"] == "ready"


def test_an_earlier_answer_keeps_what_it_cited(sign_in):
    article, junior = _approved(sign_in), sign_in("junior2")
    asked = ask(junior, QUESTION)
    _revised(sign_in, article, **SECOND)
    url = f"/api/v1/conversations/{asked['conversation_id']}/messages"
    sources = junior.get(url).json()["items"][1]["sources"]
    assert sources == asked["reply"]["sources"]
    # The link opens the article with the text that counts now.
    assert _open(junior, {"id": sources[0]["article_id"]}).json()["title"] == SECOND["title"]


# --- Slice 4.4: writing a new version ----------------------------------------------------------


def test_only_the_author_and_the_owner_write_a_new_version(sign_in, db, users):
    for_payments = _approved(sign_in, access=_payments(db))
    assert _new_version(sign_in("mentor2"), for_payments).status_code == 404
    article = _approved(sign_in, **_owner(users, "mentor2"))
    for name in ("junior1", "reviewer", "admin"):
        client = sign_in(name)
        assert "new_version" not in _open(client, article).json()["allowed_actions"], name
        assert _new_version(client, article).status_code == 403, name
    assert _count(db, KnowledgeArticle) == 2
    for name in ("mentor1", "mentor2"):
        assert "new_version" in _open(sign_in(name), article).json()["allowed_actions"], name
    assert _new_version(sign_in("mentor2"), article).status_code == 201


def test_only_an_approved_article_gets_a_new_version(sign_in, db):
    meera = sign_in("mentor1")
    article = _draft(meera)
    for status in ("draft", "pending_review", "rejected", "archived"):
        _set(db, article, status=status)
        refused = _new_version(meera, article)
        assert _error(refused) == (409, "INVALID_ARTICLE_STATUS"), status
    assert _count(db, KnowledgeArticle) == 1


def test_a_new_version_says_what_is_different(sign_in):
    meera = sign_in("mentor1")
    article = _approved(sign_in)
    for words in (None, "", "   ", "ab", "x" * 501):
        refused = _new_version(meera, article, change_summary=words)
        assert refused.status_code == 422
        assert refused.json()["error"]["details"][0]["field"] == "change_summary"
    version = _revise(meera, article, change_summary="  A new command. ")
    assert version["change_summary"] == "A new command."
    # It cannot get lost when the draft is saved again.
    refused = _edit(meera, version, title="Another title")
    assert _error(refused) == (422, "CHANGE_SUMMARY_REQUIRED")
    assert refused.json()["error"]["details"][0]["field"] == "change_summary"
    assert _open(meera, version).json() == version
    # The first text of an article is not different from anything.
    first = _edit(meera, _draft(meera), change_summary="Not used.").json()
    assert first["change_summary"] is None


def test_a_new_version_starts_from_the_text_that_was_read(sign_in, users):
    """The author still has version 1 on the screen when version 2 by the owner is approved."""
    owner = _owner(users, "mentor2")
    article = _approved(sign_in, **owner)
    meera, tomas = sign_in("mentor1"), sign_in("mentor2")
    sent = _submit(tomas, _revise(tomas, article, **SECOND, **owner))
    assert _decide(sign_in("reviewer"), sent).status_code == 200
    assert _error(_new_version(meera, article, **owner)) == (409, "ARTICLE_CHANGED")
    assert _revise(meera, _open(meera, article).json(), **owner)["version"] == 3


def test_an_article_has_one_new_version_at_a_time(sign_in, db, users):
    """The owner gave it to somebody else and cannot open it, so the message says whom to ask."""
    meera, tomas = sign_in("mentor1"), sign_in("mentor2")
    article = _approved(sign_in, **_owner(users, "mentor2"))
    version = _revise(tomas, article, **_owner(users, "admin"))
    assert _open(tomas, article).json()["next_version"] is None
    refused = _new_version(tomas, article)
    assert _error(refused) == (409, "VERSION_EXISTS")
    assert "Priya Raman looks after it" in refused.json()["error"]["message"]

    # The author can open it. After a rejection it is corrected, and not written again.
    rejected = _decide(sign_in("reviewer"), _submit(meera, version), "rejected", "Too short.")
    assert rejected.status_code == 200
    page = _open(meera, article).json()
    assert (page["next_version"]["id"], page["next_version"]["status"]) == (
        version["id"],
        "rejected",
    )
    assert "new_version" not in page["allowed_actions"]
    assert _error(_new_version(meera, article)) == (409, "VERSION_EXISTS")
    assert _count(db, KnowledgeArticle) == 2


def test_two_people_write_a_new_version_at_once(sign_in, db, users, monkeypatch):
    owner = _owner(users, "mentor2")
    article = _approved(sign_in, **owner)
    meera, tomas = sign_in("mentor1"), sign_in("mentor2")
    won, lost = _at_once(
        monkeypatch,
        db,
        (articles, "_record"),
        lambda: _new_version(meera, article, **owner),
        lambda: _new_version(tomas, article, **owner),
    )
    assert won.status_code == 201, won.text
    assert _error(lost) == (409, "VERSION_EXISTS")
    assert _count(db, KnowledgeArticle) == 2


def test_what_the_form_cannot_show_stays_in_a_new_version(sign_in, documents, db, users):  # noqa: F811
    """Tomas is not in Payments, so that document is missing in the form. So are a person who was
    let in alone, and a category that was closed."""
    category = db.scalar(select(Category.id).where(Category.name == "Databases and SQL"))
    same = _owner(users, "mentor2") | {
        "category_id": str(category),
        "access": _payments(db) | {"scope": "restricted"},
    }
    both = [documents["all"], documents["payments"]]
    article = _approved(sign_in, **same, related_source_ids=both)
    person = {"user_id": users["junior3"].id}
    db.add(KnowledgeAccessGrant(knowledge_article_id=uuid.UUID(article["id"]), **person))
    db.execute(update(Category).where(Category.id == category).values(active=False))
    db.commit()

    tomas = sign_in("mentor2")
    seen = _open(tomas, article).json()
    assert [document["id"] for document in seen["related_documents"]] == [documents["all"]]
    version = _revise(tomas, seen, **same, related_source_ids=[])
    assert version["access"]["people"] == 1
    assert _links(db, version) == [documents["payments"]], "only what Tomas saw is gone"
    assert set(_links(db, article)) == set(both), "not approved yet"

    assert _decide(sign_in("reviewer"), _submit(tomas, version)).status_code == 200
    assert _links(db, article) == [documents["payments"]]
    assert _open(sign_in("junior3"), article).json()["category"]["id"] == str(category)


# --- Slice 4.4: reviewing a new version --------------------------------------------------------


def test_who_changed_one_version_never_decides_on_a_later_one(sign_in, db, users):
    """D16: their words can still be in the text. They are not asked to decide either."""
    for name in ("mentor2", "admin"):
        _give_role(db, users[name], "reviewer")
    meera, daniel, tomas = sign_in("mentor1"), sign_in("reviewer"), sign_in("mentor2")
    priya = sign_in("admin")

    def refuses(client, article: dict) -> None:
        assert _error(_decide(client, article)) == (403, "PERMISSION_DENIED")
        assert _unread(client) == []

    # Daniel changes version 1 and gives it back to Meera. Tomas does the same with version 2.
    draft = _edit(daniel, _draft(meera, **_owner(users, "reviewer"))).json()
    first = _decide(priya, _submit(meera, draft)).json()
    draft = _revise(meera, first, **_owner(users, "mentor2"))
    draft = _edit(tomas, draft, change_summary="Shorter.").json()
    _clear(daniel, tomas)
    second = _submit(meera, draft)
    for client in (daniel, tomas):
        refuses(client, second)
    third = _submit(meera, _revise(meera, _decide(priya, second).json()))
    for client in (daniel, tomas):
        refuses(client, third)
    assert _decide(priya, third).json()["version"] == 3


def test_a_new_version_is_approved_only_once(sign_in, db, users, monkeypatch):
    """Two reviewers at once. For the second one the draft is gone already."""
    _give_role(db, users["mentor2"], "reviewer")
    meera, daniel, tomas = sign_in("mentor1"), sign_in("reviewer"), sign_in("mentor2")
    article = _approved(sign_in)
    sent = _submit(meera, _revise(meera, article, **SECOND))
    won, lost = _at_once(
        monkeypatch,
        db,
        (articles, "_record"),
        lambda: _decide(daniel, sent),
        lambda: _decide(tomas, sent),
    )
    assert (won.status_code, won.json()["version"]) == (200, 2)
    assert _error(lost) == (404, "NOT_FOUND")
    assert [item["version"] for item in _versions(meera, article).json()] == [2, 1]
    assert len(_open(meera, article).json()["reviews"]) == 2


@pytest.mark.parametrize("wider", [True, False])
def test_the_readers_change_only_when_a_new_version_is_approved(sign_in, db, wider):
    for_team, for_all = _payments(db), FORM["access"]
    old, new = (for_team, for_all) if wider else (for_all, for_team)
    people = {"team": {"junior1"}, "organisation": {"junior1", "junior2"}}
    article, meera = _approved(sign_in, access=old), sign_in("mentor1")
    sent = _submit(meera, _revise(meera, article, access=new))

    def reached() -> tuple[set[str], set[str]]:
        """The juniors who can open the article, and those whose answers use it."""
        names = people["organisation"]
        return _readers(sign_in, article) & names, _gets_answers(sign_in, sorted(names))

    assert reached() == (people[old["scope"]], people[old["scope"]])
    assert _decide(sign_in("reviewer"), sent).status_code == 200
    assert reached() == (people[new["scope"]], people[new["scope"]])


@pytest.mark.parametrize("document_first", [True, False])
def test_a_related_document_is_replaced_while_a_new_version_is_approved(
    sign_in,
    documents,  # noqa: F811
    db,
    monkeypatch,
    document_first,
):
    """The article must not be left with the archived document, and nobody waits for ever."""
    admin, meera, reviewer = sign_in("admin"), sign_in("mentor1"), sign_in("reviewer")
    related = {"related_source_ids": [documents["all"]]}
    article = _approved(sign_in, **related)
    sent = _submit(meera, _revise(meera, article, **related))
    newer = _new_edition(admin, documents["all"], "The second edition.")
    both = [
        ((knowledge, "_relate_to_newer"), lambda: _approve(admin, newer)),
        ((article_form, "copy_documents"), lambda: _decide(reviewer, sent)),
    ]
    (stop, first), (_, second) = both if document_first else reversed(both)
    answers = _at_once(monkeypatch, db, stop, first, second)
    assert [answer.status_code for answer in answers] == [200, 200]
    assert _links(db, article) == [newer]


# --- Slice 4.4: what people see of it ----------------------------------------------------------


def test_only_people_who_may_open_a_new_version_hear_of_it(sign_in, db, users):
    article = _approved(sign_in, access=_payments(db))
    meera, tomas, reviewer = sign_in("mentor1"), sign_in("mentor2"), sign_in("reviewer")

    def next_version() -> dict[str, str | None]:
        """What the page of the article says to each of these people."""
        found = {}
        for name in ("mentor1", "reviewer", "admin", "junior1"):
            link = _open(sign_in(name), article).json()["next_version"]
            found[name] = link and link["status"]
        return found

    nobody = {"mentor1": None, "reviewer": None, "admin": None, "junior1": None}
    assert next_version() == nobody
    version = _revise(meera, article, **_owner(users, "mentor2"), access=_payments(db))
    assert next_version() == nobody | {"mentor1": "draft"}
    # Tomas looks after the new version, but is not in Payments and cannot open the article.
    assert _open(tomas, version).json()["revises"] is None
    assert _open(tomas, article).status_code == _versions(tomas, article).status_code == 404

    sent = _submit(tomas, version)
    waits = nobody | {"mentor1": "pending_review", "reviewer": "pending_review"}
    assert next_version() == waits
    assert [(item["is_new_version"], item["version"]) for item in _queue(reviewer)] == [(True, 2)]
    link = {"id": article["id"], "title": article["title"], "status": "approved"}
    assert _open(reviewer, version).json()["revises"] == link
    _decide(reviewer, sent, "changes_requested", "Too long.")
    assert next_version() == nobody | {"mentor1": "draft"}
    assert _open(meera, article).json()["next_version"]["changes_requested"] is True


def test_the_texts_of_all_versions_are_for_those_who_look_after_the_article(sign_in, db, users):
    """Everybody else who may open it sees what changed, when, and by whom."""
    article = _approved(sign_in, access=_payments(db))
    owner, team = _owner(users, "mentor2"), {"access": _payments(db)}
    draft = _revise(sign_in("mentor1"), article, **owner, **team)
    edited = _edit(sign_in("mentor2"), draft, **SECOND, **owner, **team).json()
    live = _decide(sign_in("reviewer"), _submit(sign_in("mentor2"), edited)).json()

    for name in ("mentor1", "mentor2", "reviewer", "admin"):
        found = _versions(sign_in(name), article).json()
        assert [(item["version"], item["summary"], item["body_markdown"]) for item in found] == [
            (2, SECOND["summary"], SECOND["body_markdown"]),
            (1, FORM["summary"], FORM["body_markdown"].strip()),
        ], name
    found = _versions(sign_in("junior1"), article).json()
    assert [(item["summary"], item["body_markdown"]) for item in found] == [(None, None)] * 2
    assert [item["change_summary"] for item in found] == [SECOND["change_summary"], None]
    assert [item["changed_by"]["name"] for item in found] == ["Tomas Silva", "Meera Iyer"]
    assert [item["approved_by"]["name"] for item in found] == ["Daniel Okafor"] * 2
    approved_at = [item["approved_at"] for item in found]
    assert approved_at == [live["published_at"], article["published_at"]]
    assert _versions(sign_in("junior2"), article).status_code == 404


def test_new_readers_learn_nothing_of_a_text_that_was_not_for_them(sign_in, db):
    """Version 1 was only for Payments. It can name a customer, also in its title."""
    article = _approved(sign_in, access=_payments(db))
    _revised(sign_in, article, **SECOND)  # for everybody
    history = _versions(sign_in("junior2"), article)
    assert [item["version"] for item in history.json()] == [2, 1]
    for words in (FORM["title"], FORM["summary"], CODE):
        assert words not in history.text


def test_a_new_version_still_belongs_to_the_ticket_of_its_article(sign_in):
    article, meera = _article(sign_in), sign_in("mentor1")
    ticket = _open(meera, article).json()["source_ticket"]
    version = _revise(meera, article, **SECOND)
    assert version["source_ticket"] == ticket

    def on_the_ticket() -> dict:
        return meera.get(f"{TICKETS}/{ticket['id']}").json()["article"]

    link = {"id": article["id"], "title": FORM["title"], "status": "approved"}
    assert on_the_ticket() == link
    assert _decide(sign_in("reviewer"), _submit(meera, version)).status_code == 200
    assert on_the_ticket() == link | {"title": SECOND["title"]}
    assert _open(meera, article).json()["source_ticket"] == ticket


# --- What is left behind -----------------------------------------------------------------------


def test_the_audit_log_follows_a_new_version_without_its_words(sign_in, db):
    meera, reviewer, article = sign_in("mentor1"), sign_in("reviewer"), _approved(sign_in)
    version = _revise(meera, article, **SECOND, tags=["confidential-name"])
    words = ("changes_requested", "A secret remark.")
    back = _decide(reviewer, _submit(meera, version), *words).json()
    sent = _submit(meera, _edit(meera, back, **SECOND).json())
    assert _decide(reviewer, sent, comments="Another secret remark.").status_code == 200

    entries = db.scalars(
        select(AuditLog).where(AuditLog.action.like("article.%")).order_by(AuditLog.created_at)
    ).all()[3:]  # after the first approval
    steps = [(entry.action.removeprefix("article."), str(entry.entity_id)) for entry in entries]
    assert steps == [
        ("version_created", version["id"]),
        ("submitted", version["id"]),
        ("changes_requested", version["id"]),
        ("updated", version["id"]),
        ("submitted", version["id"]),
        ("approved", article["id"]),
    ]
    facts = [entry.metadata_json for entry in entries]
    owned = {"owner": article["owner"]["id"], "scope": "organisation"}
    assert facts[0] == owned | {"article": article["id"], "version": 2}
    assert [set(facts[step]) for step in (2, 5)] == [{"review", "version", "scope"}] * 2
    assert (facts[2]["version"], facts[5]["version"]) == (2, 2)
    written = str(facts).lower()
    for secret in ("secret", "cache", "command", "confidential", NEW_CODE.lower()):
        assert secret not in written


def test_existing_articles_survive_the_migrations_for_reviews_and_versions(empty_database):  # noqa: F811
    """Migrations 0020 and 0021: an approved text becomes version 1. The way back keeps it, and
    removes only what the earlier database has no place for."""
    db, approved_at = empty_database, datetime(2026, 12, 1, 10, tzinfo=UTC)
    ids = {name: uuid.uuid4() for name in ("user", "approved", "draft", "new", "other")}
    add = """INSERT INTO knowledge_articles
        (id, title, summary, body_markdown, author_user_id, owner_user_id, status{columns})
        VALUES (:{id}, '{id}', 'S', 'B', :user, :user, '{status}'{values})"""
    version = {"columns": ", revises_id, changed_by_user_id", "values": ", :approved, :user"}

    def run(statement: str):
        return db.execute(text(statement), ids | {"approved_at": approved_at})

    def versions() -> list[tuple]:
        found = run("""SELECT article_id, version_number, title, body_markdown, change_summary,
            changed_by_user_id, approved_by, created_at FROM knowledge_article_versions""")
        return [tuple(row) for row in found]

    _move(db, "0019")
    run(_ADD[0])
    approval = {"columns": ", published_at, approved_by", "values": ", :approved_at, :user"}
    run(add.format(id="approved", status="approved", **approval))
    run(add.format(id="draft", status="draft", columns="", values=""))
    db.commit()

    _move(db, "0021")
    first = (ids["approved"], 1, "approved", "B", None, ids["user"], ids["user"], approved_at)
    assert versions() == [first]
    run(add.format(id="new", status="pending_review", **version))
    run("""INSERT INTO notifications
        (id, recipient_user_id, type, title, body, target_type, target_id)
        VALUES (:other, :user, 'article_submitted', 'T', 'B', 'article', :new)""")
    run("""INSERT INTO notification_preferences (user_id, preference_key, enabled)
        VALUES (:user, 'article_reviewed', false)""")
    db.commit()
    for refused in (
        add.format(id="other", status="draft", **version),  # a second new version
        "UPDATE knowledge_articles SET status = 'approved' WHERE id = :new",  # in use twice
    ):
        with pytest.raises(IntegrityError):
            run(refused)
        db.rollback()

    _move(db, "0019", up=False)
    kept = run("SELECT title, status FROM knowledge_articles ORDER BY title")
    assert [tuple(row) for row in kept] == [("approved", "approved"), ("draft", "draft")]
    assert run("SELECT count(*) FROM notifications").scalar() == 0
    assert run("SELECT count(*) FROM notification_preferences").scalar() == 0
    _move(db, "head")
    assert versions() == [first]
