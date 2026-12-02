"""Throughput-based Adaptive Bitrate (ABR) ladder and selector."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Rendition:
    """Single ABR ladder rendition."""

    bitrate_kbps: int
    width: int
    height: int
    label: str
    fps: float = 30.0


ABR_LADDER: list[Rendition] = [
    Rendition(235, 426, 240, "240p"),
    Rendition(750, 640, 360, "360p"),
    Rendition(1750, 854, 480, "480p"),
    Rendition(3000, 1280, 720, "720p"),
    Rendition(4300, 1920, 1080, "1080p"),
    Rendition(5800, 2560, 1440, "1440p"),
    Rendition(8000, 3840, 2160, "2160p", 60.0),
]


def select_rendition(
    bandwidth_kbps: float,
    current_idx: int,
    buffer_len_ms: int,
) -> int:
    """Select next ABR ladder index using throughput with safety factor and buffer hysteresis."""
    safety = 0.72 if buffer_len_ms < 8000 else 0.80
    target_kbps = bandwidth_kbps * safety

    best_idx = 0
    for idx, rendition in enumerate(ABR_LADDER):
        if rendition.bitrate_kbps <= target_kbps:
            best_idx = idx

    # Avoid aggressive step-ups if buffer is low
    if best_idx > current_idx and buffer_len_ms < 6000:
        return current_idx
    if best_idx > current_idx + 1:
        return current_idx + 1
    return best_idx
