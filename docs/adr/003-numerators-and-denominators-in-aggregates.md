# ADR 003: Storing Numerators and Denominators in Continuous Aggregates

## Status
Accepted

## Context
Averaging pre-computed ratios (such as `AVG(rebuffer_ratio)` or `AVG(avg_bitrate_kbps)`) across time buckets or dimensions produces mathematically incorrect results (Simpson's paradox / unweighted mean bias).

## Decision
Store additive numerators and denominators (`stall_time_ms`, `playing_time_ms`, `bitrate_weighted_sum`, `bitrate_duration_ms`, `event_count`, `heartbeat_bitrate_sum`, `heartbeat_count`, `fatal_error_count`) in `sessions`, `metrics_1m`, and `metrics_1h`, and compute ratios only at query time (`SUM(num) / NULLIF(SUM(den), 0)`).

## Consequences
- Rollups are 100% composable across arbitrary time windows and dimension filters.
- Percentiles (VST p50/p90/p95/p99) are computed via `percentile_cont` over `sessions` in the query layer.
