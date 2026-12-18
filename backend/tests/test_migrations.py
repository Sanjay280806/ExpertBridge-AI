"""The test database is created by the real migrations (see conftest.py)."""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import IntegrityError

from tests.conftest import _BASE_URL

_INI = str(Path(__file__).parent.parent / "alembic.ini")


def test_migrations_create_exactly_what_the_models_describe():
    # Raises an error if a model was changed without a new migration.
    command.check(Config(_INI))


@pytest.fixture
def empty_database() -> Iterator[Connection]:
    """A database of its own, so that the other tests keep theirs."""
    name = f"expertbridge_migration_{uuid.uuid4().hex[:8]}"
    admin = create_engine(_BASE_URL.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    engine = create_engine(_BASE_URL.set(database=name))
    with engine.connect() as connection:
        yield connection
    engine.dispose()
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
    admin.dispose()


def _move(connection: Connection, revision: str, *, up: bool = True) -> None:
    config = Config(_INI)
    config.attributes["connection"] = connection
    (command.upgrade if up else command.downgrade)(config, revision)
    connection.commit()


_ADD = [
    "INSERT INTO users (id, name, email, password_hash) VALUES (:user, 'A', 'a@example.test', 'x')",
    """INSERT INTO knowledge_sources
        (id, title, file_name, storage_key, mime_type, file_size, checksum, owner_user_id)
        VALUES (:source, 'Guide', 'guide.md', 'k', 'text/markdown', 1, 'c', :user)""",
    """INSERT INTO knowledge_chunks (id, knowledge_source_id, chunk_index, content, vector_id)
        VALUES (:chunk, :source, 0, 'An old passage', 'v')""",
    "INSERT INTO conversations (id, owner_user_id, title) VALUES (:conversation, :user, 'T')",
    """INSERT INTO messages (id, conversation_id, sender_type, content)
        VALUES (:message, :conversation, 'assistant', 'Yes [S1].')""",
    """INSERT INTO message_sources
        (id, message_id, knowledge_source_id, chunk_id, citation_number, source_title, excerpt)
        VALUES (:citation, :message, :source, :chunk, 1, 'Guide', 'An old passage')""",
]


def test_existing_passages_survive_the_migration_for_articles(empty_database):
    """Migration 0018 gives passages a second kind of parent, and can take it away again."""
    db = empty_database
    names = ("user", "source", "chunk", "conversation", "message", "citation", "article", "other")
    ids = {name: uuid.uuid4() for name in names}

    def unchanged() -> None:
        chunk = "SELECT id, knowledge_source_id, content FROM knowledge_chunks WHERE id = :chunk"
        assert db.execute(text(chunk), ids).one() == (ids["chunk"], ids["source"], "An old passage")
        cited = "SELECT knowledge_source_id, chunk_id, excerpt FROM message_sources"
        assert db.execute(text(cited)).one() == (ids["source"], ids["chunk"], "An old passage")

    _move(db, "0017")
    for statement in _ADD:
        db.execute(text(statement), ids)
    db.commit()

    _move(db, "0018")
    unchanged()
    article = """INSERT INTO knowledge_articles (id, title, summary, body_markdown, author_user_id)
        VALUES (:article, 'T', 'S', 'B', :user)"""
    passage = """INSERT INTO knowledge_chunks
        (id, knowledge_article_id, article_version, chunk_index, content, vector_id)
        VALUES (:other, :article, 1, 0, 'A new passage', 'w')"""
    db.execute(text(article), ids)
    db.execute(text(passage), ids)
    db.commit()
    with pytest.raises(IntegrityError):  # one of the two parents may be empty, but not both
        db.execute(text("UPDATE knowledge_chunks SET knowledge_source_id = NULL"))
    db.rollback()

    _move(db, "0017", up=False)
    unchanged()
    assert db.execute(text("SELECT count(*) FROM knowledge_chunks")).scalar() == 1
    _move(db, "head")
    unchanged()


def test_articles_and_document_access_survive_the_migration_for_the_editor(empty_database):
    """Migration 0019: authors own their articles, and document grants stay as they were."""
    db = empty_database
    names = ("user", "source", "article", "department", "team", "grant", "other")
    ids = {name: uuid.uuid4() for name in names}

    def run(statement: str):
        return db.execute(text(statement), ids)

    def grants() -> list[tuple]:
        found = run("SELECT id, knowledge_source_id, team_id FROM knowledge_access_grants")
        return [tuple(row) for row in found]

    _move(db, "0018")
    for statement in (
        *_ADD[:2],
        """INSERT INTO knowledge_articles
            (id, title, summary, body_markdown, author_user_id, access_scope)
            VALUES (:article, 'T', 'S', 'B', :user, 'team')""",
        "INSERT INTO departments (id, name) VALUES (:department, 'D')",
        "INSERT INTO teams (id, department_id, name) VALUES (:team, :department, 'Team')",
        """INSERT INTO knowledge_access_grants (id, knowledge_source_id, team_id)
            VALUES (:grant, :source, :team)""",
    ):
        run(statement)
    db.commit()
    of_document = [(ids["grant"], ids["source"], ids["team"])]

    _move(db, "0019")
    assert grants() == of_document
    owner = "SELECT author_user_id, owner_user_id FROM knowledge_articles"
    assert tuple(run(owner).one()) == (ids["user"], ids["user"])
    wrote = "SELECT article_id, user_id FROM article_contributors"
    assert tuple(run(wrote).one()) == (ids["article"], ids["user"])
    add = """INSERT INTO knowledge_access_grants (id, knowledge_article_id, team_id)
        VALUES ({id}, :article, :team)"""
    run(add.format(id=":other"))
    db.commit()
    for refused in (
        add.format(id="gen_random_uuid()"),  # the same team twice
        "UPDATE knowledge_access_grants SET knowledge_source_id = :source",  # two parents
        "UPDATE knowledge_access_grants SET knowledge_article_id = NULL",  # none
    ):
        with pytest.raises(IntegrityError):
            run(refused)
        db.rollback()

    _move(db, "0018", up=False)
    assert grants() == of_document, "only the grants of articles are gone"
    assert run("SELECT access_scope FROM knowledge_articles").scalar() == "team"
    _move(db, "head")
    assert grants() == of_document


def test_approved_articles_get_their_first_version(empty_database):
    """Migration 0021: the text in use becomes version 1. Going back keeps that text."""
    db = empty_database
    ids = {name: uuid.uuid4() for name in ("user", "approved", "draft", "newer")}

    def run(statement: str):
        return db.execute(text(statement), ids)

    _move(db, "0020")
    run(_ADD[0])
    add = """INSERT INTO knowledge_articles
        (id, title, summary, body_markdown, author_user_id, owner_user_id, status, approved_by,
         published_at)
        VALUES ({}, 'T', 'S', 'The text', :user, :user, {})"""
    run(add.format(":approved", "'approved', :user, '2026-01-05T10:00:00Z'"))
    run(add.format(":draft", "'draft', NULL, NULL"))
    db.commit()

    _move(db, "0021")
    versions = """SELECT article_id, version_number, body_markdown, changed_by_user_id, approved_by,
        change_summary, created_at = '2026-01-05T10:00:00Z' FROM knowledge_article_versions"""
    first = (ids["approved"], 1, "The text", ids["user"], ids["user"], None, True)
    assert [tuple(row) for row in run(versions)] == [first], "nobody approved the draft"
    run("""INSERT INTO knowledge_articles
        (id, title, summary, body_markdown, author_user_id, owner_user_id, changed_by_user_id,
         current_version, revises_id, change_summary)
        VALUES (:newer, 'T', 'S', 'A new text', :user, :user, :user, 2, :approved, 'More')""")
    db.commit()
    with pytest.raises(IntegrityError):  # its text is copied into the article instead
        run("UPDATE knowledge_articles SET status = 'approved' WHERE id = :newer")
    db.rollback()

    _move(db, "0020", up=False)
    left = {tuple(row) for row in run("SELECT id, body_markdown FROM knowledge_articles")}
    assert left == {(ids["approved"], "The text"), (ids["draft"], "The text")}
    _move(db, "head")
    assert [tuple(row) for row in run(versions)] == [first]


def test_reviews_of_reports_can_be_taken_away_again(empty_database):
    """Migration 0024: their reports wait again, and the reviews of mentors stay as they were."""
    db = empty_database
    names = ("user", "conversation", "message", "ticket", "report", "mentor", "reviewer")
    ids = {name: uuid.uuid4() for name in names}

    def run(statement: str):
        return db.execute(text(statement), ids)

    def reviews() -> set[uuid.UUID]:
        return set(run("SELECT id FROM ai_answer_reviews").scalars())

    _move(db, "0023")
    review = """INSERT INTO ai_answer_reviews
        (id, {origin}, message_id, reviewer_user_id, verdict, explanation)
        VALUES ({id}, {value}, :message, :user, 'correct', '')"""
    for statement in (
        _ADD[0],
        _ADD[3],
        _ADD[4],
        """INSERT INTO tickets (id, ticket_number, created_by_user_id, title, description)
            VALUES (:ticket, 'EB-1', :user, 'T', 'D')""",
        """INSERT INTO answer_reports (id, message_id, reporter_user_id, reason, shared_json)
            VALUES (:report, :message, :user, 'inaccurate', '{}')""",
        review.format(origin="ticket_id", id=":mentor", value=":ticket"),
    ):
        run(statement)
    db.commit()

    _move(db, "0024")
    assert reviews() == {ids["mentor"]}
    run(review.format(origin="report_id", id=":reviewer", value=":report"))
    run("UPDATE answer_reports SET status = 'closed'")
    run("""INSERT INTO notifications
        (id, recipient_user_id, type, title, body, target_type, target_id) VALUES
        (gen_random_uuid(), :user, 'answer_reviewed', 'T', 'B', 'conversation', :conversation),
        (gen_random_uuid(), :user, 'ticket_reply', 'T', 'B', 'ticket', :ticket)""")
    db.commit()
    for refused in ("report_id = NULL", "ticket_id = :ticket"):  # from nowhere, or from both
        with pytest.raises(IntegrityError):
            run(f"UPDATE ai_answer_reviews SET {refused} WHERE id = :reviewer")  # noqa: S608
        db.rollback()

    _move(db, "0023", up=False)
    assert reviews() == {ids["mentor"]}
    assert run("SELECT status FROM answer_reports").scalar() == "open"
    assert run("SELECT type FROM notifications").scalars().all() == ["ticket_reply"]
    _move(db, "head")
    assert reviews() == {ids["mentor"]}
