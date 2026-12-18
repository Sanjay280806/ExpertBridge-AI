"""Slice 4.5: browsing and searching the knowledge base, and the demo articles."""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app import seed
from app.demo_articles import DEMO_ARTICLES, DEMO_TAG
from app.models import Category, KnowledgeArticle, Notification, utcnow
from app.services.rag.retrieval import ANYONE, retrieve
from tests.test_article_editor import (
    _approved,
    _draft,
    _open,
    _payments,
    _submit,
    _team,
)
from tests.test_articles import CODE, URL, _decide, _set

TOPICS = f"{URL}/topics"


def _category(db, name: str = "Databases and SQL") -> str:
    return str(db.scalar(select(Category.id).where(Category.name == name)))


def _find(client, **filters) -> list[str]:
    """The titles in the order of the list. Everything fits on one page, so the total agrees."""
    response = client.get(URL, params=filters)
    assert response.status_code == 200, response.text
    page = response.json()
    assert page["total"] == len(page["items"])
    return [article["title"] for article in page["items"]]


# --- The Done-when line ------------------------------------------------------------------------


def test_a_junior_finds_only_approved_articles_that_are_open_to_them(sign_in, db):
    """Done when: a junior finds an approved article by keyword and category, and sees no draft,
    pending or other-team article in results or counts."""
    meera, reviewer = sign_in("mentor1"), sign_in("reviewer")
    category = _category(db)
    same = {"category_id": category, "tags": ["runner"]}
    open_to_all = _approved(sign_in, title="Cache for everybody", **same)
    _approved(sign_in, title="Cache for Payments", access=_payments(db), **same)
    _draft(meera, title="Cache draft", **same)
    _submit(meera, _draft(meera, title="Cache that waits", **same))
    sent = _submit(meera, _draft(meera, title="Cache that was rejected", **same))
    assert _decide(reviewer, sent, "rejected", "Wrong.").status_code == 200
    archived = _approved(sign_in, title="Cache from last year", **same)
    _set(db, archived, status="archived")

    every_way = (
        {},
        {"search": "cache"},
        {"category_id": category},
        {"tag": "runner"},
        {"search": "runner", "category_id": category, "tag": "Runner", "sort": "title"},
    )
    visible = {"junior2": ["Cache for everybody"]}
    visible["junior1"] = ["Cache for Payments", "Cache for everybody"]
    for name, titles in visible.items():
        client = sign_in(name)
        for filters in every_way:
            assert sorted(_find(client, **filters)) == titles, (name, filters)
        topics = client.get(TOPICS).json()
        assert topics["total"] == len(titles)
        counted = [(item["category"]["id"], item["articles"]) for item in topics["categories"]]
        assert counted == [(category, len(titles))]
        assert topics["tags"] == [{"name": "runner", "articles": len(titles)}]
        related = _open(client, open_to_all).json()["related_articles"]
        assert [article["title"] for article in related] == titles[:-1]


def test_a_reviewer_finds_the_articles_of_every_team(sign_in, db):
    """They look after all of them. Answers of the AI still follow the team, see
    test_article_editor.py."""
    for_payments = _approved(sign_in, access=_payments(db))
    assert _find(sign_in("reviewer")) == _find(sign_in("admin")) == [for_payments["title"]]
    assert _find(sign_in("mentor2")) == []


# --- Searching ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "search",
    [
        "cleared caches",  # other forms of the words
        "runner cac",  # the title, while somebody is still typing
        CODE.lower(),  # only in the text
        "build machines",
        "try again",  # only in the summary
        "CI CD",  # a whole tag
        '"runner cache"',
        "cache -printer",
        "  runner \n cache ",
        "run\x00ner",
        "",
    ],
)
def test_a_search_that_finds_the_article(sign_in, search):
    article = _approved(sign_in, tags=["ci cd", "pipelines"])
    assert _find(sign_in("junior2"), search=search) == [article["title"]]


@pytest.mark.parametrize(
    "search",
    ["printer", "cache printer", "cache -pipeline", "and", "%", "_", "\\", "'); --", "ci", "&|!()"],
)
def test_a_search_that_finds_nothing(sign_in, search):
    """Every word has to be in the article, and no character has a secret meaning."""
    _approved(sign_in, tags=["ci cd"])
    assert _find(sign_in("junior2"), search=search) == []


