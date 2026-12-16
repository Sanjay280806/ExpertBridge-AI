"""Request IDs, one access-log line per request, and a safe answer to unexpected errors."""

import logging
import re
import time
import uuid

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_body
from app.core.logging import request_id_var

logger = logging.getLogger("app.access")
_SAFE_ID = re.compile(r"^[\w-]{8,64}$")


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = dict(scope["headers"]).get(b"x-request-id", b"").decode("latin-1")
        request_id = incoming if _SAFE_ID.match(incoming) else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status: int | None = None

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [
                    *message.get("headers", []),
                    (b"x-request-id", request_id.encode()),
                ]
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception:
            # The details go to the log only. The user never sees a stack trace.
            logger.exception("Unexpected error")
            if status is not None:
                raise
            response = JSONResponse(
                error_body("INTERNAL_ERROR", "Something went wrong on our side. Please try again."),
                500,
            )
            await response(scope, receive, send_with_id)
        finally:
            if not scope["path"].startswith("/api/v1/health"):
                logger.info(
                    "request",
                    extra={
                        "method": scope["method"],
                        "path": scope["path"][:300],
                        "status": status,
                        "duration_ms": round((time.perf_counter() - started) * 1000),
                    },
                )
            request_id_var.reset(token)
