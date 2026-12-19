"""How the API hands work to the background worker."""

import uuid
from typing import Any


class QueueUnavailable(Exception):
    pass


def enqueue_ingestion(source_id: uuid.UUID) -> None:
    from app.workers.tasks import ingest_document

    _send(ingest_document, source_id)


def enqueue_article(article_id: uuid.UUID) -> None:
    """Makes an approved article searchable (slice 4.1)."""
    from app.workers.tasks import index_article

    _send(index_article, article_id)


def enqueue_emails() -> None:
    """Sends the notifications that wait for email (slice 7.7)."""
    from app.workers.tasks import send_emails

    _send(send_emails)


def _send(task: Any, record_id: uuid.UUID | None = None) -> None:
    from kombu.exceptions import OperationalError
    from redis.exceptions import RedisError

    from app.core.logging import request_id_var

    try:
        task.apply_async(
            args=[str(record_id)] if record_id else [],
            kwargs={"request_id": request_id_var.get()},
            retry=True,
            retry_policy={"max_retries": 2, "interval_start": 0.2},
        )
    except (OperationalError, RedisError, OSError) as exc:
        raise QueueUnavailable from exc


def worker_is_running() -> bool:
    from app.workers.celery_app import celery_app

    try:
        return bool(celery_app.control.ping(timeout=1.0))
    except Exception:
        return False
