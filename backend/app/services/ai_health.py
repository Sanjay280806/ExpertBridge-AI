"""The admin AI health page (slice 2.1): is the AI working, and how well does it answer?"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models import KnowledgeSource
from app.models.knowledge import INGESTION_STATUSES
from app.schemas import (
    AIHealthOut,
    EvaluationRunOut,
    IngestionHealthOut,
    KnowledgeSourceOut,
    PageOf,
)
from app.services import health, registry
from app.services.ai.answering import PROMPT_VERSION
from app.services.ai.evaluation import latest_run
from app.services.rag.retrieval import usable_sources


def ai(db: Session) -> AIHealthOut:
    settings = get_settings()
    components = health.check_components()
    llm = registry.llm()
    run = latest_run(db)
    return AIHealthOut(
        model_status=components["ai_model"],
        provider=llm.name,
        model=llm.model or None,
        prompt_version=PROMPT_VERSION,
        search_status=components["vector_store"],
        search_model=settings.embedding_model,
        min_relevance=settings.ai_min_relevance,
        documents_in_use=db.scalar(
            select(func.count()).select_from(KnowledgeSource).where(usable_sources())
        )
        or 0,
        latest_evaluation=EvaluationRunOut.of(run) if run else None,
    )


def ingestion(db: Session, limit: int, offset: int) -> IngestionHealthOut:
    counts = dict.fromkeys(INGESTION_STATUSES, 0)
    counts.update(
        db.execute(
            select(KnowledgeSource.status, func.count()).group_by(KnowledgeSource.status)
        ).all()
    )
    failed = db.scalars(
        select(KnowledgeSource)
        .where(KnowledgeSource.status == "failed")
        .options(joinedload(KnowledgeSource.owner))
        .order_by(KnowledgeSource.uploaded_at.desc(), KnowledgeSource.id)
        .limit(limit)
        .offset(offset)
    )
    return IngestionHealthOut(
        worker_status=health.check_components()["worker"],
        counts=counts,
        failed=PageOf(
            items=[KnowledgeSourceOut.of(source) for source in failed], total=counts["failed"]
        ),
    )
