# StreamPulse

![CI](https://img.shields.io/badge/CI-GitHub%20Actions-blue)
![Python](https://img.shields.io/badge/Python-3.12-3776AB)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688)
![TimescaleDB](https://img.shields.io/badge/TimescaleDB-PG16-FDB515)
![React](https://img.shields.io/badge/React-18-61DAFB)
![License](https://img.shields.io/badge/License-MIT-green)

**StreamPulse** is a production-grade, real-time video streaming analytics and QoE (Quality of Experience) platform inspired by Mux Data and Conviva.

## Architecture

```mermaid
flowchart LR
    SDK["Player SDK (TS) / Simulator"] -->|"POST /v1/events/batch · WS /v1/ingest"| API["FastAPI Ingestion"]
    API -->|"Idempotent Insert"| DB[("TimescaleDB PG16")]
    DB -->|"2s Poll"| WRK["Worker (Session + Alerts)"]
    DB -->|"REST /v1/*"| UI["React 18 Dashboard"]
    API -->|"WS /v1/live (2s)"| UI
    DB -->|"SQL"| GRAF["Grafana NOC Wall"]
```

## Quickstart (3 Commands)

```bash
cp .env.example .env
make up
make simulate SCENARIO=baseline
```

- **React Dashboard:** http://localhost:5173
- **Real HLS.js Demo Player:** http://localhost:5173/demo
- **FastAPI OpenAPI Docs:** http://localhost:8000/docs
- **Grafana NOC Wall:** http://localhost:3001 (default `admin` / `admin`)

## Documentation
- [System Architecture](docs/ARCHITECTURE.md)
- [QoE Metric Definitions](docs/METRICS.md)
- [API Reference](docs/API.md)
- [Architecture Decision Records](docs/adr/)
