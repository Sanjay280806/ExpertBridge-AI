"""The audit log viewer and the read-only configuration page (slice 6.6, spec §7.14, §14).

Audit entries hold IDs and small facts, never message text, so the viewer shows those. Names are
added for documents, articles, people, teams and categories, which administrators may see anyway.
Tickets and conversations show only their ID (decision D17).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AuditLog,
    Category,
    KnowledgeArticle,
    KnowledgeSource,
    Team,
    User,
)
from app.services import email, registry
from app.services import settings as app_settings
from app.services.ai.answering import PROMPT_VERSION

# Names that administrators may see. Anything else shows only its ID.
_NAMED: dict[str, tuple[type, str]] = {
    "knowledge_source": (KnowledgeSource, "title"),
    "knowledge_article": (KnowledgeArticle, "title"),
    "user": (User, "name"),
    "team": (Team, "name"),
    "category": (Category, "name"),
}


@dataclass(frozen=True)
class AuditFilter:
    action: str | None = None
    actor_id: uuid.UUID | None = None
    entity_type: str | None = None
    entity_id: uuid.UUID | None = None
    since: datetime | None = None
    until: datetime | None = None


def _query(filters: AuditFilter) -> Select:
    query = select(AuditLog)
    if filters.action:
        # "document." finds every document action; a full name finds one.
        action = filters.action.strip()
        if action.endswith("."):
            query = query.where(AuditLog.action.startswith(action, autoescape=True))
        else:
            query = query.where(AuditLog.action == action)
    if filters.actor_id:
        query = query.where(AuditLog.actor_user_id == filters.actor_id)
    if filters.entity_type:
        query = query.where(AuditLog.entity_type == filters.entity_type)
    if filters.entity_id:
        query = query.where(AuditLog.entity_id == filters.entity_id)
    if filters.since:
        query = query.where(AuditLog.created_at >= filters.since)
    if filters.until:
        query = query.where(AuditLog.created_at < filters.until)
    return query


def search(
    db: Session, filters: AuditFilter, limit: int, offset: int
) -> tuple[list[AuditLog], int, dict[uuid.UUID, str], dict[uuid.UUID, str]]:
    """Newest first, with the names of the people and of the things the entries are about."""
    query = _query(filters)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    entries = list(
        db.scalars(
            query.order_by(AuditLog.created_at.desc(), AuditLog.id).limit(limit).offset(offset)
        )
    )
    actor_ids = {entry.actor_user_id for entry in entries if entry.actor_user_id}
    actors = dict(db.execute(select(User.id, User.name).where(User.id.in_(actor_ids))).all())
    names: dict[uuid.UUID, str] = {}
    for entity_type, (model, column) in _NAMED.items():
        ids = {e.entity_id for e in entries if e.entity_type == entity_type and e.entity_id}
        if ids:
            names |= dict(
                db.execute(select(model.id, getattr(model, column)).where(model.id.in_(ids))).all()
            )
    return entries, total, actors, names


def actions(db: Session) -> list[str]:
    """Every action recorded so far, for the filter."""
    return list(db.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)))


def entity_types(db: Session) -> list[str]:
    return list(db.scalars(select(AuditLog.entity_type).distinct().order_by(AuditLog.entity_type)))


# --- Configuration ------------------------------------------------------------------------------


def configuration(db: Session) -> dict:
    """What the application runs with. Secrets only say whether they are set, never their value;
    addresses of services are left out, because they can hold passwords."""
    settings = get_settings()
    llm = registry.llm()
    secrets = {
        "SECRET_KEY": bool(settings.secret_key.get_secret_value()),
        "DATABASE_URL": bool(settings.database_url),
        "REDIS_URL": bool(settings.redis_url),
        "LOCAL_LLM_API_KEY": bool(settings.local_llm_api_key.get_secret_value()),
        "GEMINI_API_KEY": bool(settings.gemini_api_key.get_secret_value()),
        "S3_ACCESS_KEY": bool(settings.s3_access_key.get_secret_value()),
        "S3_SECRET_KEY": bool(settings.s3_secret_key.get_secret_value()),
        "SMTP_PASSWORD": bool(settings.smtp_password.get_secret_value()),
    }
    return {
        "environment": settings.app_env,
        "ai": {
            "provider": llm.name,
            "model": llm.model,
            "mode": llm.mode,
            "prompt_version": PROMPT_VERSION,
            "embedding_model": settings.embedding_model,
            "reranker_model": settings.reranker_model or None,
            "vector_store": settings.vector_store,
            "retrieval_top_k": settings.ai_retrieval_top_k,
            "min_relevance": settings.ai_min_relevance,
            "timeout_seconds": settings.llm_timeout_seconds,
        },
        "file_storage": settings.file_storage,
        "email": email.enabled(),
        "secrets": [{"name": name, "set": value} for name, value in secrets.items()],
        "limits": {
            "access_token_minutes": settings.access_token_expire_minutes,
            "session_max_hours": settings.session_max_hours,
            "max_upload_mb": settings.max_upload_size_mb,
            "allowed_upload_types": settings.allowed_upload_types,
            "max_question_chars": settings.max_question_chars,
            "chat_per_minute": settings.rate_limit_chat_per_minute,
            "login_per_minute": settings.rate_limit_login_per_minute,
            "upload_per_minute": settings.rate_limit_upload_per_minute,
            "invitation_hours": settings.invitation_expire_hours,
            "password_reset_hours": settings.password_reset_expire_hours,
        },
        # The organisation's own settings, changed on the admin pages.
        "settings": {key: app_settings.get(db, key) for key in sorted(app_settings.DEFAULTS)},
    }
