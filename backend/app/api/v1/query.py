"""Query API endpoints for metrics, sessions, errors, and live WebSocket."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db, get_session_factory
from app.schemas.query import (
    BreakdownResponse,
    ErrorCatalogItem,
    ErrorSummaryRow,
    FilterParams,
    HeatmapResponse,
    OverviewResponse,
    SessionListResponse,
    SessionSummary,
    SessionTimelineResponse,
    SortField,
    TimeseriesResponse,
)
from app.services.live.hub import build_live_snapshot, live_hub
from app.services.metrics.query_service import (
    get_breakdown,
    get_error_catalog,
    get_errors_summary,
    get_heatmap,
    get_overview,
    get_session_timeline,
    get_timeseries,
    get_viewer_sessions,
    list_sessions,
)

router = APIRouter(prefix="/v1", tags=["query"])


def parse_filters(
    from_ts: Annotated[datetime | None, Query(alias="from")] = None,
    to_ts: Annotated[datetime | None, Query(alias="to")] = None,
    device_type: str | None = None,
    os: str | None = None,
    browser: str | None = None,
    cdn: str | None = None,
    region: str | None = None,
    country: str | None = None,
    connection_type: str | None = None,
    video_id: str | None = None,
    player_version: str | None = None,
) -> FilterParams:
    """Parse common time-range and dimension query filters."""
    now = datetime.now(UTC)
    end = to_ts or now
    start = from_ts or (end - timedelta(hours=1))
    return FilterParams(
        from_ts=start,
        to_ts=end,
        device_type=device_type,
        os=os,
        browser=browser,
        cdn=cdn,
        region=region,
        country=country,
        connection_type=connection_type,
        video_id=video_id,
        player_version=player_version,
    )


@router.get("/metrics/overview", response_model=OverviewResponse)
async def metrics_overview(
    filters: FilterParams = Depends(parse_filters),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> OverviewResponse:
    """Return KPI tiles with previous-period delta, histograms, and resolution distribution."""
    return await get_overview(db, filters)


@router.get("/metrics/timeseries", response_model=TimeseriesResponse)
async def metrics_timeseries(
    metric: str = Query(default="qoe_score_avg"),
    interval: Literal["1m", "5m", "15m", "1h"] = Query(default="1m"),
    group_by: str | None = Query(default=None),
    filters: FilterParams = Depends(parse_filters),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> TimeseriesResponse:
    """Return time-bucketed metric series."""
    try:
        return await get_timeseries(db, metric, interval, group_by, filters)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/metrics/breakdown", response_model=BreakdownResponse)
async def metrics_breakdown(
    dimension: str = Query(default="cdn"),
    metric: str = Query(default="qoe_score_avg"),
    filters: FilterParams = Depends(parse_filters),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> BreakdownResponse:
    """Return ranked breakdown table by dimension."""
    try:
        return await get_breakdown(db, dimension, metric, filters)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/metrics/heatmap", response_model=HeatmapResponse)
async def metrics_heatmap(
    row_dim: str = Query(default="device_type"),
    col_dim: str = Query(default="cdn"),
    filters: FilterParams = Depends(parse_filters),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> HeatmapResponse:
    """Return 2D QoE matrix across two dimensions."""
    try:
        return await get_heatmap(db, row_dim, col_dim, filters)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/sessions", response_model=SessionListResponse)
async def sessions_list(
    search: str | None = None,
    sort: SortField = "started_at",
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    filters: FilterParams = Depends(parse_filters),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> SessionListResponse:
    """List sessions with cursor pagination and filters."""
    return await list_sessions(db, filters, search=search, sort=sort, cursor=cursor, limit=limit)


@router.get("/sessions/{session_id}", response_model=SessionSummary)
async def session_detail(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> SessionSummary:
    """Return summary metrics for a single session."""
    res = await get_session_timeline(db, session_id)
    if not res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return res.session


@router.get("/sessions/{session_id}/timeline", response_model=SessionTimelineResponse)
async def session_timeline(
    session_id: UUID,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> SessionTimelineResponse:
    """Return session summary and ordered events for support debugging."""
    res = await get_session_timeline(db, session_id)
    if not res:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return res


@router.get("/viewers/{viewer_id}/sessions", response_model=list[SessionSummary])
async def viewer_sessions(
    viewer_id: str,
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> list[SessionSummary]:
    """Return recent sessions for a specific viewer_id."""
    return await get_viewer_sessions(db, viewer_id)


@router.get("/errors", response_model=list[ErrorSummaryRow])
async def errors_summary(
    group_by: Literal["category", "code"] = Query(default="code"),
    filters: FilterParams = Depends(parse_filters),  # noqa: B008
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> list[ErrorSummaryRow]:
    """Return aggregated playback errors joined with error catalog."""
    return await get_errors_summary(db, group_by, filters)


@router.get("/errors/catalog", response_model=list[ErrorCatalogItem])
async def errors_catalog(
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> list[ErrorCatalogItem]:
    """Return the full error catalog."""
    return await get_error_catalog(db)


@router.websocket("/live")
async def live_websocket(websocket: WebSocket) -> None:
    """Push 2-second live KPI snapshots to connected dashboard clients."""
    await live_hub.connect(websocket)
    try:
        # Send immediate initial snapshot
        async with get_session_factory()() as db:
            snap = await build_live_snapshot(db)
        await websocket.send_json(snap.model_dump(mode="json"))
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        live_hub.disconnect(websocket)
    except Exception:
        live_hub.disconnect(websocket)
