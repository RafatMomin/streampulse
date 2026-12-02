import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Eye, Plus } from "lucide-react";
import { api, type AlertPreviewResponse } from "../api/client";
import { EmptyState, ErrorBanner, SkeletonGrid } from "../components/StateViews";
import { formatTimestamp } from "../lib/format";

export function AlertsPage() {
  const qc = useQueryClient();
  const [adminToken, setAdminToken] = useState("sp_admin_dev_token_change_me");
  const [name, setName] = useState("");
  const [metric, setMetric] = useState("rebuffer_ratio");
  const [comparator, setComparator] = useState("gt");
  const [threshold, setThreshold] = useState("0.03");
  const [groupBy, setGroupBy] = useState("cdn");
  const [severity, setSeverity] = useState("warning");
  const [preview, setPreview] = useState<AlertPreviewResponse | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  const alertsQuery = useQuery({
    queryKey: ["alerts-list"],
    queryFn: () => api.alerts(),
    refetchInterval: 10000,
  });

  const rulesQuery = useQuery({
    queryKey: ["alert-rules"],
    queryFn: () => api.alertRules(),
  });

  const ackMutation = useMutation({
    mutationFn: (id: string) => api.ackAlert(id, "oncall-engineer", adminToken),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["alerts-list"] }),
  });

  const resolveMutation = useMutation({
    mutationFn: (id: string) => api.resolveAlert(id, adminToken),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["alerts-list"] }),
  });

  const handlePreview = async () => {
    setFormError(null);
    try {
      const res = await api.previewAlertRule({
        name: name || "Preview Rule",
        metric,
        comparator,
        threshold: Number(threshold),
        group_by: groupBy || null,
        min_sessions: 20,
      });
      setPreview(res);
    } catch (err) {
      setFormError((err as Error).message);
    }
  };

  const handleCreateRule = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    if (name.trim().length < 2) {
      setFormError("Rule name must be at least 2 characters.");
      return;
    }
    try {
      await api.createAlertRule(
        {
          name: name.trim(),
          metric,
          comparator,
          threshold: Number(threshold),
          group_by: groupBy || null,
          severity,
          min_sessions: 20,
          for_evaluations: 2,
          clear_evaluations: 2,
        },
        adminToken,
      );
      setName("");
      setPreview(null);
      await qc.invalidateQueries({ queryKey: ["alert-rules"] });
    } catch (err) {
      setFormError((err as Error).message);
    }
  };

  const alerts = alertsQuery.data ?? [];
  const rules = rulesQuery.data ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Alerts & Rule Management</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Hysteresis-backed QoE alerting with minimum sample guards and 24h rule preview
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-500">Admin Token:</span>
          <input
            type="password"
            value={adminToken}
            onChange={(e) => setAdminToken(e.target.value)}
            className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1 text-xs w-48"
          />
        </div>
      </div>

      {alertsQuery.error && <ErrorBanner message={(alertsQuery.error as Error).message} />}

      {alertsQuery.isLoading ? (
        <SkeletonGrid count={2} />
      ) : alerts.length === 0 ? (
        <EmptyState
          title="No alerts recorded yet"
          subtitle="Alerts fire automatically when QoE thresholds are breached for consecutive evaluations."
        />
      ) : (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 overflow-x-auto">
          <h2 className="text-sm font-semibold mb-3">Alert History</h2>
          <table className="w-full text-xs">
            <thead className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="py-2 pr-3">State</th>
                <th className="py-2 pr-3">Rule</th>
                <th className="py-2 pr-3">Scope</th>
                <th className="py-2 pr-3">Value / Threshold</th>
                <th className="py-2 pr-3">Started</th>
                <th className="py-2">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {alerts.map((a) => (
                <tr key={a.id}>
                  <td className="py-2.5 pr-3">
                    <span className="inline-flex items-center gap-1 font-semibold uppercase text-[11px]">
                      {a.state === "resolved" ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                      ) : (
                        <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
                      )}
                      {a.state}
                    </span>
                  </td>
                  <td className="py-2.5 pr-3 font-medium">{a.rule_name ?? a.rule_id}</td>
                  <td className="py-2.5 pr-3 font-mono">{JSON.stringify(a.scope)}</td>
                  <td className="py-2.5 pr-3">
                    {a.value.toFixed(4)} / {a.threshold}
                  </td>
                  <td className="py-2.5 pr-3">{formatTimestamp(a.started_at)}</td>
                  <td className="py-2.5 flex gap-2">
                    {a.state === "firing" && (
                      <button
                        type="button"
                        onClick={() => ackMutation.mutate(a.id)}
                        className="px-2 py-1 rounded border border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
                      >
                        Ack
                      </button>
                    )}
                    {a.state !== "resolved" && (
                      <button
                        type="button"
                        onClick={() => resolveMutation.mutate(a.id)}
                        className="px-2 py-1 rounded border border-emerald-500/40 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/10"
                      >
                        Resolve
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form
          onSubmit={handleCreateRule}
          className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 space-y-3"
        >
          <h2 className="text-sm font-semibold">Create Alert Rule</h2>
          {formError && <ErrorBanner message={formError} />}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <input
              type="text"
              placeholder="Rule name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="sm:col-span-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2"
            />
            <select
              value={metric}
              onChange={(e) => setMetric(e.target.value)}
              className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2"
            >
              <option value="rebuffer_ratio">rebuffer_ratio</option>
              <option value="vst_p95_ms">vst_p95_ms</option>
              <option value="vsf_rate">vsf_rate</option>
              <option value="ebvs_rate">ebvs_rate</option>
              <option value="fatal_error_rate">fatal_error_rate</option>
              <option value="qoe_score_avg">qoe_score_avg</option>
            </select>
            <div className="flex gap-2">
              <select
                value={comparator}
                onChange={(e) => setComparator(e.target.value)}
                className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-2"
              >
                <option value="gt">&gt;</option>
                <option value="gte">&gt;=</option>
                <option value="lt">&lt;</option>
                <option value="lte">&lt;=</option>
              </select>
              <input
                type="number"
                step="any"
                value={threshold}
                onChange={(e) => setThreshold(e.target.value)}
                className="flex-1 rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-3 py-2"
              />
            </div>
            <select
              value={groupBy}
              onChange={(e) => setGroupBy(e.target.value)}
              className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2"
            >
              <option value="">Global (no group_by)</option>
              <option value="cdn">cdn</option>
              <option value="device_type">device_type</option>
              <option value="region">region</option>
              <option value="player_version">player_version</option>
            </select>
            <select
              value={severity}
              onChange={(e) => setSeverity(e.target.value)}
              className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2"
            >
              <option value="warning">warning</option>
              <option value="critical">critical</option>
              <option value="info">info</option>
            </select>
          </div>
          <div className="flex items-center gap-3 pt-2">
            <button
              type="button"
              onClick={handlePreview}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Eye className="h-3.5 w-3.5" />
              Preview: Last 24h?
            </button>
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-sky-500 text-white text-xs font-medium hover:bg-sky-600"
            >
              <Plus className="h-3.5 w-3.5" />
              Save Rule
            </button>
          </div>
          {preview && (
            <div className="text-xs p-3 rounded-lg bg-slate-100 dark:bg-slate-800">
              Would have breached <strong>{preview.would_fire_count}</strong> 5-minute window(s) in
              the last 24h.
            </div>
          )}
        </form>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-5">
          <h2 className="text-sm font-semibold mb-3">Configured Rules ({rules.length})</h2>
          <div className="space-y-2 text-xs">
            {rules.map((r) => (
              <div
                key={r.id}
                className="p-3 rounded-lg border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-3"
              >
                <div>
                  <div className="font-semibold">{r.name}</div>
                  <div className="text-slate-500">
                    {r.metric} {r.comparator} {r.threshold} · group={r.group_by ?? "all"} ·
                    min_sessions={r.min_sessions}
                  </div>
                </div>
                <span className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 uppercase text-[10px] font-semibold">
                  {r.severity}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
