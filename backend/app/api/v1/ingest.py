"""Event ingestion HTTP and WebSocket endpoints."""

import logging
import secrets
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    Header,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import verify_ingest_api_key
from app.core.config import get_settings
from app.db.session import get_db, get_session_factory
from app.schemas.events import BatchIngestRequest, BatchIngestResponse
from app.services.ingest.service import ingest_event_batch

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["ingest"])


@router.post(
    "/events/batch",
    response_model=BatchIngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_ingest_api_key)],
)
async def ingest_batch(
    body: BatchIngestRequest,
    db: AsyncSession = Depends(get_db),  # noqa: B008
    user_agent: str | None = Header(default=None, alias="User-Agent"),
) -> BatchIngestResponse:
    """Ingest a batch of up to 500 playback events idempotently."""
    return await ingest_event_batch(db=db, raw_events=body.events, user_agent_header=user_agent)


@router.websocket("/ingest")
async def ingest_websocket(websocket: WebSocket) -> None:
    """WebSocket endpoint for real-time playback event ingestion."""
    settings = get_settings()
    api_key = websocket.query_params.get("api_key") or websocket.headers.get("x-api-key")
    if not api_key or not secrets.compare_digest(api_key, settings.ingest_api_key):
        await websocket.close(code=4401, reason="Unauthorized")
        return

    await websocket.accept()
    user_agent = websocket.headers.get("user-agent")
    session_factory = get_session_factory()

    try:
        while True:
            data: Any = await websocket.receive_json()
            if isinstance(data, dict) and "events" in data and isinstance(data["events"], list):
                raw_events = data["events"][:500]
            elif isinstance(data, dict):
                raw_events = [data]
            else:
                await websocket.send_json(
                    {
                        "accepted": 0,
                        "duplicates": 0,
                        "rejected": 1,
                        "errors": [{"index": 0, "error": "Expected JSON object"}],
                    }
                )
                continue

            async with session_factory() as db:
                result = await ingest_event_batch(
                    db=db,
                    raw_events=raw_events,
                    user_agent_header=user_agent,
                )
            await websocket.send_json(result.model_dump())
    except WebSocketDisconnect:
        logger.debug("Ingest WebSocket disconnected")
