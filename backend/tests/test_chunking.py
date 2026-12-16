from itertools import pairwise

from app.services.ingestion.chunking import chunk_document, markdown_sections, split_text

MARKDOWN = "text/markdown"


def test_sections_follow_the_heading_path():
    text = (
        "# Guide\n\nIntro\n\n## Setup\n\nInstall it\n\n### Windows\n\nUse the installer"
        "\n\n## Use\n\nRun it"
    )
    sections = [(s.location, s.text) for s in markdown_sections(text)]
    assert sections == [
        ("Guide", "Intro"),
        ("Setup", "Install it"),
        ("Setup > Windows", "Use the installer"),
        ("Use", "Run it"),
    ]


def test_comment_in_a_code_block_is_not_a_heading():
    text = "## Run\n\n```bash\n# this is a comment\nmake test\n```\n\nDone"
    (section,) = markdown_sections(text)
    assert section.location == "Run"
    assert "# this is a comment" in section.text


def test_code_on_one_line_does_not_open_a_code_block():
    text = "## One\n\n```git status```\n\n## Two\n\n```\n# not a heading\n```\n\n## C#\n\nText"
    assert [s.location for s in markdown_sections(text)] == ["One", "Two", "C#"]


def test_a_longer_code_block_can_contain_a_shorter_one():
    text = "## One\n\n````md\n```\n# inside\n```\n````\n\n## Two ##\n\nText"
    assert [s.location for s in markdown_sections(text)] == ["One", "Two"]


def test_long_text_is_split_with_overlap_and_nothing_is_lost():
    words = [f"word{i}" for i in range(400)]
    pieces = split_text(" ".join(words), size=300, overlap=60)
    assert all(len(piece) <= 300 for piece in pieces)
    seen = [set(piece.split()) for piece in pieces]
    assert set().union(*seen) == set(words)
    assert all(a & b for a, b in pairwise(seen)), "neighbouring pieces share text"


def test_text_without_any_spaces_still_ends():
    pieces = split_text("x" * 1000, size=300, overlap=50)
    assert all(len(piece) <= 300 for piece in pieces)
    assert sum(len(piece) for piece in pieces) >= 1000


def test_split_prefers_paragraph_ends():
    first, second = "a" * 180, "b" * 180
    assert split_text(f"{first}\n\n{second}", size=300, overlap=0) == [first, second]


def test_plain_text_is_located_by_line_numbers():
    data = "\r\n".join(f"line {i} " + "x" * 40 for i in range(1, 21)).encode()
    chunks = chunk_document(data, "text/plain", size=300, overlap=0)
    assert chunks[0].location.startswith("Lines 1-")
    assert chunks[-1].location.endswith("-20")
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_document_with_only_headings_has_no_chunks():
    assert chunk_document(b"# Title\n\n## Empty\n", MARKDOWN, 800, 100) == []


def test_byte_order_mark_is_ignored():
    (chunk,) = chunk_document(b"\xef\xbb\xbf# Title\n\nText", MARKDOWN, 800, 100)
    assert (chunk.location, chunk.text) == ("Title", "Text")
