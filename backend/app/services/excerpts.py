"""The beginning of a Markdown text as one line of plain text, for lists and previews."""

import re

# Code keeps its characters: `__init__` and `*.py` are not emphasis.
_CODE = re.compile(r"(```.*?(?:```|\Z)|`[^`\n]+`)", re.DOTALL)
_MARKS = [
    (re.compile(r"!?\[([^\[\]]*)\]\([^()\s]*(?:\s+\"[^\"]*\")?\)"), r"\1"),  # links and images
    (re.compile(r"^[ \t]*(?:[-*_][ \t]*){3,}$", re.MULTILINE), ""),  # lines across the page
    (re.compile(r"^[ \t]*\|?[ \t]*:?-{3,}[-:| \t]*$", re.MULTILINE), ""),  # under a table's head
    (re.compile(r"^[ \t]*(?:>[ \t]?)+", re.MULTILINE), ""),  # quotes
    (re.compile(r"^[ \t]*#{1,6}[ \t]+", re.MULTILINE), ""),  # headings
    (re.compile(r"^[ \t]*[-*+][ \t]+(?:\[[ xX]\][ \t]+)?", re.MULTILINE), ""),  # bullets
    (re.compile(r"^[ \t]*\|(.*)\|[ \t]*$", re.MULTILINE), r"\1"),  # the edges of a table row
    (re.compile(r"(\*\*|~~)(?=\S)(.+?)(?<=\S)\1"), r"\2"),
    (re.compile(r"(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)"), r"\1"),
    (re.compile(r"\*(?=[^\s*])([^*\n]*[^\s*])\*"), r"\1"),
    (re.compile(r"(?<!\w)_(?=[^\s_])([^_\n]*[^\s_])_(?!\w)"), r"\1"),
]


def plain_excerpt(markdown: str, max_chars: int = 200) -> str:
    """At most `max_chars`, cut between words, and with "…" when something was left out."""
    code: list[str] = []

    def put_aside(match: re.Match[str]) -> str:
        block = match.group()
        text = block.strip("`")
        if block.startswith("```") and "\n" in text:
            text = text.split("\n", 1)[1]  # the first line names the language, as in ```python
        code.append(text)
        return f"\0{len(code) - 1}\0"  # texts never hold this character (see schemas.py)

    # Far more than is shown, so that a very long text costs nothing.
    text = _CODE.sub(put_aside, markdown[: max_chars * 10])
    for pattern, replacement in _MARKS:
        text = pattern.sub(replacement, text)
    text = re.sub(r"\0(\d+)\0", lambda match: code[int(match.group(1))], text)
    text = " ".join(text.split())
    if len(text) <= max_chars and len(markdown) <= max_chars * 10:
        return text
    cut = text[: max_chars - 1]
    # One very long word, such as an address, is cut where it is.
    if text[max_chars - 1 : max_chars].strip() and " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:.") + "…"
