from fastapi import APIRouter

from app.api.deps import Db, SignedIn
from app.api.v1.tickets import mentor_out
from app.schemas import MentorOut
from app.services.tickets import service as tickets

router = APIRouter(prefix="/mentors", tags=["mentors"])


@router.get("")
def list_mentors(db: Db, current: SignedIn) -> list[MentorOut]:
    """Senior mentors, with their team, expertise and whether they take requests. Search and
    filters come with the mentor directory in Phase 5."""
    return [mentor_out(user, profile) for user, profile in tickets.list_mentors(db)]
