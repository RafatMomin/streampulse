import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import { FilterBar } from "../components/FilterBar";
import { EmptyState, ErrorBanner, SkeletonGrid } from "../components/StateViews";
import { useQueryFilters } from "../hooks/useQueryFilters";
import {
  formatBitrate,
  formatDurationMs,
  formatNumber,
  formatPercent,
  formatTimestamp,
  PALETTE,
} from "../lib/format";

const METRICS = [
  { value: "qoe_score_avg", label: "QoE Score (0–100)" },
  { value: "vst_p95_ms", label: "VST p95 (ms)" },
  { value: "rebuffer_ratio", label: "Rebuffer Ratio" },
  { value: "avg_bitrate_kbps", label: "Avg Bitrate (kbps)" },
  { value: "fatal_error_rate", label: "Fatal Error Rate" },
  { value: "events_per_sec", label: "Events / sec" },
];

const DIMENSIONS = [
  "cdn",
  "device_type",
  "region",
  "connection_type",
  "player_version",
  "os",
  "browser",
];

export function ExplorePage() {
  const filters = useQueryFilters();
  const [metric, setMetric] = useState("qoe_score_avg");
  const [groupBy, setGroupBy] = useState("cdn");
  const [sortByImpact, setSortByImpact] = useState(true);

  const interval = filters.range === "7d" ? "1h" : filters.range === "24h" ? "15m" : "1m";

  const tsQuery = useQuery({
    queryKey: ["explore-ts", metric, interval, groupBy, filters.apiParams],
    queryFn: () => api.timeseries({ ...filters.apiParams, metric, interval, group_by: groupBy }),
  });

  const bdQuery = useQuery({
    queryKey: ["explore-bd", groupBy, metric, filters.apiParams],
    queryFn: () => api.breakdown({ ...filters.apiParams, dimension: groupBy, metric }),
  });

  const hmQuery = useQuery({
    queryKey: ["explore-hm", filters.apiParams],
    queryFn: () => api.heatmap({ ...filters.apiParams, row_dim: "device_type", col_dim: "cdn" }),
  });

  const { chartData, groups } = useMemo(() => {
    const pts = tsQuery.data?.points ?? [];
    const byTs = new Map<string, Record<string, string | number | null>>();
    const grpSet = new Set<string>();
    for (const p of pts) {
      grpSet.add(p.group);
      const row = byTs.get(p.ts) ?? { time: formatTimestamp(p.ts) };
      row[p.group] = p.value;
      byTs.set(p.ts, row);
    }
    return { chartData: Array.from(byTs.values()), groups: Array.from(grpSet) };
  }, [tsQuery.data]);

  const breakdownRows = useMemo(() => {
    const rows = [...(bdQuery.data?.rows ?? [])];
    if (sortByImpact) rows.sort((a, b) => b.impact_score - a.impact_score);
    return rows;
  }, [bdQuery.data, sortByImpact]);

  const heatmapGrid = useMemo(() => {
    const cells = hmQuery.data?.cells ?? [];
    const rows = Array.from(new Set(cells.map((c) => c.row))).sort();
    const cols = Array.from(new Set(cells.map((c) => c.col))).sort();
    const lookup = new Map(cells.map((c) => [`${c.row}|${c.col}`, c]));
    return { rows, cols, lookup };
  }, [hmQuery.data]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Explore & Historical Analysis</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          URL-synced filters — copy the browser URL to share this exact diagnostic view
        </p>
      </div>

      <FilterBar
        range={filters.range}
        cdn={filters.cdn}
        device_type={filters.device_type}
        region={filters.region}
        connection_type={filters.connection_type}
        player_version={filters.player_version}
        onChange={filters.setFilter}
        onReset={filters.clearFilters}
      />

      <div className="flex flex-wrap items-center gap-3">
        <label className="text-xs font-medium text-slate-500">Metric:</label>
        <select
          value={metric}
          onChange={(e) => setMetric(e.target.value)}
          className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs"
        >
          {METRICS.map((m) => (
            <option key={m.value} value={m.value}>
              {m.label}
            </option>
          ))}
        </select>

        <label className="text-xs font-medium text-slate-500 ml-2">Group By:</label>
        <select
          value={groupBy}
          onChange={(e) => setGroupBy(e.target.value)}
          className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs"
        >
          {DIMENSIONS.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </select>
      </div>

      {(tsQuery.error || bdQuery.error) && (
        <ErrorBanner message={((tsQuery.error || bdQuery.error) as Error).message} />
      )}

      {tsQuery.isLoading ? (
        <SkeletonGrid count={2} />
      ) : chartData.length === 0 ? (
        <EmptyState
          title="No data in selected window"
          subtitle="Run the simulator or adjust the time range and dimension filters."
        />
      ) : (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-4">
            {METRICS.find((m) => m.value === metric)?.label} by {groupBy} ({interval})
          </h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                <XAxis dataKey="time" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                {groups.map((g, i) => (
                  <Line
                    key={g}
                    type="monotone"
                    dataKey={g}
                    stroke={PALETTE[i % PALETTE.length]}
                    strokeWidth={2}
                    dot={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 overflow-x-auto">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold">Breakdown by {groupBy}</h2>
            <button
              type="button"
              onClick={() => setSortByImpact((s) => !s)}
              className="text-xs text-sky-500 hover:underline"
            >
              Sorted by: {sortByImpact ? "Impact Score" : "Sessions"}
            </button>
          </div>
          <table className="w-full text-xs">
            <thead className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="py-2 pr-3">{groupBy}</th>
                <th className="py-2 pr-3">Sessions</th>
                <th className="py-2 pr-3">VST p95</th>
                <th className="py-2 pr-3">Rebuffer</th>
                <th className="py-2 pr-3">Bitrate</th>
                <th className="py-2 pr-3">QoE</th>
                <th className="py-2">Impact</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {breakdownRows.map((r) => (
                <tr key={r.key}>
                  <td className="py-2 pr-3 font-medium">{r.key}</td>
                  <td className="py-2 pr-3">{formatNumber(r.sessions)}</td>
                  <td className="py-2 pr-3">{formatDurationMs(r.vst_p95_ms)}</td>
                  <td className="py-2 pr-3">{formatPercent(r.rebuffer_ratio)}</td>
                  <td className="py-2 pr-3">{formatBitrate(r.avg_bitrate_kbps)}</td>
                  <td className="py-2 pr-3">{formatNumber(r.qoe_score_avg, 1)}</td>
                  <td className="py-2 font-semibold">{formatNumber(r.impact_score, 1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 overflow-x-auto">
          <h2 className="text-sm font-semibold mb-3">QoE Heatmap: Device Type × CDN</h2>
          {heatmapGrid.rows.length === 0 ? (
            <div className="text-xs text-slate-500">No heatmap cells available.</div>
          ) : (
            <table className="w-full text-xs border-collapse">
              <thead>
                <tr>
                  <th className="p-2 text-left text-slate-500">Device \ CDN</th>
                  {heatmapGrid.cols.map((c) => (
                    <th key={c} className="p-2 text-center text-slate-500">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {heatmapGrid.rows.map((r) => (
                  <tr key={r}>
                    <td className="p-2 font-medium">{r}</td>
                    {heatmapGrid.cols.map((c) => {
                      const cell = heatmapGrid.lookup.get(`${r}|${c}`);
                      const qoe = cell?.qoe_score_avg;
                      const bg =
                        qoe == null
                          ? "bg-slate-100 dark:bg-slate-800"
                          : qoe >= 80
                            ? "bg-emerald-500/20 text-emerald-700 dark:text-emerald-300"
                            : qoe >= 60
                              ? "bg-amber-500/20 text-amber-700 dark:text-amber-300"
                              : "bg-rose-500/25 text-rose-700 dark:text-rose-300";
                      return (
                        <td
                          key={c}
                          className={`p-2 text-center rounded border border-white/10 ${bg}`}
                        >
                          <div className="font-semibold">{qoe != null ? qoe.toFixed(1) : "—"}</div>
                          <div className="text-[10px] opacity-75">{cell?.sessions ?? 0} sess</div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
