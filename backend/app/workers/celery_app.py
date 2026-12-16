"""Background worker. Start it with: celery -A app.workers.celery_app worker"""

import logging

from celery import Celery
from celery.signals import setup_logging, worker_process_init, worker_ready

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
)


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
