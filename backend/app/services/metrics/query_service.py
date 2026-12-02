"""SQL query service for overview KPIs, timeseries, breakdowns, sessions, and errors."""

import base64
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.query import (
    ALLOWED_DIMENSIONS,
    BreakdownResponse,
    BreakdownRow,
    ErrorCatalogItem,
    ErrorSummaryRow,
    FilterParams,
    HeatmapCell,
    HeatmapResponse,
    HistogramBucket,
    KpiTile,
    OverviewResponse,
    SessionListResponse,
    SessionSummary,
    SessionTimelineResponse,
    TimelineEvent,
    TimeseriesPoint,
    TimeseriesResponse,
)


def _build_session_where(
    filters: FilterParams,
    from_ts: datetime,
    to_ts: datetime,
    alias: str = "s",
) -> tuple[str, dict[str, Any]]:
    """Build parameterized WHERE clause for sessions table."""
    clauses = [f"{alias}.started_at >= :from_ts", f"{alias}.started_at <= :to_ts"]
    params: dict[str, Any] = {"from_ts": from_ts, "to_ts": to_ts}

    for dim in ALLOWED_DIMENSIONS:
        val = getattr(filters, dim, None)
        if val:
            parts = [v.strip() for v in val.split(",") if v.strip()]
            if len(parts) == 1:
                clauses.append(f"{alias}.{dim} = :{dim}")
                params[dim] = parts[0]
            elif parts:
                clauses.append(f"{alias}.{dim} = ANY(:{dim})")
                params[dim] = parts
    return " AND ".join(clauses), params


def _delta_pct(curr: float | None, prev: float | None) -> float | None:
    if curr is None or prev is None or prev == 0:
        return None
    return round(((curr - prev) / abs(prev)) * 100.0, 2)


def _tile(curr: float | None, prev: float | None, digits: int = 4) -> KpiTile:
    c = round(curr, digits) if curr is not None else None
    p = round(prev, digits) if prev is not None else None
    return KpiTile(value=c, previous=p, delta_pct=_delta_pct(c, p))


async def _query_period_agg(
    db: AsyncSession,
    filters: FilterParams,
    from_ts: datetime,
    to_ts: datetime,
) -> dict[str, Any]:
    where_sql, params = _build_session_where(filters, from_ts, to_ts, alias="s")
    sql = text(
        f"""
        SELECT
            COUNT(*)::int AS total_sessions,
            COUNT(*) FILTER (WHERE s.has_first_frame)::int AS plays,
            percentile_cont(0.50) WITHIN GROUP (ORDER BY s.startup_time_ms)
                FILTER (WHERE s.startup_time_ms IS NOT NULL) AS vst_p50_ms,
            percentile_cont(0.90) WITHIN GROUP (ORDER BY s.startup_time_ms)
                FILTER (WHERE s.startup_time_ms IS NOT NULL) AS vst_p90_ms,
            percentile_cont(0.95) WITHIN GROUP (ORDER BY s.startup_time_ms)
                FILTER (WHERE s.startup_time_ms IS NOT NULL) AS vst_p95_ms,
            percentile_cont(0.99) WITHIN GROUP (ORDER BY s.startup_time_ms)
                FILTER (WHERE s.startup_time_ms IS NOT NULL) AS vst_p99_ms,
            COALESCE(SUM(s.stall_time_ms)::double precision /
                NULLIF(SUM(s.playing_time_ms + s.stall_time_ms), 0), 0.0) AS rebuffer_ratio,
            COALESCE(SUM(s.stall_count)::double precision /
                NULLIF(SUM(s.playing_time_ms) / 60000.0, 0), 0.0) AS rebuffer_freq,
            COALESCE(COUNT(*) FILTER (WHERE s.is_ebvs)::double precision /
                NULLIF(COUNT(*) FILTER (WHERE s.has_play_requested), 0), 0.0) AS ebvs_rate,
            COALESCE(COUNT(*) FILTER (WHERE s.is_vsf)::double precision /
                NULLIF(COUNT(*) FILTER (WHERE s.has_play_requested), 0), 0.0) AS vsf_rate,
            COALESCE(
                COUNT(*) FILTER (
                    WHERE s.has_first_frame AND s.fatal_error_count > 0
                )::double precision
                / NULLIF(COUNT(*) FILTER (WHERE s.has_first_frame), 0),
                0.0
            ) AS vpf_rate,
            SUM(s.bitrate_weighted_sum)::double precision /
                NULLIF(SUM(s.bitrate_duration_ms), 0) AS avg_bitrate_kbps,
            COALESCE(SUM(s.abr_switches)::double precision /
                NULLIF(SUM(s.playing_time_ms) / 60000.0, 0), 0.0) AS abr_switches_per_min,
            COALESCE(COUNT(*) FILTER (WHERE s.fatal_error_count > 0)::double precision /
                NULLIF(COUNT(*), 0), 0.0) AS fatal_error_rate,
            AVG(s.qoe_score) AS qoe_score_avg
        FROM sessions s
        WHERE {where_sql}
        """
    )
    row = (await db.execute(sql, params)).mappings().first()
    return dict(row) if row else {}


