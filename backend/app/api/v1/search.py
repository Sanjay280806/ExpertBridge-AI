"""Search everything (slice 6.10)."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import Db, SignedIn
from app.schemas import SearchGroup, SearchOut
from app.services import search

router = APIRouter(tags=["search"])


@router.get("/search")
def search_everything(
    db: Db, current: SignedIn, q: Annotated[str, Query(max_length=200)] = ""
) -> SearchOut:
    """Articles, your own conversations, tickets you may open, learning modules and (for those who
    may ask for a mentor) mentors. Each group holds what you may open, its total and its first few
    results. Fewer than two characters return nothing."""
    groups, suggestions = search.everything(db, current, q)
    return SearchOut(
        query=q,
        groups=[SearchGroup(**asdict(group)) for group in groups],
        suggestions=suggestions,
    )
