"""Async multi-viewer video playback simulator with fault injection."""

import argparse
import asyncio
import contextlib
import json
import logging
import os
import random
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import yaml

from simulator.abr import ABR_LADDER, select_rendition
from simulator.personas import ConnectionProfile, DeviceProfile, sample_persona

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("simulator")

SCENARIOS_DIR = Path(__file__).parent / "scenarios"


@dataclass
class FaultSpec:
    """Fault injection rule from scenario YAML."""

    id: str
    start_sec: float
    end_sec: float
    match: dict[str, str]
    bandwidth_multiplier: float = 1.0
    extra_startup_ms: int = 0
    stall_probability_boost: float = 0.0
    error_rate_per_min: float = 0.0
    error_code: str = "NET_TIMEOUT"
    error_http_status: int | None = None
    fatal_probability: float = 0.2

    def applies_to(self, context: dict[str, Any], elapsed_sec: float) -> bool:
        if not (self.start_sec <= elapsed_sec <= self.end_sec):
            return False
        return all(context.get(k) == v for k, v in self.match.items())


def scale_fault_windows(faults: list[FaultSpec], run_seconds: float, design_seconds: float) -> None:
    """Compress fault windows when a run is shorter than the scenario was designed for.

    Without this, a 120 s run of a 300 s scenario whose fault starts at 60 s would still work,
    but a 20 s run would never reach the fault window and the scenario would be fault-free.
    """
    if design_seconds <= 0 or run_seconds >= design_seconds:
        return
    scale = run_seconds / design_seconds
    for f in faults:
        f.start_sec *= scale
        f.end_sec *= scale


