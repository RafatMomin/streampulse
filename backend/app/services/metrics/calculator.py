"""Pure QoE metric calculation functions operating on ordered session events."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.core.config import Settings, get_settings

TOP_LADDER_BITRATE_KBPS = 8000.0


def height_to_resolution_label(height: int) -> str:
    """Map video frame height in pixels to standard rendition label."""
    if height <= 0:
        return "unknown"
    if height <= 240:
        return "240p"
    if height <= 360:
        return "360p"
    if height <= 480:
        return "480p"
    if height <= 720:
        return "720p"
    if height <= 1080:
        return "1080p"
    if height <= 1440:
        return "1440p"
    return "2160p"


def percentile(sorted_values: list[float], pct: float) -> float | None:
    """Compute linear-interpolated percentile (0..100) from a sorted list."""
    if not sorted_values:
        return None
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    k = (len(sorted_values) - 1) * (pct / 100.0)
    f = int(k)
    c = min(f + 1, len(sorted_values) - 1)
    if f == c:
        return float(sorted_values[f])
    return float(sorted_values[f] + (sorted_values[c] - sorted_values[f]) * (k - f))


@dataclass
class SessionMetricsResult:
    """Computed session-level QoE metrics."""

    started_at: datetime
    ended_at: datetime | None
    last_event_at: datetime
    last_heartbeat_at: datetime | None
    status: str
    autoplay: bool
    has_play_requested: bool
    has_first_frame: bool
    startup_time_ms: int | None
    is_ebvs: bool
    is_vsf: bool
    playing_time_ms: int
    stall_time_ms: int
    stall_count: int
    initial_buffer_ms: int
    seek_buffer_ms: int
    bitrate_weighted_sum: float
    bitrate_duration_ms: int
    avg_bitrate_kbps: float | None
    abr_switches: int
    resolution_time_ms: dict[str, int] = field(default_factory=dict)
    fatal_error_count: int = 0
    non_fatal_error_count: int = 0
    error_codes: list[str] = field(default_factory=list)
    qoe_score: float | None = None
    last_seq: int = -1


def compute_qoe_score(
    *,
    startup_time_ms: int | None,
    playing_time_ms: int,
    stall_time_ms: int,
    avg_bitrate_kbps: float | None,
    fatal_error_count: int,
    non_fatal_error_count: int,
    is_ebvs: bool,
    is_vsf: bool,
    settings: Settings | None = None,
) -> float:
    """Compute composite QoE score (0-100) from session metrics and configured weights."""
    if is_vsf or is_ebvs or fatal_error_count > 0:
        return 0.0

    cfg = settings or get_settings()

    # 1. Startup latency penalty (piecewise: <2s none, linear to 100 at >=10s)
    if startup_time_ms is None or startup_time_ms <= 2000:
        startup_penalty = 0.0
    elif startup_time_ms >= 10000:
        startup_penalty = 100.0
    else:
        startup_penalty = ((startup_time_ms - 2000) / 8000.0) * 100.0

    # 2. Rebuffer ratio penalty (10% stall ratio => max penalty 100)
    total_active = playing_time_ms + stall_time_ms
    rebuffer_ratio = (stall_time_ms / total_active) if total_active > 0 else 0.0
    rebuffer_penalty = min(100.0, (rebuffer_ratio / 0.10) * 100.0)

    # 3. Bitrate penalty relative to top of ABR ladder (8000 kbps)
    if avg_bitrate_kbps is None or avg_bitrate_kbps <= 0:
        bitrate_penalty = 50.0
    else:
        ratio = min(1.0, avg_bitrate_kbps / TOP_LADDER_BITRATE_KBPS)
        bitrate_penalty = (1.0 - ratio) * 100.0

    # 4. Non-fatal error penalty
    error_penalty = min(100.0, non_fatal_error_count * 25.0)

    weighted_penalty = (
        cfg.qoe_weight_startup * startup_penalty
        + cfg.qoe_weight_rebuffer * rebuffer_penalty
        + cfg.qoe_weight_bitrate * bitrate_penalty
        + cfg.qoe_weight_error * error_penalty
    )
    return round(max(0.0, min(100.0, 100.0 - weighted_penalty)), 2)


def compute_session_metrics(
    events: list[dict[str, Any]],
    settings: Settings | None = None,
) -> SessionMetricsResult:
    """Reconstruct session QoE metrics from events ordered by seq."""
    ordered = sorted(events, key=lambda e: (int(e["seq"]), int(e["client_ts"])))
    first_ts_ms = int(ordered[0]["client_ts"])
    last_ts_ms = int(ordered[-1]["client_ts"])

    started_at = datetime.fromtimestamp(first_ts_ms / 1000.0, tz=UTC)
    last_event_at = datetime.fromtimestamp(last_ts_ms / 1000.0, tz=UTC)
    ended_at: datetime | None = None
    last_heartbeat_at: datetime | None = None

    status = "active"
    autoplay = False
    has_play_requested = False
    play_requested_ts: int | None = None
    has_first_frame = False
    startup_time_ms: int | None = None

    playing_time_ms = 0
    stall_time_ms = 0
    stall_count = 0
    initial_buffer_ms = 0
    seek_buffer_ms = 0

    bitrate_weighted_sum = 0.0
    bitrate_duration_ms = 0
    abr_switches = 0
    resolution_time_ms: dict[str, int] = {}

    fatal_error_count = 0
    non_fatal_error_count = 0
    error_codes: list[str] = []

    is_playing = False
    play_segment_start_ts: int | None = None
    buffer_state: str | None = None
    buffer_start_ts: int | None = None
    current_bitrate_kbps: int | None = None
    current_res_label: str | None = None

    def flush_playing(until_ts: int) -> None:
        nonlocal playing_time_ms, play_segment_start_ts
        nonlocal bitrate_weighted_sum, bitrate_duration_ms
        if not is_playing or play_segment_start_ts is None:
            return
        delta = max(0, until_ts - play_segment_start_ts)
        playing_time_ms += delta
        if current_bitrate_kbps is not None and current_bitrate_kbps > 0 and delta > 0:
            bitrate_weighted_sum += current_bitrate_kbps * delta
            bitrate_duration_ms += delta
        if current_res_label and current_res_label != "unknown" and delta > 0:
            resolution_time_ms[current_res_label] = (
                resolution_time_ms.get(current_res_label, 0) + delta
            )
        play_segment_start_ts = until_ts

    def flush_buffer(until_ts: int) -> None:
        nonlocal buffer_state, buffer_start_ts
        nonlocal stall_time_ms, initial_buffer_ms, seek_buffer_ms
        if buffer_state is None or buffer_start_ts is None:
            return
        delta = max(0, until_ts - buffer_start_ts)
        if buffer_state == "stall":
            stall_time_ms += delta
        elif buffer_state == "initial":
            initial_buffer_ms += delta
        elif buffer_state == "seek":
            seek_buffer_ms += delta
        buffer_state = None
        buffer_start_ts = None

    for ev in ordered:
        ev_type = str(ev["event_type"])
        ts = int(ev["client_ts"])
        payload: dict[str, Any] = ev.get("payload") or {}

        if ev_type == "session_start":
            autoplay = bool(payload.get("autoplay", False))

        elif ev_type == "play_requested":
            if not has_play_requested:
                has_play_requested = True
                play_requested_ts = ts

        elif ev_type == "first_frame":
            flush_buffer(ts)
            if not has_first_frame:
                has_first_frame = True
                if play_requested_ts is not None:
                    startup_time_ms = max(0, ts - play_requested_ts)
            is_playing = True
            play_segment_start_ts = ts

        elif ev_type == "buffer_start":
            flush_playing(ts)
            is_playing = False
            reason = str(payload.get("reason", "stall"))
            if buffer_state is None:
                buffer_state = reason
                buffer_start_ts = ts
                if reason == "stall":
                    stall_count += 1

        elif ev_type == "buffer_end":
            flush_buffer(ts)
            if has_first_frame and status == "active":
                is_playing = True
                play_segment_start_ts = ts

        elif ev_type == "pause":
            flush_playing(ts)
            is_playing = False

        elif ev_type == "resume":
            if has_first_frame and buffer_state is None:
                is_playing = True
                play_segment_start_ts = ts

        elif ev_type == "seek_start":
            flush_playing(ts)
            is_playing = False

        elif ev_type == "seek_end":
            flush_buffer(ts)
            if has_first_frame and status == "active":
                is_playing = True
                play_segment_start_ts = ts

        elif ev_type == "bitrate_change":
            flush_playing(ts)
            from_kbps = int(payload.get("from_kbps", 0))
            to_kbps = int(payload.get("to_kbps", 0))
            height = int(payload.get("height", 0))
            if from_kbps > 0 and to_kbps != from_kbps:
                abr_switches += 1
            if to_kbps > 0:
                current_bitrate_kbps = to_kbps
            if height > 0:
                current_res_label = height_to_resolution_label(height)
            if is_playing:
                play_segment_start_ts = ts

        elif ev_type == "heartbeat":
            last_heartbeat_at = datetime.fromtimestamp(ts / 1000.0, tz=UTC)
            hb_bitrate = int(payload.get("bitrate_kbps", 0))
            hb_height = int(payload.get("height", 0))
            if current_bitrate_kbps is None and hb_bitrate > 0:
                current_bitrate_kbps = hb_bitrate
            if current_res_label is None and hb_height > 0:
                current_res_label = height_to_resolution_label(hb_height)
            if is_playing:
                flush_playing(ts)

        elif ev_type == "error":
            code = str(payload.get("code", "UNKNOWN_ERR"))
            error_codes.append(code)
            if bool(payload.get("fatal", False)):
                fatal_error_count += 1
                flush_playing(ts)
                flush_buffer(ts)
                is_playing = False
            else:
                non_fatal_error_count += 1

        elif ev_type == "session_end":
            flush_playing(ts)
            flush_buffer(ts)
            is_playing = False
            status = str(payload.get("reason", "completed"))
            ended_at = datetime.fromtimestamp(ts / 1000.0, tz=UTC)

    # Flush any open intervals up to last_ts_ms for active sessions
    if status == "active":
        flush_playing(last_ts_ms)
        flush_buffer(last_ts_ms)

    is_vsf = has_play_requested and not has_first_frame and fatal_error_count > 0
    is_ebvs = (
        has_play_requested
        and not has_first_frame
        and fatal_error_count == 0
        and status in ("user_exit", "timeout")
    )

    avg_bitrate_kbps = (
        round(bitrate_weighted_sum / bitrate_duration_ms, 2)
        if bitrate_duration_ms > 0
        else None
    )

    qoe_score = compute_qoe_score(
        startup_time_ms=startup_time_ms,
        playing_time_ms=playing_time_ms,
        stall_time_ms=stall_time_ms,
        avg_bitrate_kbps=avg_bitrate_kbps,
        fatal_error_count=fatal_error_count,
        non_fatal_error_count=non_fatal_error_count,
        is_ebvs=is_ebvs,
        is_vsf=is_vsf,
        settings=settings,
    )

    return SessionMetricsResult(
        started_at=started_at,
        ended_at=ended_at,
        last_event_at=last_event_at,
        last_heartbeat_at=last_heartbeat_at,
        status=status,
        autoplay=autoplay,
        has_play_requested=has_play_requested,
        has_first_frame=has_first_frame,
        startup_time_ms=startup_time_ms,
        is_ebvs=is_ebvs,
        is_vsf=is_vsf,
        playing_time_ms=playing_time_ms,
        stall_time_ms=stall_time_ms,
        stall_count=stall_count,
        initial_buffer_ms=initial_buffer_ms,
        seek_buffer_ms=seek_buffer_ms,
        bitrate_weighted_sum=bitrate_weighted_sum,
        bitrate_duration_ms=bitrate_duration_ms,
        avg_bitrate_kbps=avg_bitrate_kbps,
        abr_switches=abr_switches,
        resolution_time_ms=resolution_time_ms,
        fatal_error_count=fatal_error_count,
        non_fatal_error_count=non_fatal_error_count,
        error_codes=error_codes,
        qoe_score=qoe_score,
        last_seq=int(ordered[-1]["seq"]),
    )
