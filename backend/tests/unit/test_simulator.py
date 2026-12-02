"""Unit tests for simulator ABR ladder, personas, and scenario YAML configs."""

import random

import yaml

from simulator.abr import ABR_LADDER, select_rendition
from simulator.personas import sample_persona
from simulator.runner import SCENARIOS_DIR, FaultSpec, scale_fault_windows


def test_abr_steps_down_on_low_bandwidth() -> None:
    idx = select_rendition(bandwidth_kbps=800.0, current_idx=4, buffer_len_ms=10000)
    assert ABR_LADDER[idx].bitrate_kbps <= 800


def test_abr_steps_up_gradually() -> None:
    idx = select_rendition(bandwidth_kbps=25000.0, current_idx=1, buffer_len_ms=15000)
    assert idx == 2  # at most +1 step per decision


def test_sample_persona_has_valid_pairings() -> None:
    rng = random.Random(123)
    for _ in range(50):
        p = sample_persona(rng)
        assert p["cdn"] in ("cdn-a", "cdn-b", "cdn-c")
        device = p["device"]
        if device.browser == "Safari":  # type: ignore[attr-defined]
            assert device.os in ("macOS", "iOS", "iPadOS")  # type: ignore[attr-defined]


def test_all_scenario_yamls_valid() -> None:
    # Use the simulator's own constant: the repo and container layouts differ, so counting
    # parent directories from this file breaks inside the API image.
    scenarios_dir = SCENARIOS_DIR
    names = {p.stem for p in scenarios_dir.glob("*.yaml")}
    expected = {
        "baseline",
        "peak_traffic",
        "cdn_b_degradation",
        "mobile_3g_congestion",
        "drm_outage",
        "new_player_version_regression",
    }
    assert expected.issubset(names)
    for path in scenarios_dir.glob("*.yaml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert "name" in data
        assert "default_viewers" in data


def test_fault_windows_are_compressed_for_short_runs() -> None:
    fault = FaultSpec(id="f", start_sec=60, end_sec=210, match={"cdn": "cdn-b"})
    scale_fault_windows([fault], run_seconds=120, design_seconds=300)
    assert (fault.start_sec, fault.end_sec) == (24.0, 84.0)
    assert fault.applies_to({"cdn": "cdn-b"}, 30.0)
    assert not fault.applies_to({"cdn": "cdn-a"}, 30.0)


def test_fault_windows_unchanged_for_full_length_runs() -> None:
    fault = FaultSpec(id="f", start_sec=60, end_sec=210, match={})
    scale_fault_windows([fault], run_seconds=300, design_seconds=300)
    assert (fault.start_sec, fault.end_sec) == (60, 210)
