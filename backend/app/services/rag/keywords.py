"""Exact terms in a question, such as error codes, commands and file names (slice 2.11).

Vector search finds passages with a similar meaning, but it treats "CI-E221" and "CI-E402" as
nearly the same. These terms are also looked up word for word with PostgreSQL full-text search.
"""

import re

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.models import KnowledgeChunk

_MAX_TERMS = 6
_TERM = re.compile(
    r"`(?P<quoted>[^`\n]{2,80})`"  # text in backticks
    r"|(?<![\w-])(?P<option>--?[A-Za-z][\w-]{1,40})"  # command options such as --force
    r"|(?P<joined>[A-Za-z0-9]+(?:[_./~:-][A-Za-z0-9]+)+)"  # CI-E221, ERR_TIMEOUT, package.json
    r"|(?P<word>[A-Za-z0-9]+)"
)


def exact_terms(question: str) -> list[str]:
    """Terms worth finding word for word. Ordinary words are left to the vector search."""
    found: list[str] = []
    for match in _TERM.finditer(question):
        kind = match.lastgroup
        term = match.group(kind or 0)
        if kind == "word":
            # Numbers such as 429, codes such as E221, and long upper-case names like ECONNREFUSED.
            has_digit = any(c.isdigit() for c in term)
            if not ((has_digit and len(term) >= 3) or (term.isupper() and len(term) >= 4)):
                continue
        elif kind == "joined":
            # "follow-up" and "e.g." are ordinary words; "CI-E221", "ERR_TIMEOUT" and
            # "package.json" are not.
            special = (
                any(c.isdigit() or c.isupper() for c in term)
                or "_" in term
                or ("." in term and len(term) >= 6)
            )
            if not special:
                continue
        if any(c.isalnum() for c in term) and term.lower() not in (t.lower() for t in found):
            found.append(term)
    return found[:_MAX_TERMS]


def _query(terms: list[str]) -> ColumnElement:
    parts = [func.phraseto_tsquery("simple", term) for term in terms]
    query = parts[0]
    for part in parts[1:]:
        query = query.op("||")(part)
    return query


def keyword_search(
    db: Session, terms: list[str], chunk_rule: ColumnElement[bool], limit: int
) -> list[KnowledgeChunk]:
    """Passages that contain the terms, best first. `chunk_rule` limits which passages count."""
    if not terms:
        return []
    query = _query(terms)
    rank = func.ts_rank_cd(KnowledgeChunk.search_vector, query)
    return list(
        db.scalars(
            select(KnowledgeChunk)
            .where(chunk_rule, KnowledgeChunk.search_vector.op("@@")(query))
            .order_by(rank.desc(), KnowledgeChunk.id)
            .limit(limit)
        )
    )
