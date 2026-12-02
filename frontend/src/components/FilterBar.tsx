import { RotateCcw } from "lucide-react";
import type { TimeRangeKey } from "../hooks/useQueryFilters";

interface FilterBarProps {
  range: TimeRangeKey;
  cdn: string;
  device_type: string;
  region: string;
  connection_type: string;
  player_version: string;
  onChange: (key: string, val: string) => void;
  onReset: () => void;
}

const RANGES: TimeRangeKey[] = ["15m", "1h", "24h", "7d"];

export function FilterBar({
  range,
  cdn,
  device_type,
  region,
  connection_type,
  player_version,
  onChange,
  onReset,
}: FilterBarProps) {
  return (
    <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-3 flex flex-wrap items-center gap-2.5">
      <div className="flex items-center rounded-lg border border-slate-200 dark:border-slate-700 overflow-hidden">
        {RANGES.map((r) => (
          <button
            key={r}
            type="button"
            onClick={() => onChange("range", r)}
            className={`px-2.5 py-1.5 text-xs font-medium transition-colors ${
              range === r
                ? "bg-sky-500 text-white"
                : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            }`}
          >
            {r}
          </button>
        ))}
      </div>

      <select
        aria-label="Filter by CDN"
        value={cdn}
        onChange={(e) => onChange("cdn", e.target.value)}
        className="rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs"
      >
        <option value="">All CDNs</option>
        <option value="cdn-a">cdn-a</option>
        <option value="cdn-b">cdn-b</option>
        <option value="cdn-c">cdn-c</option>
      </select>

      <select
        aria-label="Filter by Device"
        value={device_type}
        onChange={(e) => onChange("device_type", e.target.value)}
        className="rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs"
      >
        <option value="">All Devices</option>
        <option value="desktop">desktop</option>
        <option value="mobile">mobile</option>
        <option value="tablet">tablet</option>
        <option value="smart_tv">smart_tv</option>
        <option value="console">console</option>
      </select>

      <select
        aria-label="Filter by Region"
        value={region}
        onChange={(e) => onChange("region", e.target.value)}
        className="rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs"
      >
        <option value="">All Regions</option>
        <option value="us-east">us-east</option>
        <option value="us-west">us-west</option>
        <option value="eu-west">eu-west</option>
        <option value="eu-central">eu-central</option>
        <option value="ap-south">ap-south</option>
      </select>

      <select
        aria-label="Filter by Connection"
        value={connection_type}
        onChange={(e) => onChange("connection_type", e.target.value)}
        className="rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs"
      >
        <option value="">All Connections</option>
        <option value="ethernet">ethernet</option>
        <option value="wifi">wifi</option>
        <option value="5g">5g</option>
        <option value="4g">4g</option>
        <option value="3g">3g</option>
      </select>

      <select
        aria-label="Filter by Player Version"
        value={player_version}
        onChange={(e) => onChange("player_version", e.target.value)}
        className="rounded-lg border border-slate-200 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs"
      >
        <option value="">All Player Versions</option>
        <option value="2.3.1">2.3.1</option>
        <option value="2.4.0">2.4.0</option>
        <option value="1.5.0">1.5.0</option>
      </select>

      <button
        type="button"
        onClick={onReset}
        className="ml-auto inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
      >
        <RotateCcw className="h-3.5 w-3.5" />
        Reset
      </button>
    </div>
  );
}
