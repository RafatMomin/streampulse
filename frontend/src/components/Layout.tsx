import { useEffect, useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Clock,
  ExternalLink,
  Gauge,
  Moon,
  PlayCircle,
  Radio,
  Search,
  ShieldAlert,
  Sun,
} from "lucide-react";
import { GRAFANA_URL } from "../api/client";
import { getLocalTimezone } from "../lib/format";

const NAV_ITEMS = [
  { to: "/", label: "Live Overview", icon: Radio },
  { to: "/explore", label: "Explore", icon: BarChart3 },
  { to: "/quality", label: "Quality", icon: Gauge },
  { to: "/errors", label: "Errors", icon: ShieldAlert },
  { to: "/sessions", label: "Sessions", icon: Search },
  { to: "/alerts", label: "Alerts", icon: AlertTriangle },
  { to: "/demo", label: "Demo Player", icon: PlayCircle },
];

export function Layout({ children }: { children: ReactNode }) {
  const [dark, setDark] = useState(true);
  const tz = getLocalTimezone();

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100 flex flex-col md:flex-row">
      <aside className="w-full md:w-60 shrink-0 border-b md:border-b-0 md:border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 flex flex-col">
        <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center gap-2.5">
          <Activity className="h-6 w-6 text-sky-500" />
          <div>
            <div className="font-bold tracking-tight text-base">StreamPulse</div>
            <div className="text-[11px] text-slate-500 dark:text-slate-400">
              Video QoE Analytics
            </div>
          </div>
        </div>

        <nav className="flex md:flex-col gap-1 p-3 overflow-x-auto">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium whitespace-nowrap transition-colors ${
                  isActive
                    ? "bg-sky-500/15 text-sky-600 dark:text-sky-400"
                    : "text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/70"
                }`
              }
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/50 backdrop-blur px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
            <Clock className="h-3.5 w-3.5" />
            <span>TZ: {tz}</span>
          </div>
          <div className="flex items-center gap-3">
            <a
              href={GRAFANA_URL}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              <span>Grafana NOC</span>
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
            <button
              type="button"
              onClick={() => setDark((d) => !d)}
              aria-label="Toggle color theme"
              className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              {dark ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </header>

        <main className="flex-1 p-6 max-w-[1440px] w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
