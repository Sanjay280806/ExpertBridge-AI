"""Live updates: telling open pages that something changed (slice 7.2).

A message names only the kind of thing that changed, such as "tickets", never which one or what it
says. The page then asks the normal endpoints, which check access as always. So a message that
reaches the wrong person could not reveal anything.

Redis passes the messages on between the API processes and the worker. When Redis is away, nothing
is sent, and pages go on asking at intervals as before.
"""

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from typing import Literal

import redis.asyncio
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.hooks import after_commit
from app.core.rate_limit import with_redis

Topic = Literal["notifications", "tickets", "sessions"]

# Everyone who works on tickets hears that the queue changed.
MENTORS = "live:mentors"
_KEEP_ALIVE_SECONDS = 20
# The browser then connects again, which checks the sign-in from the start. Below the 300 seconds
# after which the website ends a request.
_LIFETIME_SECONDS = 270
# Changes that come together are told once.
_COLLECT_SECONDS = 0.2


def _channel(user_id: uuid.UUID) -> str:
    return f"live:{user_id}"


def tell(
    db: Session, topic: Topic, people: Iterable[uuid.UUID | None] = (), *, mentors: bool = False
) -> None:
    """After this change is saved, the open pages of these people read the topic again."""
    channels = {_channel(person) for person in people if person is not None}
    if mentors:
        channels.add(MENTORS)

    def publish(channel: str) -> None:
        with_redis(lambda client: client.publish(channel, json.dumps({"topic": topic})))

    for channel in channels:
        after_commit(db, ("live", channel, topic), lambda channel=channel: publish(channel))


async def subscribe(
    user_id: uuid.UUID, *, mentor: bool, still_allowed: Callable[[], Awaitable[bool]]
) -> AsyncIterator[str]:
    """Connects first, so that a problem is a normal error response and not a broken stream."""
    client = redis.asyncio.Redis.from_url(
        get_settings().redis_url, socket_connect_timeout=2, decode_responses=True
    )
    pubsub = client.pubsub(ignore_subscribe_messages=True)
    try:
        await pubsub.subscribe(_channel(user_id), *([MENTORS] if mentor else []))
    except (RedisError, OSError) as exc:
        await client.aclose()
        raise AppError(
            503, "LIVE_UNAVAILABLE", "Live updates are not available right now."
        ) from exc
    return _events(client, pubsub, still_allowed)


async def _events(client, pubsub, still_allowed) -> AsyncIterator[str]:
    ends = time.monotonic() + _LIFETIME_SECONDS
    try:
        yield "event: ready\ndata: {}\n\n"
        while time.monotonic() < ends:
            message = await pubsub.get_message(timeout=_KEEP_ALIVE_SECONDS)
            if message is None:
                # Signing out, deactivation and the end of a session also end this connection.
                if not await still_allowed():
                    return
                yield ": still here\n\n"
                continue
            topics = {json.loads(message["data"])["topic"]}
            await asyncio.sleep(_COLLECT_SECONDS)
            while more := await pubsub.get_message(timeout=0):
                topics.add(json.loads(more["data"])["topic"])
            if not await still_allowed():
                return
            yield f"event: change\ndata: {json.dumps({'topics': sorted(topics)})}\n\n"
    except (RedisError, OSError):
        return  # the page falls back to asking, and connects again later
    finally:
        await pubsub.aclose()
        await client.aclose()
