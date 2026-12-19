"""The audit log and the read-only configuration (slice 6.6). Administrators only."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime

from app.api.deps import Db, Paging, require
from app.core.permissions import Permission
from app.schemas import (
    AuditActor,
    AuditEntryOut,
    AuditFiltersOut,
    ConfigurationOut,
    PageOf,
)
from app.services import audit_view
from app.services.auth import CurrentUser

router = APIRouter(prefix="/admin", tags=["audit"])
Auditor = Annotated[CurrentUser, Depends(require(Permission.VIEW_AUDIT))]


@router.get("/audit")
def search(
    db: Db,
    _: Auditor,
    page: Paging,
    action: Annotated[str | None, Query(max_length=100)] = None,
    actor_id: uuid.UUID | None = None,
    entity_type: Annotated[str | None, Query(max_length=50)] = None,
    entity_id: uuid.UUID | None = None,
    since: AwareDatetime | None = None,
    until: AwareDatetime | None = None,
) -> PageOf[AuditEntryOut]:
    """Newest first. `action` ending in a dot (`document.`) finds every action of that kind.
    To trace a document, give `entity_type=knowledge_source` and its `entity_id`."""
    filters = audit_view.AuditFilter(
        action=action,
        actor_id=actor_id,
        entity_type=entity_type,
        entity_id=entity_id,
        since=since,
        until=until,
    )
    entries, total, actors, names = audit_view.search(db, filters, page.limit, page.offset)
    return PageOf(
        items=[
            AuditEntryOut(
                id=entry.id,
                action=entry.action,
                entity_type=entry.entity_type,
                entity_id=entry.entity_id,
                entity_name=names.get(entry.entity_id) if entry.entity_id else None,
                actor=AuditActor(id=entry.actor_user_id, name=actors[entry.actor_user_id])
                if entry.actor_user_id in actors
                else None,
                facts=entry.metadata_json or {},
                created_at=entry.created_at,
            )
            for entry in entries
        ],
        total=total,
    )


@router.get("/audit/filters")
def filters(db: Db, _: Auditor) -> AuditFiltersOut:
    """The actions and kinds of things recorded so far."""
    return AuditFiltersOut(actions=audit_view.actions(db), entity_types=audit_view.entity_types(db))


@router.get("/config")
def configuration(db: Db, _: Auditor) -> ConfigurationOut:
    """Whether each secret is set (never its value), the AI provider, model and prompt version,
    the limits and the organisation's settings."""
    return ConfigurationOut(**audit_view.configuration(db))