async def get_overview(db: AsyncSession, filters: FilterParams) -> OverviewResponse:
    """Compute overview KPIs with previous-period deltas, histograms, and resolution share."""
    span = filters.to_ts - filters.from_ts
    prev_from = filters.from_ts - span
    prev_to = filters.from_ts

    curr = await _query_period_agg(db, filters, filters.from_ts, filters.to_ts)
    prev = await _query_period_agg(db, filters, prev_from, prev_to)

    # Concurrent viewers (heartbeat in last 30s)
    now = datetime.now(UTC)
    cutoff_30s = now - timedelta(seconds=30)
    cv_res = await db.execute(
        text("SELECT COUNT(*)::int FROM sessions WHERE last_heartbeat_at >= :cutoff"),
        {"cutoff": cutoff_30s},
    )
    concurrent_viewers = int(cv_res.scalar() or 0)

    where_sql, params = _build_session_where(filters, filters.from_ts, filters.to_ts, alias="s")

    # Resolution distribution
    res_sql = text(
        f"""
        SELECT kv.key AS res, SUM((kv.value)::bigint)::double precision AS total_ms
        FROM sessions s, jsonb_each_text(s.resolution_time_ms) kv
        WHERE {where_sql}
        GROUP BY kv.key
        """
    )
    res_rows = (await db.execute(res_sql, params)).fetchall()
    total_res_ms = sum(float(r[1]) for r in res_rows) or 0.0
    resolution_distribution = (
        {str(r[0]): round(float(r[1]) / total_res_ms, 4) for r in res_rows}
        if total_res_ms > 0
        else {}
    )

    # VST histogram
    vst_sql = text(
        f"""
        SELECT
            COUNT(*) FILTER (WHERE s.startup_time_ms < 500)::int AS b0,
            COUNT(*) FILTER (
                WHERE s.startup_time_ms >= 500 AND s.startup_time_ms < 1000
            )::int AS b1,
            COUNT(*) FILTER (
                WHERE s.startup_time_ms >= 1000 AND s.startup_time_ms < 2000
            )::int AS b2,
            COUNT(*) FILTER (
                WHERE s.startup_time_ms >= 2000 AND s.startup_time_ms < 4000
            )::int AS b3,
            COUNT(*) FILTER (
                WHERE s.startup_time_ms >= 4000 AND s.startup_time_ms < 8000
            )::int AS b4,
            COUNT(*) FILTER (WHERE s.startup_time_ms >= 8000)::int AS b5
        FROM sessions s
        WHERE {where_sql} AND s.startup_time_ms IS NOT NULL
        """
    )
    vst_res = (await db.execute(vst_sql, params)).mappings().first()
    vst_row: dict[str, Any] = dict(vst_res) if vst_res else {}
    vst_histogram = [
        HistogramBucket(label="<0.5s", count=int(vst_row.get("b0") or 0)),
        HistogramBucket(label="0.5-1s", count=int(vst_row.get("b1") or 0)),
        HistogramBucket(label="1-2s", count=int(vst_row.get("b2") or 0)),
        HistogramBucket(label="2-4s", count=int(vst_row.get("b3") or 0)),
        HistogramBucket(label="4-8s", count=int(vst_row.get("b4") or 0)),
        HistogramBucket(label=">8s", count=int(vst_row.get("b5") or 0)),
    ]

    # QoE histogram
    qoe_sql = text(
        f"""
        SELECT
            COUNT(*) FILTER (WHERE s.qoe_score < 20)::int AS q0,
            COUNT(*) FILTER (WHERE s.qoe_score >= 20 AND s.qoe_score < 40)::int AS q1,
            COUNT(*) FILTER (WHERE s.qoe_score >= 40 AND s.qoe_score < 60)::int AS q2,
            COUNT(*) FILTER (WHERE s.qoe_score >= 60 AND s.qoe_score < 80)::int AS q3,
            COUNT(*) FILTER (WHERE s.qoe_score >= 80)::int AS q4
        FROM sessions s
        WHERE {where_sql} AND s.qoe_score IS NOT NULL
        """
    )
    qoe_res = (await db.execute(qoe_sql, params)).mappings().first()
    qoe_row: dict[str, Any] = dict(qoe_res) if qoe_res else {}
    qoe_histogram = [
        HistogramBucket(label="0-20", count=int(qoe_row.get("q0") or 0)),
        HistogramBucket(label="20-40", count=int(qoe_row.get("q1") or 0)),
        HistogramBucket(label="40-60", count=int(qoe_row.get("q2") or 0)),
        HistogramBucket(label="60-80", count=int(qoe_row.get("q3") or 0)),
        HistogramBucket(label="80-100", count=int(qoe_row.get("q4") or 0)),
    ]

    return OverviewResponse(
        from_ts=filters.from_ts,
        to_ts=filters.to_ts,
        concurrent_viewers=concurrent_viewers,
        total_sessions=_tile(curr.get("total_sessions"), prev.get("total_sessions"), 0),
        plays=_tile(curr.get("plays"), prev.get("plays"), 0),
        vst_p50_ms=_tile(curr.get("vst_p50_ms"), prev.get("vst_p50_ms"), 1),
        vst_p90_ms=_tile(curr.get("vst_p90_ms"), prev.get("vst_p90_ms"), 1),
        vst_p95_ms=_tile(curr.get("vst_p95_ms"), prev.get("vst_p95_ms"), 1),
        vst_p99_ms=_tile(curr.get("vst_p99_ms"), prev.get("vst_p99_ms"), 1),
        rebuffer_ratio=_tile(curr.get("rebuffer_ratio"), prev.get("rebuffer_ratio"), 5),
        rebuffer_frequency_per_min=_tile(curr.get("rebuffer_freq"), prev.get("rebuffer_freq"), 4),
        ebvs_rate=_tile(curr.get("ebvs_rate"), prev.get("ebvs_rate"), 5),
        vsf_rate=_tile(curr.get("vsf_rate"), prev.get("vsf_rate"), 5),
        vpf_rate=_tile(curr.get("vpf_rate"), prev.get("vpf_rate"), 5),
        avg_bitrate_kbps=_tile(curr.get("avg_bitrate_kbps"), prev.get("avg_bitrate_kbps"), 1),
        abr_switches_per_min=_tile(
            curr.get("abr_switches_per_min"), prev.get("abr_switches_per_min"), 3
        ),
        fatal_error_rate=_tile(curr.get("fatal_error_rate"), prev.get("fatal_error_rate"), 5),
        qoe_score_avg=_tile(curr.get("qoe_score_avg"), prev.get("qoe_score_avg"), 2),
        resolution_distribution=resolution_distribution,
        vst_histogram=vst_histogram,
        qoe_histogram=qoe_histogram,
    )


