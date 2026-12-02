# StreamPulse Analysis Report

*Generated automatically by `scripts/generate_report.py` on 2026-12-02T15:33:26.471616+00:00*

## 1. Executive Summary
- **Total Analyzed Sessions:** 600 sessions across 5 executed scenarios.
- **Startup Latency:** Median (p50) VST = **731.0 ms**, tail (p95) VST = **1132.7 ms**.
- **Rebuffering & Bitrate:** Aggregate rebuffer ratio = **0.50%**, time-weighted avg bitrate = **6215.9 kbps**.
- **Reliability & QoE:** Fatal error rate = **6.00%**, mean composite QoE score = **86.4 / 100**.
- **Automated Alerting:** 3 alert evaluation record(s) captured with hysteresis & scope isolation.

## 2. Problem Statement & Personas
- **Streaming / Infrastructure Engineers:** Need to isolate CDN, player-version, and regional regressions in < 2 minutes using percentile latency and dimension breakdowns.
- **Customer Support Teams:** Need instant lookup by `viewer_id` with a seq-ordered event timeline and human-readable `error_catalog` remediation steps.

## 3. System Architecture
See [ARCHITECTURE.md](ARCHITECTURE.md) and ADRs in [docs/adr/](adr/).

## 4. QoE Metric Definitions
See [METRICS.md](METRICS.md) for exact formulas and weights.

## 5. Experimental Setup
| Scenario | Viewers | Duration | Events Sent | Injected Faults |
|---|---:|---:|---:|---:|
| baseline | 120 | 120s | 3068 | 0 |
| cdn_b_degradation | 120 | 120s | 3452 | 1 |
| mobile_3g_congestion | 120 | 120s | 3067 | 1 |
| drm_outage | 120 | 120s | 2914 | 1 |
| new_player_version_regression | 120 | 120s | 3066 | 1 |

## 6. Results by CDN & Quality Distributions
| CDN | Sessions | Rebuffer Ratio | Avg QoE Score |
|---|---:|---:|---:|
| cdn-a | 245 | 0.30% | 87.5 |
| cdn-b | 200 | 0.94% | 82.1 |
| cdn-c | 155 | 0.27% | 90.1 |

![VST CDF](images/vst_cdf.png)
![Rebuffer by CDN](images/rebuffer_by_cdn.png)
![QoE Distribution](images/qoe_distribution.png)

## 7. Alerting Evaluation
| Rule | Scope | State | Observed Value | Threshold |
|---|---|---|---:|---:|
| High Rebuffer Ratio (> 2% per CDN) | `{"cdn": "cdn-b"}` | resolved | 0.0170 | 0.0200 |
| High Fatal Error Rate (> 1% per player version) | `{"player_version": "2.4.0"}` | firing | 0.2632 | 0.0100 |
| High Fatal Error Rate (> 1% per player version) | `{"player_version": "2.3.1"}` | firing | 0.0989 | 0.0100 |

## 8. Performance & Scalability
Load testing via `loadtest/locustfile.py` validates high-throughput batched ingestion (`POST /v1/events/batch`) and sub-500ms TimescaleDB query latency.

## 9. Root-Cause Walkthrough
1. Alert fires for `cdn-b` (`rebuffer_ratio > 2%`).
2. Engineer opens **Explore** filtered to `cdn=cdn-b` and confirms elevated `CDN_503_UNAVAILABLE` errors.
3. Support inspects an affected `viewer_id` in **Sessions**, views the Gantt timeline, and applies the `error_catalog` action to fail over traffic from `cdn-b`.

## 10. Limitations & Threats to Validity
- Synthetic viewer traffic and simplified throughput-based ABR model.
- Single-node Docker Compose deployment.

## 11. Future Work
- Kafka/Redpanda ingest buffer for > 20,000 events/s multi-region scale.
- ClickHouse OLAP tier, seasonal anomaly detection, and CMCD header integration.
