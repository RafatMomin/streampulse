import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Wifi, WifiOff } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { KpiCard } from "../components/KpiCard";
import { ErrorBanner, SkeletonGrid } from "../components/StateViews";
import { useLiveMetrics } from "../hooks/useLiveMetrics";
import {
  formatBitrate,
  formatDurationMs,
  formatNumber,
  formatPercent,
  formatTimestamp,
  PALETTE,
} from "../lib/format";

export function LiveOverviewPage() {
  const { latest, history, connected } = useLiveMetrics();

  const {
    data: overview,
    isLoading,
    error,
  } = useQuery({
    queryKey: ["overview-live-15m"],
    queryFn: () => {
      const to = new Date();
      const from = new Date(to.getTime() - 15 * 60 * 1000);
      return api.overview({ from: from.toISOString(), to: to.toISOString() });
    },
    refetchInterval: 10000,
  });

  const activeAlerts = latest?.active_alerts ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Live Overview</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Real-time streaming QoE telemetry (2-second WebSocket stream)
          </p>
        </div>
        <div
          className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium border ${
            connected
              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
              : "border-amber-500/30 bg-amber-500/10 text-amber-600 dark:text-amber-400"
          }`}
        >
          {connected ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
          <span>{connected ? "Live WS Connected" : "Reconnecting..."}</span>
        </div>
      </div>

      {activeAlerts.length > 0 ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 space-y-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 font-semibold text-sm text-amber-700 dark:text-amber-300">
              <AlertTriangle className="h-4 w-4" />
              <span>{activeAlerts.length} Active Alert(s)</span>
            </div>
            <Link to="/alerts" className="text-xs font-medium text-sky-500 hover:underline">
              Manage Alerts →
            </Link>
          </div>
          <div className="flex flex-wrap gap-2">
            {activeAlerts.map((a) => (
              <span
                key={a.id}
                className="text-xs px-2.5 py-1 rounded-lg bg-white/70 dark:bg-slate-900/80 border border-amber-500/30"
              >
                <strong>[{a.severity.toUpperCase()}]</strong> {a.name}{" "}
                {Object.keys(a.scope).length > 0 ? `(${JSON.stringify(a.scope)})` : ""}
              </span>
            ))}
          </div>
        </div>
      ) : (
        <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/5 px-4 py-2.5 flex items-center gap-2 text-xs text-emerald-700 dark:text-emerald-400">
          <CheckCircle2 className="h-4 w-4" />
          <span>All QoE SLAs healthy — no firing alerts.</span>
        </div>
      )}

      {error && <ErrorBanner message={(error as Error).message} />}

      {isLoading && !latest ? (
        <SkeletonGrid count={7} />
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <KpiCard
            title="Concurrent Viewers"
            value={formatNumber(latest?.concurrent_viewers ?? overview?.concurrent_viewers ?? 0)}
            sparkline={history.map((h) => h.concurrent_viewers)}
            color={PALETTE[0]}
            subtitle="Heartbeat in last 30s"
          />
          <KpiCard
            title="Plays (15m)"
            value={formatNumber(overview?.plays.value)}
            deltaPct={overview?.plays.delta_pct}
            color={PALETTE[2]}
          />
          <KpiCard
            title="Video Startup Time (p95)"
            value={formatDurationMs(latest?.vst_p95_ms ?? overview?.vst_p95_ms.value)}
            deltaPct={overview?.vst_p95_ms.delta_pct}
            invertDelta
            sparkline={history.map((h) => h.vst_p95_ms ?? 0)}
            color={PALETTE[1]}
          />
          <KpiCard
            title="Rebuffer Ratio"
            value={formatPercent(latest?.rebuffer_ratio ?? overview?.rebuffer_ratio.value)}
            deltaPct={overview?.rebuffer_ratio.delta_pct}
            invertDelta
            sparkline={history.map((h) => h.rebuffer_ratio * 100)}
            color={PALETTE[4]}
          />
          <KpiCard
            title="Avg Bitrate"
            value={formatBitrate(overview?.avg_bitrate_kbps.value)}
            deltaPct={overview?.avg_bitrate_kbps.delta_pct}
            color={PALETTE[0]}
          />
          <KpiCard
            title="Fatal Error Rate"
            value={formatPercent(latest?.error_rate ?? overview?.fatal_error_rate.value)}
            deltaPct={overview?.fatal_error_rate.delta_pct}
            invertDelta
            sparkline={history.map((h) => h.error_rate * 100)}
            color={PALETTE[3]}
          />
          <KpiCard
            title="QoE Score (0–100)"
            value={formatNumber(latest?.qoe_score_avg ?? overview?.qoe_score_avg.value, 1)}
            deltaPct={overview?.qoe_score_avg.delta_pct}
            sparkline={history.map((h) => h.qoe_score_avg ?? 0)}
            color={PALETTE[2]}
          />
          <KpiCard
            title="Ingest Throughput"
            value={`${formatNumber(latest?.events_per_sec ?? 0, 1)} ev/s`}
            sparkline={history.map((h) => h.events_per_sec)}
            color={PALETTE[5]}
            subtitle="Last 10s rolling"
          />
        </div>
      )}

      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
        <h2 className="text-sm font-semibold mb-4">Live Ingest Rate (events / sec)</h2>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart
              data={history.map((h) => ({
                time: formatTimestamp(h.ts),
                eps: h.events_per_sec,
                viewers: h.concurrent_viewers,
              }))}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
              <XAxis dataKey="time" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Area
                type="monotone"
                dataKey="eps"
                name="Events/s"
                stroke={PALETTE[0]}
                fill={PALETTE[0]}
                fillOpacity={0.2}
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
