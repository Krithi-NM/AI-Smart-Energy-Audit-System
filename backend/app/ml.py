"""Time-ordered forecasting, anomaly detection, and appliance profiles."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import f1_score, mean_absolute_error, precision_score, recall_score, root_mean_squared_error
from sklearn.preprocessing import StandardScaler

from .analytics import clean_readings
from . import anomaly_pipeline


def forecast_evaluate(readings: pd.DataFrame, seed: int = 42) -> dict:
    frame = clean_readings(readings)
    frame = frame.groupby("timestamp", as_index=False)["power_w"].sum().sort_values("timestamp")
    if len(frame) < 30:
        raise ValueError("At least 30 chronological readings are required for forecasting")
    ts = frame["timestamp"]
    values = frame["power_w"].to_numpy(dtype=float)
    features = pd.DataFrame({
        "current_power_w": values,
        "previous_power_w": pd.Series(values).shift(1).fillna(values[0]),
        "power_3_intervals_ago_w": pd.Series(values).shift(3).fillna(values[0]),
        "rolling_mean_4_w": pd.Series(values).rolling(4, min_periods=1).mean(),
        "hour": ts.dt.hour.to_numpy(),
        "weekday": ts.dt.day_of_week.to_numpy(),
        "weekend": (ts.dt.day_of_week >= 5).astype(int).to_numpy(),
    })
    features["target"] = pd.Series(values).shift(-1)
    future_features = features.drop(columns="target").iloc[[-1]]
    training = features.dropna().reset_index(drop=True)
    target = training.pop("target").to_numpy(dtype=float)
    if len(target) < 20:
        raise ValueError("Insufficient data for chronological train/test split")
    split = int(len(target) * 0.8)
    if split < 10 or split >= len(target):
        raise ValueError("Insufficient data for chronological train/test split")
    x_train, x_test = training.iloc[:split], training.iloc[split:]
    y_train, y_test = target[:split], target[split:]
    persistence = x_test["current_power_w"].to_numpy()
    moving = x_test["rolling_mean_4_w"].to_numpy()
    model = RandomForestRegressor(n_estimators=150, min_samples_leaf=2, random_state=seed, n_jobs=-1)
    model.fit(x_train, y_train)
    predictions = model.predict(x_test)

    def metrics(actual, predicted):
        mae = float(mean_absolute_error(actual, predicted))
        rmse = float(root_mean_squared_error(actual, predicted))
        mask = np.abs(actual) > 1e-6
        mape = float(np.mean(np.abs((actual[mask] - predicted[mask]) / actual[mask])) * 100) if mask.any() else None
        return {"mae_w": mae, "rmse_w": rmse, "mape_percent_nonzero": mape}

    return {
        "model_version": "random-forest-v2",
        "split": {"method": "chronological", "train_samples": split, "test_samples": len(y_test)},
        "metrics": {"persistence": metrics(y_test, persistence), "moving_average_4": metrics(y_test, moving), "random_forest": metrics(y_test, predictions)},
        "feature_importance": dict(zip(training.columns.tolist(), model.feature_importances_.astype(float).tolist())),
        "next_interval_power_w": float(model.predict(future_features)[0]),
        "explanation": "Feature importance is from the fitted Random Forest. It describes model reliance, not causal influence.",
    }


def detect_anomalies(readings: pd.DataFrame) -> dict:
    frame = clean_readings(readings)
    if not anomaly_pipeline.model_status()["trained"]:
        return {"anomalies": [], "evaluation": None}
    predictions = anomaly_pipeline.evaluate_frame(frame)
    if not predictions:
        return {"anomalies": [], "evaluation": None}
    flags = np.asarray([item["is_anomaly"] for item in predictions], dtype=bool)
    labels = frame["is_anomaly"].astype(bool).to_numpy() if "is_anomaly" in frame else None
    evaluation = None
    if labels is not None and labels.any():
        evaluation = {
            "precision": float(precision_score(labels, flags, zero_division=0)),
            "recall": float(recall_score(labels, flags, zero_division=0)),
            "f1": float(f1_score(labels, flags, zero_division=0)),
            "false_positive_rate": float(((flags & ~labels).sum() / max(1, (~labels).sum()))),
        }
    results = []
    for index in np.flatnonzero(flags):
        row = frame.iloc[index]
        prediction = predictions[index]
        results.append({
            "timestamp": row["timestamp"].isoformat(),
            "device_id": row.get("device_id"),
            "appliance_id": row.get("appliance_id"),
            "power_w": float(row["power_w"]),
            "severity": "high" if prediction["score"] >= 0.5 else "medium",
            "method": "isolation_forest",
            "score": prediction["score"],
            "explanation": f"Isolation Forest flagged {prediction['power_w']:.1f} W against a normal-only baseline.",
            "recommended_action": "Review the synthetic or generated telemetry and appliance schedule; this statistical flag does not establish a physical fault.",
            "source": row.get("source", "unknown"),
        })
    return {"anomalies": results, "evaluation": evaluation}


def profile_appliances(readings: pd.DataFrame, clusters: int = 3) -> list[dict]:
    frame = clean_readings(readings)
    if "appliance_id" not in frame or frame.empty:
        return []
    output = []
    for appliance_id, group in frame.groupby("appliance_id"):
        power = group["power_w"].to_numpy(dtype=float)
        output.append({
            "appliance_id": str(appliance_id),
            "category": str(group["appliance_category"].iloc[0]) if "appliance_category" in group else "unknown",
            "average_power_w": float(power.mean()),
            "peak_power_w": float(power.max()),
            "estimated_energy_kwh": float(group["energy_kwh"].sum()) if "energy_kwh" in group else 0.0,
            "usage_variability_w": float(power.std()),
            "standby_estimate_w": float(np.quantile(power, 0.1)),
            "source": str(group["source"].iloc[0]) if "source" in group else "unknown",
            "explanation": "Profile uses observed synthetic/firmware-generated power samples; low-percentile power is only a standby proxy.",
        })
    if len(output) >= 2:
        matrix = np.array([[item["average_power_w"], item["peak_power_w"], item["usage_variability_w"]] for item in output])
        count = min(clusters, len(output))
        scaled = StandardScaler().fit_transform(matrix)
        km = KMeans(n_clusters=count, random_state=42, n_init=10).fit(scaled)
        for item, label in zip(output, km.labels_):
            item["cluster"] = int(label)
    return output
