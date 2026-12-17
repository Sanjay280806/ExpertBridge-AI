"""Managing the company documents that the AI may use, through their whole life.

A document is uploaded, processed, then approved or rejected. Later it can be changed, replaced
by a new version, expire, or be archived. Whether the AI may use it is decided in one place:
`usable_sources()` in app.services.rag.retrieval.
"""

import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import ColumnElement, and_, delete, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.errors import AppError, conflict, not_found
from app.core.permissions import Permission
from app.models import (
    Category,
    KnowledgeAccessGrant,
    KnowledgeSource,
    Role,
    Team,
    utcnow,
)
from app.services import audit, registry
from app.services.auth import CurrentUser
from app.services.files import CheckedFile
from app.services.rag.retrieval import usable_sources, viewer_of
from app.services.rag.vector_store import VectorStoreError
from app.workers import queue

logger = logging.getLogger("app.knowledge")

AccessScope = Literal["organisation", "team", "restricted"]
# Loads what KnowledgeSourceOut shows, in a fixed number of queries.
_SHOWN = (
    joinedload(KnowledgeSource.owner),
    joinedload(KnowledgeSource.category),
    selectinload(KnowledgeSource.grants).joinedload(KnowledgeAccessGrant.team),
    selectinload(KnowledgeSource.grants).joinedload(KnowledgeAccessGrant.role),
)

SourceState = Literal[
    "in_use", "needs_approval", "rejected", "processing", "failed", "expired", "archived"
]


def _is_expired() -> ColumnElement[bool]:
    return and_(KnowledgeSource.expires_at.is_not(None), KnowledgeSource.expires_at <= func.now())


def _state_rule(state: SourceState | None) -> ColumnElement[bool]:
    not_archived = KnowledgeSource.status != "archived"
    rules: dict[str | None, ColumnElement[bool]] = {
        None: not_archived,
        "in_use": usable_sources(),
        "needs_approval": and_(
            KnowledgeSource.status == "indexed", KnowledgeSource.approval_status == "pending"
        ),
        "rejected": and_(not_archived, KnowledgeSource.approval_status == "rejected"),
        "processing": KnowledgeSource.status.in_(("pending", "processing")),
        "failed": KnowledgeSource.status == "failed",
        "expired": and_(not_archived, _is_expired()),
        "archived": KnowledgeSource.status == "archived",
    }
    return rules[state]


def list_sources(
    db: Session,
    limit: int,
    offset: int,
    *,
    state: SourceState | None = None,
    category_id: uuid.UUID | None = None,
    search: str = "",
) -> tuple[list[KnowledgeSource], int]:
    """Archived documents are listed only when asked for."""
    rules = [_state_rule(state)]
    if category_id is not None:
        rules.append(KnowledgeSource.category_id == category_id)
    if search.strip():
        pattern = "%" + search.strip().replace("\\", "\\\\").replace("%", r"\%") + "%"
        rules.append(
            or_(
                KnowledgeSource.title.ilike(pattern, escape="\\"),
                KnowledgeSource.file_name.ilike(pattern, escape="\\"),
            )
        )
    total = db.scalar(select(func.count()).select_from(KnowledgeSource).where(*rules)) or 0
    items = db.scalars(
        select(KnowledgeSource)
        .where(*rules)
        .options(*_SHOWN)
        .order_by(KnowledgeSource.uploaded_at.desc(), KnowledgeSource.id)
        .limit(limit)
        .offset(offset)
    )
    return list(items), total


def list_categories(db: Session) -> list[Category]:
    return list(db.scalars(select(Category).where(Category.active).order_by(Category.name)))


def access_options(db: Session) -> tuple[list[Team], list[str]]:
    """The teams and roles a document can be shared with."""
    teams = db.scalars(select(Team).options(joinedload(Team.department)).order_by(Team.name))
    return list(teams), list(db.scalars(select(Role.name).order_by(Role.name)))


def get_source(db: Session, source_id: uuid.UUID, *, lock: bool = False) -> KnowledgeSource:
    query = select(KnowledgeSource).where(KnowledgeSource.id == source_id)
    # A locked row is about to change, so what it shows is loaded later, after the change.
    query = query.with_for_update(of=KnowledgeSource) if lock else query.options(*_SHOWN)
    source = db.scalar(query)
    if source is None:
        raise not_found("document")
    return source


