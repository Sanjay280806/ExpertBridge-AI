"""Health checks, the home page and the development AI test."""

import time
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.deps import Db, SignedIn, require
from app.core.config import get_settings
from app.core.errors import AppError, not_found
from app.core.permissions import Permission
from app.schemas import AIStatusOut, AITestOut, DashboardOut, HealthOut
from app.services import dashboard, health, registry
from app.services.ai.provider import AIUnavailable
from app.services.auth import CurrentUser

router = APIRouter(tags=["system"])


@router.get("/health")
def live() -> HealthOut:
    """The API process is running."""
    return HealthOut(status="ok")


@router.get("/health/ready")
def ready(response: Response) -> HealthOut:
    """The API can do useful work. Outside production it also lists each component."""
    components = health.check_components()
    if components["database"] == "down":
        status = "down"
        response.status_code = 503
    else:
        status = "degraded" if "down" in components.values() else "ok"
    return HealthOut(status=status, components=None if get_settings().is_production else components)


@router.get("/ai/status")
def ai_status(_: SignedIn) -> AIStatusOut:
    """Lets every page show a banner for limited mode or simulated answers."""
    return AIStatusOut(
        mode=registry.llm().mode, max_question_chars=get_settings().max_question_chars
    )


@router.get("/dashboard")
def get_dashboard(db: Db, current: SignedIn) -> DashboardOut:
    return dashboard.build(db, current)


@router.post("/dev/ai-test")
def ai_test(_: Annotated[CurrentUser, Depends(require(Permission.VIEW_SYSTEM))]) -> AITestOut:
    """Sends a fixed prompt through the backend to the model. Not available in production."""
    if get_settings().is_production:
        raise not_found("page")
    started = time.perf_counter()
    try:
        result = registry.llm().generate(
            "You are a connection test. Reply with one short, friendly sentence.",
            "Say hello to the ExpertBridge AI team.",
        )
    except AIUnavailable as exc:
        raise AppError(503, "AI_UNAVAILABLE", exc.message) from exc
    return AITestOut(
        reply=result.text[:1000],
        provider=result.provider,
        model=result.model,
        duration_ms=round((time.perf_counter() - started) * 1000),
    )
