"""Slice 4.6: ratings, reports, usage, and taking an article out of use."""

import re
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select

from app.models import (
    ArticleFeedback,
    ArticleFlag,
    ArticleUsageEvent,
    AuditLog,
    Notification,
)
from app.services import registry
from app.services.ai.fake_provider import FakeProvider
from tests.conftest import ask
from tests.test_article_editor import (
    _approved,
    _draft,
    _gets_answers,
    _open,
    _payments,
    _readers,
    _submit,
)
from tests.test_articles import (
    FORM,
    QUESTION,
    URL,
    _count,
    _decide,
    _error,
    _send,
    _set,
)

COMMENT = "The command has a new name since November."
REASON = "The runner was replaced."


# --- Helpers -----------------------------------------------------------------------------------


def _rate(client, article: dict, helpful: bool, comment: str | None = None):
    url = f"{URL}/{article['id']}/feedback"
    return client.post(url, json={"helpful": helpful, "comment": comment})


def _flag(client, article: dict, reason: str = "outdated", comment: str = COMMENT):
    return client.post(f"{URL}/{article['id']}/flag", json={"reason": reason, "comment": comment})


def _close_flags(client, article: dict, *ids: str):
    return client.post(f"{URL}/{article['id']}/close-flags", json={"flag_ids": list(ids)})


def _archive(client, article: dict, reason: str | None = REASON):
    body = {"reason": reason, "seen_updated_at": article["updated_at"]}
    return client.post(f"{URL}/{article['id']}/archive", json=body)


def _restore(client, article: dict):
    return client.post(f"{URL}/{article['id']}/restore")


def _reported(client) -> list[tuple[str, int]]:
    page = client.get(URL, params={"view": "reported"}).json()
    return [(article["id"], article["open_flags"]) for article in page["items"]]


def _new_version(client, article: dict, **fields):
    seen = {
        "seen_updated_at": article["updated_at"],
        "seen_source_ids": [item["id"] for item in article["related_documents"]],
    }
    body = FORM | seen | {"change_summary": "The new command"} | fields
    return client.post(f"{URL}/{article['id']}/versions", json=body)


# --- The Done-when line ------------------------------------------------------------------------


def test_a_reported_article_reaches_the_reviewers_and_an_archived_one_leaves_the_ai(sign_in):
    """Done when: a flagged article reaches the reviewer queue, and archiving removes it from the
    next AI answer."""
    article = _approved(sign_in)
    junior, reviewer = sign_in("junior2"), sign_in("reviewer")
    assert _reported(reviewer) == []
    assert _flag(junior, article).status_code == 201
    assert _reported(reviewer) == [(article["id"], 1)]
    assert _gets_answers(sign_in, ["junior1", "junior2"]) == {"junior1", "junior2"}

    archived = _archive(reviewer, _open(reviewer, article).json())
    assert archived.status_code == 200, archived.text
    assert (archived.json()["status"], archived.json()["search_state"]) == ("archived", None)
    assert _gets_answers(sign_in) == set()
    assert _reported(reviewer) == [], "nothing is left to do"
    # Only the people who look after it can still open it. Readers find no trace of it.
    assert _readers(sign_in, article) == {"mentor1", "reviewer", "admin"}
    assert junior.get(URL).json()["total"] == junior.get(f"{URL}/topics").json()["total"] == 0

    restored = _restore(reviewer, article)
    assert restored.status_code == 200, restored.text
    assert (restored.json()["status"], restored.json()["search_state"]) == ("approved", "ready")
    assert _gets_answers(sign_in, ["junior2"]) == {"junior2"}
    assert _open(junior, article).status_code == 200


# --- Ratings -----------------------------------------------------------------------------------


def test_readers_rate_an_article_and_can_change_their_mind(sign_in, db):
    article = _approved(sign_in)
    junior = sign_in("junior2")
    assert _open(junior, article).json()["own_feedback"] is None
    first = _rate(junior, article, False, "  Step 2 is missing.  ").json()
    assert first["own_feedback"] == {"helpful": False, "comment": "Step 2 is missing."}
    again = _rate(junior, article, True, "Kept only for the other choice").json()
    assert again["own_feedback"] == {"helpful": True, "comment": None}
    assert _count(db, ArticleFeedback) == 1
    assert _rate(sign_in("junior1"), article, False, "Too short.").status_code == 200

    quality = _open(sign_in("mentor1"), article).json()["quality"]
    assert (quality["helpful"], quality["not_helpful"]) == (1, 1)
    assert [item["comment"] for item in quality["comments"]] == ["Too short."]
    assert set(quality["comments"][0]) == {"comment", "created_at"}, "nobody is named"