def test_the_best_match_comes_first(sign_in):
    texts = [
        ("Runner basics", "Something else.", "Restart the runner. A webhook is mentioned here."),
        ("Send a webhook again", "For payments.", "Press the button and wait."),
        ("Payments", "Every webhook of it.", "Read the page of the provider."),
    ]
    for title, summary, body in texts:
        _approved(sign_in, title=title, summary=summary, body_markdown=body)
    junior = sign_in("junior2")
    by_match = ["Send a webhook again", "Payments", "Runner basics"]
    assert _find(junior, search="webhook") == by_match
    assert _find(junior, search="webhook", sort="newest") == [
        "Payments",
        "Send a webhook again",
        "Runner basics",
    ]
    assert _find(junior, search="webhook", sort="title") == sorted(by_match)
    # Without a search there is no match to compare, so the newest comes first.
    assert _find(junior, sort="best") == _find(junior, sort="newest")


def test_pages_hold_every_article_once(sign_in, db):
    for number in range(5):
        article = _approved(sign_in, title=f"Article {number}")
        _set(db, article, published_at=utcnow().replace(microsecond=0))  # the order is not enough
    junior, found = sign_in("junior2"), []
    for offset in (0, 2, 4):
        page = junior.get(URL, params={"limit": 2, "offset": offset}).json()
        assert page["total"] == 5
        found += [article["title"] for article in page["items"]]
    assert sorted(found) == [f"Article {number}" for number in range(5)]


@pytest.mark.parametrize(
    "filters",
    [{"search": "x" * 201}, {"tag": "x" * 31}, {"view": "all"}, {"sort": "worst"}, {"limit": 0}],
)
def test_wrong_filters_are_refused(sign_in, filters):
    assert sign_in("junior2").get(URL, params=filters).status_code == 422


def test_an_unknown_category_or_tag_finds_nothing(sign_in):
    _approved(sign_in, tags=["runner"])
    junior = sign_in("junior2")
    assert _find(junior, category_id=str(uuid.uuid4())) == []
    assert _find(junior, tag="run") == [], "a filter is a whole tag"


def test_a_new_title_is_found_at_once(sign_in, db):
    """The search column belongs to the row, so it can never be behind the text."""
    article = _approved(sign_in)
    _set(db, article, title="Emptying the disk", summary="Short.", body_markdown="Other text.")
    junior = sign_in("junior2")
    assert _find(junior, search="disks") == ["Emptying the disk"]
    assert _find(junior, search="runner") == []


# --- Topics and related articles ---------------------------------------------------------------


def test_topics_name_the_most_used_tags_and_every_category(sign_in, db):
    sql, git = _category(db), _category(db, "Git and version control")
    _approved(sign_in, title="One", category_id=sql, tags=["slow", "plan"])
    _approved(sign_in, title="Two", category_id=git, tags=["slow", "branch"])
    _approved(sign_in, title="Three", category_id=git, tags=["slow"])
    _approved(sign_in, title="Four")
    topics = sign_in("junior2").get(TOPICS).json()
    assert topics["total"] == 4, "also the one without a category"
    assert [(c["category"]["name"], c["articles"]) for c in topics["categories"]] == [
        ("Databases and SQL", 1),
        ("Git and version control", 2),
    ]
    assert [(tag["name"], tag["articles"]) for tag in topics["tags"]] == [
        ("slow", 3),
        ("branch", 1),
        ("plan", 1),
    ]


def test_related_articles_share_tags_first_and_then_the_category(sign_in, db):
    sql, git = _category(db), _category(db, "Git and version control")
    article = _approved(sign_in, title="This one", category_id=sql, tags=["slow", "plan"])
    _approved(sign_in, title="Only the category", category_id=sql)
    _approved(sign_in, title="One tag", category_id=git, tags=["slow"])
    _approved(sign_in, title="Both tags", tags=["plan", "slow"])
    _approved(sign_in, title="One tag and the category", category_id=sql, tags=["plan"])
    _approved(sign_in, title="Nothing in common", category_id=git, tags=["branch"])

    related = _open(sign_in("junior2"), article).json()["related_articles"]
    assert [item["title"] for item in related] == [
        "Both tags",
        "One tag and the category",
        "One tag",
        "Only the category",
    ]
    assert set(related[0]) == {"id", "title", "status"}
    assert _open(sign_in("junior2"), related[0]).status_code == 200


