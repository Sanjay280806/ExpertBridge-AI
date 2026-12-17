"""Splits a document into overlapping passages that remember where they came from."""

import re
from dataclasses import dataclass

_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_BREAKS = ("\n\n", "\n", ". ", " ")


@dataclass(frozen=True)
class Section:
    location: str | None  # for example "Branches > Naming", or "Lines 1-20"
    text: str


@dataclass(frozen=True)
class Chunk:
    index: int
    location: str | None
    text: str


def decode_text(data: bytes) -> str:
    return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")


def _heading(line: str) -> tuple[int, str] | None:
    """Level and text of a heading line. Closing marks as in "## Title ##" are left out."""
    match = _HEADING.match(line)
    if match is None:
        return None
    name = line[match.end() :].strip()
    without_marks = name.rstrip("#")
    if not without_marks or without_marks[-1] in " \t":
        name = without_marks.strip()
    return (len(match.group(1)), name) if name else None


def _next_fence(line: str, fence: str | None) -> str | None:
    """The code block that is open after this line, if any."""
    match = _FENCE.match(line)
    if match is None:
        return fence
    marks, rest = match.group(1), line[match.end() :]
    if fence is None:
        # "```git status```" on one line is inline code, not the start of a block.
        return None if marks[0] == "`" and "`" in rest else marks
    closes = marks[0] == fence[0] and len(marks) >= len(fence) and not rest.strip()
    return None if closes else fence


def heading_location(path: list[tuple[int, str]]) -> str | None:
    """The headings above a passage. The document title (level 1) is left out below a heading."""
    names = [name for level, name in path if level > 1] or [name for _, name in path]
    return " > ".join(names)[:300] or None


def markdown_sections(text: str) -> list[Section]:
    """One section per heading. The location is the path of headings above the text."""
    sections: list[Section] = []
    path: list[tuple[int, str]] = []
    lines: list[str] = []
    fence: str | None = None

    def close() -> None:
        body = "\n".join(lines).strip()
        if body:
            sections.append(Section(heading_location(path), body))
        lines.clear()

    for line in text.split("\n"):
        fence = _next_fence(line, fence)
        heading = _heading(line) if fence is None else None
        if heading:
            close()
            path = [item for item in path if item[0] < heading[0]]
            path.append(heading)
        else:
            lines.append(line)
    close()
    return sections


def plain_text_sections(text: str, size: int) -> list[Section]:
    """Plain text has no headings, so each section is located by its line numbers."""
    sections: list[Section] = []
    block: list[str] = []
    start = 1

    def close(end: int) -> None:
        body = "\n".join(block).strip()
        if body:
            sections.append(Section(f"Lines {start}-{end}", body))
        block.clear()

    for number, line in enumerate(text.split("\n"), start=1):
        if block and sum(len(item) + 1 for item in block) + len(line) > size:
            close(number - 1)
            start = number
        block.append(line)
    close(start + len(block) - 1)
    return sections


def split_text(text: str, size: int, overlap: int) -> list[str]:
    """Cut at paragraph, line, sentence or word ends where possible."""
    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            for separator in _BREAKS:
                cut = text.rfind(separator, start + size // 2, end)
                if cut != -1:
                    end = cut + len(separator)
                    break
        if piece := text[start:end].strip():
            pieces.append(piece)
        if end >= len(text):
            break
        next_start = max(end - overlap, start + 1)
        # Begin the overlap at a word, not in the middle of one.
        space = text.find(" ", next_start, end)
        start = space + 1 if space != -1 else next_start
    return pieces


def chunk_document(data: bytes, mime_type: str, size: int, overlap: int) -> list[Chunk]:
    """Raises UnreadableDocument when a PDF or Word file cannot be read."""
    # Imported here, because the readers build on the functions above.
    from app.services.ingestion.readers import read_sections

    sections = read_sections(data, mime_type, size)
    pieces = [
        (section.location, piece)
        for section in sections
        for piece in split_text(section.text, size, overlap)
    ]
    return [Chunk(index, location, piece) for index, (location, piece) in enumerate(pieces)]
