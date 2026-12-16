"""Refuses requests that are too large before their content is read into memory or to disk."""

from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import error_body

_MEGABYTE = 1024 * 1024
UPLOAD_PATH = "/api/v1/knowledge/sources"


class BodyLimitMiddleware:
    def __init__(self, app: ASGIApp, max_upload_bytes: int) -> None:
        self.app = app
        self._max_upload_bytes = max_upload_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        is_upload = scope["path"].rstrip("/") == UPLOAD_PATH
        # An upload also contains a title and separators, so it may be a little larger.
        limit = _MEGABYTE + (self._max_upload_bytes if is_upload else 0)
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            size = self._max_upload_bytes // _MEGABYTE
            body = (
                error_body("FILE_TOO_LARGE", f"This file is larger than the {size} MB limit.")
                if is_upload
                else error_body("REQUEST_TOO_LARGE", "This request is too large.")
            )
            await JSONResponse(body, 413, headers={"Connection": "close"})(scope, receive, send)
            return

        received = 0

        async def counted() -> Message:
            # The declared length can be missing, so the real content is counted too.
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(413)
            return message

        await self.app(scope, counted, send)
