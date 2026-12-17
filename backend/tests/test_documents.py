"""Slice 2.2: PDF and Word files, refused files, duplicates, reprocessing and re-indexing."""

import io
import uuid
import zipfile

import docx
import pymupdf
import pytest
from sqlalchemy import select, update

from app import reindex
from app.core.config import get_settings
from app.models import AuditLog, KnowledgeChunk, KnowledgeSource
from app.services.ingestion.readers import MAX_UNPACKED_BYTES
from tests.conftest import GIT_GUIDE, ask

URL = "/api/v1/knowledge/sources"


def _pdf(*pages: str, **save) -> bytes:
    document = pymupdf.open()
    for text in pages:
        page = document.new_page()
        if text:
            page.insert_textbox(pymupdf.Rect(72, 72, 520, 770), text)
    return document.tobytes(**save)


def _docx(*blocks: tuple[str, str]) -> bytes:
    """Blocks are (style, text). The style is a heading level such as "1", or "p" for text."""
    document = docx.Document()
    for style, text in blocks:
        if style == "p":
            document.add_paragraph(text)
        else:
            document.add_heading(text, level=int(style))
    stream = io.BytesIO()
    document.save(stream)
    return stream.getvalue()


def _zip(files: dict[str, bytes]) -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return stream.getvalue()


def _upload(client, name: str, content: bytes):
    return client.post(URL, files={"file": (name, content)})


RELEASE_PDF = _pdf(
    "Release handbook. This guide explains how releases are planned.",
    "Hotfix rule: every hotfix needs approval from the release manager before it is deployed.",
)


def test_pdf_answer_cites_the_right_page(sign_in, add_document, db):
    source = add_document(RELEASE_PDF, name="release-handbook.pdf")
    assert source["mime_type"] == "application/pdf"
    pages = db.scalars(select(KnowledgeChunk.page_or_section)).all()
    assert sorted(pages) == ["Page 1", "Page 2"]

    reply = ask(sign_in("junior1"), "Who must approve a hotfix before it is deployed?")["reply"]
    assert reply["evidence_status"] == "supported"
    assert reply["sources"][0]["page_or_section"] == "Page 2"
    assert "release manager" in reply["sources"][0]["excerpt"]


def test_word_passages_keep_their_headings(add_document, db):
    data = _docx(
        ("0", "Onboarding"),
        ("p", "Welcome to the team."),
        ("1", "First week"),
        ("2", "Laptop"),
        ("p", "Collect the laptop from the IT desk on the first day."),
    )
    source = add_document(data, name="onboarding.docx")
    assert source["status"] == "indexed"
    chunks = db.execute(
        select(KnowledgeChunk.page_or_section, KnowledgeChunk.content).order_by(
            KnowledgeChunk.chunk_index
        )
    ).all()
    assert [(row[0], row[1]) for row in chunks] == [
        ("Onboarding", "Welcome to the team."),
        ("First week > Laptop", "Collect the laptop from the IT desk on the first day."),
    ]


def test_word_tables_are_read(add_document, db):
    document = docx.Document()
    document.add_heading("Contacts", level=1)
    table = document.add_table(rows=2, cols=2)
    for row, (team, person) in enumerate([("Team", "Contact"), ("Payments", "Priya")]):
        table.cell(row, 0).text = team
        table.cell(row, 1).text = person
    stream = io.BytesIO()
    document.save(stream)
    add_document(stream.getvalue(), name="contacts.docx")
    assert db.scalar(select(KnowledgeChunk.content)) == "Team | Contact\nPayments | Priya"