METRIC_SQL_EXPRESSIONS: dict[str, str] = {
    "vst_p95_ms": (
        "percentile_cont(0.95) WITHIN GROUP (ORDER BY s.startup_time_ms) "
        "FILTER (WHERE s.startup_time_ms IS NOT NULL)"
    ),
    "rebuffer_ratio": (
        "COALESCE(SUM(s.stall_time_ms)::double precision / "
        "NULLIF(SUM(s.playing_time_ms + s.stall_time_ms), 0), 0.0)"
    ),
    "avg_bitrate_kbps": (
        "SUM(s.bitrate_weighted_sum)::double precision / NULLIF(SUM(s.bitrate_duration_ms), 0)"
    ),
    "fatal_error_rate": (
        "COALESCE(COUNT(*) FILTER (WHERE s.fatal_error_count > 0)::double precision / "
        "NULLIF(COUNT(*), 0), 0.0)"
    ),
    "ebvs_rate": (
        "COALESCE(COUNT(*) FILTER (WHERE s.is_ebvs)::double precision / "
        "NULLIF(COUNT(*) FILTER (WHERE s.has_play_requested), 0), 0.0)"
    ),
    "vsf_rate": (
        "COALESCE(COUNT(*) FILTER (WHERE s.is_vsf)::double precision / "
        "NULLIF(COUNT(*) FILTER (WHERE s.has_play_requested), 0), 0.0)"
    ),
    "qoe_score_avg": "AVG(s.qoe_score)",
    "plays": "COUNT(*) FILTER (WHERE s.has_first_frame)::double precision",
    "sessions": "COUNT(*)::double precision",
}

