"""The API application. Start it with: uvicorn app.main:app"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import (
    admin,
    analytics,
    announcements,
    answers,
    articles,
    audit,
    auth,
    conversations,
    escalation,
    knowledge,
    learning,
    learning_assign,
    learning_manage,
    learning_progress,
    live,
    mentors,
    notifications,
    people,
    privacy,
    profile,
    search,
    sessions,
    system,
    tickets,
)
from app.core.body_limit import BodyLimitMiddleware
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.services import registry

logger = logging.getLogger("app")


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logger.info("Starting", extra={"environment": settings.app_env, "ai_mode": registry.llm().mode})
    if settings.app_env != "test":
        registry.warm_up_search()
    yield


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    docs = None if settings.is_production else "/docs"
    app = FastAPI(
        title=f"{settings.app_name} API",
        version="0.1.0",
        lifespan=_lifespan,
        docs_url=docs,
        redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
    )
    register_error_handlers(app)

    api = APIRouter(prefix="/api/v1")
    for module in (
        system,
        auth,
        knowledge,
        articles,
        conversations,
        answers,
        tickets,
        mentors,
        notifications,
        learning,
        learning_assign,
        learning_manage,
        learning_progress,
        profile,
        admin,
        people,
        escalation,
        announcements,
        audit,
        privacy,
        analytics,
        search,
        sessions,
        live,
    ):
        api.include_router(module.router)
    app.include_router(api)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_url.rstrip("/")],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"],
    )
    app.add_middleware(BodyLimitMiddleware, max_upload_bytes=settings.max_upload_bytes)
    app.add_middleware(RequestContextMiddleware)
    return app


app = create_app()
