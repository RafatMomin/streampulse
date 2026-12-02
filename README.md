<div align="center">

# 📈 StreamPulse

### Real-time video Quality-of-Experience analytics: the dashboard a streaming team opens when viewers start complaining.

[![CI](https://github.com/RafatMomin/streampulse/actions/workflows/ci.yml/badge.svg)](https://github.com/RafatMomin/streampulse/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![TimescaleDB](https://img.shields.io/badge/TimescaleDB-PG16-FDB515?logo=timescale&logoColor=black)
![React 18](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![Grafana](https://img.shields.io/badge/Grafana-NOC_wall-F46800?logo=grafana&logoColor=white)
![License: MIT](https://img.shields.io/badge/License-MIT-green)

![Dashboard tour: live overview, explore, sessions, alerts, demo player](docs/images/dashboard-tour.gif)

**~3,000 events/s ingest at p95 290 ms** · **54× faster 24 h queries** with continuous aggregates ·
**CDN outage detected in 66 s** · **5 fault scenarios** you can replay with one command

</div>

---

## 🎬 The idea in one minute

Every time someone presses play on Netflix, YouTube or Twitch, the player quietly reports how it
went: *how long until the first frame? did it freeze? which quality did it pick? did it crash?*
Streaming companies collect millions of these events per minute to answer one question:
**"is anyone having a bad time right now, and why?"**

StreamPulse is that system, end to end:

| | |
|---|---|
| 📡 **Collect** | A tiny TypeScript **player SDK** (and a viewer **simulator**) sends playback events over batched HTTP or WebSocket |
| 🗄️ **Store** | Events land in **TimescaleDB** with idempotent, out-of-order-safe writes (retries and late events never double-count) |
| 🧮 **Measure** | A worker turns raw events into industry QoE metrics: **startup time, rebuffering ratio, time-weighted bitrate, exits-before-start (EBVS), error taxonomy**, and a 0–100 QoE score |
| 🚨 **Alert** | A rule engine with **hysteresis** and **per-dimension scoping** raises "CDN-B is rebuffering" instead of "something is wrong" |
| 🔍 **Explain** | A React dashboard + Grafana wall slice everything by CDN, device, region, network and player version, down to a single viewer's session timeline |

## 🍿 Watch it with real films

The **Demo Player** page plays real streams through hls.js with the StreamPulse SDK attached, so
your own viewing shows up in the dashboard. Pick a film, open DevTools → Network → *Slow 3G*, and
watch the stalls and quality drops appear in the live overview.

<table>
<tr>
<td width="60%"><img src="docs/images/demo-player.png" alt="Demo player playing Tears of Steel with live SDK telemetry"></td>
<td>

| Film | From |
|---|---|
| **Big Buck Bunny** | Blender Foundation, 2008 |
| **Tears of Steel** | Blender Foundation, 2012 |
| **Elephants Dream** | Blender Foundation, 2006 |
| **Apple BipBop** | Apple's HLS reference stream |

These are the open movies the streaming industry itself uses for testing: free to stream, Creative
Commons licensed, and served over public CDNs with CORS.

</td>
</tr>
</table>

## 🧪 Break it on purpose: fault scenarios

The simulator spins up hundreds of virtual viewers with realistic devices, networks and an ABR
model, then injects a fault partway through. Each run writes its **ground truth** (what broke,
where, when) so the alert engine can be scored honestly.

| Scenario | What we break | What the dashboard shows |
|---|---|---|
| `baseline` | nothing | healthy reference |
| `cdn_b_degradation` | CDN-B returns 503s and slows to 25% bandwidth | CDN-B rebuffering ~3× the others; alert scoped to `cdn=cdn-b` |
| `mobile_3g_congestion` | 3G users lose bandwidth | stalls concentrated on `connection_type=3g` |
| `drm_outage` | license server fails for everyone | fatal error spike across all versions |
| `new_player_version_regression` | player 2.4.0 starts crashing | fatal errors isolated to `player_version=2.4.0` |

```bash
make simulate SCENARIO=cdn_b_degradation VIEWERS=300
```

![Explore view: CDN-B's QoE score dips during the injected outage](docs/images/explore.png)

## 📊 Measured results

Everything below was measured on a laptop (i7-13700K, Docker Desktop, single API process) and is
reproducible with the commands shown. Raw outputs live in [`docs/benchmarks/`](docs/benchmarks).

### Ingest throughput: `POST /v1/events/batch` (100 events per batch, Locust)

| Concurrent SDK clients | Throughput | p95 latency | Failures |
|---:|---:|---:|---:|
| **10** | **3,066 events/s** | **290 ms** | 0 |
| 25 | 3,022 events/s | 850 ms | 0 |
| 50 | 2,925 events/s | 2,100 ms | 0 |

A single API process saturates at ~30 batches/s; beyond that, more clients only add queueing.
Next step would be more Uvicorn workers or a Kafka/Redpanda buffer (see [ADR 002](docs/adr/002-batch-http-and-ws-without-kafka.md)).

### Query latency: raw hypertable vs continuous aggregate

Same question ("per-CDN events, stalls and average bitrate over the last 24 h") over **2.59 M events**:

| Source | Median of 7 runs |
|---|---:|
| `playback_events` (raw) | 192.0 ms |
| `metrics_1m` (continuous aggregate) | **3.6 ms** → **54× faster** |

Results agree within 0.3% (the aggregate works in whole minutes, so it excludes the partial first
minute of the window).

### Alert engine vs ground truth

5 scenarios × 120 viewers × 2 minutes, scored by [`scripts/evaluate_alerts.py`](scripts/evaluate_alerts.py).
An alert only counts as correct if it points at the dimension that actually broke.

| Injected fault | Detected | Time to detect | Scope |
|---|---|---:|---|
| CDN-B outage | ✅ | **66.4 s** | `cdn=cdn-b` |
| DRM outage | ✅ | **42.7 s** | global (any version) |
| Player 2.4.0 regression | ⚠️ already alerting (raised during the CDN outage) | — | `player_version=2.4.0` |
| Mobile 3G congestion | ❌ no rule on `connection_type` yet | — | — |

**Precision: 2 of 3 alerts correctly localized (67%)**. The miss is instructive: the CDN-B outage
caused real fatal errors that also tripped the per-player-version rule. Correlating alerts across
dimensions (and adding a `connection_type` rule) is the top item on the roadmap.

<sub>Time to detect is dominated by design choices, not compute: rules need 2 consecutive breaches
(evaluated every 30 s) and at least 20 sessions, which suppresses flapping on small samples.</sub>

## 🐛 The bug that made the alerts silent

The first time we generated the analysis report, the "CDN-B outage" showed **0% rebuffering** and
**no alerts fired**. The faults weren't being injected at all: the report ran each scenario for
20 s, but the faults are scheduled at 60 s or later. The fix: the simulator now **compresses fault
windows proportionally** when a run is shorter than the scenario was designed for (with unit tests),
and the report waits for sessions to finalize before scoring. After the fix, CDN-B rebuffering came
out ~3× higher than the other CDNs and the alerts above fired. Lesson: *score your detector against
ground truth, or you'll ship a smoke alarm without a battery.*

## 🏗️ Architecture

```mermaid
flowchart LR
    SDK["Player SDK (TS) / Simulator"] -->|"POST /v1/events/batch · WS /v1/ingest"| API["FastAPI ingestion"]
    API -->|"idempotent insert"| DB[("TimescaleDB · PG16<br/>hypertable + continuous aggregates")]
    DB -->|"2 s poll"| WRK["Worker<br/>sessionizer + alert engine"]
    WRK --> DB
    DB -->|"REST /v1/*"| UI["React 18 dashboard"]
    API -->|"WS /v1/live (2 s)"| UI
    DB -->|"SQL"| GRAF["Grafana NOC wall"]
```

Design decisions are written up as ADRs: [TimescaleDB + idempotency](docs/adr/001-timescaledb-idempotency.md) ·
[batch HTTP + WebSocket without Kafka](docs/adr/002-batch-http-and-ws-without-kafka.md) ·
[numerators and denominators in aggregates](docs/adr/003-numerators-and-denominators-in-aggregates.md).
Metric formulas: [METRICS.md](docs/METRICS.md) · API: [API.md](docs/API.md) · Full report: [ANALYSIS_REPORT.md](docs/ANALYSIS_REPORT.md).

## 🖼️ Screens

| Live overview (during the CDN-B outage) | Alerts & rules |
|---|---|
| ![Live overview](docs/images/live-overview.png) | ![Alerts](docs/images/alerts.png) |
| **Sessions: one viewer's timeline** | **Errors: taxonomy + remediation** |
| ![Sessions](docs/images/sessions.png) | ![Errors](docs/images/errors.png) |

<details>
<summary>Charts from the analysis report</summary>

![Startup time CDF](docs/images/vst_cdf.png)
![Rebuffer ratio by CDN](docs/images/rebuffer_by_cdn.png)
![QoE score distribution](docs/images/qoe_distribution.png)

</details>

## 🚀 Quick start

```bash
cp .env.example .env
make up                                   # TimescaleDB, API, worker, dashboard, Grafana
make simulate SCENARIO=baseline           # 300 virtual viewers
```

| | |
|---|---|
| Dashboard | http://localhost:5173 |
| Demo player | http://localhost:5173/demo |
| API docs | http://localhost:8000/docs |
| Grafana | http://localhost:3001 (`admin` / `admin`) |

Reproduce the numbers above:

```bash
make report                                                              # 5 scenarios + charts
docker compose run --rm --no-deps api python -m scripts.evaluate_alerts  # precision / TTD
docker compose run --rm --no-deps api python -m scripts.benchmark_queries --events 2000000
docker compose run --rm --no-deps api locust -f loadtest/locustfile.py IngestUser \
    --headless -u 10 -r 10 -t 45s --host http://api:8000
```

## 🧰 Tech stack

| Layer | Tools |
|---|---|
| Ingest & API | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async), WebSocket, API-key auth, rate limiting |
| Storage | PostgreSQL 16 + TimescaleDB (hypertables, continuous aggregates `metrics_1m` / `metrics_1h`), Alembic |
| Processing | Async worker: sessionization, QoE scoring, alert evaluation with hysteresis |
| Frontend | React 18, TypeScript, Vite, TanStack Query, Tailwind, hls.js |
| SDK | `@streampulse/player-sdk` (TypeScript): batching, retries, video element instrumentation |
| Ops | Docker Compose, Grafana dashboards, Locust load tests, GitHub Actions CI |
| Testing | pytest (unit + TimescaleDB integration via testcontainers), ruff, mypy, ESLint, Prettier |

## 🗺️ Roadmap

- Cross-dimension alert correlation (attribute a player-version spike to the CDN that caused it)
- `connection_type` and region rules; seasonal baselines instead of fixed thresholds
- Kafka/Redpanda ingest buffer and multiple API workers for >20k events/s
- CMCD (Common Media Client Data) ingestion from CDN logs; ClickHouse OLAP tier

## 👥 Authors

A collaboration project by

| | |
|---|---|
| **Rafat Momin** · Computer Engineering, Iowa State University | [@RafatMomin](https://github.com/RafatMomin) |
| **Md. Konok-uz-zaman** | [@konokuzzaman](https://github.com/konokuzzaman) |

<sub>Demo films: *Big Buck Bunny* (2008), *Elephants Dream* (2006) and *Tears of Steel* (2012) ©
Blender Foundation, licensed CC BY 3.0 / 2.5. Streams are loaded from public test CDNs and are not
stored in this repository. MIT licensed, see [LICENSE](LICENSE).</sub>