def test_only_readers_rate_or_report(sign_in, users):
    """The author and the owner write a new version instead."""
    article = _approved(sign_in, owner_user_id=str(users["mentor2"].id))
    for name in ("mentor1", "mentor2"):
        client = sign_in(name)
        assert _rate(client, article, True).status_code == 403, name
        assert _flag(client, article).status_code == 403, name
        assert not {"rate", "flag"} & set(_open(client, article).json()["allowed_actions"])
    assert {"rate", "flag"} <= set(_open(sign_in("junior2"), article).json()["allowed_actions"])


def test_an_article_that_is_not_open_to_you_cannot_be_rated_or_reported(sign_in, db):
    for_payments = _approved(sign_in, access=_payments(db))
    junior, reviewer = sign_in("junior2"), sign_in("reviewer")
    for request in (_rate(junior, for_payments, True), _flag(junior, for_payments)):
        assert request.status_code == 404
    assert junior.post(f"{URL}/{for_payments['id']}/views").status_code == 404
    meera = sign_in("mentor1")
    waiting = _submit(meera, _draft(meera))
    for request in (_rate(reviewer, waiting, True), _flag(reviewer, waiting)):
        assert _error(request) == (409, "INVALID_ARTICLE_STATUS")


def test_two_ratings_of_one_person_at_once(sign_in, db):
    article = _approved(sign_in)
    tabs = [sign_in("junior2") for _ in range(4)]
    with ThreadPoolExecutor(4) as pool:
        saved = list(pool.map(lambda tab: _rate(tab, article, True).status_code, tabs))
    assert saved == [200] * 4
    assert _count(db, ArticleFeedback) == 1


def test_a_new_version_is_rated_again(sign_in, db):
    article = _approved(sign_in)
    meera, junior, reviewer = sign_in("mentor1"), sign_in("junior2"), sign_in("reviewer")
    _rate(junior, article, False, "Outdated command.")
    version = _new_version(meera, _open(meera, article).json())
    assert version.status_code == 201, version.text
    assert _decide(reviewer, _submit(meera, version.json())).status_code == 200
    assert _open(junior, article).json()["own_feedback"] is None
    quality = _open(meera, article).json()["quality"]
    assert (quality["helpful"], quality["not_helpful"], quality["comments"]) == (0, 0, [])
    _rate(junior, article, True)
    assert _open(meera, article).json()["quality"]["helpful"] == 1


# --- Reports -----------------------------------------------------------------------------------


def test_a_report_is_anonymous_for_the_people_who_look_after_the_article(sign_in, users):
    article = _approved(sign_in)
    junior, other = sign_in("junior2"), sign_in("junior1")
    own = _flag(junior, article, "incorrect").json()
    assert (own["own_flag"]["reason"], own["own_flag"]["comment"]) == ("incorrect", COMMENT)
    assert "flag" not in own["allowed_actions"], "one open report is enough"
    assert _error(_flag(junior, article)) == (409, "ALREADY_REPORTED")
    seen = _open(other, article).json()
    assert (seen["own_flag"], seen["open_flags"], seen["quality"]) == (None, [], None)
    assert _flag(other, article, comment="It names the old server.").status_code == 201

    for name in ("mentor1", "reviewer", "admin"):
        response = _open(sign_in(name), article)
        flags = response.json()["open_flags"]
        assert [(flag["reason"], flag["comment"], flag["version"]) for flag in flags] == [
            ("incorrect", COMMENT, 1),
            ("outdated", "It names the old server.", 1),
        ], name
        assert users["junior2"].name not in response.text
        assert str(users["junior2"].id) not in response.text


