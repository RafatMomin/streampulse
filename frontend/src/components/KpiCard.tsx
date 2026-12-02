import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { Line, LineChart, ResponsiveContainer } from "recharts";

interface KpiCardProps {
  title: string;
  value: string;
  deltaPct?: number | null;
  invertDelta?: boolean;
  sparkline?: number[];
  color?: string;
  subtitle?: string;
}

export function KpiCard({
  title,
  value,
  deltaPct,
  invertDelta = false,
  sparkline,
  color = "#0ea5e9",
  subtitle,
}: KpiCardProps) {
  const hasDelta = deltaPct != null && !Number.isNaN(deltaPct);
  const isPositive = (deltaPct ?? 0) > 0;
  const isGood = invertDelta ? !isPositive : isPositive;

  return (
    <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-sm flex flex-col justify-between gap-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-slate-500 dark:text-slate-400">{title}</span>
        {hasDelta && (
          <span
            className={`inline-flex items-center gap-0.5 text-xs font-medium px-1.5 py-0.5 rounded ${
              Math.abs(deltaPct) < 0.01
                ? "bg-slate-100 dark:bg-slate-800 text-slate-500"
                : isGood
                  ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
                  : "bg-amber-500/15 text-amber-600 dark:text-amber-400"
            }`}
          >
            {Math.abs(deltaPct) < 0.01 ? (
              <Minus className="h-3 w-3" />
            ) : isPositive ? (
              <ArrowUpRight className="h-3 w-3" />
            ) : (
              <ArrowDownRight className="h-3 w-3" />
            )}
            {Math.abs(deltaPct).toFixed(1)}%
          </span>
        )}
      </div>

      <div className="flex items-end justify-between gap-3">
        <div>
          <div className="text-2xl font-bold tracking-tight">{value}</div>
          {subtitle && (
            <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">{subtitle}</div>
          )}
        </div>
        {sparkline && sparkline.length > 1 && (
          <div className="w-20 h-9">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={sparkline.map((v, i) => ({ i, v }))}>
                <Line
                  type="monotone"
                  dataKey="v"
                  stroke={color}
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  );
}
