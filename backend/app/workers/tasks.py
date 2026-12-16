import uuid

from app.core.db import session_scope
from app.services.ingestion.service import ingest_source
from app.workers.celery_app import celery_app


@celery_app.task(name="ingest_document")
def ingest_document(source_id: str) -> None:
    with session_scope() as db:
        ingest_source(db, uuid.UUID(source_id))
