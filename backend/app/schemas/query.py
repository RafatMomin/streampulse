"""Pydantic schemas for Query API, sessions, errors, and live WebSocket."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

ALLOWED_DIMENSIONS = {
    "device_type",
    "os",
    "browser",
    "cdn",
    "region",
    "country",
    "connection_type",
    "video_id",
    "player_version",
}


class FilterParams(BaseModel):
    """Common query filters across overview, timeseries, breakdown, sessions, and errors."""

    from_ts: datetime
    to_ts: datetime
    device_type: str | None = None
    os: str | None = None
    browser: str | None = None
    cdn: str | None = None
    region: str | None = None
    country: str | None = None
    connection_type: str | None = None
    video_id: str | None = None
    player_version: str | None = None


class KpiTile(BaseModel):
    """Single KPI value with comparison against the previous equal-length period."""

    value: float | None = None
    previous: float | None = None
    delta_pct: float | None = None


class HistogramBucket(BaseModel):
    label: str
    count: int


class OverviewResponse(BaseModel):
    from_ts: datetime
    to_ts: datetime
    concurrent_viewers: int
    total_sessions: KpiTile
    plays: KpiTile
    vst_p50_ms: KpiTile
    vst_p90_ms: KpiTile
    vst_p95_ms: KpiTile
    vst_p99_ms: KpiTile
    rebuffer_ratio: KpiTile
    rebuffer_frequency_per_min: KpiTile
    ebvs_rate: KpiTile
    vsf_rate: KpiTile
    vpf_rate: KpiTile
    avg_bitrate_kbps: KpiTile
    abr_switches_per_min: KpiTile
    fatal_error_rate: KpiTile
    qoe_score_avg: KpiTile
    resolution_distribution: dict[str, float] = Field(default_factory=dict)
    vst_histogram: list[HistogramBucket] = Field(default_factory=list)
    qoe_histogram: list[HistogramBucket] = Field(default_factory=list)


class TimeseriesPoint(BaseModel):
    ts: datetime
    group: str = "all"
    value: float | None = None
    sessions: int = 0


class TimeseriesResponse(BaseModel):
    metric: str
    interval: str
    group_by: str | None = None
    points: list[TimeseriesPoint]


class BreakdownRow(BaseModel):
    key: str
    sessions: int
    plays: int
    vst_p95_ms: float | None = None
    rebuffer_ratio: float
    avg_bitrate_kbps: float | None = None
    fatal_error_rate: float
    qoe_score_avg: float | None = None
    value: float | None = None
    impact_score: float = 0.0


class BreakdownResponse(BaseModel):
    dimension: str
    metric: str
    rows: list[BreakdownRow]


class HeatmapCell(BaseModel):
    row: str
    col: str
    qoe_score_avg: float | None = None
    sessions: int


class HeatmapResponse(BaseModel):
    row_dim: str
    col_dim: str
    cells: list[HeatmapCell]


class SessionSummary(BaseModel):
    session_id: UUID
    viewer_id: str
    video_id: str
    device_type: str
    os: str
    browser: str
    player_version: str
    cdn: str
    region: str
    connection_type: str
    started_at: datetime
    ended_at: datetime | None = None
    status: str
    startup_time_ms: int | None = None
    playing_time_ms: int
    stall_time_ms: int
    stall_count: int
    avg_bitrate_kbps: float | None = None
    fatal_error_count: int
    non_fatal_error_count: int
    error_codes: list[str]
    qoe_score: float | None = None


class SessionListResponse(BaseModel):
    items: list[SessionSummary]
    next_cursor: str | None = None


class TimelineEvent(BaseModel):
    event_id: UUID
    seq: int
    event_type: str
    client_ts: int
    received_at: datetime
    playhead_ms: int
    payload: dict[str, Any]


class SessionTimelineResponse(BaseModel):
    session: SessionSummary
    events: list[TimelineEvent]


class ErrorSummaryRow(BaseModel):
    key: str
    category: str
    severity: str | None = None
    description: str | None = None
    suggested_action: str | None = None
    count: int
    fatal_count: int
    affected_sessions: int


class ErrorCatalogItem(BaseModel):
    code: str
    category: str
    severity: str
    description: str
    suggested_action: str


class LiveSnapshot(BaseModel):
    ts: datetime
    concurrent_viewers: int
    events_per_sec: float
    vst_p95_ms: float | None = None
    rebuffer_ratio: float
    error_rate: float
    qoe_score_avg: float | None = None
    active_alerts: list[dict[str, Any]] = Field(default_factory=list)


SortField = Literal["started_at", "qoe_score", "startup_time_ms", "stall_time_ms"]