def _check_category(db: Session, category_id: uuid.UUID | None) -> None:
    if category_id is None:
        return
    category = db.get(Category, category_id)
    if category is None or not category.active:
        raise AppError(422, "UNKNOWN_CATEGORY", "Choose one of the listed categories.")


def _check_expiry(expires_at: datetime | None) -> datetime | None:
    if expires_at is None:
        return None
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= utcnow():
        raise AppError(422, "EXPIRY_IN_PAST", "Choose an expiry date in the future.")
    return expires_at


def _refuse_archived(source: KnowledgeSource, action: str) -> None:
    if source.status == "archived":
        raise conflict("DOCUMENT_ARCHIVED", f"Archived documents cannot be {action}.")


def _refuse_duplicate(db: Session, file: CheckedFile) -> None:
    """The same file may be uploaded again only after the earlier copy was archived.

    Only document managers upload, and they may open every document in the documents console,
    whatever its access, so the earlier copy is always named.
    """
    existing = db.scalar(
        select(KnowledgeSource)
        .where(KnowledgeSource.checksum == file.checksum, KnowledgeSource.status != "archived")
        .order_by(KnowledgeSource.uploaded_at)
        .limit(1)
    )
    if existing is None:
        return
    message = f'This file has already been uploaded as "{existing.title}".'
    if existing.status == "failed":
        message += " To try it again, use Reprocess on that document."
    raise AppError(409, "DUPLICATE_DOCUMENT", message, details=[{"source_id": str(existing.id)}])


def add_source(
    db: Session,
    owner_id: uuid.UUID,
    file: CheckedFile,
    title: str,
    description: str = "",
    *,
    category_id: uuid.UUID | None = None,
    expires_at: datetime | None = None,
    replaces: KnowledgeSource | None = None,
    access_scope: AccessScope = "organisation",
    team_ids: Sequence[uuid.UUID] = (),
    roles: Sequence[str] = (),
) -> KnowledgeSource:
    _refuse_duplicate(db, file)
    _check_category(db, category_id)
    expires_at = _check_expiry(expires_at)
    grants = _grants(db, access_scope, team_ids, roles, owner_id)
    storage = registry.storage()
    key = storage.save("knowledge", file.extension, file.data)
    source = KnowledgeSource(
        title=title,
        description=description,
        file_name=file.name,
        storage_key=key,
        mime_type=file.mime_type,
        file_size=len(file.data),
        checksum=file.checksum,
        owner_user_id=owner_id,
        category_id=category_id,
        expires_at=expires_at,
        replaces_source_id=replaces.id if replaces else None,
        version=replaces.version + 1 if replaces else 1,
        access_scope=access_scope,
        grants=grants,
    )
    try:
        db.add(source)
        db.flush()
        facts = {"replaces": str(replaces.id)} if replaces else {}
        audit.record(db, "document.uploaded", "knowledge_source", source.id, owner_id, **facts)
        db.commit()
    except Exception:
        storage.delete(key)
        raise
    _queue(db, source, "Please upload the document again.")
    return source


def replace(
    db: Session, owner_id: uuid.UUID, source_id: uuid.UUID, file: CheckedFile, title: str
) -> KnowledgeSource:
    """Adds a new version. The current version stays in use until the new one is approved (D7)."""
    current = get_source(db, source_id, lock=True)
    _refuse_archived(current, "replaced")
    waiting = db.scalar(
        select(KnowledgeSource).where(
            KnowledgeSource.replaces_source_id == current.id,
            KnowledgeSource.status.in_(("pending", "processing", "indexed")),
            KnowledgeSource.approval_status == "pending",
        )
    )
    if waiting is not None:
        raise conflict(
            "REPLACEMENT_WAITING",
            f"Version {waiting.version} of this document is already waiting for approval. "
            "Approve, reject or archive it first.",
        )
    expires_at = (
        current.expires_at if current.expires_at and current.expires_at > utcnow() else None
    )
    source = add_source(
        db,
        owner_id,
        file,
        title or current.title,
        current.description,
        category_id=current.category_id,
        expires_at=expires_at,
        replaces=current,
    )
    # Shared exactly like the current version. The new version waits for approval, so it is
    # never used before this is saved.
    source.access_scope = current.access_scope
    source.grants = [
        KnowledgeAccessGrant(
            team_id=grant.team_id, role_id=grant.role_id, user_id=grant.user_id, created_by=owner_id
        )
        for grant in current.grants
    ]
    db.commit()
    return source


