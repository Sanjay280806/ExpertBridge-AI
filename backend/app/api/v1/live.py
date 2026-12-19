"""Live updates for open pages, as Server-Sent Events (slice 7.2)."""

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.api.deps import Db, SignedIn
from app.core import live
from app.core.db import session_scope
from app.core.permissions import Permission
from app.core.rate_limit import check_rate_limit
from app.services.auth import load_session

router = APIRouter(tags=["live updates"])

_CONNECTIONS_PER_MINUTE = 60


@router.get("/events")
async def events(db: Db, current: SignedIn) -> StreamingResponse:
    """Events: `ready` once connected, then `change` with the topics to read again
    (`notifications`, `tickets`, `sessions`). Never what changed: the normal endpoints say that,
    and check access. The connection ends after some minutes and the browser opens a new one.

    `503 LIVE_UNAVAILABLE` without Redis. Pages then ask at intervals, as they did before.
    """
    user_id, session_id = current.id, current.session_id
    mentor = current.can(Permission.WORK_TICKETS)
    await run_in_threadpool(check_rate_limit, "live", str(user_id), _CONNECTIONS_PER_MINUTE)
    # A connection lasts minutes, so it must not keep one of the database connections.
    await run_in_threadpool(db.close)

    def signed_in() -> bool:
        with session_scope() as own:
            return load_session(own, session_id) is not None

    async def still_allowed() -> bool:
        return await run_in_threadpool(signed_in)

    stream = await live.subscribe(user_id, mentor=mentor, still_allowed=still_allowed)
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        # no-transform stops compression, which would hold the events back.
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
