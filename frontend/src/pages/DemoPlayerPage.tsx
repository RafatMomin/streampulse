import { useEffect, useRef, useState } from "react";
import Hls from "hls.js";
import { Info } from "lucide-react";
import { StreamPulseSDK } from "../../../packages/player-sdk/src/index";
import { API_BASE_URL, INGEST_API_KEY } from "../api/client";

const TEST_STREAM_URL = "https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8";

export function DemoPlayerPage() {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [sessionId, setSessionId] = useState<string>("");
  const [logs, setLogs] = useState<string[]>([]);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    const appendLog = (msg: string) => {
      setLogs((prev) => [`[${new Date().toLocaleTimeString()}] ${msg}`, ...prev.slice(0, 29)]);
    };

    const sdk = new StreamPulseSDK({
      endpointUrl: API_BASE_URL,
      apiKey: INGEST_API_KEY,
      viewerId: "demo-browser-viewer",
      videoId: "mux-big-buck-bunny",
      context: {
        device_type: "desktop",
        player_name: "hls.js",
        player_version: Hls.version || "1.5.0",
        cdn: "cdn-a",
        region: "us-east",
      },
      onBatchSent: (accepted, rejected) => {
        appendLog(`Batch sent -> accepted=${accepted}, rejected=${rejected}`);
      },
      onError: (err) => {
        appendLog(`Ingest error -> ${String(err)}`);
      },
    });
    setSessionId(sdk.getSessionId());
    const detachVideo = sdk.attachVideoElement(video);

    let hls: Hls | null = null;
    if (Hls.isSupported()) {
      hls = new Hls();
      hls.loadSource(TEST_STREAM_URL);
      hls.attachMedia(video);
      let prevBitrate = 0;
      hls.on(Hls.Events.LEVEL_SWITCHED, (_event, data) => {
        const lvl = hls?.levels[data.level];
        if (lvl) {
          const kbps = Math.round(lvl.bitrate / 1000);
          sdk.recordBitrateSwitch(
            prevBitrate,
            kbps,
            lvl.width,
            lvl.height,
            30,
            kbps >= prevBitrate ? "abr_up" : "abr_down",
          );
          appendLog(`ABR switch -> ${kbps} kbps (${lvl.width}x${lvl.height})`);
          prevBitrate = kbps;
        }
      });
      hls.on(Hls.Events.ERROR, (_event, data) => {
        sdk.track("error", {
          code: data.fatal ? "MANIFEST_PARSE_ERR" : "NET_TIMEOUT",
          message: `${data.type}: ${data.details}`,
          fatal: data.fatal,
        });
        appendLog(`HLS error (fatal=${data.fatal}): ${data.details}`);
      });
    } else if (video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = TEST_STREAM_URL;
    }

    return () => {
      detachVideo();
      hls?.destroy();
    };
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight">Real HLS.js Player Demo</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Live hls.js playback instrumented with{" "}
          <code className="font-mono">@streampulse/player-sdk</code>
        </p>
      </div>

      <div className="rounded-xl border border-sky-500/30 bg-sky-500/10 p-4 flex items-start gap-3 text-xs text-sky-800 dark:text-sky-200">
        <Info className="h-4 w-4 shrink-0 mt-0.5" />
        <div>
          <strong>Throttle Test:</strong> Open Chrome DevTools → Network → set throttling to{" "}
          <em>Slow 3G</em> while playing. You will see ABR step-downs and{" "}
          <code className="font-mono">buffer_start (reason=&quot;stall&quot;)</code> events appear
          in the Live Overview and Sessions timeline (<span className="font-mono">{sessionId}</span>
          ).
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-black overflow-hidden">
          <video ref={videoRef} controls className="w-full aspect-video" />
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 flex flex-col">
          <h2 className="text-sm font-semibold mb-2">SDK Telemetry Log</h2>
          <div className="text-[11px] font-mono text-slate-500 mb-2">Session: {sessionId}</div>
          <div className="flex-1 max-h-72 overflow-y-auto space-y-1 text-[11px] font-mono">
            {logs.length === 0 ? (
              <div className="text-slate-400">Press Play to start emitting QoE events...</div>
            ) : (
              logs.map((line, i) => (
                <div key={i} className="text-slate-600 dark:text-slate-300">
                  {line}
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