def _grants(
    db: Session,
    scope: AccessScope,
    team_ids: Sequence[uuid.UUID],
    roles: Sequence[str],
    actor_id: uuid.UUID,
) -> list[KnowledgeAccessGrant]:
    """Checks an access choice. Team documents name teams; restricted ones teams or roles."""

    def invalid(message: str) -> AppError:
        return AppError(422, "ACCESS_INVALID", message)

    team_ids, roles = list(dict.fromkeys(team_ids)), list(dict.fromkeys(roles))
    if scope == "organisation" and (team_ids or roles):
        raise invalid("A document for the whole organisation is not limited to teams or roles.")
    if scope == "team" and (not team_ids or roles):
        raise invalid("Choose at least one team, and no roles, for a team document.")
    if scope == "restricted" and not (team_ids or roles):
        raise invalid("Choose at least one team or role that may use this document.")

    known_teams = set(db.scalars(select(Team.id).where(Team.id.in_(team_ids))))
    role_ids = dict(db.execute(select(Role.name, Role.id).where(Role.name.in_(roles))).all())
    if len(known_teams) != len(team_ids) or len(role_ids) != len(roles):
        raise invalid("Choose from the listed teams and roles.")
    return [KnowledgeAccessGrant(team_id=id_, created_by=actor_id) for id_ in team_ids] + [
        KnowledgeAccessGrant(role_id=role_ids[name], created_by=actor_id) for name in roles
    ]


def set_access(
    db: Session,
    actor_id: uuid.UUID,
    source_id: uuid.UUID,
    scope: AccessScope,
    team_ids: Sequence[uuid.UUID],
    roles: Sequence[str],
) -> KnowledgeSource:
    """Replaces who may use the document. Takes effect on the next question."""
    source = get_source(db, source_id, lock=True)
    _refuse_archived(source, "changed")
    grants = _grants(db, scope, team_ids, roles, actor_id)
    db.execute(
        delete(KnowledgeAccessGrant).where(KnowledgeAccessGrant.knowledge_source_id == source.id)
    )
    db.expire(source, ["grants"])
    source.access_scope = scope
    source.grants = grants
    audit.record(
        db, "document.access_changed", "knowledge_source", source.id, actor_id, scope=scope
    )
    db.commit()
    return source


def open_file(
    db: Session, current: CurrentUser, source_id: uuid.UUID
) -> tuple[KnowledgeSource, bytes]:
    """The stored file, for a cited source or the documents console.

    Document managers may open every document. Everyone else may open only a document the AI
    may use for them, and gets "not found" otherwise, so that nobody learns it exists.
    """
    query = select(KnowledgeSource).where(KnowledgeSource.id == source_id)
    if not current.can(Permission.MANAGE_KNOWLEDGE):
        query = query.where(usable_sources(viewer_of(current.user, current.roles)))
    source = db.scalar(query)
    if source is None:
        raise not_found("document")
    try:
        data = registry.storage().read(source.storage_key)
    except OSError as exc:
        logger.warning("Stored file is missing", extra={"source_id": str(source.id)})
        raise not_found("document") from exc
    audit.record(db, "document.opened", "knowledge_source", source.id, current.id)
    db.commit()
    return source, data


def versions(db: Session, source_id: uuid.UUID) -> list[KnowledgeSource]:
    """Every version of the document, oldest first, including rejected and archived ones."""
    root = get_source(db, source_id)
    seen = {root.id}
    while root.replaces_source_id is not None and root.replaces_source_id not in seen:
        root = get_source(db, root.replaces_source_id)
        seen.add(root.id)

    found, frontier = [root], [root.id]
    while frontier:
        newer = db.scalars(
            select(KnowledgeSource).where(KnowledgeSource.replaces_source_id.in_(frontier))
        ).all()
        newer = [item for item in newer if item.id not in {source.id for source in found}]
        found.extend(newer)
        frontier = [item.id for item in newer]
    return sorted(found, key=lambda item: (item.version, item.uploaded_at))


