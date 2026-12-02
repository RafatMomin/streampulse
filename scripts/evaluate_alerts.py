"""Score the alert engine against simulator ground truth (precision + time-to-detect).

    docker compose run --rm --no-deps api python -m scripts.evaluate_alerts

Reads docs/ground_truth_*.json written by the simulator (fault windows in wall-clock time) and the
`alerts` table for the same period. An alert is a **true positive** when
  * it started inside a fault window, or within the rule's evaluation window after it ends
    (sessions from the fault stay in a rolling window for that long), and
  * its scope localizes the fault: every scoped dimension is one the fault actually constrains,
    with the same value (cdn=cdn-b for a cdn-b fault). A global fault (e.g. a DRM outage) is
    matched by any alert. An alert on player_version=2.4.0 during a *CDN* fault is a false
    positive: real elevated errors, but pointing engineers at the wrong dimension.
  When several faults qualify, the most recently started one wins.
Everything else is a false positive.
Time-to-detect (TTD) = first matching alert start - fault start.
Writes docs/benchmarks/alert_evaluation.json.
"""

from __future__ import annotations

import asyncio
import json
import statistics
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text

from app.db.session import dispose_engine, get_session_factory

DOCS = Path(__file__).resolve().parents[1] / "docs"


def load_faults() -> list[dict[str, Any]]:
    faults = []
    for path in sorted(DOCS.glob("ground_truth_*.json")):
        gt = json.loads(path.read_text(encoding="utf-8"))
        t0 = datetime.fromisoformat(gt["started_at"])
        for f in gt["injected_faults"]:
            faults.append(
                {
                    "scenario": gt["scenario"],
                    "id": f["id"],
                    "match": f["match"],
                    "start": t0 + timedelta(seconds=f["start_sec"]),
                    "end": t0 + timedelta(seconds=f["end_sec"]),
                    "run_start": t0,
                    "run_end": datetime.fromisoformat(gt["ended_at"]),
                }
            )
    return faults


def scope_localizes(scope: dict[str, str], match: dict[str, str]) -> bool:
    if not match:  # global fault: any alert is a correct detection
        return True
    if not scope:  # unscoped alert for a scoped fault: detects it, but cannot localize
        return True
    return all(k in match and match[k] == v for k, v in scope.items())


async def main() -> None:
    faults = load_faults()
    if not faults:
        raise SystemExit("no ground truth found; run scripts.generate_report first")
    runs_start = min(f["run_start"] for f in faults) - timedelta(minutes=1)

    factory = get_session_factory()
    async with factory() as s:
        rows = (
            await s.execute(
                text(
                    """
                    SELECT a.started_at, a.scope, a.value, a.threshold, a.state,
                           r.name, r.metric, r.window_minutes
                    FROM alerts a JOIN alert_rules r ON r.id = a.rule_id
                    WHERE a.started_at >= :since AND a.state IN ('firing', 'resolved')
                    ORDER BY a.started_at
                    """
                ),
                {"since": runs_start},
            )
        ).mappings().all()

    alerts = [dict(r) for r in rows]
    tp, fp = [], []
    ttd: dict[str, float] = {}
    for a in alerts:
        grace = timedelta(minutes=int(a["window_minutes"]))
        candidates = [
            f
            for f in faults
            if f["start"] <= a["started_at"] <= f["end"] + grace
            and scope_localizes(a["scope"] or {}, f["match"])
        ]
        hit = max(candidates, key=lambda f: f["start"]) if candidates else None
        if hit:
            tp.append(a)
            key = f"{hit['scenario']}:{hit['id']}"
            secs = (a["started_at"] - hit["start"]).total_seconds()
            ttd[key] = min(ttd.get(key, secs), secs)
        else:
            fp.append(a)

    result = {
        "alerts_fired": len(alerts),
        "true_positives": len(tp),
        "false_positives": len(fp),
        "precision": round(len(tp) / len(alerts), 3) if alerts else None,
        "faults_injected": len(faults),
        "faults_detected": len(ttd),
        "recall": round(len(ttd) / len(faults), 3),
        "ttd_seconds_by_fault": {k: round(v, 1) for k, v in ttd.items()},
        "ttd_median_seconds": round(statistics.median(ttd.values()), 1) if ttd else None,
        "alerts": [
            {
                "rule": a["name"],
                "scope": a["scope"],
                "started_at": a["started_at"].isoformat(),
                "value": round(a["value"], 4),
                "threshold": a["threshold"],
                "true_positive": a in tp,
            }
            for a in alerts
        ],
    }
    out = DOCS / "benchmarks" / "alert_evaluation.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "alerts"}, indent=2))
    for a in result["alerts"]:
        tag = "TP" if a["true_positive"] else "FP"
        print(f"{tag} {a['started_at']} {a['rule']} {a['scope']}")
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
