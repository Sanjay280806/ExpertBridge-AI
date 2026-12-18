import uuid
from datetime import datetime
from pathlib import PurePath
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile

from app.api.deps import Db, Paging, SignedIn, require
from app.core.config import get_settings
from app.core.permissions import Permission
from app.core.rate_limit import check_rate_limit
from app.schemas import (
    AccessIn,
    AccessOptionsOut,
    CategoryOut,
    KnowledgeSourceOut,
    KnowledgeSourceUpdate,
    PageOf,
    RejectIn,
    RoleName,
    TeamOut,
)
from app.services import access, knowledge
from app.services.auth import CurrentUser
from app.services.files import CheckedFile, check_upload

router = APIRouter(prefix="/knowledge", tags=["knowledge"])
Manager = Annotated[CurrentUser, Depends(require(Permission.MANAGE_KNOWLEDGE))]


def _clean_title(title: str) -> str:
    return " ".join(title.replace("\x00", "").split())


def checked_upload(current: CurrentUser, file: UploadFile) -> CheckedFile:
    """The checks for every uploaded file: documents and ticket attachments (D19)."""
    settings = get_settings()
    check_rate_limit("upload", str(current.id), settings.rate_limit_upload_per_minute)
    return check_upload(
        file.filename or "", file.file, settings.upload_types, settings.max_upload_bytes
    )


@router.get("/categories")
def list_categories(db: Db, _: Manager) -> list[CategoryOut]:
    return [CategoryOut.model_validate(item) for item in knowledge.list_categories(db)]


@router.get("/access-options")
def access_options(db: Db, _: Manager) -> AccessOptionsOut:
    teams, roles = access.options(db)
    return AccessOptionsOut(teams=[TeamOut.of(team) for team in teams], roles=roles)


@router.get("/sources")
def list_sources(
    db: Db,
    _: Manager,
    page: Paging,
    state: knowledge.SourceState | None = None,
    category_id: uuid.UUID | None = None,
    search: Annotated[str, Query(max_length=200)] = "",
) -> PageOf[KnowledgeSourceOut]:
    items, total = knowledge.list_sources(
        db, page.limit, page.offset, state=state, category_id=category_id, search=search
    )
    return PageOf(items=[KnowledgeSourceOut.of(item) for item in items], total=total)


@router.post("/sources", status_code=201)
def upload_source(
    db: Db,
    current: Manager,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form(max_length=200)] = "",
    description: Annotated[str, Form(max_length=2000)] = "",
    category_id: Annotated[uuid.UUID | None, Form()] = None,
    expires_at: Annotated[datetime | None, Form()] = None,
    access_scope: Annotated[access.AccessScope, Form()] = "organisation",
    team_ids: Annotated[list[uuid.UUID], Form(max_length=50)] = [],  # noqa: B006 - FastAPI copies it
    roles: Annotated[list[RoleName], Form(max_length=10)] = [],  # noqa: B006 - FastAPI copies it
) -> KnowledgeSourceOut:
    checked = checked_upload(current, file)
    source = knowledge.add_source(
        db,
        current.id,
        checked,
        _clean_title(title) or PurePath(checked.name).stem,
        description.replace("\x00", "").strip(),
        category_id=category_id,
        expires_at=expires_at,
        access_scope=access_scope,
        team_ids=team_ids,
        roles=roles,
    )
    return KnowledgeSourceOut.of(knowledge.get_source(db, source.id))


@router.get("/sources/{source_id}")
def get_source(source_id: uuid.UUID, db: Db, _: Manager) -> KnowledgeSourceOut:
    return KnowledgeSourceOut.of(knowledge.get_source(db, source_id))


@router.patch("/sources/{source_id}")
def update_source(
    source_id: uuid.UUID, body: KnowledgeSourceUpdate, db: Db, current: Manager
) -> KnowledgeSourceOut:
    changes = body.model_dump(include=body.model_fields_set)
    return KnowledgeSourceOut.of(knowledge.update(db, current.id, source_id, changes))


@router.put("/sources/{source_id}/access")
def set_access(
    source_id: uuid.UUID, body: AccessIn, db: Db, current: Manager
) -> KnowledgeSourceOut:
    knowledge.set_access(db, current.id, source_id, body.scope, body.team_ids, body.roles)
    return KnowledgeSourceOut.of(knowledge.get_source(db, source_id))


@router.get("/sources/{source_id}/file")
def open_file(source_id: uuid.UUID, db: Db, current: SignedIn) -> Response:
    """Downloads the document, if the reader may use it. Otherwise "not found"."""
    source, data = knowledge.open_file(db, current, source_id)
    return Response(
        data,
        media_type=source.mime_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(source.file_name)}",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/sources/{source_id}")
def archive_source(source_id: uuid.UUID, db: Db, current: Manager) -> KnowledgeSourceOut:
    """Archives the document. Its file and history are kept."""
    return KnowledgeSourceOut.of(knowledge.archive(db, current.id, source_id))


@router.get("/sources/{source_id}/versions")
def list_versions(source_id: uuid.UUID, db: Db, _: Manager) -> list[KnowledgeSourceOut]:
    return [KnowledgeSourceOut.of(item) for item in knowledge.versions(db, source_id)]


@router.post("/sources/{source_id}/replace", status_code=201)
def replace_source(
    source_id: uuid.UUID,
    db: Db,
    current: Manager,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form(max_length=200)] = "",
) -> KnowledgeSourceOut:
    checked = checked_upload(current, file)
    source = knowledge.replace(db, current.id, source_id, checked, _clean_title(title))
    return KnowledgeSourceOut.of(source)


@router.post("/sources/{source_id}/approve")
def approve_source(source_id: uuid.UUID, db: Db, current: Manager) -> KnowledgeSourceOut:
    return KnowledgeSourceOut.of(knowledge.approve(db, current.id, source_id))


@router.post("/sources/{source_id}/reject")
def reject_source(
    source_id: uuid.UUID, body: RejectIn, db: Db, current: Manager
) -> KnowledgeSourceOut:
    return KnowledgeSourceOut.of(knowledge.reject(db, current.id, source_id, body.reason))


@router.post("/sources/{source_id}/reprocess")
def reprocess_source(source_id: uuid.UUID, db: Db, current: Manager) -> KnowledgeSourceOut:
    check_rate_limit("upload", str(current.id), get_settings().rate_limit_upload_per_minute)
    return KnowledgeSourceOut.of(knowledge.reprocess(db, current.id, source_id))
