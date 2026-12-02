"""Hand-computed unit tests for QoE metrics and session state reconstruction."""

import pytest

from app.core.config import Settings
from app.services.metrics.calculator import (
    compute_qoe_score,
    compute_session_metrics,
    percentile,
)


def test_happy_path_hand_computed_metrics() -> None:
    t0 = 1_700_000_000_000
    events = [
        {"event_type": "session_start", "client_ts": t0, "seq": 0, "payload": {"autoplay": True}},
        {"event_type": "play_requested", "client_ts": t0 + 100, "seq": 1, "payload": {}},
        {
            "event_type": "buffer_start",
            "client_ts": t0 + 100,
            "seq": 2,
            "payload": {"reason": "initial"},
        },
        {"event_type": "buffer_end", "client_ts": t0 + 1600, "seq": 3, "payload": {}},
        {"event_type": "first_frame", "client_ts": t0 + 1600, "seq": 4, "payload": {}},
        {
            "event_type": "bitrate_change",
            "client_ts": t0 + 1600,
            "seq": 5,
            "payload": {
                "from_kbps": 0,
                "to_kbps": 3000,
                "width": 1280,
                "height": 720,
                "fps": 30.0,
                "reason": "abr_up",
            },
        },
        # 10s at 3000 kbps (720p)
        {
            "event_type": "bitrate_change",
            "client_ts": t0 + 11600,
            "seq": 6,
            "payload": {
                "from_kbps": 3000,
                "to_kbps": 6000,
                "width": 2560,
                "height": 1440,
                "fps": 30.0,
                "reason": "abr_up",
            },
        },
        # 10s at 6000 kbps (1440p), then 2s stall
        {
            "event_type": "buffer_start",
            "client_ts": t0 + 21600,
            "seq": 7,
            "payload": {"reason": "stall"},
        },
        {"event_type": "buffer_end", "client_ts": t0 + 23600, "seq": 8, "payload": {}},
        # 10s more at 6000 kbps (1440p)
        {
            "event_type": "session_end",
            "client_ts": t0 + 33600,
            "seq": 9,
            "payload": {"reason": "completed"},
        },
    ]

    m = compute_session_metrics(events)
    assert m.startup_time_ms == 1500
    assert m.initial_buffer_ms == 1500
    assert m.stall_time_ms == 2000
    assert m.stall_count == 1
    assert m.playing_time_ms == 30000
    assert m.abr_switches == 1  # from_kbps=0 excluded
    assert m.resolution_time_ms == {"720p": 10000, "1440p": 20000}
    # Time-weighted avg bitrate = (3000*10000 + 6000*20000) / 30000 = 5000.0
    assert m.avg_bitrate_kbps == pytest.approx(5000.0)
    assert m.is_ebvs is False
    assert m.is_vsf is False
    assert m.status == "completed"
    # QoE: startup<=2000 => 0; rebuffer=2000/32000=0.0625 => 62.5*0.35=21.875;
    # bitrate=(1 - 5000/8000)*100=37.5*0.25=9.375; error=0 => 100 - 31.25 = 68.75
    assert m.qoe_score == pytest.approx(68.75)


def test_out_of_order_events_produce_identical_metrics() -> None:
    t0 = 1_700_000_000_000
    ordered = [
        {"event_type": "session_start", "client_ts": t0, "seq": 0, "payload": {"autoplay": False}},
        {"event_type": "play_requested", "client_ts": t0 + 100, "seq": 1, "payload": {}},
        {"event_type": "first_frame", "client_ts": t0 + 1100, "seq": 2, "payload": {}},
        {
            "event_type": "session_end",
            "client_ts": t0 + 11100,
            "seq": 3,
            "payload": {"reason": "completed"},
        },
    ]
    shuffled = [ordered[2], ordered[0], ordered[3], ordered[1]]
    m1 = compute_session_metrics(ordered)
    m2 = compute_session_metrics(shuffled)
    assert m1.startup_time_ms == m2.startup_time_ms == 1000
    assert m1.playing_time_ms == m2.playing_time_ms == 10000
    assert m1.status == m2.status == "completed"


def test_ebvs_and_vsf_classification() -> None:
    t0 = 1_700_000_000_000
    ebvs_events = [
        {"event_type": "session_start", "client_ts": t0, "seq": 0, "payload": {"autoplay": True}},
        {"event_type": "play_requested", "client_ts": t0 + 100, "seq": 1, "payload": {}},
        {
            "event_type": "session_end",
            "client_ts": t0 + 3100,
            "seq": 2,
            "payload": {"reason": "user_exit"},
        },
    ]
    m_ebvs = compute_session_metrics(ebvs_events)
    assert m_ebvs.is_ebvs is True
    assert m_ebvs.is_vsf is False
    assert m_ebvs.qoe_score == 0.0

    vsf_events = [
        {"event_type": "session_start", "client_ts": t0, "seq": 0, "payload": {"autoplay": True}},
        {"event_type": "play_requested", "client_ts": t0 + 100, "seq": 1, "payload": {}},
        {
            "event_type": "error",
            "client_ts": t0 + 900,
            "seq": 2,
            "payload": {"code": "DRM_LICENSE_FAIL", "message": "500", "fatal": True},
        },
        {
            "event_type": "session_end",
            "client_ts": t0 + 950,
            "seq": 3,
            "payload": {"reason": "error"},
        },
    ]
    m_vsf = compute_session_metrics(vsf_events)
    assert m_vsf.is_vsf is True
    assert m_vsf.is_ebvs is False
    assert m_vsf.qoe_score == 0.0


def test_seek_buffer_excluded_from_stall_metrics() -> None:
    t0 = 1_700_000_000_000
    events = [
        {"event_type": "play_requested", "client_ts": t0, "seq": 0, "payload": {}},
        {"event_type": "first_frame", "client_ts": t0 + 500, "seq": 1, "payload": {}},
        {
            "event_type": "seek_start",
            "client_ts": t0 + 5500,
            "seq": 2,
            "payload": {"from_ms": 5000},
        },
        {
            "event_type": "buffer_start",
            "client_ts": t0 + 5500,
            "seq": 3,
            "payload": {"reason": "seek"},
        },
        {"event_type": "buffer_end", "client_ts": t0 + 7500, "seq": 4, "payload": {}},
        {"event_type": "seek_end", "client_ts": t0 + 7500, "seq": 5, "payload": {"to_ms": 60000}},
        {
            "event_type": "session_end",
            "client_ts": t0 + 12500,
            "seq": 6,
            "payload": {"reason": "completed"},
        },
    ]
    m = compute_session_metrics(events)
    assert m.stall_count == 0
    assert m.stall_time_ms == 0
    assert m.seek_buffer_ms == 2000
    assert m.playing_time_ms == 10000


def test_qoe_score_startup_piecewise_and_percentiles() -> None:
    cfg = Settings()
    # 6000ms startup => 50*0.25 = 12.5 penalty; 8000kbps => 0 bitrate penalty
    score = compute_qoe_score(
        startup_time_ms=6000,
        playing_time_ms=60000,
        stall_time_ms=0,
        avg_bitrate_kbps=8000.0,
        fatal_error_count=0,
        non_fatal_error_count=0,
        is_ebvs=False,
        is_vsf=False,
        settings=cfg,
    )
    assert score == pytest.approx(87.5)

    vals = [100.0, 200.0, 300.0, 400.0, 500.0]
    assert percentile(vals, 50) == pytest.approx(300.0)
    assert percentile(vals, 95) == pytest.approx(480.0)
    assert percentile([], 95) is None
