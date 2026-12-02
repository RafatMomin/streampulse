# StreamPulse QoE Metric Definitions

All metrics are computed at the session level in `app/services/metrics/calculator.py` and aggregated without ratio-averaging in `app/services/metrics/query_service.py`.

| Metric | Formula | Why It Matters |
|---|---|---|
| **Video Startup Time (VST)** | `first_frame.client_ts - play_requested.client_ts` (reported as `p50/p90/p95/p99`) | Every 1s increase in startup delay measurably increases viewer abandonment. |
| **Exit Before Video Start (EBVS)** | `sessions(play_requested, !first_frame, !fatal_error, status in {user_exit, timeout}) / sessions(play_requested)` | Measures viewer impatience during slow startup. |
| **Video Start Failure (VSF)** | `sessions(play_requested, !first_frame, fatal_error > 0) / sessions(play_requested)` | Captures hard failures (DRM/manifest/4xx/5xx) preventing playback from starting. |
| **Rebuffering Ratio** | `sum(stall_time_ms) / (sum(playing_time_ms) + sum(stall_time_ms))` (`reason="stall"` only) | Primary driver of mid-stream abandonment; excludes initial & seek buffering. |
| **Rebuffering Frequency** | `sum(stall_count) / (sum(playing_time_ms) / 60000)` | Distinguishes one long stall from frequent micro-stutters. |
| **Time-Weighted Avg Bitrate** | `sum(bitrate_i * duration_i) / sum(duration_i)` | Accurately reflects visual quality across ABR switches. |
| **Bitrate Switches / Min** | `sum(abr_switches) / (sum(playing_time_ms) / 60000)` | Measures ABR stability and oscillation. |
| **Playback Failure Rate (VPF)** | `sessions(first_frame, fatal_error > 0) / sessions(first_frame)` | Captures mid-playback crashes or origin failures. |
| **Concurrent Viewers** | `count(sessions where last_heartbeat_at >= now - 30s)` | Real-time audience concurrency. |
| **Composite QoE Score (0–100)** | `100 - (0.25*P_startup + 0.35*P_rebuffer + 0.25*P_bitrate + 0.15*P_error)` (0 on fatal/EBVS) | Single executive and alerting health index combining all QoE dimensions. |
