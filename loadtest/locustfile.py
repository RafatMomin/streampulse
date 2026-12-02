"""Locust load test for StreamPulse ingestion and query endpoints."""

import os
import random
import time
import uuid

from locust import HttpUser, between, task

API_KEY = os.getenv("INGEST_API_KEY", "sp_ingest_dev_key_change_me")
CDNS = ["cdn-a", "cdn-b", "cdn-c"]
DEVICES = ["desktop", "mobile", "tablet", "smart_tv"]
REGIONS = ["us-east", "us-west", "eu-west", "ap-south"]


def _make_batch(size: int = 100) -> dict[str, object]:
    now_ms = int(time.time() * 1000)
    session_id = str(uuid.uuid4())
    events = []
    for seq in range(size):
        events.append(
            {
                "event_id": str(uuid.uuid4()),
                "schema_version": 1,
                "event_type": "heartbeat" if seq > 0 else "session_start",
                "session_id": session_id,
                "viewer_id": f"load-{random.randint(1, 5000)}",
                "video_id": "load-test-stream",
                "client_ts": now_ms - random.randint(10, 200),
                "seq": seq,
                "playhead_ms": seq * 10000,
                "context": {
                    "device_type": random.choice(DEVICES),
                    "os": "Windows",
                    "os_version": "11",
                    "browser": "Chrome",
                    "browser_version": "130.0",
                    "player_name": "hls.js",
                    "player_version": "2.3.1",
                    "cdn": random.choice(CDNS),
                    "region": random.choice(REGIONS),
                    "country": "US",
                    "isp": "LoadISP",
                    "connection_type": "wifi",
                },
                "payload": (
                    {"autoplay": True}
                    if seq == 0
                    else {
                        "bitrate_kbps": 4300,
                        "width": 1920,
                        "height": 1080,
                        "dropped_frames": 0,
                        "buffer_len_ms": 12000,
                        "bandwidth_estimate_kbps": 10000,
                    }
                ),
            }
        )
    return {"events": events}


class IngestUser(HttpUser):
    """Simulates SDKs pushing 100-event batches at high concurrency."""

    wait_time = between(0.05, 0.2)
    weight = 5

    @task
    def post_batch(self) -> None:
        self.client.post(
            "/v1/events/batch",
            headers={"X-API-Key": API_KEY},
            json=_make_batch(100),
            name="/v1/events/batch (100 events)",
        )


class DashboardQueryUser(HttpUser):
    """Simulates dashboard users querying overview and timeseries."""

    wait_time = between(1.0, 2.0)
    weight = 1

    @task
    def get_overview(self) -> None:
        self.client.get("/v1/metrics/overview", name="/v1/metrics/overview")

    @task
    def get_timeseries(self) -> None:
        self.client.get(
            "/v1/metrics/timeseries?metric=qoe_score_avg&interval=1m&group_by=cdn",
            name="/v1/metrics/timeseries",
        )
