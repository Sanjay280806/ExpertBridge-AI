"""Background worker. Start it with: celery -A app.workers.celery_app worker"""

from celery import Celery
from celery.signals import setup_logging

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
