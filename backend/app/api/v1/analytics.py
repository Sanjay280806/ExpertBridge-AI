"""Analytics (slices 6.8 and 6.9). Figures only: no ranking of people, no personal scores."""

import uuid
from typing import Literal

from fastapi import APIRouter

from app.api.deps import Db, SignedIn
from app.schemas import OrganisationAnalyticsOut, PersonalAnalyticsOut
from app.services.analytics import organisation, personal

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/me")
def mine(db: Db, current: SignedIn) -> PersonalAnalyticsOut:
    """Your own tickets, learning and feedback; for mentors also your tickets, response times,
    mentoring and categories. Nobody else's records."""
    return PersonalAnalyticsOut(**personal.build(db, current))


@router.get("/organisation")
def whole(
    db: Db,
    current: SignedIn,
    period: Literal["30d", "90d", "365d"] = "30d",
    team_id: uuid.UUID | None = None,
) -> OrganisationAnalyticsOut:
    """Administrators: everyone, or one team with `team_id`. A team lead (a reviewer with a team):
    their own team only, whatever `team_id` says. Anyone else: `403`."""
    return OrganisationAnalyticsOut(**organisation.build(db, current, period, team_id))
