export type DeviceType = "desktop" | "mobile" | "tablet" | "smart_tv" | "console";
export type ConnectionType = "wifi" | "4g" | "5g" | "3g" | "ethernet";

export type EventType =
  | "session_start"
  | "play_requested"
  | "first_frame"
  | "buffer_start"
  | "buffer_end"
  | "bitrate_change"
  | "pause"
  | "resume"
  | "seek_start"
  | "seek_end"
  | "error"
  | "heartbeat"
  | "session_end";

export interface EventContext {
  device_type: DeviceType;
  os: string;
  os_version: string;
  browser: string;
  browser_version: string;
  player_name: string;
  player_version: string;
  cdn: string;
  region: string;
  country: string;
  isp: string;
  connection_type: ConnectionType;
}

export interface PlaybackEvent {
  event_id: string;
  schema_version: 1;
  event_type: EventType;
  session_id: string;
  viewer_id: string;
  video_id: string;
  client_ts: number;
  seq: number;
  playhead_ms: number;
  context: EventContext;
  payload: Record<string, unknown>;
}

export interface StreamPulseConfig {
  endpointUrl: string;
  apiKey: string;
  viewerId: string;
  videoId: string;
  context: Partial<EventContext>;
  batchSize?: number;
  flushIntervalMs?: number;
  heartbeatIntervalMs?: number;
  maxRetries?: number;
  onBatchSent?: (accepted: number, rejected: number) => void;
  onError?: (err: unknown) => void;
}