def test_at_most_five_related_articles(sign_in):
    articles = [_approved(sign_in, title=f"Article {n}", tags=["runner"]) for n in range(7)]
    related = _open(sign_in("junior2"), articles[0]).json()["related_articles"]
    assert [item["title"] for item in related] == [f"Article {n}" for n in (6, 5, 4, 3, 2)]


def test_an_article_without_tags_and_category_has_no_related_ones(sign_in):
    first = _approved(sign_in, title="First")
    _approved(sign_in, title="Second")
    assert _open(sign_in("junior2"), first).json()["related_articles"] == []


# --- The demo data -----------------------------------------------------------------------------


def test_the_demo_articles(sign_in, db):
    """Several approved ones, one that waits and one draft. A second run adds nothing."""
    users = seed.seed_users(db)  # the accounts exist, and are read in this session
    assert seed.seed_articles(db, users) == len(DEMO_ARTICLES) == 7
    statuses = dict(
        db.execute(
            select(KnowledgeArticle.status, func.count()).group_by(KnowledgeArticle.status)
        ).all()
    )
    assert statuses == {"approved": 5, "pending_review": 1, "draft": 1}
    for_payments = next(demo.title for demo in DEMO_ARTICLES if demo.team == "Payments")
    open_to_payments, open_to_others = _find(sign_in("junior1")), _find(sign_in("junior2"))
    assert set(open_to_payments) - set(open_to_others) == {for_payments}
    assert len(open_to_others) == 4
    assert sign_in("reviewer").get(URL, params={"view": "review"}).json()["total"] == 1
    topics = sign_in("junior1").get(TOPICS).json()
    assert topics["tags"][0] == {"name": DEMO_TAG, "articles": 5}
    assert len(topics["categories"]) >= 3, "there is something to browse"

    # Only the article that waits is news, and only for the reviewer.
    unread = db.scalars(select(Notification).where(Notification.read_at.is_(None))).all()
    assert [(item.type, item.recipient_user_id) for item in unread] == [
        ("article_submitted", users["reviewer"].id)
    ]

    # The title of an approved article can change, and the demo article still exists.
    changed = db.scalar(select(KnowledgeArticle).where(KnowledgeArticle.title == for_payments))
    changed.title = "Another title"
    db.commit()
    assert seed.seed_articles(db, users) == 0
    assert db.scalar(select(func.count()).select_from(KnowledgeArticle)) == 7


def test_the_ai_uses_the_approved_demo_articles(db):
    seed.seed_articles(db, seed.seed_users(db))
    waiting = next(demo for demo in DEMO_ARTICLES if demo.status == "pending_review")
    ready = next(demo for demo in DEMO_ARTICLES if demo.status == "approved" and not demo.team)
    assert retrieve(db, ready.title, viewer=ANYONE)[0].title == ready.title
    found = {chunk.title for chunk in retrieve(db, waiting.title, viewer=ANYONE)}
    assert waiting.title not in found


def test_an_article_for_a_team_shows_up_when_somebody_joins_it(sign_in, db, users):
    _approved(sign_in, access=_payments(db), title="For Payments")
    client = sign_in("junior2")
    assert _find(client) == []
    person = db.get(type(users["junior2"]), users["junior2"].id)
    person.team_id = uuid.UUID(_team(db, "Payments"))
    db.commit()
    assert _find(client) == ["For Payments"]


def test_the_newest_approval_comes_first(sign_in, db):
    old, new = _approved(sign_in, title="Old"), _approved(sign_in, title="New")
    assert _find(sign_in("junior2")) == ["New", "Old"]
    _set(db, old, published_at=utcnow() + timedelta(minutes=1))
    assert _find(sign_in("junior2")) == ["Old", "New"]
    assert new["published_at"]
