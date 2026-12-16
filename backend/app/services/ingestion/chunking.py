"""Splits a document into overlapping passages that remember where they came from."""

import re
from dataclasses import dataclass

_HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE = re.compile(r"^ {0,3}(```|~~~)")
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


def markdown_sections(text: str) -> list[Section]:
    """One section per heading. The location is the path of headings above the text."""
    sections: list[Section] = []
    path: list[tuple[int, str]] = []
    lines: list[str] = []
    fence: str | None = None

    def close() -> None:
        body = "\n".join(lines).strip()
        if body:
            # The document title (a level 1 heading) is left out when there is a deeper heading.
            names = [name for level, name in path if level > 1] or [name for _, name in path]
            sections.append(Section(" > ".join(names)[:300] or None, body))
        lines.clear()

    for line in text.split("\n"):
        if marker := _FENCE.match(line):
            if fence is None:
                fence = marker.group(1)
            elif fence == marker.group(1):
                fence = None
        heading = _HEADING.match(line) if fence is None else None
        if heading:
            close()
            level = len(heading.group(1))
            path = [item for item in path if item[0] < level]
            path.append((level, heading.group(2)))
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
    text = decode_text(data)
    if mime_type == "text/markdown":
        sections = markdown_sections(text)
    else:
        sections = plain_text_sections(text, size)
    pieces = [
        (section.location, piece)
        for section in sections
        for piece in split_text(section.text, size, overlap)
    ]
    return [Chunk(index, location, piece) for index, (location, piece) in enumerate(pieces)]
