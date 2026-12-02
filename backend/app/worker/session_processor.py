"""Incremental session state processor and idle-session timeout closer."""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.models.playback_event import PlaybackEvent
from app.models.session import SessionRecord
from app.services.metrics.calculator import compute_qoe_score, compute_session_metrics

logger = logging.getLogger(__name__)


async def process_dirty_sessions(
    db: AsyncSession,
    since: datetime,
    batch_limit: int = 200,
    settings: Settings | None = None,
) -> int:
    """Find sessions with newly arrived events since watermark and recompute their metrics."""
    cfg = settings or get_settings()
    dirty_q = text(
        """
        SELECT DISTINCT e.session_id
        FROM playback_events e
        LEFT JOIN sessions s ON s.session_id = e.session_id
        WHERE e.received_at >= :since
          AND (s.session_id IS NULL OR e.received_at > s.updated_at)
        LIMIT :lim
        """
    )
    res = await db.execute(dirty_q, {"since": since, "lim": batch_limit})
    session_ids: list[uuid.UUID] = [row[0] for row in res.fetchall()]
    if not session_ids:
        return 0

    events_res = await db.execute(
        select(PlaybackEvent)
        .where(PlaybackEvent.session_id.in_(session_ids))
        .order_by(PlaybackEvent.session_id, PlaybackEvent.seq, PlaybackEvent.client_ts)
    )
    events_by_session: dict[uuid.UUID, list[PlaybackEvent]] = {}
    for ev in events_res.scalars().all():
        events_by_session.setdefault(ev.session_id, []).append(ev)

    now = datetime.now(UTC)
    rows: list[dict[str, Any]] = []
    for sid, ev_list in events_by_session.items():
        if not ev_list:
            continue
        first_ev = ev_list[0]
        raw_events = [
            {
                "event_type": e.event_type,
                "client_ts": e.client_ts,
                "seq": e.seq,
                "payload": e.payload,
            }
            for e in ev_list
        ]
        metrics = compute_session_metrics(raw_events, settings=cfg)
        rows.append(
            {
                "session_id": sid,
                "viewer_id": first_ev.viewer_id,
                "video_id": first_ev.video_id,
                "device_type": first_ev.device_type,
                "os": first_ev.os,
                "os_version": first_ev.os_version,
                "browser": first_ev.browser,
                "browser_version": first_ev.browser_version,
                "player_name": first_ev.player_name,
                "player_version": first_ev.player_version,
                "cdn": first_ev.cdn,
                "region": first_ev.region,
                "country": first_ev.country,
                "isp": first_ev.isp,
                "connection_type": first_ev.connection_type,
                "started_at": metrics.started_at,
                "ended_at": metrics.ended_at,
                "last_event_at": metrics.last_event_at,
                "last_heartbeat_at": metrics.last_heartbeat_at,
                "status": metrics.status,
                "autoplay": metrics.autoplay,
                "has_play_requested": metrics.has_play_requested,
                "has_first_frame": metrics.has_first_frame,
                "startup_time_ms": metrics.startup_time_ms,
                "is_ebvs": metrics.is_ebvs,
                "is_vsf": metrics.is_vsf,
                "playing_time_ms": metrics.playing_time_ms,
                "stall_time_ms": metrics.stall_time_ms,
                "stall_count": metrics.stall_count,
                "initial_buffer_ms": metrics.initial_buffer_ms,
                "seek_buffer_ms": metrics.seek_buffer_ms,
                "bitrate_weighted_sum": metrics.bitrate_weighted_sum,
                "bitrate_duration_ms": metrics.bitrate_duration_ms,
                "avg_bitrate_kbps": metrics.avg_bitrate_kbps,
                "abr_switches": metrics.abr_switches,
                "resolution_time_ms": metrics.resolution_time_ms,
                "fatal_error_count": metrics.fatal_error_count,
                "non_fatal_error_count": metrics.non_fatal_error_count,
                "error_codes": metrics.error_codes,
                "qoe_score": metrics.qoe_score,
                "last_seq": metrics.last_seq,
                "updated_at": now,
            }
        )

    if rows:
        stmt = pg_insert(SessionRecord).values(rows)
        update_cols = {
            c.name: stmt.excluded[c.name]
            for c in SessionRecord.__table__.columns
            if c.name != "session_id"
        }
        await db.execute(
            stmt.on_conflict_do_update(index_elements=["session_id"], set_=update_cols)
        )
        await db.commit()
    return len(rows)


async def close_idle_sessions(
    db: AsyncSession,
    now: datetime | None = None,
    settings: Settings | None = None,
) -> int:
    """Close active sessions with no events for > session_idle_timeout_seconds."""
    cfg = settings or get_settings()
    ref_now = now or datetime.now(UTC)
    cutoff = ref_now - timedelta(seconds=cfg.session_idle_timeout_seconds)

    res = await db.execute(
        select(SessionRecord)
        .where(SessionRecord.status == "active", SessionRecord.last_event_at < cutoff)
        .limit(500)
    )
    idle_sessions = list(res.scalars().all())
    if not idle_sessions:
        return 0

    for sess in idle_sessions:
        sess.status = "timeout"
        sess.ended_at = sess.last_event_at
        sess.is_ebvs = (
            sess.has_play_requested
            and not sess.has_first_frame
            and sess.fatal_error_count == 0
        )
        sess.qoe_score = compute_qoe_score(
            startup_time_ms=sess.startup_time_ms,
            playing_time_ms=sess.playing_time_ms,
            stall_time_ms=sess.stall_time_ms,
            avg_bitrate_kbps=sess.avg_bitrate_kbps,
            fatal_error_count=sess.fatal_error_count,
            non_fatal_error_count=sess.non_fatal_error_count,
            is_ebvs=sess.is_ebvs,
            is_vsf=sess.is_vsf,
            settings=cfg,
        )
        sess.updated_at = ref_now

    await db.commit()
    return len(idle_sessions)
