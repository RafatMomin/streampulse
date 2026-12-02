export const PALETTE = [
  "#0ea5e9", // sky
  "#e69f00", // amber (Okabe-Ito)
  "#009e73", // bluish green
  "#cc79a7", // reddish purple
  "#d55e00", // vermilion
  "#56b4e9", // light blue
  "#f0e442", // yellow
] as const;

export function formatDurationMs(ms: number | null | undefined): string {
  if (ms == null || Number.isNaN(ms)) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

export function formatBitrate(kbps: number | null | undefined): string {
  if (kbps == null || Number.isNaN(kbps)) return "—";
  if (kbps < 1000) return `${Math.round(kbps)} kbps`;
  return `${(kbps / 1000).toFixed(2)} Mbps`;
}

export function formatPercent(ratio: number | null | undefined, decimals = 2): string {
  if (ratio == null || Number.isNaN(ratio)) return "—";
  return `${(ratio * 100).toFixed(decimals)}%`;
}

export function formatNumber(val: number | null | undefined, decimals = 0): string {
  if (val == null || Number.isNaN(val)) return "—";
  return val.toLocaleString(undefined, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function formatTimestamp(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function getLocalTimezone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
}
