"""One error format for the whole API (spec section 15).

Unexpected errors are handled in app.core.middleware, which logs them with the request ID.
"""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

_HTTP_CODES = {
    400: ("BAD_REQUEST", "The request could not be understood."),
    401: ("NOT_AUTHENTICATED", "Please sign in to continue."),
    403: ("PERMISSION_DENIED", "You do not have permission to do this."),
    404: ("NOT_FOUND", "We could not find what you were looking for."),
    405: ("METHOD_NOT_ALLOWED", "This action is not supported here."),
    413: ("REQUEST_TOO_LARGE", "This request is too large."),
}


class AppError(Exception):
    """An expected problem with a message that is safe to show to the user."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[dict[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or []
        self.headers = headers


def not_found(what: str = "item") -> AppError:
    """Also used when a record exists but the user may not know about it."""
    return AppError(404, "NOT_FOUND", f"We could not find this {what}.")


def permission_denied() -> AppError:
    return AppError(403, "PERMISSION_DENIED", "You do not have permission to do this.")


def conflict(code: str, message: str) -> AppError:
    return AppError(409, code, message)


def error_body(
    code: str, message: str, details: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or []}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            error_body(exc.code, exc.message, exc.details), exc.status_code, headers=exc.headers
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # The rejected value is left out on purpose: it may be private.
        details = [
            {
                "field": ".".join(str(part) for part in error["loc"][1:]),
                "message": error["msg"].removeprefix("Value error, "),
            }
            for error in exc.errors()
        ]
        message = "Please check the submitted information."
        return JSONResponse(error_body("VALIDATION_ERROR", message, details), 422)

    @app.exception_handler(HTTPException)
    async def handle_http(_: Request, exc: HTTPException) -> JSONResponse:
        code, message = _HTTP_CODES.get(
            exc.status_code, ("REQUEST_FAILED", "The request could not be completed.")
        )
        return JSONResponse(error_body(code, message), exc.status_code, headers=exc.headers)
