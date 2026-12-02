"""Benchmark: 24h QoE rollup on raw events vs the metrics_1m continuous aggregate.

    docker compose run --rm --no-deps api python -m scripts.benchmark_queries --events 2000000

1. Inserts N synthetic heartbeat/stall/start events spread evenly over the last 24 h
   (video_id = 'bench-synthetic', so they are easy to remove).
2. Refreshes metrics_1m for that window.
3. Runs the same "per-CDN event count, stalls, avg bitrate over 24 h" query against
   playback_events (raw) and metrics_1m (aggregate), `--runs` times each, and reports the median.
4. Deletes the synthetic rows (unless --keep) and writes docs/benchmarks/query_latency.json.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text

from app.db.session import dispose_engine, get_engine, get_session_factory

OUT = Path(__file__).resolve().parents[1] / "docs" / "benchmarks" / "query_latency.json"
REFRESH_SQL = (
    "CALL refresh_continuous_aggregate('metrics_1m', now() - interval '25 hours', now())"
)

SEED_SQL = """
INSERT INTO playback_events (
    event_id, received_at, schema_version, event_type, session_id, viewer_id, video_id,
    client_ts, seq, playhead_ms, device_type, os, os_version, browser, browser_version,
    player_name, player_version, cdn, region, country, isp, connection_type, payload)
SELECT
    gen_random_uuid(),
    now() - interval '24 hours' + (g * (interval '24 hours' / :n)),
    1,
    CASE WHEN g % 50 = 0 THEN 'buffer_start'
         WHEN g % 200 = 0 THEN 'session_start'
         ELSE 'heartbeat' END,
    md5((g / 100)::text)::uuid,
    'bench-' || (g % 5000),
    'bench-synthetic',
    (extract(epoch FROM now()) * 1000)::bigint,
    g % 100,
    (g % 100) * 10000,
    (ARRAY['desktop','mobile','tablet','smart_tv'])[1 + g % 4],
    'Windows', '11', 'Chrome', '130.0', 'hls.js', '1.7.4',
    (ARRAY['cdn-a','cdn-b','cdn-c'])[1 + g % 3],
    (ARRAY['us-east','us-west','eu-west','ap-south'])[1 + g % 4],
    'US', 'BenchISP', 'wifi',
    CASE WHEN g % 50 = 0 THEN '{"reason":"stall"}'::jsonb
         ELSE jsonb_build_object('bitrate_kbps', 800 + (g % 5) * 1000) END
FROM generate_series(1, :n) AS g
"""

RAW_SQL = """
SELECT cdn,
       COUNT(*) AS events,
       COUNT(*) FILTER (
           WHERE event_type = 'buffer_start' AND payload->>'reason' = 'stall'
       ) AS stalls,
       AVG((payload->>'bitrate_kbps')::double precision)
           FILTER (WHERE event_type = 'heartbeat') AS avg_bitrate
FROM playback_events
WHERE received_at >= now() - interval '24 hours'
GROUP BY cdn ORDER BY cdn
"""

CAGG_SQL = """
SELECT cdn,
       SUM(event_count) AS events,
       SUM(stall_events) AS stalls,
       SUM(heartbeat_bitrate_sum) / NULLIF(SUM(heartbeat_count), 0) AS avg_bitrate
FROM metrics_1m
WHERE bucket >= now() - interval '24 hours'
GROUP BY cdn ORDER BY cdn
"""


async def timed(session, sql: str, runs: int) -> tuple[float, list]:  # type: ignore[no-untyped-def]
    samples = []
    rows: list = []
    for _ in range(runs):
        t0 = time.perf_counter()
        rows = (await session.execute(text(sql))).all()
        samples.append((time.perf_counter() - t0) * 1000)
    return statistics.median(samples), rows


async def main(n: int, runs: int, keep: bool) -> None:
    factory = get_session_factory()
    async with factory() as s:
        t0 = time.perf_counter()
        await s.execute(text(SEED_SQL), {"n": n})
        await s.commit()
        seed_s = time.perf_counter() - t0
        print(f"seeded {n:,} events over 24h in {seed_s:.1f}s")

    # refresh_continuous_aggregate cannot run inside a transaction block.
    engine = get_engine()
    async with engine.connect() as conn:
        conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
        await conn.execute(text(REFRESH_SQL))
    print("refreshed metrics_1m")

    async with factory() as s:
        await s.execute(text("ANALYZE playback_events"))
        await timed(s, RAW_SQL, 1)  # warm caches for a fair comparison
        await timed(s, CAGG_SQL, 1)
        raw_ms, raw_rows = await timed(s, RAW_SQL, runs)
        cagg_ms, cagg_rows = await timed(s, CAGG_SQL, runs)
        total = (await s.execute(text(
            "SELECT COUNT(*) FROM playback_events WHERE received_at >= now() - interval '24 hours'"
        ))).scalar_one()

    result = {
        "measured_at": datetime.now(UTC).isoformat(),
        "events_in_window": int(total),
        "synthetic_events": n,
        "runs_each": runs,
        "raw_median_ms": round(raw_ms, 1),
        "cagg_median_ms": round(cagg_ms, 1),
        "speedup_x": round(raw_ms / cagg_ms, 1) if cagg_ms else None,
        "raw_rows": [list(map(str, r)) for r in raw_rows],
        "cagg_rows": [list(map(str, r)) for r in cagg_rows],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if not k.endswith("_rows")}, indent=2))

    if not keep:
        async with factory() as s:
            await s.execute(text("DELETE FROM playback_events WHERE video_id = 'bench-synthetic'"))
            await s.commit()
        async with engine.connect() as conn:
            conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
            await conn.execute(text(REFRESH_SQL))
        print("removed synthetic rows")
    await dispose_engine()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--events", type=int, default=2_000_000)
    ap.add_argument("--runs", type=int, default=7)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()
    asyncio.run(main(a.events, a.runs, a.keep))
