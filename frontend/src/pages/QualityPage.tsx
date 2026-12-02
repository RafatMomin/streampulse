import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api/client";
import { FilterBar } from "../components/FilterBar";
import { KpiCard } from "../components/KpiCard";
import { ErrorBanner, SkeletonGrid } from "../components/StateViews";
import { useQueryFilters } from "../hooks/useQueryFilters";
import {
  formatBitrate,
  formatDurationMs,
  formatNumber,
  formatPercent,
  PALETTE,
} from "../lib/format";

export function QualityPage() {
  const filters = useQueryFilters();
  const { data, isLoading, error } = useQuery({
    queryKey: ["quality-overview", filters.apiParams],
    queryFn: () => api.overview(filters.apiParams),
  });

  const resolutionData = Object.entries(data?.resolution_distribution ?? {}).map(
    ([res, share]) => ({
      resolution: res,
      pct: Number((share * 100).toFixed(1)),
    }),
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Quality Deep-Dive</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Startup latency percentiles, rebuffering, ABR stability, and rendition distribution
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

      {error && <ErrorBanner message={(error as Error).message} />}

      {isLoading ? (
        <SkeletonGrid count={8} />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <KpiCard
              title="VST p50 / p95 / p99"
              value={formatDurationMs(data?.vst_p95_ms.value)}
              subtitle={`p50: ${formatDurationMs(data?.vst_p50_ms.value)} · p99: ${formatDurationMs(data?.vst_p99_ms.value)}`}
              deltaPct={data?.vst_p95_ms.delta_pct}
              invertDelta
            />
            <KpiCard
              title="EBVS Rate"
              value={formatPercent(data?.ebvs_rate.value)}
              deltaPct={data?.ebvs_rate.delta_pct}
              invertDelta
            />
            <KpiCard
              title="VSF Rate"
              value={formatPercent(data?.vsf_rate.value)}
              deltaPct={data?.vsf_rate.delta_pct}
              invertDelta
            />
            <KpiCard
              title="Rebuffer Freq / Min"
              value={formatNumber(data?.rebuffer_frequency_per_min.value, 3)}
              subtitle={`Ratio: ${formatPercent(data?.rebuffer_ratio.value)}`}
              deltaPct={data?.rebuffer_frequency_per_min.delta_pct}
              invertDelta
            />
            <KpiCard
              title="Time-Weighted Bitrate"
              value={formatBitrate(data?.avg_bitrate_kbps.value)}
              deltaPct={data?.avg_bitrate_kbps.delta_pct}
            />
            <KpiCard
              title="ABR Switches / Min"
              value={formatNumber(data?.abr_switches_per_min.value, 2)}
              deltaPct={data?.abr_switches_per_min.delta_pct}
              invertDelta
            />
            <KpiCard
              title="Playback Failure (VPF)"
              value={formatPercent(data?.vpf_rate.value)}
              deltaPct={data?.vpf_rate.delta_pct}
              invertDelta
            />
            <KpiCard
              title="Composite QoE Score"
              value={formatNumber(data?.qoe_score_avg.value, 1)}
              deltaPct={data?.qoe_score_avg.delta_pct}
            />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
              <h2 className="text-sm font-semibold mb-4">Video Startup Time (VST) Distribution</h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data?.vst_histogram ?? []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                    <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Sessions" fill={PALETTE[0]} radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
              <h2 className="text-sm font-semibold mb-4">Rendition Time Share (%)</h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={resolutionData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" opacity={0.3} />
                    <XAxis dataKey="resolution" tick={{ fontSize: 11 }} />
                    <YAxis unit="%" tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="pct" name="Share %" fill={PALETTE[2]} radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
