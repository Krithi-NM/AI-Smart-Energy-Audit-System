"""Unit-aware energy calculations for irregular time series."""

from __future__ import annotations

import pandas as pd


def clean_readings(readings: pd.DataFrame) -> pd.DataFrame:
    required = {"timestamp", "power_w"}
    missing = required - set(readings.columns)
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")
    frame = readings.copy()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
    frame["power_w"] = pd.to_numeric(frame["power_w"], errors="coerce")
    frame = frame.dropna(subset=["timestamp", "power_w"])
    frame = frame[frame["power_w"] >= 0]
    if "device_id" in frame and "appliance_id" in frame:
        frame = frame.drop_duplicates(["timestamp", "device_id", "appliance_id"], keep="last")
    else:
        frame = frame.drop_duplicates(["timestamp"], keep="last")
    return frame.sort_values("timestamp").reset_index(drop=True)


def _integrate_series(frame: pd.DataFrame) -> float:
    if len(frame) < 2:
        return 0.0
    seconds = frame["timestamp"].diff().dt.total_seconds().iloc[1:].to_numpy()
    values = frame["power_w"].to_numpy(dtype=float)
    elapsed_hours = seconds.clip(0, 3600) / 3600
    return float((((values[:-1] + values[1:]) / 2) * elapsed_hours).sum() / 1000)


def integrate_energy(readings: pd.DataFrame) -> float:
    """Integrate power per appliance timeline; return kWh."""
    frame = clean_readings(readings)
    identity = [column for column in ("device_id", "appliance_id") if column in frame]
    if identity:
        return float(sum(_integrate_series(group) for _, group in frame.groupby(identity, sort=False)))
    return _integrate_series(frame)


def _total_energy(frame: pd.DataFrame) -> float:
    if "energy_kwh" not in frame or frame["energy_kwh"].notna().all():
        return float(frame["energy_kwh"].sum()) if "energy_kwh" in frame else integrate_energy(frame)
    known = frame["energy_kwh"].notna()
    known_total = float(frame.loc[known, "energy_kwh"].sum())
    return known_total + integrate_energy(frame.loc[~known])


def summarize(readings: pd.DataFrame, tariff_per_kwh: float = 0.25) -> dict:
    if tariff_per_kwh < 0:
        raise ValueError("tariff_per_kwh cannot be negative")
    frame = clean_readings(readings)
    total_kwh = _total_energy(frame) if not frame.empty else 0.0
    if frame.empty:
        return {"reading_count": 0, "total_energy_kwh": 0.0, "estimated_cost": 0.0, "peak_power_w": 0.0, "average_power_w": 0.0, "baseload_w": 0.0, "by_appliance": {}}
    frame["period"] = frame["timestamp"].dt.floor("h")
    hourly = frame.groupby("period")["power_w"].mean()
    by_appliance = {}
    if "appliance_id" in frame:
        for appliance_id, group in frame.groupby("appliance_id"):
            by_appliance[str(appliance_id)] = _total_energy(group)
    return {
        "reading_count": int(len(frame)),
        "total_energy_kwh": total_kwh,
        "estimated_cost": total_kwh * tariff_per_kwh,
        "peak_power_w": float(frame["power_w"].max()),
        "average_power_w": float(frame["power_w"].mean()),
        "baseload_w": float(frame["power_w"].quantile(0.1)),
        "hourly_average_power_w": {ts.isoformat(): float(value) for ts, value in hourly.items()},
        "by_appliance": by_appliance,
        "assumption": "Energy is trapezoid-integrated between timestamped power samples; gaps over one hour are capped.",
    }
