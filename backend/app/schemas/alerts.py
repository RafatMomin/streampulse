"""Pydantic schemas for alert rules, alert instances, and 24h preview."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

AlertMetric = Literal[
    "vst_p95_ms",
    "rebuffer_ratio",
    "vsf_rate",
    "ebvs_rate",
    "fatal_error_rate",
    "avg_bitrate_drop_pct",
    "qoe_score_avg",
]
Comparator = Literal["gt", "gte", "lt", "lte"]
AlertSeverity = Literal["critical", "warning", "info"]
AlertState = Literal["pending", "firing", "resolved", "acknowledged"]


class AlertRuleCreate(BaseModel):
    name: str = Field(min_length=2, max_length=128)
    metric: AlertMetric
    comparator: Comparator
    threshold: float
    window_minutes: int = Field(default=5, ge=1, le=60)
    group_by: str | None = None
    min_sessions: int = Field(default=20, ge=1, le=10000)
    for_evaluations: int = Field(default=2, ge=1, le=20)
    clear_evaluations: int = Field(default=2, ge=1, le=20)
    severity: AlertSeverity = "warning"
    enabled: bool = True
    notify_webhook_url: str | None = None


class AlertRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=128)
    threshold: float | None = None
    window_minutes: int | None = Field(default=None, ge=1, le=60)
    min_sessions: int | None = Field(default=None, ge=1, le=10000)
    for_evaluations: int | None = Field(default=None, ge=1, le=20)
    clear_evaluations: int | None = Field(default=None, ge=1, le=20)
    severity: AlertSeverity | None = None
    enabled: bool | None = None
    notify_webhook_url: str | None = None


class AlertRuleOut(BaseModel):
    id: UUID
    name: str
    metric: str
    comparator: str
    threshold: float
    window_minutes: int
    group_by: str | None
    min_sessions: int
    for_evaluations: int
    clear_evaluations: int
    severity: str
    enabled: bool
    notify_webhook_url: str | None
    created_at: datetime
    updated_at: datetime


class AlertOut(BaseModel):
    id: UUID
    rule_id: UUID
    rule_name: str | None = None
    severity: str | None = None
    metric: str | None = None
    fingerprint: str
    scope: dict[str, Any]
    state: str
    value: float
    threshold: float
    consecutive_breaches: int
    consecutive_clears: int
    started_at: datetime
    resolved_at: datetime | None
    acknowledged_by: str | None
    acknowledged_at: datetime | None
    notes: str | None
    updated_at: datetime


class AlertAckRequest(BaseModel):
    acknowledged_by: str = Field(min_length=1, max_length=128)
    notes: str | None = None


class AlertResolveRequest(BaseModel):
    notes: str | None = None


class AlertPreviewBreach(BaseModel):
    ts: datetime
    scope: dict[str, Any]
    value: float
    sessions: int


class AlertPreviewResponse(BaseModel):
    would_fire_count: int
    breaches: list[AlertPreviewBreach]
