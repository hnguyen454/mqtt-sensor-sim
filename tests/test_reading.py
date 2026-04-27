"""Sanity tests for the reading generator. No broker required."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sim import SensorConfig, make_reading


def test_reading_has_required_fields() -> None:
    cfg = SensorConfig(device_id="test-01")
    r = make_reading(cfg, now=1700000000.0)
    assert {"device_id", "ts", "temp_c", "humidity_pct"} <= r.keys()
    assert r["device_id"] == "test-01"
    assert r["ts"] == 1700000000


def test_humidity_clamped_to_valid_range() -> None:
    cfg = SensorConfig(device_id="x", base_humidity_pct=0.0,
                       humidity_amplitude_pct=100.0, noise_sigma=10.0)
    for t in range(0, 86400, 600):
        r = make_reading(cfg, float(t))
        assert 0.0 <= r["humidity_pct"] <= 100.0


def test_temp_within_plausible_envelope() -> None:
    cfg = SensorConfig(device_id="x", base_temp_c=25.0,
                       temp_amplitude_c=5.0, noise_sigma=0.3)
    for t in range(0, 86400, 600):
        r = make_reading(cfg, float(t))
        # base ± amplitude ± a few sigma
        assert 18.0 < r["temp_c"] < 32.0


if __name__ == "__main__":
    test_reading_has_required_fields()
    test_humidity_clamped_to_valid_range()
    test_temp_within_plausible_envelope()
    print("ALL TESTS PASSED")