@pytest.mark.parametrize(
    "body",
    [
        {"reason": "outdated"},
        {"reason": "outdated", "comment": "  "},
        {"reason": "outdated", "comment": "x" * 1001},
        {"reason": "boring", "comment": COMMENT},
    ],
)
def test_a_report_says_what_is_wrong(sign_in, body):
    article = _approved(sign_in)
    assert sign_in("junior2").post(f"{URL}/{article['id']}/flag", json=body).status_code == 422


def test_a_reviewer_closes_only_the_reports_that_they_read(sign_in, db):
    article = _approved(sign_in)
    junior, reviewer = sign_in("junior2"), sign_in("reviewer")
    _flag(junior, article)
    read = _open(reviewer, article).json()
    _flag(sign_in("junior1"), article, comment="This came in later.")
    closed = _close_flags(reviewer, article, read["open_flags"][0]["id"])
    assert [flag["comment"] for flag in closed.json()["open_flags"]] == ["This came in later."]
    assert _reported(reviewer) == [(article["id"], 1)]
    flag = db.scalars(select(ArticleFlag).where(ArticleFlag.status == "closed")).one()
    assert flag.closed_by_user_id and flag.closed_at
    # The article can get worse again, so the same person can report it again.
    assert _open(junior, article).json()["own_flag"] is None
    assert _flag(junior, article, comment="It is wrong again.").status_code == 201
    assert _reported(reviewer) == [(article["id"], 2)]


def test_who_may_close_reports(sign_in):
    """Only a reviewer who did not write the article (D16). The author writes a new version."""
    by_mentor = _approved(sign_in)
    _flag(sign_in("junior2"), by_mentor)
    id_ = _open(sign_in("reviewer"), by_mentor).json()["open_flags"][0]["id"]
    for name in ("junior1", "mentor1", "admin"):
        assert _close_flags(sign_in(name), by_mentor, id_).status_code == 403, name
    assert _close_flags(sign_in("reviewer"), by_mentor).status_code == 422, "name at least one"


def test_a_reviewer_cannot_close_reports_about_their_own_article(sign_in, db):
    reviewer = sign_in("reviewer")
    own = _draft(reviewer)
    _set(db, own, status="approved", published_at=own["created_at"])
    _flag(sign_in("junior2"), own)
    seen = _open(reviewer, own).json()
    assert len(seen["open_flags"]) == 1
    assert "close_flags" not in seen["allowed_actions"]
    assert _close_flags(reviewer, own, seen["open_flags"][0]["id"]).status_code == 403


def test_a_new_version_answers_the_reports(sign_in):
    article = _approved(sign_in)
    meera, reviewer = sign_in("mentor1"), sign_in("reviewer")
    _flag(sign_in("junior2"), article)
    version = _new_version(meera, _open(meera, article).json()).json()
    assert _reported(reviewer) == [(article["id"], 1)], "not before it is approved"
    _decide(reviewer, _submit(meera, version))
    assert _reported(reviewer) == []
    assert _open(meera, article).json()["open_flags"] == []


def test_the_longest_waiting_report_comes_first(sign_in):
    first, second = _approved(sign_in, title="First"), _approved(sign_in, title="Second")
    junior, reviewer = sign_in("junior2"), sign_in("reviewer")
    _flag(junior, second)
    _flag(junior, first)
    _flag(sign_in("junior1"), second)
    assert _reported(reviewer) == [(second["id"], 2), (first["id"], 1)]


# --- Archive and restore -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "archives", "restores"),
    [
        ("mentor1", 200, 403),  # the author: a reviewer may have archived it
        ("mentor2", 403, 403),
        ("junior2", 403, 403),
        ("reviewer", 200, 200),
        ("admin", 200, 200),
    ],
)
def test_who_may_archive_and_restore(sign_in, db, name, archives, restores):
    article = _approved(sign_in)
    client = sign_in(name)
    assert ("archive" in _open(client, article).json()["allowed_actions"]) == (archives == 200)
    response = _archive(client, article)
    assert response.status_code == archives
    _set(db, article, status="archived")
    assert _restore(client, article).status_code == restores


