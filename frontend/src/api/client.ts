export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
export const WS_BASE_URL = import.meta.env.VITE_WS_BASE_URL || "ws://localhost:8000";
export const GRAFANA_URL = import.meta.env.VITE_GRAFANA_URL || "http://localhost:3001";
export const INGEST_API_KEY = import.meta.env.VITE_INGEST_API_KEY || "sp_ingest_dev_key_change_me";

export interface KpiTile {
  value: number | null;
  previous: number | null;
  delta_pct: number | null;
}

export interface HistogramBucket {
  label: string;
  count: number;
}

export interface OverviewResponse {
  from_ts: string;
  to_ts: string;
  concurrent_viewers: number;
  total_sessions: KpiTile;
  plays: KpiTile;
  vst_p50_ms: KpiTile;
  vst_p90_ms: KpiTile;
  vst_p95_ms: KpiTile;
  vst_p99_ms: KpiTile;
  rebuffer_ratio: KpiTile;
  rebuffer_frequency_per_min: KpiTile;
  ebvs_rate: KpiTile;
  vsf_rate: KpiTile;
  vpf_rate: KpiTile;
  avg_bitrate_kbps: KpiTile;
  abr_switches_per_min: KpiTile;
  fatal_error_rate: KpiTile;
  qoe_score_avg: KpiTile;
  resolution_distribution: Record<string, number>;
  vst_histogram: HistogramBucket[];
  qoe_histogram: HistogramBucket[];
}

export interface TimeseriesPoint {
  ts: string;
  group: string;
  value: number | null;
  sessions: number;
}

export interface TimeseriesResponse {
  metric: string;
  interval: string;
  group_by: string | null;
  points: TimeseriesPoint[];
}

export interface BreakdownRow {
  key: string;
  sessions: number;
  plays: number;
  vst_p95_ms: number | null;
  rebuffer_ratio: number;
  avg_bitrate_kbps: number | null;
  fatal_error_rate: number;
  qoe_score_avg: number | null;
  value: number | null;
  impact_score: number;
}

export interface BreakdownResponse {
  dimension: string;
  metric: string;
  rows: BreakdownRow[];
}

export interface HeatmapCell {
  row: string;
  col: string;
  qoe_score_avg: number | null;
  sessions: number;
}

export interface HeatmapResponse {
  row_dim: string;
  col_dim: string;
  cells: HeatmapCell[];
}

export interface SessionSummary {
  session_id: string;
  viewer_id: string;
  video_id: string;
  device_type: string;
  os: string;
  browser: string;
  player_version: string;
  cdn: string;
  region: string;
  connection_type: string;
  started_at: string;
  ended_at: string | null;
  status: string;
  startup_time_ms: number | null;
  playing_time_ms: number;
  stall_time_ms: number;
  stall_count: number;
  avg_bitrate_kbps: number | null;
  fatal_error_count: number;
  non_fatal_error_count: number;
  error_codes: string[];
  qoe_score: number | null;
}

export interface SessionListResponse {
  items: SessionSummary[];
  next_cursor: string | null;
}

export interface TimelineEvent {
  event_id: string;
  seq: number;
  event_type: string;
  client_ts: number;
  received_at: string;
  playhead_ms: number;
  payload: Record<string, unknown>;
}

export interface SessionTimelineResponse {
  session: SessionSummary;
  events: TimelineEvent[];
}

export interface ErrorSummaryRow {
  key: string;
  category: string;
  severity: string | null;
  description: string | null;
  suggested_action: string | null;
  count: number;
  fatal_count: number;
  affected_sessions: number;
}

export interface ErrorCatalogItem {
  code: string;
  category: string;
  severity: string;
  description: string;
  suggested_action: string;
}

export interface AlertRule {
  id: string;
  name: string;
  metric: string;
  comparator: string;
  threshold: number;
  window_minutes: number;
  group_by: string | null;
  min_sessions: number;
  for_evaluations: number;
  clear_evaluations: number;
  severity: string;
  enabled: boolean;
  notify_webhook_url: string | null;
}

export interface AlertItem {
  id: string;
  rule_id: string;
  rule_name: string | null;
  severity: string | null;
  metric: string | null;
  fingerprint: string;
  scope: Record<string, string>;
  state: string;
  value: number;
  threshold: number;
  started_at: string;
  resolved_at: string | null;
  acknowledged_by: string | null;
  notes: string | null;
}

export interface AlertPreviewResponse {
  would_fire_count: number;
  breaches: { ts: string; scope: Record<string, string>; value: number; sessions: number }[];
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${res.status}: ${text}`);
  }
  return (await res.json()) as T;
}

export function buildQueryString(params: Record<string, string | undefined>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v) sp.set(k, v);
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

export const api = {
  overview: (q: Record<string, string | undefined>) =>
    request<OverviewResponse>(`/v1/metrics/overview${buildQueryString(q)}`),
  timeseries: (q: Record<string, string | undefined>) =>
    request<TimeseriesResponse>(`/v1/metrics/timeseries${buildQueryString(q)}`),
  breakdown: (q: Record<string, string | undefined>) =>
    request<BreakdownResponse>(`/v1/metrics/breakdown${buildQueryString(q)}`),
  heatmap: (q: Record<string, string | undefined>) =>
    request<HeatmapResponse>(`/v1/metrics/heatmap${buildQueryString(q)}`),
  sessions: (q: Record<string, string | undefined>) =>
    request<SessionListResponse>(`/v1/sessions${buildQueryString(q)}`),
  sessionTimeline: (id: string) => request<SessionTimelineResponse>(`/v1/sessions/${id}/timeline`),
  errors: (q: Record<string, string | undefined>) =>
    request<ErrorSummaryRow[]>(`/v1/errors${buildQueryString(q)}`),
  errorCatalog: () => request<ErrorCatalogItem[]>("/v1/errors/catalog"),
  alerts: (state?: string) =>
    request<AlertItem[]>(`/v1/alerts${state ? `?state=${encodeURIComponent(state)}` : ""}`),
  alertRules: () => request<AlertRule[]>("/v1/alerts/rules"),
  createAlertRule: (body: Record<string, unknown>, adminToken: string) =>
    request<AlertRule>("/v1/alerts/rules", {
      method: "POST",
      headers: { "X-Admin-Token": adminToken },
      body: JSON.stringify(body),
    }),
  previewAlertRule: (body: Record<string, unknown>) =>
    request<AlertPreviewResponse>("/v1/alerts/rules/preview", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  ackAlert: (id: string, acknowledged_by: string, adminToken: string) =>
    request<AlertItem>(`/v1/alerts/${id}/ack`, {
      method: "POST",
      headers: { "X-Admin-Token": adminToken },
      body: JSON.stringify({ acknowledged_by }),
    }),
  resolveAlert: (id: string, adminToken: string) =>
    request<AlertItem>(`/v1/alerts/${id}/resolve`, {
      method: "POST",
      headers: { "X-Admin-Token": adminToken },
      body: JSON.stringify({}),
    }),
};
