"""Unit tests for ingest, query, live hub, and alert services with mocked DB sessions."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.alert import Alert, AlertRule
from app.schemas.alerts import AlertRuleCreate
from app.schemas.query import FilterParams
from app.services.alerts.evaluator import (
    _send_webhook,
    advance_alert_state,
    check_breach,
    evaluate_all_rules,
    preview_rule_24h,
)
from app.services.ingest.service import ingest_event_batch
from app.services.live.hub import LiveHub, build_live_snapshot
from app.services.metrics.query_service import (
    _build_session_where,
    _delta_pct,
    _tile,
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


def _scalar_result(val: Any) -> MagicMock:
    m = MagicMock()
    m.scalar.return_value = val
    m.scalar_one_or_none.return_value = val
    m.scalars.return_value.all.return_value = val if isinstance(val, list) else []
    return m


def _mappings_result(rows: list[dict[str, Any]]) -> MagicMock:
    m = MagicMock()
    m.mappings.return_value.first.return_value = rows[0] if rows else None
    m.mappings.return_value.all.return_value = rows
    m.fetchall.return_value = [tuple(r.values()) for r in rows]
    return m


def _sample_event(event_id: str | None = None) -> dict[str, Any]:
    return {
        "event_id": event_id or str(uuid.uuid4()),
        "schema_version": 1,
        "event_type": "session_start",
        "session_id": str(uuid.uuid4()),
        "viewer_id": "v-1",
        "video_id": "vid-1",
        "client_ts": 1733164800000,
        "seq": 0,
        "playhead_ms": 0,
        "context": {
            "device_type": "desktop",
            "os": "Windows",
            "os_version": "11",
            "browser": "Chrome",
            "browser_version": "130.0",
            "player_name": "hls.js",
            "player_version": "1.5.0",
            "cdn": "cdn-a",
            "region": "us-east",
            "country": "US",
            "isp": "Comcast",
            "connection_type": "wifi",
        },
        "payload": {"autoplay": True},
    }


@pytest.mark.asyncio
async def test_ingest_event_batch_dedup_and_insert() -> None:
    dup_id = str(uuid.uuid4())
    existing_id = str(uuid.uuid4())
    new_ev = _sample_event()
    dup_ev = _sample_event(dup_id)
    dup_ev2 = _sample_event(dup_id)
    existing_ev = _sample_event(existing_id)

    db = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            _scalar_result([uuid.UUID(existing_id)]),  # existing check
            MagicMock(),  # pg_insert
            MagicMock(),  # pg_notify
        ]
    )
    db.commit = AsyncMock()

    res = await ingest_event_batch(db, [new_ev, dup_ev, dup_ev2, existing_ev, {"bad": 1}])
    assert res.accepted == 2  # new_ev + first dup_ev
    assert res.duplicates == 2  # dup_ev2 + existing_ev
    assert res.rejected == 1
    db.commit.assert_awaited_once()

    # All invalid -> early return
    res2 = await ingest_event_batch(db, [{"bad": 1}])
    assert res2.accepted == 0
    assert res2.rejected == 1


@pytest.mark.asyncio
async def test_query_service_overview_ts_breakdown_heatmap() -> None:
    now = datetime.now(UTC)
    filters = FilterParams(
        from_ts=now - timedelta(hours=1),
        to_ts=now,
        cdn="cdn-a,cdn-b",
        device_type="desktop",
    )
    where_sql, _params = _build_session_where(filters, filters.from_ts, filters.to_ts)
    assert "s.cdn = ANY(:cdn)" in where_sql
    assert "s.device_type = :device_type" in where_sql
    assert _delta_pct(100.0, 50.0) == 100.0
    assert _delta_pct(100.0, 0.0) is None
    assert _tile(10.0, 5.0).delta_pct == 100.0

    period_row = {
        "total_sessions": 100,
        "plays": 95,
        "vst_p50_ms": 800.0,
        "vst_p90_ms": 1500.0,
        "vst_p95_ms": 2100.0,
        "vst_p99_ms": 3400.0,
        "rebuffer_ratio": 0.01,
        "rebuffer_freq": 0.2,
        "ebvs_rate": 0.02,
        "vsf_rate": 0.01,
        "vpf_rate": 0.005,
        "avg_bitrate_kbps": 4200.0,
        "abr_switches_per_min": 0.5,
        "fatal_error_rate": 0.015,
        "qoe_score_avg": 88.5,
    }
    db = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            _mappings_result([period_row]),  # curr
            _mappings_result([period_row]),  # prev
            _scalar_result(42),  # concurrent_viewers
            _mappings_result([{"res": "1080p", "total_ms": 50000}]),  # resolution
            _mappings_result([{"b0": 10, "b1": 20, "b2": 30, "b3": 20, "b4": 10, "b5": 5}]),  # vst
            _mappings_result([{"q0": 1, "q1": 2, "q2": 5, "q3": 20, "q4": 72}]),  # qoe
        ]
    )
    ov = await get_overview(db, filters)
    assert ov.concurrent_viewers == 42
    assert ov.qoe_score_avg.value == 88.5
    assert ov.resolution_distribution == {"1080p": 1.0}

    # Timeseries (events_per_sec + session metric)
    ts_row = {"ts": now, "grp": "cdn-a", "val": 12.5, "s": 10}
    db.execute = AsyncMock(return_value=_mappings_result([ts_row]))
    ts1 = await get_timeseries(db, "events_per_sec", "1m", "cdn", filters)
    assert len(ts1.points) == 1
    ts2 = await get_timeseries(db, "qoe_score_avg", "1m", "cdn", filters)
    assert ts2.points[0].value == 12.5

    with pytest.raises(ValueError):
        await get_timeseries(db, "qoe_score_avg", "1m", "bad_dim", filters)

    # Breakdown
    bd_row = {
        "key": "cdn-a",
        "sessions": 50,
        "plays": 48,
        "vst_p95_ms": 1900.0,
        "rebuffer_ratio": 0.01,
        "avg_bitrate_kbps": 4500.0,
        "fatal_error_rate": 0.0,
        "qoe_score_avg": 90.0,
        "val": 90.0,
    }
    db.execute = AsyncMock(return_value=_mappings_result([bd_row]))
    bd = await get_breakdown(db, "cdn", "qoe_score_avg", filters)
    assert bd.rows[0].key == "cdn-a"
    assert bd.rows[0].impact_score == 5.0

    # Heatmap
    hm_row = {"r": "desktop", "c": "cdn-a", "q": 91.0, "s": 30}
    db.execute = AsyncMock(return_value=_mappings_result([hm_row]))
    hm = await get_heatmap(db, "device_type", "cdn", filters)
    assert hm.cells[0].qoe_score_avg == 91.0


@pytest.mark.asyncio
async def test_query_service_sessions_and_errors() -> None:
    now = datetime.now(UTC)
    sid = uuid.uuid4()
    filters = FilterParams(from_ts=now - timedelta(hours=1), to_ts=now)
    sess_row = {
        "session_id": sid,
        "viewer_id": "v-1",
        "video_id": "vid-1",
        "device_type": "desktop",
        "os": "Windows",
        "browser": "Chrome",
        "player_version": "2.3.1",
        "cdn": "cdn-a",
        "region": "us-east",
        "connection_type": "wifi",
        "started_at": now,
        "ended_at": now,
        "status": "completed",
        "startup_time_ms": 900,
        "playing_time_ms": 30000,
        "stall_time_ms": 0,
        "stall_count": 0,
        "avg_bitrate_kbps": 4300.0,
        "fatal_error_count": 0,
        "non_fatal_error_count": 0,
        "error_codes": [],
        "qoe_score": 92.0,
    }
    ev_row = {
        "event_id": uuid.uuid4(),
        "seq": 0,
        "event_type": "session_start",
        "client_ts": 1733164800000,
        "received_at": now,
        "playhead_ms": 0,
        "payload": {"autoplay": True},
    }

    db = AsyncMock()
    db.execute = AsyncMock(return_value=_mappings_result([sess_row, sess_row]))
    s_list = await list_sessions(db, filters, search="v-1", limit=1)
    assert len(s_list.items) == 1
    assert s_list.next_cursor is not None

    db.execute = AsyncMock(side_effect=[_mappings_result([sess_row]), _mappings_result([ev_row])])
    tl = await get_session_timeline(db, sid)
    assert tl is not None
    assert len(tl.events) == 1

    db.execute = AsyncMock(return_value=_mappings_result([sess_row]))
    vs = await get_viewer_sessions(db, "v-1")
    assert len(vs) == 1

    err_row = {
        "key": "CDN_503_UNAVAILABLE",
        "category": "CDN_HTTP_5XX",
        "severity": "fatal",
        "description": "503",
        "suggested_action": "Failover",
        "count": 5,
        "fatal_count": 5,
        "affected_sessions": 4,
    }
    db.execute = AsyncMock(return_value=_mappings_result([err_row]))
    errs = await get_errors_summary(db, "code", filters)
    assert errs[0].key == "CDN_503_UNAVAILABLE"

    cat_row = {
        "code": "CDN_503_UNAVAILABLE",
        "category": "CDN_HTTP_5XX",
        "severity": "fatal",
        "description": "503",
        "suggested_action": "Failover",
    }
    db.execute = AsyncMock(return_value=_mappings_result([cat_row]))
    cat = await get_error_catalog(db)
    assert len(cat) == 1


@pytest.mark.asyncio
async def test_live_hub_snapshot_and_connections() -> None:
    now = datetime.now(UTC)
    db = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            _scalar_result(120),  # concurrent_viewers
            _scalar_result(45.5),  # events_per_sec
            _mappings_result(
                [
                    {
                        "vst_p95_ms": 1800.0,
                        "rebuffer_ratio": 0.005,
                        "error_rate": 0.001,
                        "qoe_score_avg": 91.2,
                    }
                ]
            ),
            _mappings_result(
                [
                    {
                        "id": str(uuid.uuid4()),
                        "name": "High Rebuffer",
                        "severity": "critical",
                        "scope": {"cdn": "cdn-b"},
                        "value": 0.05,
                        "threshold": 0.02,
                        "started_at": now,
                    }
                ]
            ),
        ]
    )
    snap = await build_live_snapshot(db)
    assert snap.concurrent_viewers == 120
    assert snap.events_per_sec == 45.5
    assert len(snap.active_alerts) == 1

    hub = LiveHub()
    ws = AsyncMock()
    await hub.connect(ws)
    assert ws in hub._clients
    hub.disconnect(ws)
    assert ws not in hub._clients


@pytest.mark.asyncio
async def test_alert_evaluator_and_preview(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(UTC)
    assert check_breach(1.0, "unknown", 0.5) is False
    assert (
        advance_alert_state(
            current_state="pending",
            consecutive_breaches=1,
            consecutive_clears=1,
            is_breaching=False,
            for_evaluations=2,
            clear_evaluations=2,
        ).new_state
        == "resolved"
    )

    rule = AlertRule(
        id=uuid.uuid4(),
        name="High Rebuffer",
        metric="rebuffer_ratio",
        comparator="gt",
        threshold=0.02,
        window_minutes=5,
        group_by="cdn",
        min_sessions=20,
        for_evaluations=1,
        clear_evaluations=2,
        severity="critical",
        enabled=True,
        notify_webhook_url=None,
        created_at=now,
        updated_at=now,
    )
    db = AsyncMock()
    db.add = MagicMock()
    db.commit = AsyncMock()
    db.execute = AsyncMock(
        side_effect=[
            _scalar_result([rule]),  # enabled rules
            _mappings_result([{"grp": "cdn-b", "val": 0.08, "cnt": 30}]),  # values
            _scalar_result(None),  # existing alert
            _scalar_result([]),  # open alerts
        ]
    )
    transitions = await evaluate_all_rules(db, now=now)
    assert transitions == 1
    db.add.assert_called_once()

    # Preview 24h
    db.execute = AsyncMock(
        return_value=_mappings_result([{"bucket": now, "grp": "cdn-b", "val": 0.05, "cnt": 25}])
    )
    prev = await preview_rule_24h(
        db,
        AlertRuleCreate(
            name="Test",
            metric="rebuffer_ratio",
            comparator="gt",
            threshold=0.02,
            group_by="cdn",
            min_sessions=20,
        ),
    )
    assert prev.would_fire_count == 1

    # Webhook helper (safe swallow on error)
    alert = Alert(
        id=uuid.uuid4(),
        rule_id=rule.id,
        fingerprint="fp",
        scope={"cdn": "cdn-b"},
        state="firing",
        value=0.08,
        threshold=0.02,
        started_at=now,
        updated_at=now,
    )
    await _send_webhook("http://127.0.0.1:9/nonexistent", rule, alert, "FIRING")