def update(
    db: Session, actor_id: uuid.UUID, source_id: uuid.UUID, changes: dict
) -> KnowledgeSource:
    """Changes the details of a document. A new file needs a new version instead."""
    source = get_source(db, source_id, lock=True)
    _refuse_archived(source, "changed")
    if changes.get("title") is None:
        changes.pop("title", None)
    if changes.get("description") is None:
        changes.pop("description", None)
    if "category_id" in changes:
        _check_category(db, changes["category_id"])
    if "expires_at" in changes:
        changes["expires_at"] = _check_expiry(changes["expires_at"])
    for field, value in changes.items():
        setattr(source, field, value)
    audit.record(
        db, "document.updated", "knowledge_source", source.id, actor_id, fields=sorted(changes)
    )
    db.commit()
    return source


def _queue(db: Session, source: KnowledgeSource, advice: str) -> None:
    try:
        queue.enqueue_ingestion(source.id)
    except queue.QueueUnavailable:
        logger.warning("Could not queue document", extra={"source_id": str(source.id)})
        source.status = "failed"
        source.error_message = f"The processing service could not be reached. {advice}"
        db.commit()


def reprocess(db: Session, actor_id: uuid.UUID, source_id: uuid.UUID) -> KnowledgeSource:
    """Reads the stored file again, for example after a failure or a fix in the readers.

    An approved document stays approved. It is used in answers again once it is processed.
    """
    source = get_source(db, source_id, lock=True)
    if source.status in ("pending", "processing"):
        raise conflict("DOCUMENT_BUSY", "This document is already being processed.")
    _refuse_archived(source, "processed again")
    source.status = "pending"
    source.error_message = None
    source.processed_at = None
    audit.record(db, "document.reprocessed", "knowledge_source", source.id, actor_id)
    db.commit()
    _queue(db, source, "Please try again later.")
    return source


def approve(db: Session, actor_id: uuid.UUID, source_id: uuid.UUID) -> KnowledgeSource:
    """Approving a new version archives the versions before it."""
    source = get_source(db, source_id, lock=True)
    _refuse_archived(source, "approved")
    if source.approval_status == "approved":
        return source
    if source.status != "indexed":
        raise conflict(
            "DOCUMENT_NOT_READY", "This document can be approved once it has been processed."
        )
    if source.expires_at is not None and source.expires_at <= utcnow():
        raise conflict(
            "DOCUMENT_EXPIRED", "This document has expired. Set a later expiry date first."
        )
    source.approval_status = "approved"
    source.approved_by = actor_id
    source.approved_at = utcnow()
    source.review_note = None
    audit.record(db, "document.approved", "knowledge_source", source.id, actor_id)

    earlier_id = source.replaces_source_id
    while earlier_id is not None:
        earlier = get_source(db, earlier_id, lock=True)
        if earlier.status != "archived":
            _archive(db, earlier, actor_id, replaced_by=str(source.id))
        earlier_id = earlier.replaces_source_id
    db.commit()
    return source


def reject(db: Session, actor_id: uuid.UUID, source_id: uuid.UUID, reason: str) -> KnowledgeSource:
    """Also withdraws an approved document. The reason is shown to other document managers."""
    source = get_source(db, source_id, lock=True)
    _refuse_archived(source, "rejected")
    source.approval_status = "rejected"
    source.review_note = reason
    source.approved_by = None
    source.approved_at = None
    audit.record(db, "document.rejected", "knowledge_source", source.id, actor_id)
    db.commit()
    return source


def archive(db: Session, actor_id: uuid.UUID, source_id: uuid.UUID) -> KnowledgeSource:
    source = get_source(db, source_id, lock=True)
    if source.status == "archived":
        return source
    if source.status in ("pending", "processing"):
        raise conflict(
            "DOCUMENT_BUSY", "This document is being processed. Archive it when that has finished."
        )
    _archive(db, source, actor_id)
    db.commit()
    return source


def _archive(db: Session, source: KnowledgeSource, actor_id: uuid.UUID, **facts: str) -> None:
    """The database change alone stops its use. Removing the vectors only saves space."""
    source.status = "archived"
    source.archived_at = utcnow()
    audit.record(db, "document.archived", "knowledge_source", source.id, actor_id, **facts)
    try:
        registry.vector_store().replace_source(str(source.id), [])
    except VectorStoreError:
        logger.warning("Could not remove archived vectors", extra={"source_id": str(source.id)})
