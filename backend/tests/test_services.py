import pandas as pd
import pytest

from app.analytics import integrate_energy
from app.ml import forecast_evaluate
from app.optimization import optimize_schedule
from app.synthetic import generate_dataset


def test_synthetic_generation_is_reproducible_and_labeled():
    first = generate_dataset(days=1, interval_minutes=60, seed=7)
    second = generate_dataset(days=1, interval_minutes=60, seed=7)
    pd.testing.assert_frame_equal(first, second)
    assert set(first.source) == {"simulated"}
    assert first.voltage_v.isna().all()
    assert first.current_a.isna().all()


def test_energy_integration_uses_actual_time_interval():
    readings = pd.DataFrame({
        "timestamp": pd.to_datetime(["2025-01-01T00:00:00Z", "2025-01-01T01:00:00Z"]),
        "power_w": [1000, 1000],
    })
    assert integrate_energy(readings) == pytest.approx(1.0)


def test_energy_integration_keeps_appliance_timelines_separate():
    readings = pd.DataFrame({
        "timestamp": pd.to_datetime([
            "2025-01-01T00:00:00Z",
            "2025-01-01T00:00:00Z",
            "2025-01-01T01:00:00Z",
            "2025-01-01T01:00:00Z",
        ]),
        "device_id": ["home", "home", "home", "home"],
        "appliance_id": ["fan", "heater", "fan", "heater"],
        "power_w": [1000, 1000, 1000, 1000],
    })
    assert integrate_energy(readings) == pytest.approx(2.0)


def test_optimizer_respects_window_and_reduces_tariff_cost():
    result = optimize_schedule(
        [{"appliance_id": "washer", "power_w": 1000, "duration_slots": 1, "earliest_start": 0, "latest_start": 2}],
        [1.0, 0.1, 0.1],
    )
    assert result["optimized_schedule"][0]["start_slot"] in (1, 2)
    assert result["cost_after"] < result["cost_before"]


def test_forecast_uses_chronological_split():
    timestamps = pd.date_range("2025-01-01", periods=100, freq="h", tz="UTC")
    readings = pd.DataFrame({"timestamp": timestamps, "power_w": [100 + i % 24 for i in range(100)]})
    result = forecast_evaluate(readings)
    assert result["split"]["method"] == "chronological"
    assert result["split"]["train_samples"] + result["split"]["test_samples"] == 99
    assert result["next_interval_power_w"] >= 0
    assert set(result["feature_importance"]) == {
        "current_power_w",
        "previous_power_w",
        "power_3_intervals_ago_w",
        "rolling_mean_4_w",
        "hour",
        "weekday",
        "weekend",
    }