INTERVAL_MAP = {"1m": "1 minute", "5m": "5 minutes", "15m": "15 minutes", "1h": "1 hour"}


async def get_timeseries(
    db: AsyncSession,
    metric: str,
    interval: str,
    group_by: str | None,
    filters: FilterParams,
) -> TimeseriesResponse:
    """Query time-bucketed metric series, optionally grouped by a dimension."""
    pg_interval = INTERVAL_MAP.get(interval, "1 minute")
    if group_by and group_by not in ALLOWED_DIMENSIONS:
        raise ValueError(f"Unsupported group_by dimension: {group_by}")

    if metric == "events_per_sec":
        where_parts = ["received_at >= :from_ts", "received_at <= :to_ts"]
        params: dict[str, Any] = {"from_ts": filters.from_ts, "to_ts": filters.to_ts}
        for dim in ALLOWED_DIMENSIONS:
            val = getattr(filters, dim, None)
            if val:
                where_parts.append(f"{dim} = :{dim}")
                params[dim] = val
        grp_col = f"{group_by}::text" if group_by else "'all'"
        grp_by_sql = f", {group_by}" if group_by else ""
        sec_div = {"1m": 60.0, "5m": 300.0, "15m": 900.0, "1h": 3600.0}.get(interval, 60.0)
        sql = text(
            f"""
            SELECT
                time_bucket('{pg_interval}', received_at) AS ts,
                {grp_col} AS grp,
                COUNT(*)::double precision / {sec_div} AS val,
                COUNT(DISTINCT session_id)::int AS sessions
            FROM playback_events
            WHERE {" AND ".join(where_parts)}
            GROUP BY ts {grp_by_sql}
            ORDER BY ts ASC
            """
        )
        rows = (await db.execute(sql, params)).fetchall()
        return TimeseriesResponse(
            metric=metric,
            interval=interval,
            group_by=group_by,
            points=[
                TimeseriesPoint(
                    ts=r[0], group=str(r[1]), value=round(float(r[2]), 2), sessions=r[3]
                )
                for r in rows
            ],
        )

    expr = METRIC_SQL_EXPRESSIONS.get(metric, METRIC_SQL_EXPRESSIONS["qoe_score_avg"])
    where_sql, params = _build_session_where(filters, filters.from_ts, filters.to_ts, alias="s")
    grp_col = f"s.{group_by}::text" if group_by else "'all'"
    grp_by_sql = f", s.{group_by}" if group_by else ""
    sql = text(
        f"""
        SELECT
            time_bucket('{pg_interval}', s.started_at) AS ts,
            {grp_col} AS grp,
            {expr} AS val,
            COUNT(*)::int AS sessions
        FROM sessions s
        WHERE {where_sql}
        GROUP BY ts {grp_by_sql}
        ORDER BY ts ASC
        """
    )
    rows = (await db.execute(sql, params)).fetchall()
    return TimeseriesResponse(
        metric=metric,
        interval=interval,
        group_by=group_by,
        points=[
            TimeseriesPoint(
                ts=r[0],
                group=str(r[1]),
                value=round(float(r[2]), 4) if r[2] is not None else None,
                sessions=int(r[3]),
            )
            for r in rows
        ],
    )


