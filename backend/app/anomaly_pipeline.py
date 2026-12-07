"""Persisted normal-baseline Isolation Forest and isolated software tests."""

from __future__ import annotations

import os
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score

FEATURES = [
    "power_w",
    "previous_power_w",
    "power_difference_w",
    "rolling_average_w",
    "rolling_standard_deviation_w",
    "operating_state",
    "expected_operating_schedule",
]
MIN_TRAINING_SAMPLES = 30


def _model_path() -> Path:
    configured = os.getenv("ANOMALY_MODEL_PATH")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[1] / "model_artifacts" / "isolation_forest.joblib"


def _normalized_frame(readings: pd.DataFrame) -> pd.DataFrame:
    frame = readings.copy()
    if frame.empty:
        return frame
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True, errors="coerce")
    frame["power_w"] = pd.to_numeric(frame["power_w"], errors="coerce")
    frame = frame.dropna(subset=["timestamp", "power_w"])
    frame = frame[frame["power_w"] >= 0].sort_values("timestamp").reset_index(drop=True)
    if "device_id" not in frame:
        frame["device_id"] = "unknown"
    if "appliance_id" not in frame:
        frame["appliance_id"] = "unknown"
    if "operating" not in frame:
        frame["operating"] = False
    return frame


def _schedule_profile(frame: pd.DataFrame) -> dict[str, list[int]]:
    profile: dict[str, list[int]] = {}
    if frame.empty:
        return profile
    times = frame["timestamp"].dt.hour
    for appliance_id, group in frame.assign(_hour=times).groupby("appliance_id"):
        active_hours = group.groupby("_hour")["operating"].mean()
        profile[str(appliance_id)] = [
            int(hour) for hour, ratio in active_hours.items() if float(ratio) >= 0.5
        ]
    return profile


def build_features(
    readings: pd.DataFrame,
    schedule: dict[str, list[int]] | None = None,
) -> pd.DataFrame:
    frame = _normalized_frame(readings)
    if frame.empty:
        return pd.DataFrame(columns=FEATURES)
    schedule = schedule or {}
    feature_rows: list[pd.DataFrame] = []
    for appliance_id, group in frame.groupby(["device_id", "appliance_id"], sort=False, dropna=False):
        group = group.sort_values("timestamp").copy()
        power = group["power_w"].astype(float)
        group["power_w"] = power
        history = power.iloc[:-1]
        group["previous_power_w"] = power.shift(1)
        group["power_difference_w"] = power.diff()
        group["rolling_average_w"] = history.rolling(window=5, min_periods=1).mean().reindex(power.index)
        group.loc[group.index[0], "rolling_average_w"] = power.iloc[0]
        group["rolling_standard_deviation_w"] = history.rolling(window=5, min_periods=2).std().reindex(power.index)
        first = group.index[0]
        group.loc[first, "previous_power_w"] = power.iloc[0]
        group.loc[first, "power_difference_w"] = 0.0
        group.loc[first, "rolling_average_w"] = power.iloc[0]
        group.loc[first, "rolling_standard_deviation_w"] = 0.0
        feature_columns = [
            "previous_power_w",
            "power_difference_w",
            "rolling_average_w",
            "rolling_standard_deviation_w",
        ]
        group[feature_columns] = group[feature_columns].fillna(0.0)
        hours = schedule.get(str(appliance_id[1]), [])
        group["operating_state"] = group["operating"].astype(bool).astype(int)
        group["expected_operating_schedule"] = group["timestamp"].dt.hour.isin(hours).astype(int)
        feature_rows.append(group[FEATURES])
    return pd.concat(feature_rows).sort_index()


def model_status() -> dict:
    path = _model_path()
    if not path.is_file():
        return {
            "trained": False,
            "model": "IsolationForest",
            "training_samples": 0,
            "trained_at": None,
            "feature_names": FEATURES,
        }
    artifact = joblib.load(path)
    return {
        "trained": True,
        "model": "IsolationForest",
        "training_samples": int(artifact["training_samples"]),
        "trained_at": artifact["trained_at"],
        "feature_names": artifact["feature_names"],
    }


