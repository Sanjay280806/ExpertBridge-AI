"""Background worker. Start it with: celery -A app.workers.celery_app worker"""

import logging
from pathlib import Path

from celery import Celery
from celery.signals import heartbeat_sent, setup_logging, worker_process_init, worker_ready

from app.core.config import get_settings
from app.core.logging import configure_logging

celery_app = Celery("expertbridge", broker=get_settings().redis_url, include=["app.workers.tasks"])
celery_app.conf.update(
    task_ignore_result=True,
    task_serializer="json",
    accept_content=["json"],
    # A task is confirmed only when finished, so a crashed worker does not lose a document.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 3600},
    # Scheduled jobs (Phase 6). The worker runs the scheduler itself (`--beat`), so this small
    # setup needs no extra container. Times are UTC.
    timezone="UTC",
    beat_schedule={
        "publish-announcements": {"task": "publish_announcements", "schedule": 300.0},
        # Catches what could not be sent at once (slice 7.7). Does nothing while email is off.
        "send-emails": {"task": "send_emails", "schedule": 300.0},
        # Once a day. With every retention period at 0 (the default) it removes nothing.
        "apply-retention": {"task": "apply_retention", "schedule": 24 * 3600.0},
    },
    beat_schedule_filename="/tmp/celerybeat-schedule",  # noqa: S108
)


# The health check in docker-compose.yml looks at the age of this file. Asking the worker with a
# Celery command would use a whole processor core for some seconds, every 30 seconds.
_ALIVE = Path("/tmp/worker-alive")  # noqa: S108


@heartbeat_sent.connect
def _show_that_the_worker_is_alive(**_: object) -> None:
    """Celery calls this every two seconds, as long as it is connected to the queue."""
    _ALIVE.touch()


@setup_logging.connect
def _use_our_logging(**_: object) -> None:
    configure_logging()


@worker_ready.connect
def _resume(**_: object) -> None:
    from app.workers.tasks import resume_unfinished

    try:
        resume_unfinished()
    except Exception:
        # The worker must start anyway, so that new documents are processed.
        logging.getLogger("app.worker").warning("Could not look for unfinished documents")


@worker_process_init.connect
def _prepare_search_model(**_: object) -> None:
    from app.services import registry

    registry.warm_up_search()