async def get_breakdown(
    db: AsyncSession,
    dimension: str,
    metric: str,
    filters: FilterParams,
) -> BreakdownResponse:
    """Query ranked breakdown table by a single dimension."""
    if dimension not in ALLOWED_DIMENSIONS:
        raise ValueError(f"Unsupported dimension: {dimension}")
    expr = METRIC_SQL_EXPRESSIONS.get(metric, METRIC_SQL_EXPRESSIONS["qoe_score_avg"])
    where_sql, params = _build_session_where(filters, filters.from_ts, filters.to_ts, alias="s")
    sql = text(
        f"""
        SELECT
            s.{dimension}::text AS key,
            COUNT(*)::int AS sessions,
            COUNT(*) FILTER (WHERE s.has_first_frame)::int AS plays,
            percentile_cont(0.95) WITHIN GROUP (ORDER BY s.startup_time_ms)
                FILTER (WHERE s.startup_time_ms IS NOT NULL) AS vst_p95_ms,
            COALESCE(SUM(s.stall_time_ms)::double precision /
                NULLIF(SUM(s.playing_time_ms + s.stall_time_ms), 0), 0.0) AS rebuffer_ratio,
            SUM(s.bitrate_weighted_sum)::double precision /
                NULLIF(SUM(s.bitrate_duration_ms), 0) AS avg_bitrate_kbps,
            COALESCE(COUNT(*) FILTER (WHERE s.fatal_error_count > 0)::double precision /
                NULLIF(COUNT(*), 0), 0.0) AS fatal_error_rate,
            AVG(s.qoe_score) AS qoe_score_avg,
            {expr} AS val
        FROM sessions s
        WHERE {where_sql}
        GROUP BY s.{dimension}
        ORDER BY sessions DESC
        LIMIT 50
        """
    )
    rows = (await db.execute(sql, params)).mappings().all()
    out: list[BreakdownRow] = []
    for r in rows:
        qoe = float(r["qoe_score_avg"]) if r["qoe_score_avg"] is not None else 100.0
        sessions_cnt = int(r["sessions"])
        impact = round(sessions_cnt * max(0.0, 100.0 - qoe) / 100.0, 2)
        out.append(
            BreakdownRow(
                key=str(r["key"]),
                sessions=sessions_cnt,
                plays=int(r["plays"]),
                vst_p95_ms=round(float(r["vst_p95_ms"]), 1)
                if r["vst_p95_ms"] is not None
                else None,
                rebuffer_ratio=round(float(r["rebuffer_ratio"]), 5),
                avg_bitrate_kbps=round(float(r["avg_bitrate_kbps"]), 1)
                if r["avg_bitrate_kbps"] is not None
                else None,
                fatal_error_rate=round(float(r["fatal_error_rate"]), 5),
                qoe_score_avg=round(float(r["qoe_score_avg"]), 2)
                if r["qoe_score_avg"] is not None
                else None,
                value=round(float(r["val"]), 4) if r["val"] is not None else None,
                impact_score=impact,
            )
        )
    return BreakdownResponse(dimension=dimension, metric=metric, rows=out)