def train_normal_baseline(readings: pd.DataFrame) -> dict:
    frame = _normalized_frame(readings)
    if "source" in frame:
        frame = frame[frame["source"] != "injected_test"]
    if "is_anomaly" in frame:
        frame = frame[~frame["is_anomaly"].astype(bool)]
    if len(frame) < MIN_TRAINING_SAMPLES:
        raise ValueError(
            f"At least {MIN_TRAINING_SAMPLES} normal, non-injected readings are required; found {len(frame)}"
        )
    schedule = _schedule_profile(frame)
    features = build_features(frame, schedule)
    if len(features) < MIN_TRAINING_SAMPLES:
        raise ValueError("Insufficient feature rows after normal baseline preparation")
    model = IsolationForest(
        n_estimators=200,
        contamination=0.03,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(features[FEATURES].to_numpy(dtype=float))
    trained_at = datetime.now(timezone.utc).isoformat()
    artifact = {
        "model": model,
        "feature_names": FEATURES,
        "schedule": schedule,
        "training_samples": len(features),
        "trained_at": trained_at,
        "baseline_source_counts": frame["source"].value_counts().to_dict() if "source" in frame else {},
    }
    path = _model_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix="isolation-forest-", suffix=".joblib", dir=path.parent)
    os.close(fd)
    try:
        joblib.dump(artifact, temporary_name)
        os.replace(temporary_name, path)
    finally:
        if os.path.exists(temporary_name):
            os.unlink(temporary_name)
    return {
        "trained": True,
        "model": "IsolationForest",
        "training_samples": len(features),
        "trained_at": trained_at,
        "feature_names": FEATURES,
        "baseline_source_counts": artifact["baseline_source_counts"],
    }


def evaluate_frame(readings: pd.DataFrame) -> list[dict]:
    path = _model_path()
    if not path.is_file():
        raise ValueError("Isolation Forest has not been trained on a normal baseline")
    artifact = joblib.load(path)
    frame = _normalized_frame(readings)
    features = build_features(frame, artifact["schedule"])
    if features.empty:
        return []
    values = features[FEATURES].to_numpy(dtype=float)
    predictions = artifact["model"].predict(values)
    scores = -artifact["model"].decision_function(values)
    output = []
    for index, (_, row) in enumerate(frame.iterrows()):
        output.append({
            "timestamp": row["timestamp"].isoformat(),
            "device_id": row["device_id"],
            "appliance_id": row["appliance_id"],
            "power_w": float(row["power_w"]),
            "prediction": "ANOMALY" if predictions[index] == -1 else "NORMAL",
            "is_anomaly": bool(predictions[index] == -1),
            "score": float(scores[index]),
            "features": {
                name: float(features.iloc[index][name]) for name in FEATURES
            },
        })
    return output


