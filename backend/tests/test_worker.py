"""Documents must get a clear end state, whatever happens to the worker or the database."""

import threading
import uuid

import pytest
from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError

from app import seed
from app.core.db import session_scope
from app.models import KnowledgeSource, User
from app.services import registry
from app.services.ingestion import service as ingestion
from app.services.rag import vector_store
from app.services.rag.embeddings import SentenceTransformerEmbeddings
from app.services.rag.vector_store import ChromaVectorStore, VectorStoreError
from app.workers import queue, tasks


@pytest.fixture
def source_id(add_document, db) -> uuid.UUID:
    """A document whose processing was interrupted."""
    id_ = uuid.UUID(add_document(approve=False)["id"])
    db.execute(update(KnowledgeSource).values(status="processing"))
    db.commit()
    return id_


def _source(db, id_: uuid.UUID) -> KnowledgeSource:
    db.rollback()
    return db.get(KnowledgeSource, id_, populate_existing=True)


def test_a_lost_database_connection_is_retried_later(source_id, db, monkeypatch):
    def away(*_args):
        raise OperationalError("SELECT", {}, Exception("connection lost"))

    monkeypatch.setattr(ingestion, "_index", away)
    with pytest.raises(OperationalError):
        ingestion.ingest_source(db, source_id)
    assert OperationalError in tasks.ingest_document.autoretry_for
    assert _source(db, source_id).status == "processing", "not marked as failed"


def test_a_document_that_takes_too_long_is_marked_as_failed(source_id, db):
    class Slow:
        def encode(self, *_args, **_options):
            raise SoftTimeLimitExceeded  # Celery raises it wherever the work is at that moment.

    model = SentenceTransformerEmbeddings("test")
    model._loaded = Slow()
    with registry.override(embeddings=model):
        ingestion.ingest_source(db, source_id)
    source = _source(db, source_id)
    assert source.status == "failed"
    assert "too long" in source.error_message


def test_unfinished_documents_are_queued_again_after_a_restart(source_id, monkeypatch):
    queued = []
    monkeypatch.setattr(tasks.ingest_document, "apply_async", lambda args: queued.extend(args))
    assert tasks.resume_unfinished() == 1
    assert queued == [str(source_id)]


@pytest.mark.parametrize("status", ["indexed", "failed"])
def test_a_repeated_job_leaves_a_finished_document_alone(source_id, db, monkeypatch, status):
    db.execute(update(KnowledgeSource).values(status=status, error_message="The reason"))
    db.commit()
    monkeypatch.setattr(ingestion, "_index", lambda *_: pytest.fail("must not be processed again"))
    ingestion.ingest_source(db, source_id)
    source = _source(db, source_id)
    assert (source.status, source.error_message) == (status, "The reason")


def test_a_frozen_search_index_is_given_up(monkeypatch):
    release = threading.Event()
    store = ChromaVectorStore("chroma.test", 1, "model")
    monkeypatch.setattr(vector_store, "_TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(store, "_collection", release.wait)
    try:
        with pytest.raises(VectorStoreError):
            store.search([0.1], 5, ["source"])
    finally:
        release.set()


# --- Demo data ---------------------------------------------------------------------------------


@pytest.fixture
def documents(tmp_path, tmp_path_factory, monkeypatch):
    monkeypatch.setattr(seed, "TEAM_DOCUMENTS", tmp_path_factory.mktemp("team_documents"))
    for name in ("one", "two"):
        (tmp_path / f"{name}.md").write_text(f"# Guide {name}\n\n## Part\n\nSome text", "utf-8")
    monkeypatch.setattr(seed, "SAMPLE_DOCUMENTS", tmp_path)
    return tmp_path


def _state() -> tuple[int, list[tuple[str, str]]]:
    with session_scope() as db:
        sources = db.scalars(select(KnowledgeSource).order_by(KnowledgeSource.file_name))
        people = len(db.scalars(select(User)).all())
        return people, [(s.status, s.approval_status) for s in sources]


def test_demo_data_can_be_loaded_twice(documents):
    assert seed.main() == 0
    assert seed.main() == 0
    assert _state() == (len(seed.DEMO_USERS), [("indexed", "approved")] * 2)


def test_demo_data_recovers_after_a_failed_first_run(documents, monkeypatch):
    def unavailable(_):
        raise queue.QueueUnavailable

    work = queue.enqueue_ingestion
    monkeypatch.setattr(queue, "enqueue_ingestion", unavailable)
    assert seed.main() == 1
    assert _state()[1] == [("failed", "pending")] * 2
    assert seed.main() == 1, "still unavailable, but without a stack trace"

    # The worker is back, but starts only after the command has looked once.
    waiting = []
    monkeypatch.setattr(queue, "enqueue_ingestion", waiting.append)
    monkeypatch.setattr(seed.time, "sleep", lambda _: [work(waiting.pop()) for _ in list(waiting)])
    assert seed.main() == 0
    assert _state()[1] == [("indexed", "approved")] * 2


def test_knowledge_base_is_added_only_when_asked(documents, tmp_path_factory, monkeypatch):
    extra = tmp_path_factory.mktemp("knowledge_base")
    (extra / "three.md").write_text("# Guide three\n\n## Part\n\nMore text", "utf-8")
    monkeypatch.setattr(seed, "KNOWLEDGE_BASE", extra)

    assert seed.main() == 0
    assert len(_state()[1]) == 2, "the default run leaves the knowledge base out"

    assert seed.main(["--knowledge-base"]) == 0
    assert seed.main(["--knowledge-base"]) == 0
    assert _state()[1] == [("indexed", "approved")] * 3
