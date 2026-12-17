"""Slice 2.1: the AI health page, and evaluation runs that are measured and saved."""

import csv
import io
import json

import pytest
from sqlalchemy import select, update

from app import evaluation as cli
from app.models import EvaluationRun, KnowledgeSource
from app.services import health
from app.services.ai import evaluation
from app.services.ai.fake_provider import FakeProvider

AI = "/api/v1/admin/health/ai"
INGESTION = "/api/v1/admin/health/ingestion"

OTHER_GUIDE = b"""# Office Guide

## Printer

The office printer is reset with the red button at the back.
"""

QUESTION_SET = {
    "documents": ["git-guide.md"],
    "questions": [
        {
            "id": "branch",
            "question": "How should I name a branch for a bug?",
            "expected": "git-guide.md",
            "must_mention": ["fix/"],
        },
        # Answered by office-guide.md, which this set does not include.
        {"id": "printer", "question": "How is the office printer reset?", "expected": None},
    ],
}


@pytest.fixture
def components(monkeypatch):
    values = dict.fromkeys(("database", "redis", "vector_store", "worker", "ai_model"), "up")
    values["ai_model"] = "simulated"
    monkeypatch.setattr(health, "check_components", lambda: values)
    return values


@pytest.fixture
def documents(add_document):
    add_document()
    add_document(OTHER_GUIDE, "office-guide.md")


@pytest.fixture
def question_file(tmp_path, monkeypatch):
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(QUESTION_SET), "utf-8")
    monkeypatch.setattr(cli, "QUESTIONS", path)
    return path


@pytest.mark.parametrize("name", ["junior1", "mentor1", "reviewer"])
@pytest.mark.parametrize("url", [AI, INGESTION])
def test_only_admins_see_ai_health(sign_in, components, name, url):
    assert sign_in(name).get(url).status_code == 403


def test_ai_health_names_the_model_but_never_its_address(sign_in, components, documents):
    response = sign_in("admin").get(AI)
    assert response.status_code == 200
    body = response.json()
    assert body["model_status"] == "simulated"
    assert (body["provider"], body["model"]) == ("fake", "simulated")
    assert body["prompt_version"] == "assistant_v5"
    assert body["documents_in_use"] == 2
    assert body["latest_evaluation"] is None
    assert "http" not in response.text
    assert "key" not in response.text.lower()


def test_ingestion_health_lists_failed_documents(sign_in, components, documents, db):
    db.execute(
        update(KnowledgeSource)
        .where(KnowledgeSource.file_name == "office-guide.md")
        .values(status="failed", error_message="No readable text was found in this document.")
    )
    db.commit()
    components["worker"] = "down"

    body = sign_in("admin").get(INGESTION).json()
    assert body["worker_status"] == "down"
    assert body["counts"]["indexed"] == 1
    assert body["counts"]["failed"] == 1
    assert body["counts"]["pending"] == 0
    assert [s["file_name"] for s in body["failed"]["items"]] == ["office-guide.md"]
    assert body["failed"]["items"][0]["error_message"].startswith("No readable text")


def test_evaluation_searches_only_the_documents_of_the_set(documents, db, question_file):
    report = evaluation.evaluate(db, evaluation.load_questions(question_file))
    by_id = {r.id: r for r in report.results}
    assert by_id["branch"].rank == 1
    # office-guide.md would answer this, but it is not part of the set.
    assert by_id["printer"].stopped_by_search
    summary = report.summary()
    assert (summary["found"], summary["ranked_first"], summary["stopped_by_search"]) == (1, 1, 1)
    assert "answered_with_correct_source" not in summary


def test_evaluation_names_documents_that_are_not_available(db, question_file):
    report = evaluation.evaluate(db, evaluation.load_questions(question_file))
    assert report.missing_documents == ["git-guide.md"]
    assert report.summary()["found"] == 0


def test_answer_run_is_saved_without_answer_text(sign_in, components, documents, db, question_file):
    report = evaluation.evaluate(db, evaluation.load_questions(question_file), FakeProvider())
    summary = report.summary()
    assert summary["answered_with_correct_source"] == 1
    assert summary["correctly_refused"] == 1
    assert summary["no_answer"] == 0

    evaluation.save(db, report)
    run = db.scalar(select(EvaluationRun))
    assert run.kind == "answers"
    assert run.answer_model == "simulated"
    assert "fix/ticket-description" not in json.dumps(run.results_json)
    assert {r["id"] for r in run.results_json} == {"branch", "printer"}

    latest = sign_in("admin").get(AI).json()["latest_evaluation"]
    assert latest["kind"] == "answers"
    assert latest["summary"]["answered_with_correct_source"] == 1
    assert latest["question_count"] == 2


def test_command_saves_a_search_run_and_shows_the_latest(documents, db, question_file, capsys):
    assert cli.main([]) == 0
    assert cli.main(["--no-save"]) == 0
    assert len(db.scalars(select(EvaluationRun)).all()) == 1
    assert "Correct document found:          1/1" in capsys.readouterr().out


def test_groundedness_sheet_has_one_row_per_question(documents, question_file, capsys):
    assert cli.main(["--answers", "--sheet", "--no-save"]) == 0
    rows = list(csv.reader(io.StringIO(capsys.readouterr().out)))
    assert rows[0] == evaluation.SHEET_COLUMNS
    assert [row[0] for row in rows[1:]] == ["branch", "printer"]
    assert "fix/ticket-description" in rows[1][5]
    assert rows[1][6] == ""  # left for the person who rates it


def test_sheet_needs_answers(question_file):
    with pytest.raises(SystemExit):
        cli.main(["--sheet"])
