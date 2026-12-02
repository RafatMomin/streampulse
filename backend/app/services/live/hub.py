"""WebSocket live hub broadcasting 2-second QoE KPI snapshots."""

import asyncio
import contextlib
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import WebSocket
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session_factory
from app.schemas.query import LiveSnapshot

logger = logging.getLogger(__name__)


async def build_live_snapshot(db: AsyncSession) -> LiveSnapshot:
    """Compute a live KPI snapshot from recent sessions, events, and active alerts."""
    now = datetime.now(UTC)
    cutoff_30s = now - timedelta(seconds=30)
    cutoff_10s = now - timedelta(seconds=10)
    cutoff_5m = now - timedelta(minutes=5)

    cv_res = await db.execute(
        text("SELECT COUNT(*)::int FROM sessions WHERE last_heartbeat_at >= :c30"),
        {"c30": cutoff_30s},
    )
    concurrent_viewers = int(cv_res.scalar() or 0)

    ev_res = await db.execute(
        text(
            "SELECT COUNT(*)::double precision / 10.0 "
            "FROM playback_events WHERE received_at >= :c10"
        ),
        {"c10": cutoff_10s},
    )
    events_per_sec = round(float(ev_res.scalar() or 0.0), 2)

    qoe_row = (
        (
            await db.execute(
                text(
                    """
                    SELECT
                        percentile_cont(0.95) WITHIN GROUP (ORDER BY startup_time_ms)
                            FILTER (WHERE startup_time_ms IS NOT NULL) AS vst_p95_ms,
                        COALESCE(SUM(stall_time_ms)::double precision /
                            NULLIF(SUM(playing_time_ms + stall_time_ms), 0), 0.0) AS rebuffer_ratio,
                        COALESCE(COUNT(*) FILTER (WHERE fatal_error_count > 0)::double precision /
                            NULLIF(COUNT(*), 0), 0.0) AS error_rate,
                        AVG(qoe_score) AS qoe_score_avg
                    FROM sessions
                    WHERE last_event_at >= :c5m
                    """
                ),
                {"c5m": cutoff_5m},
            )
        )
        .mappings()
        .first()
    )

    alerts_rows = (
        (
            await db.execute(
                text(
                    """
                    SELECT a.id::text, r.name, r.severity, a.scope,
                           a.value, a.threshold, a.started_at
                    FROM alerts a
                    JOIN alert_rules r ON r.id = a.rule_id
                    WHERE a.state = 'firing'
                    ORDER BY a.started_at DESC
                    LIMIT 20
                    """
                )
            )
        )
        .mappings()
        .all()
    )

    active_alerts: list[dict[str, Any]] = [
        {
            "id": r["id"],
            "name": r["name"],
            "severity": r["severity"],
            "scope": r["scope"],
            "value": round(float(r["value"]), 4),
            "threshold": round(float(r["threshold"]), 4),
            "started_at": r["started_at"].isoformat(),
        }
        for r in alerts_rows
    ]

    return LiveSnapshot(
        ts=now,
        concurrent_viewers=concurrent_viewers,
        events_per_sec=events_per_sec,
        vst_p95_ms=round(float(qoe_row["vst_p95_ms"]), 1)
        if qoe_row and qoe_row["vst_p95_ms"] is not None
        else None,
        rebuffer_ratio=round(float(qoe_row["rebuffer_ratio"]), 5) if qoe_row else 0.0,
        error_rate=round(float(qoe_row["error_rate"]), 5) if qoe_row else 0.0,
        qoe_score_avg=round(float(qoe_row["qoe_score_avg"]), 2)
        if qoe_row and qoe_row["qoe_score_avg"] is not None
        else None,
        active_alerts=active_alerts,
    )


class LiveHub:
    """In-process pub/sub hub pushing 2-second live snapshots to WebSocket clients."""

    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._task: asyncio.Task[None] | None = None
        self._running = False

    def start(self) -> None:
        if self._task is None:
            self._running = True
            self._task = asyncio.create_task(self._broadcast_loop())

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._clients.discard(ws)

    async def _broadcast_loop(self) -> None:
        factory = get_session_factory()
        while self._running:
            if self._clients:
                try:
                    async with factory() as db:
                        snap = await build_live_snapshot(db)
                    payload = snap.model_dump(mode="json")
                    dead: list[WebSocket] = []
                    for ws in list(self._clients):
                        try:
                            await ws.send_json(payload)
                        except Exception:
                            dead.append(ws)
                    for ws in dead:
                        self._clients.discard(ws)
                except Exception:
                    logger.debug("LiveHub snapshot cycle skipped", exc_info=True)
            await asyncio.sleep(2.0)


live_hub = LiveHub()