async def get_heatmap(
    db: AsyncSession,
    row_dim: str,
    col_dim: str,
    filters: FilterParams,
) -> HeatmapResponse:
    """Query 2D QoE matrix across two dimensions (e.g., device_type x cdn)."""
    if row_dim not in ALLOWED_DIMENSIONS or col_dim not in ALLOWED_DIMENSIONS:
        raise ValueError("Unsupported heatmap dimension")
    where_sql, params = _build_session_where(filters, filters.from_ts, filters.to_ts, alias="s")
    sql = text(
        f"""
        SELECT s.{row_dim}::text AS r, s.{col_dim}::text AS c,
               AVG(s.qoe_score) AS qoe_avg, COUNT(*)::int AS sessions
        FROM sessions s
        WHERE {where_sql}
        GROUP BY s.{row_dim}, s.{col_dim}
        ORDER BY r, c
        """
    )
    rows = (await db.execute(sql, params)).fetchall()
    return HeatmapResponse(
        row_dim=row_dim,
        col_dim=col_dim,
        cells=[
            HeatmapCell(
                row=str(r[0]),
                col=str(r[1]),
                qoe_score_avg=round(float(r[2]), 2) if r[2] is not None else None,
                sessions=int(r[3]),
            )
            for r in rows
        ],
    )


async def list_sessions(
    db: AsyncSession,
    filters: FilterParams,
    search: str | None = None,
    sort: str = "started_at",
    cursor: str | None = None,
    limit: int = 50,
) -> SessionListResponse:
    """List sessions with filters, search, and cursor pagination."""
    where_sql, params = _build_session_where(filters, filters.from_ts, filters.to_ts, alias="s")
    clauses = [where_sql]
    if search:
        clauses.append("(s.viewer_id ILIKE :search OR s.session_id::text ILIKE :search)")
        params["search"] = f"%{search.strip()}%"

    if cursor:
        try:
            raw_ts, raw_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|", 1)
            clauses.append("(s.started_at, s.session_id) < (:cur_ts, :cur_id)")
            params["cur_ts"] = datetime.fromisoformat(raw_ts)
            params["cur_id"] = UUID(raw_id)
        except Exception:
            pass

    order_col = {
        "started_at": "s.started_at DESC, s.session_id DESC",
        "qoe_score": "s.qoe_score ASC NULLS LAST, s.started_at DESC",
        "startup_time_ms": "s.startup_time_ms DESC NULLS LAST, s.started_at DESC",
        "stall_time_ms": "s.stall_time_ms DESC, s.started_at DESC",
    }.get(sort, "s.started_at DESC, s.session_id DESC")

    params["lim"] = min(max(1, limit), 200) + 1
    sql = text(
        f"""
        SELECT s.session_id, s.viewer_id, s.video_id, s.device_type, s.os, s.browser,
               s.player_version, s.cdn, s.region, s.connection_type, s.started_at,
               s.ended_at, s.status, s.startup_time_ms, s.playing_time_ms, s.stall_time_ms,
               s.stall_count, s.avg_bitrate_kbps, s.fatal_error_count,
               s.non_fatal_error_count, s.error_codes, s.qoe_score
        FROM sessions s
        WHERE {" AND ".join(clauses)}
        ORDER BY {order_col}
        LIMIT :lim
        """
    )
    rows = (await db.execute(sql, params)).mappings().all()
    has_more = len(rows) > limit
    page_rows = rows[:limit]
    items = [SessionSummary.model_validate(dict(r)) for r in page_rows]
    next_cursor = None
    if has_more and items:
        last = items[-1]
        token = f"{last.started_at.isoformat()}|{last.session_id}"
        next_cursor = base64.urlsafe_b64encode(token.encode()).decode()
    return SessionListResponse(items=items, next_cursor=next_cursor)


async def get_session_timeline(
    db: AsyncSession, session_id: UUID
) -> SessionTimelineResponse | None:
    """Fetch a single session and its seq-ordered event timeline."""
    s_row = (
        (
            await db.execute(
                text(
                    """
                    SELECT session_id, viewer_id, video_id, device_type, os, browser,
                           player_version, cdn, region, connection_type, started_at,
                           ended_at, status, startup_time_ms, playing_time_ms, stall_time_ms,
                           stall_count, avg_bitrate_kbps, fatal_error_count,
                           non_fatal_error_count, error_codes, qoe_score
                    FROM sessions WHERE session_id = :sid
                    """
                ),
                {"sid": session_id},
            )
        )
        .mappings()
        .first()
    )
    if not s_row:
        return None
    ev_rows = (
        (
            await db.execute(
                text(
                    """
                    SELECT event_id, seq, event_type, client_ts, received_at, playhead_ms, payload
                    FROM playback_events
                    WHERE session_id = :sid
                    ORDER BY seq ASC, client_ts ASC
                    """
                ),
                {"sid": session_id},
            )
        )
        .mappings()
        .all()
    )
    return SessionTimelineResponse(
        session=SessionSummary.model_validate(dict(s_row)),
        events=[TimelineEvent.model_validate(dict(e)) for e in ev_rows],
    )


