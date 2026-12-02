"""FastAPI application entrypoint."""

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.health import router as health_router
from app.api.v1.alerts import router as alerts_router
from app.api.v1.ingest import router as ingest_router
from app.api.v1.query import router as query_router
from app.core.config import get_settings
from app.core.logging import configure_logging, request_id_ctx
from app.core.ratelimit import ingest_rate_limiter
from app.db.session import dispose_engine
from app.services.live.hub import live_hub

MAX_INGEST_BODY_BYTES = 2 * 1024 * 1024  # 2 MiB

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle."""
    settings = get_settings()
    configure_logging(settings.log_level)
    live_hub.start()
    logger.info("StreamPulse API starting", extra={"env": settings.app_env})
    yield
    await live_hub.stop()
    await dispose_engine()
    logger.info("StreamPulse API shutting down")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="StreamPulse API",
        version="0.1.0",
        description="Real-Time Video Streaming Analytics & QoE Platform",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_id_and_guard_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        try:
            content_length = request.headers.get("content-length")
            if content_length and int(content_length) > MAX_INGEST_BODY_BYTES:
                return JSONResponse(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    content={"detail": "Payload exceeds 2 MiB limit"},
                    headers={"X-Request-ID": req_id},
                )
            if request.url.path == "/v1/events/batch" and not ingest_rate_limiter.allow():
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={"detail": "Ingest rate limit exceeded"},
                    headers={"Retry-After": "1", "X-Request-ID": req_id},
                )
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_ctx.reset(token)

    app.include_router(health_router)
    app.include_router(ingest_router)
    app.include_router(query_router)
    app.include_router(alerts_router)
    return app


app = create_app()
