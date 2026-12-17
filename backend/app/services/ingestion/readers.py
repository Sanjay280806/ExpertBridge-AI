"""Reads the text of each supported file type, and remembers where each part comes from.

PDF passages are located by page and Word passages by their headings, so that a source in an
answer can say where to look.
"""

import io
import zipfile
from collections.abc import Iterator

from app.services.ingestion.chunking import (
    Section,
    decode_text,
    heading_location,
    markdown_sections,
    plain_text_sections,
)

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MIME_TYPES = {"txt": "text/plain", "md": "text/markdown", "pdf": PDF, "docx": DOCX}

# A Word file is a ZIP archive. Its unpacked size is limited, so that a small upload cannot fill
# the memory of the server.
MAX_UNPACKED_BYTES = 200 * 1024 * 1024


class UnreadableDocument(Exception):
    """The file is damaged, protected or empty. The message is safe to show to the uploader."""


def read_sections(data: bytes, mime_type: str, size: int) -> list[Section]:
    if mime_type == PDF:
        return pdf_sections(data)
    if mime_type == DOCX:
        return docx_sections(data)
    text = decode_text(data)
    if mime_type == "text/markdown":
        return markdown_sections(text)
    return plain_text_sections(text, size)


# --- PDF -----------------------------------------------------------------------------------------


def _open_pdf(data: bytes):
    import pymupdf

    pymupdf.TOOLS.mupdf_display_errors(False)
    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise UnreadableDocument("This PDF is damaged and cannot be opened.") from exc
    if document.needs_pass:
        document.close()
        raise UnreadableDocument(
            "This PDF is protected with a password. Please upload a copy without one."
        )
    if document.page_count == 0:
        document.close()
        raise UnreadableDocument("This PDF has no pages.")
    return document


def _pdf_pages(data: bytes) -> Iterator[Section]:
    with _open_pdf(data) as document:
        for page in document:
            try:
                text = page.get_text("text", sort=True)
            except Exception as exc:
                raise UnreadableDocument(
                    f"Page {page.number + 1} of this PDF cannot be read."
                ) from exc
            text = text.replace("\x00", "").strip()
            if text:
                yield Section(f"Page {page.number + 1}", text)


def pdf_sections(data: bytes) -> list[Section]:
    return list(_pdf_pages(data))


def pdf_has_text(data: bytes) -> bool:
    """Stops at the first page with text, so a normal PDF is checked quickly."""
    return next(_pdf_pages(data), None) is not None


# --- Word ----------------------------------------------------------------------------------------


def is_docx_archive(data: bytes) -> bool:
    """A Word file, and not another ZIP archive such as a spreadsheet renamed to .docx."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = set(archive.namelist())
            unpacked = sum(item.file_size for item in archive.infolist())
    except zipfile.BadZipFile:
        return False
    if unpacked > MAX_UNPACKED_BYTES:
        raise UnreadableDocument("This Word file is too large when unpacked.")
    return "word/document.xml" in names


def _heading_level(paragraph) -> int | None:
    """Title is the document title. Heading 1 is the first level below it."""
    style = paragraph.style.name if paragraph.style is not None else ""
    if style == "Title":
        return 1
    if style.startswith("Heading "):
        number = style.removeprefix("Heading ")
        if number.isdigit():
            return int(number) + 1
    return None


def _table_lines(table) -> Iterator[str]:
    for row in table.rows:
        cells: list[str] = []
        for cell in row.cells:
            text = " ".join(cell.text.split())
            # A merged cell appears once for every column it covers.
            if text and (not cells or cells[-1] != text):
                cells.append(text)
        if cells:
            yield " | ".join(cells)


def docx_sections(data: bytes) -> list[Section]:
    import docx
    from docx.table import Table

    try:
        document = docx.Document(io.BytesIO(data))
        blocks = list(document.iter_inner_content())
    except Exception as exc:
        raise UnreadableDocument("This Word file is damaged and cannot be opened.") from exc

    sections: list[Section] = []
    path: list[tuple[int, str]] = []
    lines: list[str] = []

    def close() -> None:
        body = "\n".join(lines).strip()
        if body:
            sections.append(Section(heading_location(path), body))
        lines.clear()

    for block in blocks:
        if isinstance(block, Table):
            lines.extend(_table_lines(block))
            continue
        text = block.text.strip()
        if not text:
            continue
        level = _heading_level(block)
        if level is None:
            lines.append(text)
        else:
            close()
            path = [item for item in path if item[0] < level]
            path.append((level, " ".join(text.split())))
    close()
    return sections
