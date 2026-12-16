"""Checks whether each part of the system can be reached. Never returns settings or secrets."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from typing import Literal

import redis
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.db import get_engine
from app.core.rate_limit import get_redis
from app.services import registry
from app.workers import queue

logger = logging.getLogger("app.health")
Status = Literal["up", "down", "not_configured", "simulated"]


def _database() -> Status:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return "up"
    except SQLAlchemyError:
        return "down"


def _redis() -> Status:
    try:
        return "up" if get_redis().ping() else "down"
    except redis.RedisError:
        return "down"


def _vector_store() -> Status:
    return "up" if registry.vector_store().is_reachable() else "down"


def _worker() -> Status:
    return "up" if queue.worker_is_running() else "down"


def _ai_model() -> Status:
    llm = registry.llm()
    if llm.mode != "live":
        return llm.mode
    return "up" if llm.is_reachable() else "down"


_CHECKS = {
    "database": _database,
    "redis": _redis,
    "vector_store": _vector_store,
    "worker": _worker,
    "ai_model": _ai_model,
}
_CACHE_SECONDS = 3
_cache: tuple[float, dict[str, Status]] | None = None
_lock = Lock()


def check_components() -> dict[str, Status]:
    """Runs the checks side by side, and remembers the result briefly."""
    global _cache
    with _lock:
        if _cache and time.monotonic() - _cache[0] < _CACHE_SECONDS:
            return _cache[1]
        with ThreadPoolExecutor(len(_CHECKS)) as pool:
            futures = {name: pool.submit(check) for name, check in _CHECKS.items()}
            result = {name: future.result() for name, future in futures.items()}
        _cache = (time.monotonic(), result)
        return result
