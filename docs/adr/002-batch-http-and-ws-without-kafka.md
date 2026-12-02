# ADR 002: Batch HTTP + WebSocket Ingest Without Kafka/Redis

## Status
Accepted

## Context
StreamPulse targets >= 2,000 events/s on a single-node Docker Compose deployment while keeping operational complexity low.

## Decision
Use FastAPI `POST /v1/events/batch` (max 500 events, `202 Accepted`) and `WS /v1/ingest` writing directly to TimescaleDB via `asyncpg` bulk `INSERT`, paired with PostgreSQL `LISTEN/NOTIFY` + an in-process `asyncio` hub (`WS /v1/live`) for real-time fan-out.

## Consequences
- Eliminates ZooKeeper/Kafka/Redis operational overhead on a single node.
- **Scale-out path:** At > 20,000 events/s or multi-region ingest, `POST /v1/events/batch` would become a stateless producer publishing to Kafka/Redpanda partitioned by `session_id`, with the worker consuming partitions in parallel.