async def get_viewer_sessions(db: AsyncSession, viewer_id: str) -> list[SessionSummary]:
    """Return recent sessions for a given viewer_id (support lookup)."""
    rows = (
        (
            await db.execute(
                text(
                    """
                    SELECT session_id, viewer_id, video_id, device_type, os, browser,
                           player_version, cdn, region, connection_type, started_at,
                           ended_at, status, startup_time_ms, playing_time_ms, stall_time_ms,
                           stall_count, avg_bitrate_kbps, fatal_error_count,
                           non_fatal_error_count, error_codes, qoe_score
                    FROM sessions
                    WHERE viewer_id = :vid
                    ORDER BY started_at DESC
                    LIMIT 50
                    """
                ),
                {"vid": viewer_id},
            )
        )
        .mappings()
        .all()
    )
    return [SessionSummary.model_validate(dict(r)) for r in rows]


async def get_errors_summary(
    db: AsyncSession,
    group_by: str,
    filters: FilterParams,
) -> list[ErrorSummaryRow]:
    """Aggregate playback errors joined with error_catalog."""
    where_parts = [
        "e.event_type = 'error'",
        "e.received_at >= :from_ts",
        "e.received_at <= :to_ts",
    ]
    params: dict[str, Any] = {"from_ts": filters.from_ts, "to_ts": filters.to_ts}
    for dim in ALLOWED_DIMENSIONS:
        val = getattr(filters, dim, None)
        if val:
            where_parts.append(f"e.{dim} = :{dim}")
            params[dim] = val

    if group_by == "category":
        sql = text(
            f"""
            SELECT
                COALESCE(c.category, 'UNKNOWN') AS key,
                COALESCE(c.category, 'UNKNOWN') AS category,
                MAX(c.severity) AS severity,
                NULL::text AS description,
                NULL::text AS suggested_action,
                COUNT(*)::int AS count,
                COUNT(*) FILTER (WHERE (e.payload->>'fatal')::boolean = true)::int AS fatal_count,
                COUNT(DISTINCT e.session_id)::int AS affected_sessions
            FROM playback_events e
            LEFT JOIN error_catalog c ON c.code = e.payload->>'code'
            WHERE {" AND ".join(where_parts)}
            GROUP BY COALESCE(c.category, 'UNKNOWN')
            ORDER BY count DESC
            """
        )
    else:
        sql = text(
            f"""
            SELECT
                e.payload->>'code' AS key,
                COALESCE(c.category, 'UNKNOWN') AS category,
                c.severity,
                c.description,
                c.suggested_action,
                COUNT(*)::int AS count,
                COUNT(*) FILTER (WHERE (e.payload->>'fatal')::boolean = true)::int AS fatal_count,
                COUNT(DISTINCT e.session_id)::int AS affected_sessions
            FROM playback_events e
            LEFT JOIN error_catalog c ON c.code = e.payload->>'code'
            WHERE {" AND ".join(where_parts)}
            GROUP BY e.payload->>'code', c.category, c.severity, c.description, c.suggested_action
            ORDER BY count DESC
            LIMIT 50
            """
        )
    rows = (await db.execute(sql, params)).mappings().all()
    return [ErrorSummaryRow.model_validate(dict(r)) for r in rows]


async def get_error_catalog(db: AsyncSession) -> list[ErrorCatalogItem]:
    """Return full error_catalog reference table."""
    rows = (
        (
            await db.execute(
                text(
                    "SELECT code, category, severity, description, suggested_action "
                    "FROM error_catalog ORDER BY category, code"
                )
            )
        )
        .mappings()
        .all()
    )
    return [ErrorCatalogItem.model_validate(dict(r)) for r in rows]
