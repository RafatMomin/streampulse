import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search, X } from "lucide-react";
import { api, type SessionSummary } from "../api/client";
import { FilterBar } from "../components/FilterBar";
import { EmptyState, ErrorBanner, SkeletonGrid } from "../components/StateViews";
import { useQueryFilters } from "../hooks/useQueryFilters";
import { formatBitrate, formatDurationMs, formatNumber, formatTimestamp } from "../lib/format";

export function SessionsPage() {
  const filters = useQueryFilters();
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("started_at");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const listQuery = useQuery({
    queryKey: ["sessions", filters.apiParams, search, sort],
    queryFn: () =>
      api.sessions({
        ...filters.apiParams,
        search: search || undefined,
        sort,
        limit: "50",
      }),
  });

  const timelineQuery = useQuery({
    queryKey: ["session-timeline", selectedId],
    queryFn: () => api.sessionTimeline(selectedId!),
    enabled: Boolean(selectedId),
  });

  const sessions = listQuery.data?.items ?? [];

  const renderGanttTimeline = (
    sess: SessionSummary,
    events: {
      seq: number;
      event_type: string;
      client_ts: number;
      playhead_ms: number;
      payload: Record<string, unknown>;
    }[],
  ) => {
    if (events.length === 0) return null;
    const minTs = events[0].client_ts;
    const maxTs = Math.max(minTs + 1000, events[events.length - 1].client_ts);
    const span = maxTs - minTs;

    const eventColor = (t: string) => {
      if (t === "error") return "bg-rose-500 text-white";
      if (t === "buffer_start" || t === "buffer_end") return "bg-amber-500 text-slate-950";
      if (t === "bitrate_change") return "bg-sky-500 text-white";
      if (t === "first_frame") return "bg-emerald-500 text-white";
      return "bg-slate-600 text-white";
    };

    return (
      <div className="space-y-4">
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="p-2.5 rounded-lg bg-slate-100 dark:bg-slate-800">
            <div className="text-slate-500">Viewer</div>
            <div className="font-mono font-semibold">{sess.viewer_id}</div>
          </div>
          <div className="p-2.5 rounded-lg bg-slate-100 dark:bg-slate-800">
            <div className="text-slate-500">CDN / Device</div>
            <div className="font-semibold">
              {sess.cdn} · {sess.device_type} ({sess.connection_type})
            </div>
          </div>
          <div className="p-2.5 rounded-lg bg-slate-100 dark:bg-slate-800">
            <div className="text-slate-500">VST / Stall</div>
            <div className="font-semibold">
              {formatDurationMs(sess.startup_time_ms)} / {formatDurationMs(sess.stall_time_ms)}
            </div>
          </div>
          <div className="p-2.5 rounded-lg bg-slate-100 dark:bg-slate-800">
            <div className="text-slate-500">QoE Score</div>
            <div className="font-bold text-base">{formatNumber(sess.qoe_score, 1)}</div>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 dark:border-slate-700 p-3">
          <div className="text-xs font-semibold mb-2">Gantt Playback Timeline</div>
          <div className="relative h-10 bg-slate-100 dark:bg-slate-800 rounded overflow-hidden">
            {events.map((ev) => {
              const leftPct = ((ev.client_ts - minTs) / span) * 100;
              return (
                <div
                  key={ev.seq}
                  title={`#${ev.seq} ${ev.event_type} @ +${((ev.client_ts - minTs) / 1000).toFixed(1)}s`}
                  style={{ left: `${Math.min(97, leftPct)}%` }}
                  className={`absolute top-1.5 h-7 w-2 rounded-sm ${eventColor(ev.event_type)}`}
                />
              );
            })}
          </div>
          <div className="flex justify-between text-[10px] text-slate-500 mt-1">
            <span>0.0s</span>
            <span>{(span / 1000).toFixed(1)}s</span>
          </div>
        </div>

        <div className="max-h-72 overflow-y-auto border border-slate-200 dark:border-slate-800 rounded-lg">
          <table className="w-full text-xs">
            <thead className="bg-slate-100 dark:bg-slate-800 text-left sticky top-0">
              <tr>
                <th className="p-2">Seq</th>
                <th className="p-2">Offset</th>
                <th className="p-2">Event</th>
                <th className="p-2">Playhead</th>
                <th className="p-2">Payload</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {events.map((ev) => (
                <tr key={ev.seq}>
                  <td className="p-2 font-mono">{ev.seq}</td>
                  <td className="p-2 font-mono">+{((ev.client_ts - minTs) / 1000).toFixed(2)}s</td>
                  <td className="p-2">
                    <span
                      className={`px-1.5 py-0.5 rounded text-[11px] font-medium ${eventColor(ev.event_type)}`}
                    >
                      {ev.event_type}
                    </span>
                  </td>
                  <td className="p-2 font-mono">{formatDurationMs(ev.playhead_ms)}</td>
                  <td className="p-2 font-mono text-[11px] text-slate-500 dark:text-slate-400">
                    {JSON.stringify(ev.payload)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Sessions & Support Timeline</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Search by viewer_id or session_id to inspect exact event-by-event playback timelines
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
        <div className="relative flex-1 min-w-[240px]">
          <Search className="h-4 w-4 absolute left-3 top-2.5 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search viewer_id (e.g. viewer-00012) or session_id..."
            className="w-full pl-9 pr-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs"
          />
        </div>
        <select
          aria-label="Sort sessions"
          value={sort}
          onChange={(e) => setSort(e.target.value)}
          className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs"
        >
          <option value="started_at">Newest First</option>
          <option value="qoe_score">Lowest QoE Score</option>
          <option value="startup_time_ms">Highest Startup Time</option>
          <option value="stall_time_ms">Highest Stall Time</option>
        </select>
      </div>

      {listQuery.error && <ErrorBanner message={(listQuery.error as Error).message} />}

      {listQuery.isLoading ? (
        <SkeletonGrid count={4} />
      ) : sessions.length === 0 ? (
        <EmptyState title="No matching sessions" subtitle="Adjust your search query or filters." />
      ) : (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="p-3">Started</th>
                <th className="p-3">Viewer</th>
                <th className="p-3">CDN / Device</th>
                <th className="p-3">Status</th>
                <th className="p-3">VST</th>
                <th className="p-3">Stalls</th>
                <th className="p-3">Bitrate</th>
                <th className="p-3">QoE</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {sessions.map((s) => (
                <tr
                  key={s.session_id}
                  onClick={() => setSelectedId(s.session_id)}
                  className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/50"
                >
                  <td className="p-3 whitespace-nowrap">{formatTimestamp(s.started_at)}</td>
                  <td className="p-3 font-mono">{s.viewer_id}</td>
                  <td className="p-3">
                    {s.cdn} · {s.device_type} ({s.connection_type})
                  </td>
                  <td className="p-3">{s.status}</td>
                  <td className="p-3">{formatDurationMs(s.startup_time_ms)}</td>
                  <td className="p-3">
                    {s.stall_count} ({formatDurationMs(s.stall_time_ms)})
                  </td>
                  <td className="p-3">{formatBitrate(s.avg_bitrate_kbps)}</td>
                  <td className="p-3 font-semibold">{formatNumber(s.qoe_score, 1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selectedId && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl max-w-4xl w-full p-5 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold font-mono">Session {selectedId}</h2>
              <button
                type="button"
                onClick={() => setSelectedId(null)}
                className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {timelineQuery.isLoading ? (
              <div className="text-xs text-slate-500">Loading timeline...</div>
            ) : timelineQuery.data ? (
              renderGanttTimeline(timelineQuery.data.session, timelineQuery.data.events)
            ) : (
              <div className="text-xs text-rose-500">Failed to load session timeline.</div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
