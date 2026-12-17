import uuid

import pytest
from sqlalchemy import func, select, update

from app.models import AuditLog, KnowledgeChunk, KnowledgeSource
from app.services import registry
from app.services.ingestion.service import ingest_source
from app.services.rag.embeddings import EmbeddingError
from app.services.rag.retrieval import ANYONE, retrieve
from app.workers import queue
from tests.conftest import GIT_GUIDE, MemoryVectorStore

URL = "/api/v1/knowledge/sources"
QUESTION = "How do I undo the last commit and keep the changes?"


def _upload(client, name: str, content: bytes, **data):
    return client.post(URL, files={"file": (name, content)}, data=data)


def test_upload_is_indexed_then_approved(sign_in, db):
    admin = sign_in("admin")
    source = _upload(admin, "git-guide.md", GIT_GUIDE, title="  Git   Guide ").json()
    assert source["title"] == "Git Guide"
    assert source["approval_status"] == "pending"
    assert "storage_key" not in source

    current = admin.get(f"{URL}/{source['id']}").json()
    assert current["status"] == "indexed"
    sections = db.scalars(
        select(KnowledgeChunk.page_or_section).order_by(KnowledgeChunk.chunk_index)
    ).all()
    assert sections == ["Branch names", "Undoing a commit"]

    assert admin.post(f"{URL}/{source['id']}/approve").json()["approval_status"] == "approved"
    actions = db.scalars(
        select(AuditLog.action).where(AuditLog.entity_id == uuid.UUID(source["id"]))
    )
    assert set(actions) == {"document.uploaded", "document.approved"}


def test_title_defaults_to_the_file_name(sign_in):
    source = _upload(sign_in("reviewer"), "team notes.txt", b"Some useful notes").json()
    assert source["title"] == "team notes"


@pytest.mark.parametrize(
    ("name", "content", "status", "code"),
    [
        ("report.csv", b"a,b", 415, "UNSUPPORTED_FILE_TYPE"),
        ("no-extension", b"hello", 415, "UNSUPPORTED_FILE_TYPE"),
        ("renamed.md", b"%PDF-1.7 something", 415, "FILE_CONTENT_MISMATCH"),
        ("renamed.txt", b"PK\x03\x04zip", 415, "FILE_CONTENT_MISMATCH"),
        ("binary.txt", b"abc\x00def", 415, "FILE_CONTENT_MISMATCH"),
        ("not-utf8.txt", b"\xff\xfe\xfa", 415, "FILE_CONTENT_MISMATCH"),
        ("empty.md", b"  \n ", 422, "FILE_EMPTY"),
        ("big.txt", b"a" * (1024 * 1024 + 1), 413, "FILE_TOO_LARGE"),
    ],
)
def test_unsuitable_files_are_refused(sign_in, db, name, content, status, code):
    response = _upload(sign_in("admin"), name, content)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert db.scalar(select(func.count()).select_from(KnowledgeSource)) == 0


def test_file_name_cannot_choose_where_the_file_is_stored(sign_in, db):
    source = _upload(sign_in("admin"), "../../etc/passwd.txt", b"harmless text").json()
    assert source["file_name"] == "passwd.txt"
    key = db.scalar(select(KnowledgeSource.storage_key))
    assert key.startswith("knowledge/")
    assert ".." not in key


def test_a_very_long_file_name_keeps_its_type(sign_in):
    source = _upload(sign_in("admin"), "x" * 240 + ".md", GIT_GUIDE).json()
    assert len(source["file_name"]) == 200
    assert source["file_name"].endswith("x.md")


def test_document_without_readable_text_fails_with_a_reason(sign_in):
    admin = sign_in("admin")
    source_id = _upload(admin, "only-headings.md", b"# One\n\n## Two\n").json()["id"]
    source = admin.get(f"{URL}/{source_id}").json()
    assert source["status"] == "failed"
    assert "No readable text" in source["error_message"]
    assert admin.post(f"{URL}/{source_id}/approve").status_code == 409


def test_search_model_failure_is_explained(sign_in):
    class Broken:
        model = "broken"

        def embed_documents(self, texts):
            raise EmbeddingError("secret internal detail")

    with registry.override(embeddings=Broken()):
        admin = sign_in("admin")
        source_id = _upload(admin, "a.md", GIT_GUIDE).json()["id"]
    source = admin.get(f"{URL}/{source_id}").json()
    assert source["status"] == "failed"
    assert "secret internal detail" not in source["error_message"]


def test_unreachable_worker_is_reported(sign_in, monkeypatch):
    def broken(_):
        raise queue.QueueUnavailable

    monkeypatch.setattr(queue, "enqueue_ingestion", broken)
    source = _upload(sign_in("admin"), "a.md", GIT_GUIDE).json()
    assert source["status"] == "failed"
    assert "could not be reached" in source["error_message"]


def test_processing_twice_does_not_duplicate_passages(add_document, adapters, db):
    source = add_document()
    before = len(adapters.records)
    db.execute(update(KnowledgeSource).values(status="processing"))  # as after a crash
    db.commit()
    ingest_source(db, uuid.UUID(source["id"]))
    assert len(adapters.records) == before
    assert db.scalar(select(func.count()).select_from(KnowledgeChunk)) == before


def test_only_approved_documents_are_retrieved(add_document, sign_in, db):
    source = add_document(approve=False)
    assert retrieve(db, QUESTION, viewer=ANYONE) == []
    sign_in("admin").post(f"{URL}/{source['id']}/approve")
    db.rollback()
    found = retrieve(db, QUESTION, viewer=ANYONE)
    assert found[0].title == "git-guide"
    assert found[0].location == "Undoing a commit"


@pytest.mark.parametrize(
    "change",
    [{"approval_status": "rejected"}, {"approval_status": "pending"}, {"status": "archived"}],
)
def test_vector_store_is_not_trusted_about_access(add_document, db, change):
    """Even if the search index returns a passage, PostgreSQL has the final word."""
    source = add_document()

    class IgnoresFilter(MemoryVectorStore):
        def search(self, vector, top_k, source_ids):
            return super().search(vector, top_k, [source["id"]])

    other = add_document(b"# Other\n\nSomething else entirely", "other.md")
    assert other["approval_status"] == "approved"
    row = db.get(KnowledgeSource, uuid.UUID(source["id"]))
    for name, value in change.items():
        setattr(row, name, value)
    db.commit()

    store = IgnoresFilter()
    store.records = registry.vector_store().records
    with registry.override(vector_store=store):
        assert [
            c.source_id
            for c in retrieve(db, QUESTION, viewer=ANYONE)
            if str(c.source_id) == source["id"]
        ] == []


def test_unrelated_question_finds_nothing(add_document, db):
    add_document()
    assert retrieve(db, "When does the cafeteria open?", viewer=ANYONE) == []
