"""Slice 2.4: team and restricted documents are used and opened only by the people they are for."""

import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select

from app import seed
from app.models import AuditLog, KnowledgeAccessGrant, KnowledgeSource, Team
from app.services.ai.evaluation import evaluate, load_questions
from tests.conftest import ask

URL = "/api/v1/knowledge/sources"
DISPUTES = b"""# Card disputes

## Deadlines

We have 7 calendar days to respond to a new card dispute.
"""
QUESTION = "How many days do we have to respond to a card dispute?"


def _team(db, name: str) -> str:
    return str(db.scalar(select(Team.id).where(Team.name == name)))


@pytest.fixture
def team_document(sign_in, db) -> dict:
    """A Payments document. junior1 is in Payments, junior2 in Mobile apps, junior3 in no team."""
    admin = sign_in("admin")
    response = admin.post(
        URL,
        files={"file": ("disputes.md", DISPUTES)},
        data={"access_scope": "team", "team_ids": [_team(db, "Payments")]},
    )
    assert response.status_code == 201, response.text
    source = response.json()
    assert admin.post(f"{URL}/{source['id']}/approve").status_code == 200
    return source


def _reply(client) -> dict:
    return ask(client, QUESTION)["reply"]


# --- The done-when case --------------------------------------------------------------------------


def test_only_the_permitted_team_gets_an_answer(sign_in, team_document):
    allowed = _reply(sign_in("junior1"))
    assert allowed["evidence_status"] == "supported"
    assert allowed["sources"][0]["source_id"] == team_document["id"]

    for name in ("junior2", "junior3"):
        refused = _reply(sign_in(name))
        assert refused["evidence_status"] == "insufficient"
        assert refused["sources"] == []
        # No hint that the document exists: neither its title nor its words.
        assert "disputes" not in str(refused).lower()
        assert "7 calendar days" not in refused["content"]


def test_admins_get_answers_only_from_documents_shared_with_them(sign_in, team_document):
    assert _reply(sign_in("admin"))["evidence_status"] == "insufficient"


def test_team_access_shows_on_the_document(team_document):
    assert team_document["access"] == {
        "scope": "team",
        "teams": [
            {
                "id": team_document["access"]["teams"][0]["id"],
                "name": "Payments",
                "department": "Engineering",
            }
        ],
        "roles": [],
        "people": 0,
    }


def test_a_role_can_be_given_access(sign_in, team_document):
    admin = sign_in("admin")
    response = admin.put(
        f"{URL}/{team_document['id']}/access", json={"scope": "restricted", "roles": ["mentor"]}
    )
    assert response.status_code == 200, response.text
    assert response.json()["access"]["roles"] == ["mentor"]
    assert _reply(sign_in("mentor2"))["evidence_status"] == "supported"
    assert _reply(sign_in("junior1"))["evidence_status"] == "insufficient"


def test_a_single_person_can_be_given_access(sign_in, team_document, users, db):
    db.add(
        KnowledgeAccessGrant(
            knowledge_source_id=uuid.UUID(team_document["id"]), user_id=users["junior3"].id
        )
    )
    db.commit()
    assert _reply(sign_in("junior3"))["evidence_status"] == "supported"
    assert _reply(sign_in("junior2"))["evidence_status"] == "insufficient"


def test_access_change_takes_effect_on_the_next_question(sign_in, team_document, db):
    junior2 = sign_in("junior2")
    assert _reply(junior2)["evidence_status"] == "insufficient"
    sign_in("reviewer").put(f"{URL}/{team_document['id']}/access", json={"scope": "organisation"})
    assert _reply(junior2)["evidence_status"] == "supported"
    assert db.scalar(select(KnowledgeAccessGrant.id)) is None
    action = db.scalar(select(AuditLog.action).where(AuditLog.action == "document.access_changed"))
    assert action is not None


@pytest.mark.parametrize(
    "body",
    [
        {"scope": "team"},
        {"scope": "team", "roles": ["mentor"], "team_ids": []},
        {"scope": "restricted"},
        {"scope": "organisation", "roles": ["mentor"]},
        {"scope": "restricted", "roles": ["owner"]},
        {"scope": "team", "team_ids": [str(uuid.uuid4())]},
    ],
)
def test_wrong_access_choices_are_refused(sign_in, team_document, body):
    response = sign_in("admin").put(f"{URL}/{team_document['id']}/access", json=body)
    assert (response.status_code, response.json()["error"]["code"]) == (422, "ACCESS_INVALID")


