"""Slice 2.11: exact terms such as error codes are found word for word, within the access rules."""

from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.core.config import get_settings
from app.models import KnowledgeSource, Team, utcnow
from app.services import registry
from app.services.rag.keywords import exact_terms
from app.services.rag.retrieval import ANYONE, retrieve, viewer_of
from tests.conftest import ask
from tests.test_follow_ups import Recording

URL = "/api/v1/knowledge/sources"

# Short sections that differ only in their code, which vector search cannot tell apart.
CODES = b"""# Pipeline error codes

## CI-E101

The lockfile does not match. Run npm install and commit the lockfile.

## CI-E221

Coverage fell below the limit. Add tests for the new code.

## CI-E402

Staging deploys pause from 18:00 to 19:00 for backups. Try again later.
""" + b"\n".join(
    f"## CI-E{n}\n\nA pipeline step failed. Read the job log and try again.\n".encode()
    for n in range(500, 520)
)


@pytest.mark.parametrize(
    ("question", "terms"),
    [
        ("My pipeline failed with CI-E221. What now?", ["CI-E221"]),
        ("Why does the API return 401?", ["401"]),
        ("git push --force-with-lease is refused", ["--force-with-lease"]),
        (
            "ECONNREFUSED with ERR_TIMEOUT in package.json",
            ["ECONNREFUSED", "ERR_TIMEOUT", "package.json"],
        ),
        ("Run `git reset --soft HEAD~1` please", ["git reset --soft HEAD~1"]),
        ("How do I name a branch for a bug fix?", []),
        ("How do I undo that follow-up, e.g. the commit?", []),
        ("I have 2 questions about the API", []),
    ],
)
def test_exact_terms_are_codes_commands_and_names_not_ordinary_words(question, terms):
    assert exact_terms(question) == terms


def test_a_question_with_an_error_code_finds_the_passage_with_that_code(add_document, db):
    add_document(CODES, "ci-codes.md")
    found = retrieve(db, "What does CI-E221 mean?", viewer=ANYONE)
    assert found, "nothing found"
    # The code is the section heading, which the chunk keeps as its location.
    assert found[0].location == "CI-E221"
    assert found[0].exact_match
    # Found by its code, so it counts as relevant even if its meaning is not close.
    assert found[0].score >= get_settings().ai_min_relevance


def test_without_exact_terms_the_search_is_unchanged(add_document, db):
    add_document()
    found = retrieve(db, "How do I undo the last commit and keep the changes?", viewer=ANYONE)
    assert found
    assert not any(chunk.exact_match for chunk in found)


def test_an_unknown_code_finds_no_exact_match(add_document, db):
    add_document(CODES, "ci-codes.md")
    found = retrieve(db, "What does CI-E999 mean?", viewer=ANYONE)
    assert not any(chunk.exact_match for chunk in found)


def test_exact_terms_are_found_only_in_documents_the_person_may_use(
    add_document, sign_in, db, users
):
    team = str(db.scalar(select(Team.id).where(Team.name == "Payments")))
    admin = sign_in("admin")
    response = admin.post(
        URL,
        files={
            "file": ("payments-codes.md", b"# Payments codes\n\n## PAY-7781\n\nCall the bank.\n")
        },
        data={"access_scope": "team", "team_ids": [team]},
    )
    source = response.json()
    admin.post(f"{URL}/{source['id']}/approve")
    unapproved = add_document(b"# Draft\n\n## PAY-7781\n\nDraft text.\n", "draft.md", approve=False)

    payments = viewer_of(users["junior1"], ["junior"])
    mobile = viewer_of(users["junior2"], ["junior"])
    found = retrieve(db, "What is PAY-7781?", viewer=payments)
    assert {chunk.source_id for chunk in found} == {source["id"]} or all(
        str(chunk.source_id) == source["id"] for chunk in found
    )
    assert all(str(chunk.source_id) != unapproved["id"] for chunk in found)
    assert retrieve(db, "What is PAY-7781?", viewer=mobile) == []


def test_exact_terms_are_not_found_in_expired_or_archived_documents(add_document, sign_in, db):
    expired = add_document(CODES, "ci-codes.md")
    assert retrieve(db, "What does CI-E221 mean?", viewer=ANYONE)

    db.execute(
        update(KnowledgeSource)
        .where(KnowledgeSource.id == expired["id"])
        .values(expires_at=utcnow() - timedelta(minutes=1))
    )
    db.commit()
    assert retrieve(db, "What does CI-E221 mean?", viewer=ANYONE) == []

    archived = add_document(b"# Codes\n\n## CI-E777\n\nRestart the runner.\n", "more-codes.md")
    assert retrieve(db, "What does CI-E777 mean?", viewer=ANYONE)
    sign_in("reviewer").delete(f"/api/v1/knowledge/sources/{archived['id']}")
    assert retrieve(db, "What does CI-E777 mean?", viewer=ANYONE) == []


def test_the_model_receives_the_passage_with_the_code(add_document, sign_in):
    add_document(CODES, "ci-codes.md")
    model = Recording()
    with registry.override(llm=model):
        ask(sign_in("junior1"), "My pipeline failed with CI-E402. How do I fix it?")
    assert "Staging deploys pause from 18:00 to 19:00" in model.prompts[-1]
