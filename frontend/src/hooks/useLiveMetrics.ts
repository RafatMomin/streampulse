import { useEffect, useState } from "react";
import { WS_BASE_URL } from "../api/client";

export interface LiveAlertSummary {
  id: string;
  name: string;
  severity: string;
  scope: Record<string, string>;
  value: number;
  threshold: number;
  started_at: string;
}

export interface LiveSnapshot {
  ts: string;
  concurrent_viewers: number;
  events_per_sec: number;
  vst_p95_ms: number | null;
  rebuffer_ratio: number;
  error_rate: number;
  qoe_score_avg: number | null;
  active_alerts: LiveAlertSummary[];
}

export function useLiveMetrics() {
  const [latest, setLatest] = useState<LiveSnapshot | null>(null);
  const [history, setHistory] = useState<LiveSnapshot[]>([]);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let unmounted = false;

    const connect = () => {
      if (unmounted) return;
      ws = new WebSocket(`${WS_BASE_URL}/v1/live`);
      ws.onopen = () => setConnected(true);
      ws.onmessage = (ev) => {
        try {
          const snap = JSON.parse(ev.data as string) as LiveSnapshot;
          setLatest(snap);
          setHistory((prev) => [...prev.slice(-59), snap]);
        } catch {
          // ignore malformed frames
        }
      };
      ws.onclose = () => {
        setConnected(false);
        if (!unmounted) {
          reconnectTimer = setTimeout(connect, 2500);
        }
      };
      ws.onerror = () => ws?.close();
    };

    connect();
    return () => {
      unmounted = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      ws?.close();
    };
  }, []);

  return { latest, history, connected };
}
