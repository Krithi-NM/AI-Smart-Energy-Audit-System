"""Reproducible, explicitly synthetic household energy data."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class ApplianceProfile:
    category: str
    rated_power_w: float
    standby_power_w: float
    start_hour: int
    end_hour: int
    cycle_minutes: int = 0


PROFILES = (
    ApplianceProfile("refrigerator", 150, 8, 0, 24, 20),
    ApplianceProfile("air_conditioner", 1500, 3, 13, 23, 45),
    ApplianceProfile("ceiling_fan", 70, 1, 7, 23),
    ApplianceProfile("lighting", 60, 1, 18, 23),
    ApplianceProfile("washing_machine", 500, 1, 9, 20, 45),
    ApplianceProfile("water_heater", 1800, 1, 6, 9, 30),
    ApplianceProfile("television", 110, 2, 18, 23),
    ApplianceProfile("computer", 180, 3, 9, 22),
    ApplianceProfile("microwave", 1100, 2, 7, 21, 15),
    ApplianceProfile("other_load", 250, 5, 8, 22),
)


def generate_dataset(
    days: int = 30,
    interval_minutes: int = 15,
    household_count: int = 2,
    seed: int = 42,
    start: str | pd.Timestamp = "2025-01-01",
    missing_rate: float = 0.002,
    interruption_rate: float = 0.001,
    anomaly_rate: float = 0.002,
) -> pd.DataFrame:
    """Generate appliance-level synthetic readings with interval energy in kWh."""
    if days < 1 or household_count < 1 or interval_minutes not in (1, 5, 15, 60):
        raise ValueError("days and household_count must be positive; interval must be 1, 5, 15, or 60")
    for name, value in (("missing_rate", missing_rate), ("interruption_rate", interruption_rate), ("anomaly_rate", anomaly_rate)):
        if not 0 <= value < 1:
            raise ValueError(f"{name} must be in [0, 1)")

    rng = np.random.default_rng(seed)
    timestamps = pd.date_range(start=start, periods=days * 24 * 60 // interval_minutes, freq=f"{interval_minutes}min", tz="UTC")
    rows: list[dict] = []
    interval_hours = interval_minutes / 60

    for home_index in range(household_count):
        device_id = f"SIM-HOME-{home_index + 1:03d}"
        occupancy_scale = float(rng.uniform(0.75, 1.25))
        seasonal_scale = float(rng.uniform(0.9, 1.15))
        for profile in PROFILES:
            appliance_id = f"{device_id}-{profile.category.upper()}"
            active = False
            cycle_remaining = 0
            previous = False
            for timestamp in timestamps:
                hour, weekday = timestamp.hour, timestamp.weekday()
                weekend = weekday >= 5
                home_awake = (6 <= hour < 9 or 17 <= hour < 23) if not weekend else (7 <= hour < 23)
                occupancy = home_awake and rng.random() < min(0.98, 0.85 * occupancy_scale)
                probability = 0.0
                if profile.start_hour <= hour < profile.end_hour and occupancy:
                    probability = 0.72 if weekend else 0.52
                    if profile.category in ("refrigerator", "other_load"):
                        probability = 1.0
                if profile.category == "refrigerator":
                    active = rng.random() < 0.45
                elif profile.cycle_minutes:
                    steps = max(1, profile.cycle_minutes // interval_minutes)
                    if cycle_remaining <= 0 and rng.random() < probability * min(1.0, interval_minutes / profile.cycle_minutes):
                        cycle_remaining = steps
                    active = cycle_remaining > 0
                    cycle_remaining = max(0, cycle_remaining - 1)
                else:
                    active = rng.random() < probability

                power = profile.rated_power_w * (seasonal_scale if profile.category == "air_conditioner" else 1.0) if active else profile.standby_power_w
                power *= float(rng.normal(1.0, 0.04))
                is_anomaly = False
                anomaly_type = None
                if rng.random() < anomaly_rate:
                    power *= float(rng.uniform(1.8, 3.0))
                    is_anomaly, anomaly_type = True, "synthetic_spike"
                if profile.category in ("television", "computer") and hour < 5 and power > profile.standby_power_w * 2:
                    if rng.random() < 0.02:
                        is_anomaly, anomaly_type = True, "overnight_usage"

                missing = rng.random() < missing_rate
                interruption = rng.random() < interruption_rate
                if missing or interruption:
                    continue
                power = max(0.0, power)
                rows.append({
                    "timestamp": timestamp,
                    "device_id": device_id,
                    "appliance_id": appliance_id,
                    "appliance_category": profile.category,
                    "voltage_v": None,
                    "current_a": None,
                    "power_w": power,
                    "energy_kwh": power / 1000 * interval_hours,
                    "interval_minutes": interval_minutes,
                    "operating": bool(active),
                    "occupancy": bool(occupancy),
                    "weekday": weekday,
                    "hour": hour,
                    "weekend": bool(weekend),
                    "scenario_id": f"household-{home_index + 1}",
                    "source": "simulated",
                    "is_anomaly": is_anomaly,
                    "anomaly_type": anomaly_type,
                    "communication_gap": False,
                    "previous_operating": previous,
                })
                previous = active

    frame = pd.DataFrame.from_records(rows)
    if frame.empty:
        raise ValueError("Generation produced no readings; check the input rates")
    return frame.sort_values(["timestamp", "device_id", "appliance_id"]).reset_index(drop=True)


def write_dataset(path: str, **kwargs) -> pd.DataFrame:
    frame = generate_dataset(**kwargs)
    frame.to_csv(path, index=False)
    return frame


if __name__ == "__main__":
    from pathlib import Path

    output = Path(__file__).resolve().parents[2] / "datasets" / "synthetic_energy.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    data = write_dataset(str(output))
    print(f"Wrote {len(data):,} explicitly synthetic readings to {output}")