def test_archiving_needs_a_reason_and_the_text_that_was_read(sign_in):
    article = _approved(sign_in)
    reviewer = sign_in("reviewer")
    for reason in (None, "", "  ", "x" * 2001):
        assert _archive(reviewer, article, reason).status_code == 422
    stale = article | {"updated_at": article["created_at"]}
    assert _error(_archive(reviewer, stale)) == (409, "ARTICLE_CHANGED")
    archived = _archive(reviewer, article).json()
    assert _error(_archive(reviewer, archived)) == (409, "INVALID_ARTICLE_STATUS")
    assert _error(_rate(reviewer, archived, True)) == (409, "INVALID_ARTICLE_STATUS")


def test_only_an_archived_article_can_be_restored(sign_in):
    article = _approved(sign_in)
    assert _error(_restore(sign_in("reviewer"), article)) == (409, "INVALID_ARTICLE_STATUS")


def test_the_history_says_who_archived_it_and_why(sign_in):
    article = _approved(sign_in)
    reviewer = sign_in("reviewer")
    _archive(reviewer, article)
    _restore(reviewer, article)
    reviews = _open(sign_in("mentor1"), article).json()["reviews"]
    assert [(item["decision"], item["comments"]) for item in reviews] == [
        ("restored", None),
        ("archived", REASON),
        ("approved", None),
    ]
    assert _open(sign_in("junior2"), article).json()["reviews"] == []


def test_the_list_of_archived_articles_is_for_the_people_who_restore_them(sign_in):
    article = _approved(sign_in)
    _archive(sign_in("mentor1"), article)
    for name, expected in {"reviewer": 200, "admin": 200, "mentor1": 403, "junior1": 403}.items():
        response = sign_in(name).get(URL, params={"view": "archived"})
        assert response.status_code == expected, name
        if expected == 200:
            assert [item["id"] for item in response.json()["items"]] == [article["id"]]
    for name in ("junior1", "mentor1", "admin"):
        response = sign_in(name).get(URL, params={"view": "reported"})
        assert response.status_code == 403, name
    # Its author still finds it among their own.
    mine = sign_in("mentor1").get(URL, params={"view": "mine"}).json()["items"]
    assert [item["status"] for item in mine] == ["archived"]


def test_a_new_version_waits_until_its_article_is_restored(sign_in):
    article = _approved(sign_in)
    meera, reviewer = sign_in("mentor1"), sign_in("reviewer")
    draft = _new_version(meera, _open(meera, article).json()).json()
    second = _approved(sign_in, title="Another one")
    waiting = _submit(meera, _new_version(meera, _open(meera, second).json()).json())
    _archive(reviewer, _open(reviewer, article).json())
    _archive(reviewer, _open(reviewer, second).json())

    assert _error(_send(meera, draft)) == (409, "ARTICLE_ARCHIVED")
    assert _error(_decide(reviewer, waiting)) == (409, "ARTICLE_ARCHIVED")
    assert _decide(reviewer, waiting, "rejected", "Not needed any more.").status_code == 200
    assert _gets_answers(sign_in, ["junior2"]) == set()
    _restore(reviewer, article)
    assert _send(meera, draft).status_code == 200


def test_an_archived_article_stays_out_when_the_worker_is_late(sign_in, db):
    """Restoring prepares it again. Until that is done, the AI does not use it."""
    article = _approved(sign_in)
    reviewer = sign_in("reviewer")
    _archive(reviewer, article)
    _restore(reviewer, article)
    _set(db, article, index_status="pending")
    assert _gets_answers(sign_in, ["junior2"]) == set()
    assert _open(reviewer, article).json()["search_state"] == "preparing"


# --- Usage -------------------------------------------------------------------------------------


def test_views_and_citations_are_counted_without_names(sign_in, db):
    article = _approved(sign_in)
    meera, junior = sign_in("mentor1"), sign_in("junior2")
    for client in (junior, junior, sign_in("junior1"), meera):
        assert client.post(f"{URL}/{article['id']}/views").status_code == 204
    ask(junior, QUESTION)
    quality = _open(meera, article).json()["quality"]
    assert (quality["views"], quality["citations"]) == (3, 1), "the author is not a reader"
    columns = {column.name for column in ArticleUsageEvent.__table__.columns}
    assert columns == {"id", "article_id", "kind", "created_at"}


