"""How the API hands work to the background worker."""

import uuid


class QueueUnavailable(Exception):
    pass


def enqueue_ingestion(source_id: uuid.UUID) -> None:
    from kombu.exceptions import OperationalError
    from redis.exceptions import RedisError

    from app.core.logging import request_id_var
    from app.workers.tasks import ingest_document

    try:
        ingest_document.apply_async(
            args=[str(source_id)],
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
