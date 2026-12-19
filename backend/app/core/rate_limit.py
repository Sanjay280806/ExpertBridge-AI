"""Counts attempts per minute in Redis, with an in-process fallback if Redis is down."""

import hashlib
import logging
import threading
import time
from collections.abc import Callable
from functools import lru_cache

import redis

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger("app.rate_limit")
_WINDOW_SECONDS = 60
_REDIS_PAUSE_SECONDS = 30
_redis_paused_until = 0.0


@lru_cache
def get_redis() -> redis.Redis:
    return redis.Redis.from_url(
        get_settings().redis_url, socket_connect_timeout=2, socket_timeout=2, decode_responses=True
    )


class _LocalCounter:
    def __init__(self) -> None:
        self._counts: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def increment(self, key: str) -> int:
        now = time.monotonic()
        with self._lock:
            self._counts = {k: v for k, v in self._counts.items() if v[1] > now}
            count, expires = self._counts.get(key, (0, now + _WINDOW_SECONDS))
            self._counts[key] = (count + 1, expires)
            return count + 1

    def clear(self, key: str) -> None:
        with self._lock:
            self._counts.pop(key, None)


_local = _LocalCounter()


def _key(scope: str, identity: str) -> str:
    # Hashed, so that email addresses are not stored in Redis.
    return f"rate:{scope}:{hashlib.sha256(identity.encode()).hexdigest()[:32]}"


def _redis_is_paused() -> bool:
    return time.monotonic() < _redis_paused_until


def _pause_redis() -> None:
    """Looking for a stopped server takes seconds, so nobody should wait for it at every step."""
    global _redis_paused_until
    _redis_paused_until = time.monotonic() + _REDIS_PAUSE_SECONDS
    logger.warning("Redis is unavailable; counting attempts in this process for a while")


def with_redis(work: Callable[[redis.Redis], object]) -> None:
    """For messages that may be lost. Does nothing while Redis is away."""
    if _redis_is_paused():
        return
    try:
        work(get_redis())
    except redis.RedisError:
        _pause_redis()


def _increment(key: str) -> int:
    if not _redis_is_paused():
        try:
            pipe = get_redis().pipeline()
            pipe.incr(key)
            pipe.expire(key, _WINDOW_SECONDS, nx=True)
            return int(pipe.execute()[0])
        except redis.RedisError:
            _pause_redis()
    return _local.increment(key)


def check_rate_limit(
    scope: str,
    identity: str,
    limit: int,
    message: str = "Too many attempts. Please wait a minute and try again.",
) -> None:
    if _increment(_key(scope, identity)) > limit:
        raise AppError(429, "RATE_LIMITED", message, headers={"Retry-After": str(_WINDOW_SECONDS)})


def reset_rate_limit(scope: str, identity: str) -> None:
    key = _key(scope, identity)
    _local.clear(key)
    if _redis_is_paused():
        return
    try:
        get_redis().delete(key)
    except redis.RedisError:
        _pause_redis()