class CitesAll(FakeProvider):
    """Like a real model, it can name several passages of one article in an answer."""

    @staticmethod
    def _answer(prompt):
        labels = re.findall(r'<document id="(S\d+)"', prompt)
        marks = " ".join(f"[{label}]" for label in labels)
        answer = {"answer": f"Clear the cache. {marks}", "source_ids": labels}
        return FakeProvider._answer(prompt) | answer


def test_an_answer_counts_once_and_only_when_it_cites_the_article(sign_in, db, add_document):
    add_document()
    long = "\n\n".join(
        f"## Part {n}\n\nThe shared build cache of the runner. {n}" for n in range(4)
    )
    article = _approved(sign_in, body_markdown=long)
    junior = sign_in("junior2")
    with registry.override(llm=CitesAll()):
        sources = ask(junior, QUESTION)["reply"]["sources"]
    assert [source["article_id"] for source in sources].count(article["id"]) > 1
    assert _count(db, ArticleUsageEvent) == 1
    # One answer from a document, and one without any source.
    for question, cites in (("How do I undo the last commit?", True), ("What is a fax?", False)):
        sources = ask(junior, question)["reply"]["sources"]
        assert [bool(source["source_id"]) for source in sources] == ([True] if cites else [])
    assert _count(db, ArticleUsageEvent) == 1


def test_an_archived_or_waiting_article_counts_no_views(sign_in, db):
    article = _approved(sign_in)
    reviewer = sign_in("reviewer")
    _archive(reviewer, article)
    assert reviewer.post(f"{URL}/{article['id']}/views").status_code == 204
    assert _count(db, ArticleUsageEvent) == 0


# --- Who is told, and what is left behind ------------------------------------------------------


def _told(db, type_: str) -> list[tuple[uuid.UUID, str]]:
    db.rollback()
    rows = db.scalars(select(Notification).where(Notification.type == type_))
    return [(item.recipient_user_id, item.body) for item in rows]


def test_the_owner_and_the_reviewers_are_told_about_a_report(sign_in, db, users):
    article = _approved(sign_in, owner_user_id=str(users["mentor2"].id))
    _flag(sign_in("junior2"), article)
    body = f"A reader reported “{article['title']}” as outdated."
    told = {users["mentor2"].id, users["reviewer"].id}
    assert dict(_told(db, "article_flagged")) == dict.fromkeys(told, body)


def test_a_reviewer_who_owns_the_article_is_told_once_and_the_reporter_never(sign_in, db, users):
    article = _approved(sign_in)
    reviewer = sign_in("reviewer")
    _flag(reviewer, article)
    assert [person for person, _ in _told(db, "article_flagged")] == [users["mentor1"].id]


def test_the_author_is_told_when_the_article_is_archived_or_restored(sign_in, db, users):
    article = _approved(sign_in)
    reviewer = sign_in("reviewer")
    _archive(reviewer, article)
    _restore(reviewer, article)
    by, title = users["reviewer"].name, article["title"]
    about = [body for person, body in _told(db, "article_reviewed")]
    assert about == [f"{by} {what} “{title}”." for what in ("approved", "archived", "restored")]
    assert {person for person, _ in _told(db, "article_reviewed")} == {users["mentor1"].id}


def test_comments_and_reasons_are_never_in_notifications_or_the_audit_log(sign_in, db):
    article = _approved(sign_in)
    junior, reviewer = sign_in("junior2"), sign_in("reviewer")
    _rate(junior, article, False, "Secret rating")
    _flag(junior, article, comment="Secret report")
    flag = _open(reviewer, article).json()["open_flags"][0]["id"]
    _close_flags(reviewer, article, flag)
    _archive(reviewer, _open(reviewer, article).json(), "Secret reason")
    _restore(reviewer, article)

    entries = db.scalars(select(AuditLog).order_by(AuditLog.created_at)).all()
    written = [entry.action for entry in entries if entry.action.startswith("article.")]
    assert written[-4:] == [
        "article.flagged",
        "article.flags_closed",
        "article.archived",
        "article.restored",
    ]
    texts = [str(entry.metadata_json) for entry in entries]
    texts += [item.title + item.body for item in db.scalars(select(Notification))]
    assert "secret" not in " ".join(texts).lower()
