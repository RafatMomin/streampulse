"""Health and readiness endpoints."""

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.db.session import check_db_health

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Liveness response payload."""

    status: str
    service: str
    env: str


class ReadinessResponse(BaseModel):
    """Readiness response payload."""

    status: str
    checks: dict[str, str]


@router.get("/healthz", response_model=HealthResponse, status_code=status.HTTP_200_OK)
async def healthz(settings: Settings = Depends(get_settings)) -> HealthResponse:  # noqa: B008
    """Return service liveness status."""
    return HealthResponse(
        status="ok",
        service="streampulse-api",
        env=settings.app_env,
    )


@router.get("/readyz", response_model=ReadinessResponse)
async def readyz() -> JSONResponse:
    """Return service readiness status including database connectivity."""
    db_ok = await check_db_health()
    checks = {"app": "ok", "database": "ok" if db_ok else "unavailable"}
    http_status = status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(
        status_code=http_status,
        content=ReadinessResponse(
            status="ready" if db_ok else "not_ready",
            checks=checks,
        ).model_dump(),
    )