def run_injected_tests(
    readings: pd.DataFrame,
    scenarios: list[str] | None = None,
    samples_per_scenario: int = 8,
) -> dict:
    path = _model_path()
    if not path.is_file():
        raise ValueError("Train Isolation Forest on a normal baseline before running injected tests")
    artifact = joblib.load(path)
    baseline = _normalized_frame(readings)
    baseline = baseline[~baseline.get("is_anomaly", pd.Series(False, index=baseline.index)).astype(bool)]
    baseline = baseline[baseline.get("source", pd.Series("", index=baseline.index)) != "injected_test"]
    if len(baseline) < MIN_TRAINING_SAMPLES:
        raise ValueError("Insufficient normal baseline history to run isolated tests")
    selected_scenarios = scenarios or [
        "sudden_power_spike",
        "sustained_increase",
        "unexpected_off_schedule",
        "historical_deviation",
    ]
    supported = {
        "sudden_power_spike",
        "sustained_increase",
        "unexpected_off_schedule",
        "historical_deviation",
    }
    if not selected_scenarios or any(item not in supported for item in selected_scenarios):
        raise ValueError(f"Scenarios must be a non-empty subset of {sorted(supported)}")
    if not 1 <= samples_per_scenario <= 100:
        raise ValueError("samples_per_scenario must be between 1 and 100")

    appliance = str(baseline["appliance_id"].iloc[-1])
    device = str(baseline["device_id"].iloc[-1])
    history = baseline[
        (baseline["appliance_id"].astype(str) == appliance)
        & (baseline["device_id"].astype(str) == device)
    ].tail(100)
    if history.empty:
        history = baseline.tail(100)
    median_power = float(history["power_w"].median())
    deviation = float(history["power_w"].std(ddof=0))
    if not np.isfinite(deviation) or deviation < 1:
        deviation = max(1.0, median_power * 0.1)
    interval = history["timestamp"].diff().dt.total_seconds().median()
    interval_seconds = float(interval) if pd.notna(interval) and interval > 0 else 60.0
    latest_baseline = baseline["timestamp"].max().to_pydatetime()
    start = max(datetime.now(timezone.utc), latest_baseline).replace(
        minute=0,
        second=0,
        microsecond=0,
    ) + timedelta(hours=1)
    test_run_id = str(uuid.uuid4())
    observations: list[dict] = []

    for scenario in selected_scenarios:
        # Include baseline controls in the test set; injected rows remain isolated from telemetry.
        scenario_rows: list[dict] = []
        test_device = f"TEST-{device}-{scenario}"
        test_appliance = f"TEST-{appliance}-{scenario}"
        control_rows = []
        for index in range(samples_per_scenario):
            control_rows.append({
                "timestamp": start + timedelta(seconds=index * interval_seconds),
                "device_id": test_device,
                "appliance_id": test_appliance,
                "power_w": median_power,
                "operating": False,
                "source": "injected_test",
                "is_anomaly": False,
                "scenario": scenario,
                "ground_truth": False,
            })
        injected_rows = []
        for index in range(samples_per_scenario):
            power = median_power
            operating = False
            if scenario == "sudden_power_spike" and index == 0:
                power = max(median_power * 4, median_power + 100)
            elif scenario == "sustained_increase":
                power = max(median_power * 2, median_power + 30)
                operating = True
            elif scenario == "unexpected_off_schedule":
                power = max(median_power + 100, 100)
            elif scenario == "historical_deviation":
                power = median_power + max(6 * deviation, 100)
                operating = True
            injected_rows.append({
                "timestamp": start + timedelta(seconds=(samples_per_scenario + index) * interval_seconds),
                "device_id": test_device,
                "appliance_id": test_appliance,
                "power_w": power,
                "operating": operating,
                "source": "injected_test",
                "is_anomaly": True,
                "scenario": scenario,
                "ground_truth": True,
            })
        scenario_rows = control_rows + injected_rows
        combined = pd.concat([history, pd.DataFrame(scenario_rows)], ignore_index=True)
        test_schedule = {
            **artifact["schedule"],
            test_appliance: artifact["schedule"].get(appliance, []),
        }
        if scenario == "unexpected_off_schedule":
            test_schedule[test_appliance] = []
        features = build_features(combined, test_schedule).tail(len(scenario_rows))
        values = features[FEATURES].to_numpy(dtype=float)
        predictions = artifact["model"].predict(values)
        scores = -artifact["model"].decision_function(values)
        for offset, row in enumerate(scenario_rows):
            index = offset
            observations.append({
                "test_run_id": test_run_id,
                "timestamp": row["timestamp"].isoformat(),
                "scenario": scenario,
                "device_id": row["device_id"],
                "appliance_id": row["appliance_id"],
                "power_w": float(row["power_w"]),
                "data_source": "injected_test",
                "ground_truth": bool(row["ground_truth"]),
                "prediction": "ANOMALY" if predictions[index] == -1 else "NORMAL",
                "score": float(scores[index]),
                "features": {
                    name: float(features.iloc[index][name]) for name in FEATURES
                },
                "features": {name: float(features.iloc[index][name]) for name in FEATURES},
            })
    truth = [item["ground_truth"] for item in observations]
    predicted = [item["prediction"] == "ANOMALY" for item in observations]
    matrix = confusion_matrix(truth, predicted, labels=[False, True])
    return {
        "test_run_id": test_run_id,
        "data_source": "injected_test",
        "scenario_count": len(selected_scenarios),
        "observation_count": len(observations),
        "metrics": {
            "precision": float(precision_score(truth, predicted, zero_division=0)),
            "recall": float(recall_score(truth, predicted, zero_division=0)),
            "f1": float(f1_score(truth, predicted, zero_division=0)),
            "confusion_matrix": {
                "actual_normal": {"predicted_normal": int(matrix[0, 0]), "predicted_anomaly": int(matrix[0, 1])},
                "actual_anomaly": {"predicted_normal": int(matrix[1, 0]), "predicted_anomaly": int(matrix[1, 1])},
            },
        },
        "observations": observations,
    }
