import uuid
from pathlib import PurePath
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.api.deps import Db, Paging, require
from app.core.config import get_settings
from app.core.permissions import Permission
from app.schemas import KnowledgeSourceOut, PageOf
from app.services import knowledge
from app.services.auth import CurrentUser
from app.services.files import check_text_upload

router = APIRouter(prefix="/knowledge/sources", tags=["knowledge"])
Manager = Annotated[CurrentUser, Depends(require(Permission.MANAGE_KNOWLEDGE))]


@router.get("")
def list_sources(db: Db, _: Manager, page: Paging) -> PageOf[KnowledgeSourceOut]:
    items, total = knowledge.list_sources(db, page.limit, page.offset)
    return PageOf(items=[KnowledgeSourceOut.of(item) for item in items], total=total)


@router.post("", status_code=201)
def upload_source(
    db: Db,
    current: Manager,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form(max_length=200)] = "",
) -> KnowledgeSourceOut:
    settings = get_settings()
    checked = check_text_upload(
        file.filename or "", file.file, settings.upload_types, settings.max_upload_bytes
    )
    title = " ".join(title.replace("\x00", "").split()) or PurePath(checked.name).stem
    return KnowledgeSourceOut.of(knowledge.add_source(db, current.id, checked, title))


@router.get("/{source_id}")
def get_source(source_id: uuid.UUID, db: Db, _: Manager) -> KnowledgeSourceOut:
    return KnowledgeSourceOut.of(knowledge.get_source(db, source_id))


@router.post("/{source_id}/approve")
def approve_source(source_id: uuid.UUID, db: Db, current: Manager) -> KnowledgeSourceOut:
    return KnowledgeSourceOut.of(knowledge.approve(db, current.id, source_id))
