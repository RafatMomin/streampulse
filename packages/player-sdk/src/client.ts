import type { EventContext, EventType, PlaybackEvent, StreamPulseConfig } from "./types";

function generateUuid(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

function detectContext(overrides: Partial<EventContext>): EventContext {
  const ua = typeof navigator !== "undefined" ? navigator.userAgent : "";
  const isMobile = /Mobi|Android|iPhone/i.test(ua);
  return {
    device_type: overrides.device_type ?? (isMobile ? "mobile" : "desktop"),
    os: overrides.os ?? "unknown",
    os_version: overrides.os_version ?? "0",
    browser: overrides.browser ?? "unknown",
    browser_version: overrides.browser_version ?? "0",
    player_name: overrides.player_name ?? "hls.js",
    player_version: overrides.player_version ?? "1.5.0",
    cdn: overrides.cdn ?? "cdn-a",
    region: overrides.region ?? "us-east",
    country: overrides.country ?? "XX",
    isp: overrides.isp ?? "WebViewer",
    connection_type: overrides.connection_type ?? "wifi",
  };
}

export class StreamPulseSDK {
  private readonly config: Required<
    Pick<StreamPulseConfig, "endpointUrl" | "apiKey" | "viewerId" | "videoId" | "batchSize" | "flushIntervalMs" | "heartbeatIntervalMs" | "maxRetries">
  > & {
    onBatchSent?: (accepted: number, rejected: number) => void;
    onError?: (err: unknown) => void;
  };
  private readonly context: EventContext;
  private readonly sessionId: string;
  private seq = 0;
  private queue: PlaybackEvent[] = [];
  private flushTimer: ReturnType<typeof setInterval> | null = null;
  private heartbeatTimer: ReturnType<typeof setInterval> | null = null;
  private currentPlayheadMs = 0;
  private currentBitrateKbps = 0;
  private currentWidth = 0;
  private currentHeight = 0;
  private isPlaying = false;
  private hasFirstFrame = false;

  constructor(config: StreamPulseConfig) {
    this.config = {
      endpointUrl: config.endpointUrl.replace(/\/$/, ""),
      apiKey: config.apiKey,
      viewerId: config.viewerId,
      videoId: config.videoId,
      batchSize: config.batchSize ?? 10,
      flushIntervalMs: config.flushIntervalMs ?? 2000,
      heartbeatIntervalMs: config.heartbeatIntervalMs ?? 10000,
      maxRetries: config.maxRetries ?? 3,
      onBatchSent: config.onBatchSent,
      onError: config.onError,
    };
    this.context = detectContext(config.context);
    this.sessionId = generateUuid();
    this.flushTimer = setInterval(() => {
      void this.flush();
    }, this.config.flushIntervalMs);
  }

  getSessionId(): string {
    return this.sessionId;
  }

  setPlayheadMs(ms: number): void {
    this.currentPlayheadMs = Math.max(0, Math.round(ms));
  }

  track(eventType: EventType, payload: Record<string, unknown> = {}): void {
    const event: PlaybackEvent = {
      event_id: generateUuid(),
      schema_version: 1,
      event_type: eventType,
      session_id: this.sessionId,
      viewer_id: this.config.viewerId,
      video_id: this.config.videoId,
      client_ts: Date.now(),
      seq: this.seq++,
      playhead_ms: this.currentPlayheadMs,
      context: this.context,
      payload,
    };
    this.queue.push(event);
    if (this.queue.length >= this.config.batchSize) {
      void this.flush();
    }
  }

  attachVideoElement(video: HTMLVideoElement): () => void {
    let isBuffering = false;
    let bufferReason: "initial" | "seek" | "stall" = "initial";
    let seeking = false;

    this.track("session_start", { autoplay: video.autoplay });

    const onPlay = () => {
      this.setPlayheadMs(video.currentTime * 1000);
      if (!this.hasFirstFrame) {
        this.track("play_requested", {});
        isBuffering = true;
        bufferReason = "initial";
        this.track("buffer_start", { reason: "initial" });
      } else {
        this.track("resume", {});
      }
    };

    const onPlaying = () => {
      this.setPlayheadMs(video.currentTime * 1000);
      this.isPlaying = true;
      if (isBuffering) {
        isBuffering = false;
        this.track("buffer_end", {});
      }
      if (!this.hasFirstFrame) {
        this.hasFirstFrame = true;
        this.track("first_frame", {});
      }
    };

    const onWaiting = () => {
      this.setPlayheadMs(video.currentTime * 1000);
      if (!isBuffering) {
        isBuffering = true;
        bufferReason = !this.hasFirstFrame ? "initial" : seeking ? "seek" : "stall";
        this.track("buffer_start", { reason: bufferReason });
      }
    };

    const onPause = () => {
      this.setPlayheadMs(video.currentTime * 1000);
      this.isPlaying = false;
      if (!video.ended) {
        this.track("pause", {});
      }
    };

    const onSeeking = () => {
      seeking = true;
      this.track("seek_start", { from_ms: this.currentPlayheadMs });
    };

    const onSeeked = () => {
      seeking = false;
      this.setPlayheadMs(video.currentTime * 1000);
      this.track("seek_end", { to_ms: this.currentPlayheadMs });
    };

    const onEnded = () => {
      this.isPlaying = false;
      this.track("session_end", { reason: "completed" });
      void this.flush(true);
    };

    const onError = () => {
      this.track("error", {
        code: "PLAYER_INTERNAL_ERR",
        message: video.error?.message || "HTMLVideoElement error",
        fatal: true,
      });
    };

    video.addEventListener("play", onPlay);
    video.addEventListener("playing", onPlaying);
    video.addEventListener("waiting", onWaiting);
    video.addEventListener("pause", onPause);
    video.addEventListener("seeking", onSeeking);
    video.addEventListener("seeked", onSeeked);
    video.addEventListener("ended", onEnded);
    video.addEventListener("error", onError);

    this.heartbeatTimer = setInterval(() => {
      if (!this.isPlaying && !this.hasFirstFrame) return;
      this.setPlayheadMs(video.currentTime * 1000);
      const buffered = video.buffered;
      const bufLenMs =
        buffered.length > 0
          ? Math.max(0, Math.round((buffered.end(buffered.length - 1) - video.currentTime) * 1000))
          : 0;
      const quality = video.getVideoPlaybackQuality?.();
      this.track("heartbeat", {
        bitrate_kbps: this.currentBitrateKbps,
        width: this.currentWidth || video.videoWidth || 0,
        height: this.currentHeight || video.videoHeight || 0,
        dropped_frames: quality?.droppedVideoFrames ?? 0,
        buffer_len_ms: bufLenMs,
        bandwidth_estimate_kbps: this.currentBitrateKbps,
      });
    }, this.config.heartbeatIntervalMs);

    return () => {
      video.removeEventListener("play", onPlay);
      video.removeEventListener("playing", onPlaying);
      video.removeEventListener("waiting", onWaiting);
      video.removeEventListener("pause", onPause);
      video.removeEventListener("seeking", onSeeking);
      video.removeEventListener("seeked", onSeeked);
      video.removeEventListener("ended", onEnded);
      video.removeEventListener("error", onError);
      this.destroy();
    };
  }

  recordBitrateSwitch(
    fromKbps: number,
    toKbps: number,
    width: number,
    height: number,
    fps = 30,
    reason: "abr_up" | "abr_down" | "manual" = "abr_up",
  ): void {
    this.currentBitrateKbps = toKbps;
    this.currentWidth = width;
    this.currentHeight = height;
    this.track("bitrate_change", {
      from_kbps: fromKbps,
      to_kbps: toKbps,
      width,
      height,
      fps,
      reason,
    });
  }

  async flush(keepalive = false): Promise<void> {
    if (this.queue.length === 0) return;
    const batch = this.queue.splice(0, 500);
    const url = `${this.config.endpointUrl}/v1/events/batch`;

    for (let attempt = 0; attempt <= this.config.maxRetries; attempt++) {
      try {
        const res = await fetch(url, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-API-Key": this.config.apiKey,
          },
          body: JSON.stringify({ events: batch }),
          keepalive,
        });
        if (!res.ok) {
          throw new Error(`Ingest HTTP ${res.status}`);
        }
        const data = (await res.json()) as { accepted: number; rejected: number };
        this.config.onBatchSent?.(data.accepted, data.rejected);
        return;
      } catch (err) {
        if (attempt === this.config.maxRetries) {
          this.config.onError?.(err);
          return;
        }
        await new Promise((r) => setTimeout(r, 250 * 2 ** attempt));
      }
    }
  }

  destroy(): void {
    if (this.flushTimer) clearInterval(this.flushTimer);
    if (this.heartbeatTimer) clearInterval(this.heartbeatTimer);
    this.flushTimer = null;
    this.heartbeatTimer = null;
    if (this.hasFirstFrame) {
      this.track("session_end", { reason: "user_exit" });
    }
    void this.flush(true);
  }
}
