import { useMemo } from "react";
import { useSearchParams } from "react-router-dom";

export type TimeRangeKey = "15m" | "1h" | "24h" | "7d";

const RANGE_MS: Record<TimeRangeKey, number> = {
  "15m": 15 * 60 * 1000,
  "1h": 60 * 60 * 1000,
  "24h": 24 * 60 * 60 * 1000,
  "7d": 7 * 24 * 60 * 60 * 1000,
};

export function useQueryFilters() {
  const [searchParams, setSearchParams] = useSearchParams();

  const range = (searchParams.get("range") as TimeRangeKey) || "1h";
  const cdn = searchParams.get("cdn") || "";
  const device_type = searchParams.get("device_type") || "";
  const region = searchParams.get("region") || "";
  const connection_type = searchParams.get("connection_type") || "";
  const player_version = searchParams.get("player_version") || "";
  const video_id = searchParams.get("video_id") || "";

  const apiParams = useMemo(() => {
    const now = new Date();
    const from = new Date(now.getTime() - (RANGE_MS[range] || RANGE_MS["1h"]));
    return {
      from: from.toISOString(),
      to: now.toISOString(),
      cdn: cdn || undefined,
      device_type: device_type || undefined,
      region: region || undefined,
      connection_type: connection_type || undefined,
      player_version: player_version || undefined,
      video_id: video_id || undefined,
    };
  }, [range, cdn, device_type, region, connection_type, player_version, video_id]);

  const setFilter = (key: string, value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(key, value);
    else next.delete(key);
    setSearchParams(next, { replace: true });
  };

  const clearFilters = () => {
    const next = new URLSearchParams();
    if (range !== "1h") next.set("range", range);
    setSearchParams(next, { replace: true });
  };

  return {
    range,
    cdn,
    device_type,
    region,
    connection_type,
    player_version,
    video_id,
    apiParams,
    setFilter,
    clearFilters,
  };
}
