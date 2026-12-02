# StreamPulse Architecture

## System Diagram

```mermaid
flowchart LR
    SDK["Player SDK (TS) / Simulator (Python)"] -->|"POST /v1/events/batch or WS /v1/ingest"| API["Ingestion API (FastAPI)"]
    API -->|"Validate, Enrich, Idempotent Insert"| TSDB[("PostgreSQL 16 + TimescaleDB")]
    TSDB -->|"Poll dirty sessions (2s)"| WRK["Worker Service"]
    WRK -->|"Upsert sessions & close 60s timeouts"| TSDB
    WRK -->|"Evaluate Alert Rules (30s)"| TSDB
    TSDB -->|"Query API (REST /v1/*)"| UI["React 18 Dashboard"]
    API -->|"WS /v1/live (2s KPI snapshots)"| UI
    TSDB -->|"Direct SQL"| GRAF["Grafana (NOC Wall & Ingest Health)"]
```

## Components
- **Ingestion API (`app/api/v1/ingest.py`)**: Validates `schema_version = 1` events per-item, enriches OS/browser via User-Agent and country via region stub, enforces 2 MiB payload limit and token-bucket rate limiting, and performs idempotent bulk inserts into `playback_events`.
- **TimescaleDB (`alembic/versions/`)**: `playback_events` hypertable partitioned by `received_at` (7-day compression, 30-day retention), `metrics_1m` and `metrics_1h` continuous aggregates, `sessions` table, `error_catalog`, `alert_rules`, and `alerts`.
- **Worker (`app/worker/main.py`)**: Reconstructs per-session QoE metrics ordered by `seq`, closes idle sessions (>60s) as `timeout`, and runs the hysteresis alert evaluator every 30s.
- **Query API & Live Hub (`app/api/v1/query.py`, `app/services/live/hub.py`)**: Serves filtered KPIs, timeseries, breakdowns, heatmaps, session timelines, and 2-second WebSocket snapshots.

## Architecture Decision Records
- [ADR 001: Idempotent Event Ingestion on TimescaleDB Hypertables](adr/001-timescaledb-idempotency.md)
- [ADR 002: Batch HTTP + WebSocket Ingest Without Kafka/Redis](adr/002-batch-http-and-ws-without-kafka.md)
- [ADR 003: Storing Numerators and Denominators in Continuous Aggregates](adr/003-numerators-and-denominators-in-aggregates.md)