@pytest.mark.parametrize("role", ["\x00", "\ud800"])
def test_a_role_that_postgresql_cannot_read_is_refused(sign_in, team_document, role):
    admin, choice = sign_in("admin"), {"scope": "restricted", "roles": [role]}
    # Written here, because the test client refuses to send half a character.
    response = admin.put(
        f"{URL}/{team_document['id']}/access",
        content=json.dumps(choice),
        headers={"Content-Type": "application/json"},
    )
    assert (response.status_code, response.json()["error"]["code"]) == (422, "VALIDATION_ERROR")


def test_the_upload_form_checks_the_roles_too(sign_in):
    response = sign_in("admin").post(
        URL,
        files={"file": ("new.md", DISPUTES)},
        data={"access_scope": "restricted", "roles": ["\x00"]},
    )
    assert (response.status_code, response.json()["error"]["code"]) == (422, "VALIDATION_ERROR")


def test_new_version_is_shared_like_the_old_one(sign_in, team_document, db):
    admin = sign_in("admin")
    new = admin.post(
        f"{URL}/{team_document['id']}/replace",
        files={"file": ("disputes-2.md", DISPUTES + b"\nUpdated.")},
    ).json()
    assert new["access"]["scope"] == "team"
    assert [team["name"] for team in new["access"]["teams"]] == ["Payments"]
    admin.post(f"{URL}/{new['id']}/approve")
    assert _reply(sign_in("junior2"))["evidence_status"] == "insufficient"
    assert _reply(sign_in("junior1"))["sources"][0]["source_id"] == new["id"]


# --- Opening a cited document --------------------------------------------------------------------


def test_cited_document_opens_only_for_those_with_access(sign_in, team_document, db):
    file_url = f"{URL}/{team_document['id']}/file"
    response = sign_in("junior1").get(file_url)
    assert response.status_code == 200
    assert response.content == DISPUTES
    assert response.headers["content-disposition"] == "attachment; filename*=UTF-8''disputes.md"

    refused = sign_in("junior2").get(file_url)
    missing = sign_in("junior2").get(f"{URL}/{uuid.uuid4()}/file")
    assert refused.status_code == missing.status_code == 404
    assert refused.json() == missing.json()

    assert sign_in("reviewer").get(file_url).status_code == 200, "managers open every document"
    opened = db.scalars(select(AuditLog.actor_user_id).where(AuditLog.action == "document.opened"))
    assert len(list(opened)) == 2


def test_document_out_of_use_cannot_be_opened_from_an_old_answer(sign_in, team_document):
    sign_in("admin").delete(f"{URL}/{team_document['id']}")
    assert sign_in("junior1").get(f"{URL}/{team_document['id']}/file").status_code == 404


# --- Teams on home pages, demo data and evaluation -----------------------------------------------


def test_my_team_is_shown(sign_in):
    me = sign_in("junior1").get("/api/v1/users/me").json()
    assert (me["team"]["name"], me["team"]["department"]) == ("Payments", "Engineering")
    assert sign_in("junior3").get("/api/v1/users/me").json()["team"] is None


def test_access_options_list_teams_and_roles(sign_in):
    options = sign_in("reviewer").get("/api/v1/knowledge/access-options").json()
    assert [team["name"] for team in options["teams"]] == ["Mobile apps", "Payments"]
    assert "junior" in options["roles"]


def test_seed_shares_the_team_document_with_payments_only(db, monkeypatch, tmp_path):
    monkeypatch.setattr(seed, "SAMPLE_DOCUMENTS", tmp_path)
    assert seed.main() == 0
    source = db.scalar(select(KnowledgeSource))
    assert (source.file_name, source.access_scope) == ("payments-dispute-handling.md", "team")
    grant = db.scalar(select(KnowledgeAccessGrant))
    assert grant.team.name == "Payments"


def test_evaluation_checks_restricted_cases(db, monkeypatch, tmp_path):
    monkeypatch.setattr(seed, "SAMPLE_DOCUMENTS", tmp_path)
    seed.main()
    questions = load_questions(Path("/srv/data/evaluation/questions.json"))
    team_cases = [q for q in questions.questions if q.asked_by]
    assert {q.asked_by for q in team_cases} == {"junior1", "junior2"}
    questions.questions[:] = team_cases
    results = {r.id: r for r in evaluate(db, questions).results}
    assert results["team-own"].rank == 1
    assert results["team-other"].stopped_by_search