class EventBatcher:
    """Thread-safe async event batcher with size/time flush and retry backoff."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        api_url: str,
        api_key: str,
        batch_size: int = 100,
        flush_interval: float = 1.0,
    ) -> None:
        self._client = client
        self._url = f"{api_url.rstrip('/')}/v1/events/batch"
        self._headers = {"X-API-Key": api_key}
        self._batch_size = batch_size
        self._flush_interval = flush_interval
        self._queue: list[dict[str, Any]] = []
        self._lock = asyncio.Lock()
        self._closed = False
        self.sent_events = 0
        self.failed_batches = 0

    async def enqueue(self, event: dict[str, Any]) -> None:
        to_send: list[dict[str, Any]] | None = None
        async with self._lock:
            self._queue.append(event)
            if len(self._queue) >= self._batch_size:
                to_send = self._queue[:500]
                del self._queue[:500]
        if to_send:
            await self._send_with_retry(to_send)

    async def flush_loop(self) -> None:
        while not self._closed:
            await asyncio.sleep(self._flush_interval)
            await self.flush()

    async def flush(self) -> None:
        while True:
            async with self._lock:
                if not self._queue:
                    return
                batch = self._queue[:500]
                del self._queue[:500]
            await self._send_with_retry(batch)

    async def close(self) -> None:
        self._closed = True
        await self.flush()

    async def _send_with_retry(self, batch: list[dict[str, Any]]) -> None:
        for attempt in range(4):
            try:
                resp = await self._client.post(
                    self._url,
                    headers=self._headers,
                    json={"events": batch},
                    timeout=10.0,
                )
                if resp.status_code in (200, 202):
                    self.sent_events += len(batch)
                    return
                logger.warning("Ingest returned %s: %s", resp.status_code, resp.text[:200])
            except Exception as exc:
                logger.warning("Ingest attempt %d failed: %s", attempt + 1, exc)
            await asyncio.sleep(0.25 * (2**attempt))
        self.failed_batches += 1


def make_event(
    *,
    event_type: str,
    session_id: str,
    viewer_id: str,
    video_id: str,
    seq: int,
    playhead_ms: int,
    context: dict[str, Any],
    payload: dict[str, Any],
    client_ts_ms: int | None = None,
) -> dict[str, Any]:
    """Build a schema_version=1 event dict."""
    return {
        "event_id": str(uuid.uuid4()),
        "schema_version": 1,
        "event_type": event_type,
        "session_id": session_id,
        "viewer_id": viewer_id,
        "video_id": video_id,
        "client_ts": client_ts_ms if client_ts_ms is not None else int(time.time() * 1000),
        "seq": seq,
        "playhead_ms": max(0, playhead_ms),
        "context": context,
        "payload": payload,
    }


async def run_viewer(
    viewer_idx: int,
    sim_start: float,
    end_time: float,
    delay_sec: float,
    scenario: dict[str, Any],
    faults: list[FaultSpec],
    batcher: EventBatcher,
    seed: int,
) -> None:
    """Execute one virtual viewer playback state machine."""
    rng = random.Random(seed + viewer_idx)
    if delay_sec > 0:
        await asyncio.sleep(delay_sec)

    persona = sample_persona(rng)
    device: DeviceProfile = persona["device"]  # type: ignore[assignment]
    conn: ConnectionProfile = persona["connection"]  # type: ignore[assignment]

    context: dict[str, Any] = {
        "device_type": device.device_type,
        "os": device.os,
        "os_version": device.os_version,
        "browser": device.browser,
        "browser_version": device.browser_version,
        "player_name": device.player_name,
        "player_version": str(persona["player_version"]),
        "cdn": str(persona["cdn"]),
        "region": str(persona["region"]),
        "country": str(persona["country"]),
        "isp": str(persona["isp"]),
        "connection_type": conn.connection_type,
    }

    session_id = str(uuid.uuid4())
    viewer_id = f"viewer-{viewer_idx:05d}"
    video_id = str(persona["video_id"])
    seq = 0
    playhead_ms = 0

    async def emit(ev_type: str, payload: dict[str, Any]) -> None:
        nonlocal seq
        await batcher.enqueue(
            make_event(
                event_type=ev_type,
                session_id=session_id,
                viewer_id=viewer_id,
                video_id=video_id,
                seq=seq,
                playhead_ms=playhead_ms,
                context=context,
                payload=payload,
            )
        )
        seq += 1

    await emit("session_start", {"autoplay": rng.random() < 0.7})
    await emit("play_requested", {})
    await emit("buffer_start", {"reason": "initial"})

    elapsed = time.monotonic() - sim_start
    active_faults = [f for f in faults if f.applies_to(context, elapsed)]
    extra_startup = sum(f.extra_startup_ms for f in active_faults)
    startup_ms = max(250, int(rng.gauss(650 + conn.latency_ms * 4 + extra_startup, 200)))

    # EBVS check
    if rng.random() < float(scenario.get("ebvs_probability", 0.012)):
        await asyncio.sleep(min(startup_ms / 1000.0, 1.5))
        await emit("session_end", {"reason": "user_exit"})
        return

    await asyncio.sleep(min(startup_ms / 1000.0, max(0.2, end_time - time.monotonic())))

    # VSF check during startup
    for fault in active_faults:
        if fault.error_rate_per_min > 0 and rng.random() < fault.error_rate_per_min * 0.5:
            await emit(
                "error",
                {
                    "code": fault.error_code,
                    "message": f"Startup failure: {fault.error_code}",
                    "fatal": True,
                    "http_status": fault.error_http_status,
                },
            )
            await emit("session_end", {"reason": "error"})
            return

    await emit("buffer_end", {})
    await emit("first_frame", {})

    # Initial rendition
    bw_est = max(200.0, rng.gauss(conn.bw_mean_kbps, conn.bw_std_kbps))
    rendition_idx = select_rendition(bw_est, 1, 10000)
    rendition = ABR_LADDER[rendition_idx]
    await emit(
        "bitrate_change",
        {
            "from_kbps": 0,
            "to_kbps": rendition.bitrate_kbps,
            "width": rendition.width,
            "height": rendition.height,
            "fps": rendition.fps,
            "reason": "abr_up",
        },
    )

    buffer_len_ms = 12000
    tick_sec = 5.0
    heartbeat_acc = 0.0

    while time.monotonic() < end_time:
        step = min(tick_sec, end_time - time.monotonic())
        if step <= 0:
            break
        await asyncio.sleep(step)
        elapsed = time.monotonic() - sim_start
        active_faults = [f for f in faults if f.applies_to(context, elapsed)]

        bw_mult = 1.0
        stall_boost = 0.0
        for f in active_faults:
            bw_mult = min(bw_mult, f.bandwidth_multiplier)
            stall_boost += f.stall_probability_boost

        bw_est = max(150.0, rng.gauss(conn.bw_mean_kbps * bw_mult, conn.bw_std_kbps * 0.5))

        # Check injected or baseline errors
        for f in active_faults:
            prob = f.error_rate_per_min * (step / 60.0)
            if rng.random() < prob:
                is_fatal = rng.random() < f.fatal_probability
                await emit(
                    "error",
                    {
                        "code": f.error_code,
                        "message": f"Injected fault {f.id}: {f.error_code}",
                        "fatal": is_fatal,
                        "http_status": f.error_http_status,
                    },
                )
                if is_fatal:
                    await emit("session_end", {"reason": "error"})
                    return

        # Stall check
        base_stall = 0.004 + conn.packet_loss_prob * 0.5
        if rng.random() < (base_stall + stall_boost) * (step / 10.0):
            stall_ms = int(rng.uniform(1200, 4500))
            buffer_len_ms = 0
            await emit("buffer_start", {"reason": "stall"})
            await asyncio.sleep(min(stall_ms / 1000.0, max(0.1, end_time - time.monotonic())))
            await emit("buffer_end", {})
            buffer_len_ms = 6000
        else:
            playhead_ms += int(step * 1000)
            delta_buf = int((bw_est - rendition.bitrate_kbps) * 0.3)
            buffer_len_ms = min(30000, max(2000, buffer_len_ms + delta_buf))

        # ABR switch check
        next_idx = select_rendition(bw_est, rendition_idx, buffer_len_ms)
        if next_idx != rendition_idx:
            prev = rendition
            rendition_idx = next_idx
            rendition = ABR_LADDER[rendition_idx]
            await emit(
                "bitrate_change",
                {
                    "from_kbps": prev.bitrate_kbps,
                    "to_kbps": rendition.bitrate_kbps,
                    "width": rendition.width,
                    "height": rendition.height,
                    "fps": rendition.fps,
                    "reason": "abr_up" if next_idx > ABR_LADDER.index(prev) else "abr_down",
                },
            )

        # Heartbeat every 10s
        heartbeat_acc += step
        if heartbeat_acc >= 10.0:
            heartbeat_acc = 0.0
            await emit(
                "heartbeat",
                {
                    "bitrate_kbps": rendition.bitrate_kbps,
                    "width": rendition.width,
                    "height": rendition.height,
                    "dropped_frames": int(rng.randint(0, 3)) if bw_mult < 0.5 else 0,
                    "buffer_len_ms": buffer_len_ms,
                    "bandwidth_estimate_kbps": int(bw_est),
                },
            )

        # Occasional pause/seek
        if rng.random() < float(scenario.get("pause_probability_per_min", 0.04)) * (step / 60.0):
            await emit("pause", {})
            await asyncio.sleep(min(2.0, max(0.1, end_time - time.monotonic())))
            await emit("resume", {})

    await emit("session_end", {"reason": "completed"})


async def run_simulation(
    scenario_name: str,
    viewers: int | None,
    duration: int | None,
    ramp_up: int | None,
    api_url: str,
    api_key: str,
    ground_truth_out: str | None,
) -> dict[str, Any]:
    """Run a full scenario simulation and return summary + ground truth."""
    scenario_path = SCENARIOS_DIR / f"{scenario_name}.yaml"
    if not scenario_path.exists():
        raise FileNotFoundError(f"Scenario not found: {scenario_path}")

    scenario = yaml.safe_load(scenario_path.read_text(encoding="utf-8"))
    num_viewers = viewers or int(scenario.get("default_viewers", 300))
    dur_sec = duration or int(scenario.get("default_duration_seconds", 180))
    ramp_sec = ramp_up if ramp_up is not None else int(scenario.get("ramp_up_seconds", 15))
    faults = [FaultSpec(**f) for f in scenario.get("faults", [])]
    scale_fault_windows(faults, dur_sec, float(scenario.get("default_duration_seconds", dur_sec)))

    started_utc = datetime.now(UTC)
    sim_start = time.monotonic()
    end_time = sim_start + dur_sec

    logger.info(
        "Starting scenario=%s viewers=%d duration=%ds ramp_up=%ds",
        scenario_name,
        num_viewers,
        dur_sec,
        ramp_sec,
    )

    async with httpx.AsyncClient() as client:
        batcher = EventBatcher(client=client, api_url=api_url, api_key=api_key)
        flush_task = asyncio.create_task(batcher.flush_loop())

        viewer_tasks = [
            asyncio.create_task(
                run_viewer(
                    viewer_idx=i,
                    sim_start=sim_start,
                    end_time=end_time,
                    delay_sec=(i / max(1, num_viewers)) * ramp_sec,
                    scenario=scenario,
                    faults=faults,
                    batcher=batcher,
                    seed=42,
                )
            )
            for i in range(num_viewers)
        ]
        await asyncio.gather(*viewer_tasks)
        await batcher.close()
        flush_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await flush_task

    ended_utc = datetime.now(UTC)
    ground_truth = {
        "scenario": scenario_name,
        "viewers": num_viewers,
        "duration_seconds": dur_sec,
        "started_at": started_utc.isoformat(),
        "ended_at": ended_utc.isoformat(),
        "sent_events": batcher.sent_events,
        "failed_batches": batcher.failed_batches,
        "injected_faults": [
            {
                "id": f.id,
                "match": f.match,
                "start_sec": f.start_sec,
                "end_sec": f.end_sec,
                "error_code": f.error_code,
            }
            for f in faults
        ],
    }

    if ground_truth_out:
        out_path = Path(ground_truth_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(ground_truth, indent=2), encoding="utf-8")

    logger.info(
        "Simulation complete: scenario=%s sent_events=%d failed_batches=%d",
        scenario_name,
        batcher.sent_events,
        batcher.failed_batches,
    )
    return ground_truth


def main() -> None:
    parser = argparse.ArgumentParser(description="StreamPulse multi-viewer simulator")
    parser.add_argument("--scenario", default="baseline", help="Scenario YAML name")
    parser.add_argument("--viewers", type=int, default=None, help="Concurrent virtual viewers")
    parser.add_argument("--duration", type=int, default=None, help="Duration in seconds")
    parser.add_argument("--ramp-up", type=int, default=None, help="Ramp-up window in seconds")
    parser.add_argument(
        "--api-url",
        default=os.getenv("SIMULATOR_API_URL", "http://localhost:8000"),
        help="Ingestion API base URL",
    )
    parser.add_argument(
        "--api-key",
        default=os.getenv("INGEST_API_KEY", "sp_ingest_dev_key_change_me"),
        help="Ingest API key",
    )
    parser.add_argument("--ground-truth-out", default=None, help="Path for ground-truth JSON")
    args = parser.parse_args()

    asyncio.run(
        run_simulation(
            scenario_name=args.scenario,
            viewers=args.viewers,
            duration=args.duration,
            ramp_up=args.ramp_up,
            api_url=args.api_url,
            api_key=args.api_key,
            ground_truth_out=args.ground_truth_out,
        )
    )


if __name__ == "__main__":
    main()
