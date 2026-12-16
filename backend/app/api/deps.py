"""Shared request checks: database session, signed-in user, CSRF and permissions."""

from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError, permission_denied
from app.core.permissions import Permission
from app.core.security import CSRF_HEADER, SESSION_COOKIE, csrf_matches, read_session_token
from app.services.auth import CurrentUser, load_session

Db = Annotated[Session, Depends(get_db)]
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def get_current_user(request: Request, db: Db) -> CurrentUser:
    token = request.cookies.get(SESSION_COOKIE)
    session_id = read_session_token(token) if token else None
    current = load_session(db, session_id) if session_id else None
    if current is None:
        raise AppError(401, "NOT_AUTHENTICATED", "Please sign in to continue.")
    # Checked here so that no endpoint for signed-in users can forget it.
    if request.method not in _SAFE_METHODS and not csrf_matches(
        current.session_id, request.headers.get(CSRF_HEADER)
    ):
        raise AppError(
            403, "CSRF_FAILED", "This request could not be verified. Refresh the page and retry."
        )
    return current


SignedIn = Annotated[CurrentUser, Depends(get_current_user)]


def require(permission: Permission) -> Callable[..., CurrentUser]:
    def check(current: SignedIn) -> CurrentUser:
        if not current.can(permission):
            raise permission_denied()
        return current

    return check


def check_origin(request: Request) -> None:
    """For requests without a session, such as signing in: refuse other websites."""
    settings = get_settings()
    allowed = {settings.frontend_url.rstrip("/"), settings.backend_url.rstrip("/")}
    origin = request.headers.get("origin")
    if origin is not None and origin not in allowed:
        raise AppError(403, "CSRF_FAILED", "This request came from an unexpected address.")


class Page:
    """Standard paging for every list."""

    def __init__(
        self,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    ) -> None:
        self.limit = limit
        self.offset = offset


Paging = Annotated[Page, Depends()]
