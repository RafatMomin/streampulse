import { useQuery } from "@tanstack/react-query";
import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { FilterBar } from "../components/FilterBar";
import { EmptyState, ErrorBanner, SkeletonGrid } from "../components/StateViews";
import { useQueryFilters } from "../hooks/useQueryFilters";
import { formatNumber, PALETTE } from "../lib/format";

export function ErrorsPage() {
  const filters = useQueryFilters();

  const catQuery = useQuery({
    queryKey: ["errors-cat", filters.apiParams],
    queryFn: () => api.errors({ ...filters.apiParams, group_by: "category" }),
  });

  const codeQuery = useQuery({
    queryKey: ["errors-code", filters.apiParams],
    queryFn: () => api.errors({ ...filters.apiParams, group_by: "code" }),
  });

  const categories = catQuery.data ?? [];
  const codes = codeQuery.data ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Playback Errors & Diagnostics</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Categorized playback failures enriched with catalog explanations and suggested actions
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

      {(catQuery.error || codeQuery.error) && (
        <ErrorBanner message={((catQuery.error || codeQuery.error) as Error).message} />
      )}

      {catQuery.isLoading || codeQuery.isLoading ? (
        <SkeletonGrid count={2} />
      ) : codes.length === 0 ? (
        <EmptyState
          title="No playback errors recorded"
          subtitle="Try expanding the time range or running a fault-injection scenario such as cdn_b_degradation or drm_outage."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
            <h2 className="text-sm font-semibold mb-4">Errors by Category</h2>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={categories}
                    dataKey="count"
                    nameKey="key"
                    innerRadius={50}
                    outerRadius={85}
                    paddingAngle={2}
                  >
                    {categories.map((c, idx) => (
                      <Cell key={c.key} fill={PALETTE[idx % PALETTE.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="lg:col-span-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 overflow-x-auto">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold">Top Error Codes & Suggested Actions</h2>
              <Link to="/sessions" className="text-xs text-sky-500 hover:underline">
                Inspect Sessions →
              </Link>
            </div>
            <table className="w-full text-xs">
              <thead className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="py-2 pr-3">Code</th>
                  <th className="py-2 pr-3">Category</th>
                  <th className="py-2 pr-3">Count (Fatal)</th>
                  <th className="py-2 pr-3">Sessions</th>
                  <th className="py-2">Suggested Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
                {codes.map((row) => (
                  <tr key={row.key}>
                    <td className="py-2.5 pr-3 font-mono font-semibold">{row.key}</td>
                    <td className="py-2.5 pr-3">{row.category}</td>
                    <td className="py-2.5 pr-3">
                      {formatNumber(row.count)} ({formatNumber(row.fatal_count)})
                    </td>
                    <td className="py-2.5 pr-3">{formatNumber(row.affected_sessions)}</td>
                    <td className="py-2.5 text-slate-600 dark:text-slate-300">
                      <div>{row.description}</div>
                      {row.suggested_action && (
                        <div className="text-[11px] text-sky-600 dark:text-sky-400 mt-0.5">
                          Action: {row.suggested_action}
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
