"""Administrator pages. Slice 2.1 adds the AI health page."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import Db, Paging, require
from app.core.permissions import Permission
from app.schemas import AIHealthOut, IngestionHealthOut
from app.services import ai_health
from app.services.auth import CurrentUser

router = APIRouter(prefix="/admin", tags=["admin"])
Admin = Annotated[CurrentUser, Depends(require(Permission.VIEW_SYSTEM))]


@router.get("/health/ai")
def ai_health_status(db: Db, _: Admin) -> AIHealthOut:
    """The model, the document search and the latest evaluation run."""
    return ai_health.ai(db)


@router.get("/health/ingestion")
def ingestion_health(db: Db, _: Admin, page: Paging) -> IngestionHealthOut:
    """The document worker, documents by status, and the ones that failed."""
    return ai_health.ingestion(db, page.limit, page.offset)
