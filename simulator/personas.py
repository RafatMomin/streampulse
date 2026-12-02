"""Weighted viewer personas, device/OS/browser pairings, and connection profiles."""

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class DeviceProfile:
    """Realistic device/OS/browser/player combination."""

    device_type: str
    os: str
    os_version: str
    browser: str
    browser_version: str
    player_name: str
    weight: float


@dataclass(frozen=True)
class ConnectionProfile:
    """Network throughput and reliability profile."""

    connection_type: str
    bw_mean_kbps: float
    bw_std_kbps: float
    latency_ms: float
    packet_loss_prob: float
    weight: float


DEVICE_PROFILES: list[DeviceProfile] = [
    DeviceProfile("desktop", "Windows", "11", "Chrome", "130.0", "hls.js", 0.28),
    DeviceProfile("desktop", "Windows", "11", "Edge", "130.0", "hls.js", 0.08),
    DeviceProfile("desktop", "macOS", "14.6", "Safari", "17.6", "hls.js", 0.12),
    DeviceProfile("desktop", "macOS", "14.6", "Chrome", "130.0", "hls.js", 0.07),
    DeviceProfile("desktop", "Linux", "6.8", "Firefox", "131.0", "hls.js", 0.04),
    DeviceProfile("mobile", "iOS", "18.0", "Safari", "18.0", "avplayer", 0.16),
    DeviceProfile("mobile", "Android", "14", "Chrome", "130.0", "exoplayer", 0.14),
    DeviceProfile("tablet", "iPadOS", "18.0", "Safari", "18.0", "avplayer", 0.04),
    DeviceProfile("smart_tv", "Tizen", "7.0", "SamsungTV", "7.0", "shaka", 0.05),
    DeviceProfile("console", "PlayStation", "5.0", "PS5Media", "5.0", "shaka", 0.02),
]

CONNECTION_PROFILES: list[ConnectionProfile] = [
    ConnectionProfile("ethernet", 25000.0, 4000.0, 18.0, 0.0005, 0.25),
    ConnectionProfile("wifi", 12000.0, 3500.0, 30.0, 0.002, 0.42),
    ConnectionProfile("5g", 16000.0, 5000.0, 28.0, 0.003, 0.14),
    ConnectionProfile("4g", 5500.0, 2200.0, 55.0, 0.008, 0.14),
    ConnectionProfile("3g", 1100.0, 450.0, 140.0, 0.025, 0.05),
]

CDNS: list[tuple[str, float]] = [("cdn-a", 0.45), ("cdn-b", 0.35), ("cdn-c", 0.20)]

REGIONS: list[tuple[str, str, str, float]] = [
    ("us-east", "US", "Comcast", 0.30),
    ("us-west", "US", "AT&T", 0.22),
    ("eu-west", "GB", "BT", 0.18),
    ("eu-central", "DE", "DeutscheTelekom", 0.15),
    ("ap-south", "IN", "Jio", 0.15),
]

PLAYER_VERSIONS: list[tuple[str, float]] = [("2.3.1", 0.80), ("2.4.0", 0.20)]
VIDEOS: list[str] = [
    "live-sports-01",
    "vod-movie-4k-02",
    "vod-series-ep12",
    "live-news-24h",
    "vod-doc-nature",
]


def pick_weighted(items: list[tuple[str, float]], rng: random.Random) -> str:
    """Pick an item from (value, weight) tuples."""
    vals = [x[0] for x in items]
    weights = [x[1] for x in items]
    return rng.choices(vals, weights=weights, k=1)[0]


def sample_persona(rng: random.Random) -> dict[str, object]:
    """Sample a realistic viewer persona and network profile."""
    device = rng.choices(DEVICE_PROFILES, weights=[d.weight for d in DEVICE_PROFILES], k=1)[0]
    conn = rng.choices(
        CONNECTION_PROFILES, weights=[c.weight for c in CONNECTION_PROFILES], k=1
    )[0]
    cdn = pick_weighted(CDNS, rng)
    reg = rng.choices(REGIONS, weights=[r[3] for r in REGIONS], k=1)[0]
    player_ver = pick_weighted(PLAYER_VERSIONS, rng)
    video_id = rng.choice(VIDEOS)

    return {
        "device": device,
        "connection": conn,
        "cdn": cdn,
        "region": reg[0],
        "country": reg[1],
        "isp": reg[2],
        "player_version": player_ver,
        "video_id": video_id,
    }