@pytest.mark.parametrize(
    ("name", "content", "status", "code"),
    [
        ("renamed.pdf", b"Just some text", 415, "FILE_CONTENT_MISMATCH"),
        ("renamed.docx", RELEASE_PDF, 415, "FILE_CONTENT_MISMATCH"),
        ("sheet.docx", _zip({"xl/workbook.xml": b"<workbook/>"}), 415, "FILE_CONTENT_MISMATCH"),
        ("renamed.md", RELEASE_PDF, 415, "FILE_CONTENT_MISMATCH"),
        ("broken.pdf", b"%PDF-1.7\n" + b"\x8f" * 400, 422, "FILE_UNREADABLE"),
        ("cut.pdf", RELEASE_PDF[: len(RELEASE_PDF) // 3], 422, "FILE_UNREADABLE"),
        ("broken.docx", _zip({"word/document.xml": b"<not xml"}), 422, "FILE_UNREADABLE"),
        ("blank.pdf", _pdf(""), 422, "FILE_EMPTY"),
        ("blank.docx", _docx(("p", "  ")), 422, "FILE_EMPTY"),
        ("big.pdf", b"%PDF-1.7" + b"a" * (1024 * 1024), 413, "FILE_TOO_LARGE"),
    ],
)
def test_unsuitable_files_get_a_clear_error(sign_in, db, name, content, status, code):
    response = _upload(sign_in("admin"), name, content)
    assert (response.status_code, response.json()["error"]["code"]) == (status, code)
    assert response.json()["error"]["message"]
    assert db.scalar(select(KnowledgeSource.id)) is None


def test_password_protected_pdf_is_explained(sign_in):
    data = _pdf("Secret", encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="u")
    response = _upload(sign_in("admin"), "locked.pdf", data)
    assert response.status_code == 422
    assert "password" in response.json()["error"]["message"]


def test_word_file_that_unpacks_too_large_is_refused(sign_in, monkeypatch):
    monkeypatch.setattr("app.services.ingestion.readers.MAX_UNPACKED_BYTES", 1000)
    data = _docx(("p", "x" * 2000))
    assert MAX_UNPACKED_BYTES > 1000
    response = _upload(sign_in("admin"), "huge.docx", data)
    assert response.json()["error"]["code"] == "FILE_UNREADABLE"


def test_same_file_twice_names_the_earlier_document(sign_in, add_document):
    first = add_document(GIT_GUIDE, name="git-guide.md")
    response = _upload(sign_in("reviewer"), "copy.md", GIT_GUIDE)
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "DUPLICATE_DOCUMENT"
    assert '"git-guide"' in error["message"]
    assert error["details"] == [{"source_id": first["id"]}]


def test_duplicate_of_a_failed_document_suggests_reprocessing(sign_in, db):
    admin = sign_in("admin")
    _upload(admin, "only-headings.md", b"# One\n\n## Two\n")
    response = _upload(admin, "again.md", b"# One\n\n## Two\n")
    assert response.status_code == 409
    assert "Reprocess" in response.json()["error"]["message"]


def test_archived_copy_does_not_block_a_new_upload(sign_in, add_document, db):
    add_document(GIT_GUIDE)
    db.execute(update(KnowledgeSource).values(status="archived"))
    db.commit()
    assert _upload(sign_in("admin"), "git-guide.md", GIT_GUIDE).status_code == 201


def test_failed_document_can_be_reprocessed(sign_in, db, monkeypatch):
    admin = sign_in("admin")
    with monkeypatch.context() as patch:
        patch.setattr("app.services.ingestion.service.chunk_document", lambda *a: [])
        source = _upload(admin, "git-guide.md", GIT_GUIDE).json()
    assert admin.get(f"{URL}/{source['id']}").json()["status"] == "failed"

    reprocessed = admin.post(f"{URL}/{source['id']}/reprocess")
    assert (reprocessed.status_code, reprocessed.json()["status"]) == (200, "pending")
    current = admin.get(f"{URL}/{source['id']}").json()
    assert (current["status"], current["error_message"]) == ("indexed", None)
    actions = db.scalars(
        select(AuditLog.action).where(AuditLog.entity_id == uuid.UUID(source["id"]))
    )
    assert "document.reprocessed" in set(actions)


def test_approved_document_stays_approved_after_reprocessing(sign_in, add_document):
    source = add_document()
    reviewer = sign_in("reviewer")
    assert reviewer.post(f"{URL}/{source['id']}/reprocess").status_code == 200
    current = reviewer.get(f"{URL}/{source['id']}").json()
    assert (current["status"], current["approval_status"]) == ("indexed", "approved")


@pytest.mark.parametrize(
    ("status", "code"), [("processing", "DOCUMENT_BUSY"), ("archived", "DOCUMENT_ARCHIVED")]
)
def test_reprocessing_is_refused_when_it_makes_no_sense(sign_in, add_document, db, status, code):
    source = add_document()
    db.execute(update(KnowledgeSource).values(status=status))
    db.commit()
    response = sign_in("admin").post(f"{URL}/{source['id']}/reprocess")
    assert (response.status_code, response.json()["error"]["code"]) == (409, code)


def test_uploads_are_limited_per_minute(sign_in, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_upload_per_minute", 2)
    admin = sign_in("admin")
    codes = [_upload(admin, f"n{i}.md", f"Note {i}".encode()).status_code for i in range(3)]
    assert codes == [201, 201, 429]


def test_reindex_prepares_every_processed_document_again(add_document, adapters, capsys):
    add_document(GIT_GUIDE)
    add_document(RELEASE_PDF, name="release.pdf")
    adapters.records.clear()  # as with a new search model, whose index starts empty
    assert reindex.main([]) == 0
    assert "Done: 2 prepared, 0 failed." in capsys.readouterr().out
    assert len({record.source_id for record in adapters.records.values()}) == 2
