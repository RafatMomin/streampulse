# StreamPulse API Reference

Interactive OpenAPI documentation is available at `http://localhost:8000/docs`.

## Ingestion (API Key via `X-API-Key`)
- `POST /v1/events/batch` — Ingest up to 500 `schema_version = 1` events (`202 Accepted`, returns `{accepted, duplicates, rejected, errors}`).
- `WS /v1/ingest?api_key=...` — Streaming WebSocket event ingestion.

## Metrics & Analytics
Common filters: `from`, `to`, `device_type`, `os`, `browser`, `cdn`, `region`, `country`, `connection_type`, `video_id`, `player_version`.
- `GET /v1/metrics/overview` — KPI tiles with previous-period delta, VST & QoE histograms, resolution distribution.
- `GET /v1/metrics/timeseries?metric=&interval=1m|5m|15m|1h&group_by=` — Time-bucketed series.
- `GET /v1/metrics/breakdown?dimension=&metric=` — Ranked dimension table with impact score.
- `GET /v1/metrics/heatmap?row_dim=device_type&col_dim=cdn` — 2D QoE matrix.

## Sessions & Errors
- `GET /v1/sessions?search=&sort=&cursor=&limit=` — Cursor-paginated session list.
- `GET /v1/sessions/{session_id}` — Session QoE summary.
- `GET /v1/sessions/{session_id}/timeline` — Ordered events for support Gantt debugging.
- `GET /v1/viewers/{viewer_id}/sessions` — Viewer session history.
- `GET /v1/errors?group_by=category|code` — Error breakdown enriched with `error_catalog`.
- `GET /v1/errors/catalog` — Full error taxonomy catalog.

## Alerts & Live
- `GET /v1/alerts?state=` — Active & historical alerts.
- `POST /v1/alerts/{id}/ack` / `POST /v1/alerts/{id}/resolve` — Admin-protected (`X-Admin-Token`).
- `GET /v1/alerts/rules`, `POST /v1/alerts/rules`, `PUT /v1/alerts/rules/{id}`, `DELETE /v1/alerts/rules/{id}`
- `POST /v1/alerts/rules/preview` — 24h historical breach preview.
- `WS /v1/live` — 2-second live KPI snapshots.
- `GET /healthz`, `GET /readyz` — Liveness and readiness probes.
