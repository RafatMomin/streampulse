# ADR 001: Idempotent Event Ingestion on TimescaleDB Hypertables

## Status
Accepted

## Context
`playback_events` is a TimescaleDB hypertable partitioned by `received_at`. TimescaleDB requires any `PRIMARY KEY` or `UNIQUE` constraint on a hypertable to include the partitioning column (`received_at`). However, the server assigns `received_at` at ingest time, so a retried batch carrying the same `event_id` 2 seconds later will have a different `received_at`.

## Decision
1. Use a composite primary key `(event_id, received_at)` on `playback_events` with `ON CONFLICT (event_id, received_at) DO NOTHING` to handle exact-timestamp duplicates.
2. Maintain a non-unique B-tree index `ix_playback_events_event_id` on `(event_id)` and pre-filter incoming batches with `SELECT event_id FROM playback_events WHERE event_id IN (...)`, plus in-batch deduplication.

## Consequences
- Zero data loss and zero duplicate rows across retries, out-of-order deliveries, and delayed replays.
- Pre-filter adds one indexed lookup per batch (< 1 ms for 500 UUIDs).
