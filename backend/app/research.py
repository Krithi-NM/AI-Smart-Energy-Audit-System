"""Synthetic sensor-trust experiments and adaptation-gating evaluation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from math import sqrt
from typing import Iterable, Literal

import numpy as np

Classification = Literal["NORMAL", "LIKELY_PROCESS_CHANGE", "LIKELY_SENSOR_FAULT", "UNCERTAIN"]
Method = Literal["threshold", "cross_channel", "naive_adaptive", "trust_gate"]


@dataclass(frozen=True)
class ScenarioConfig:
    scenario: str = "normal"
    seed: int = 42
    samples: int = 300
    noise: float = 1.0
    fault_type: str = "none"
    fault_onset: int = 120
    fault_duration: int = 100
    fault_magnitude: float = 20.0
    drift_rate: float = 0.25
    process_change_onset: int = 180
    process_change_magnitude: float = 25.0
    stale_interval: int = 5


def _process_sample(t: int, cfg: ScenarioConfig, rng: np.random.Generator) -> tuple[float, float, str]:
    slow = 50.0 + 5.0 * np.sin(t / 18.0)
    baseline_change = cfg.process_change_magnitude if (
        cfg.scenario in {"process_change", "combined"} and t >= cfg.process_change_onset
    ) else 0.0
    process_a = slow + baseline_change
    process_b = 50.0 + 5.0 * np.sin((t - 3) / 18.0) + baseline_change * 0.8
    truth = "PROCESS_CHANGE" if baseline_change else "NORMAL"
    return process_a + rng.normal(0, 0.35 * cfg.noise), process_b + rng.normal(0, 0.35 * cfg.noise), truth


def generate_scenario(cfg: ScenarioConfig) -> list[dict]:
    rng = np.random.default_rng(cfg.seed)
    rows: list[dict] = []
    stuck_value: float | None = None
    stale_value: float | None = None
    for t in range(cfg.samples):
        process_a, process_b, truth = _process_sample(t, cfg, rng)
        healthy_a = process_a
        faulty_a = process_a
        fault_active = cfg.fault_type != "none" and cfg.fault_onset <= t < cfg.fault_onset + cfg.fault_duration
        fault_index = t - cfg.fault_onset

        if fault_active:
            truth = "UNCERTAIN" if cfg.scenario == "combined" else (
                "PROCESS_CHANGE" if truth == "PROCESS_CHANGE" else "SENSOR_FAULT"
            )
            if cfg.fault_type == "drift":
                faulty_a += cfg.drift_rate * fault_index
            elif cfg.fault_type == "bias":
                faulty_a += cfg.fault_magnitude
            elif cfg.fault_type == "stuck":
                if stuck_value is None:
                    stuck_value = faulty_a
                faulty_a = stuck_value
            elif cfg.fault_type == "noise":
                faulty_a += rng.normal(0, cfg.fault_magnitude)
            elif cfg.fault_type == "missing":
                if fault_index % cfg.stale_interval == 0:
                    rows.append({
                        "sample": t,
                        "timestamp_offset_s": t,
                        "underlying_process_a": process_a,
                        "underlying_process_b": process_b,
                        "healthy_measurement_a": healthy_a,
                        "faulty_measurement_a": None,
                        "faulty_measurement_b": process_b,
                        "missing": True,
                        "stale": False,
                        "_ground_truth": truth,
                    })
                    continue
            elif cfg.fault_type == "stale":
                if stale_value is None:
                    stale_value = faulty_a
                faulty_a = stale_value
        if not fault_active or cfg.fault_type not in {"stuck", "stale"}:
            faulty_a += rng.normal(0, 0.35 * cfg.noise)
        faulty_b = process_b + rng.normal(0, 0.35 * cfg.noise)
        if cfg.scenario == "common_mode" and fault_active:
            faulty_b += cfg.fault_magnitude
            truth = "UNCERTAIN"
        if cfg.scenario == "common_mode" and cfg.process_change_onset <= t:
            faulty_a += cfg.process_change_magnitude
            truth = "UNCERTAIN"

        rows.append({
            "sample": t,
            "timestamp_offset_s": t,
            "underlying_process_a": process_a,
            "underlying_process_b": process_b,
            "healthy_measurement_a": healthy_a,
            "faulty_measurement_a": faulty_a,
            "faulty_measurement_b": faulty_b,
            "missing": False,
            "stale": cfg.fault_type == "stale" and fault_active,
            "_ground_truth": truth,
        })
    return rows


class AdaptationBaseline:
    def __init__(self, alpha: float = 0.08) -> None:
        self.alpha = alpha
        self.value: float | None = None
        self.updates = 0
        self.gate_active = False
        self.gate_reason = ""
        self.gate_start: int | None = None
        self.gate_events: list[dict] = []
        self.contamination = 0.0

    def update(self, value: float, trusted: bool, sample: int) -> float:
        if not trusted:
            if not self.gate_active:
                self.gate_active = True
                self.gate_reason = "diagnostic_loss_of_trust"
                self.gate_start = sample
            self.contamination += abs(value - self.value) if self.value is not None else 0.0
            return float(self.value if self.value is not None else value)

        if self.gate_active:
            self.gate_events.append({
                "start": self.gate_start,
                "end": sample,
                "duration": sample - (self.gate_start or sample),
                "reason": self.gate_reason,
            })
            self.gate_active = False
            self.gate_reason = ""
            self.gate_start = None
        if self.value is None:
            self.value = value
        else:
            self.value = (1 - self.alpha) * self.value + self.alpha * value
        self.updates += 1
        return float(self.value)


def _window(values: list[float], size: int = 12) -> list[float]:
    return values[-size:]


def classify(rows: Iterable[dict], method: Method, channel: str = "a") -> list[dict]:
    data = list(rows)
    history_a: list[float] = []
    history_b: list[float] = []
    model_baseline = AdaptationBaseline()
    naive_baseline = AdaptationBaseline()
    flatline = 0
    results: list[dict] = []

    for row in data:
        a = row["faulty_measurement_a"]
        b = row["faulty_measurement_b"]
        if a is not None:
            history_a.append(float(a))
        history_b.append(float(b))

        wa = _window(history_a)
        wb = _window(history_b)
        mean_a = sum(wa) / len(wa) if wa else 0.0
        mean_b = sum(wb) / len(wb) if wb else 0.0
        residual = abs((wa[-1] if wa else 0.0) - (wb[-1] if wb else 0.0) - (mean_a - mean_b))
        variance = sum((x - mean_a) ** 2 for x in wa) / len(wa) if wa else 0.0
        rate = abs(wa[-1] - wa[-2]) if len(wa) >= 2 else 0.0
        flatline = flatline + 1 if len(wa) >= 2 and abs(wa[-1] - wa[-2]) < 0.05 else 0

        predicted = model_baseline.value if model_baseline.value is not None else mean_a
        prediction_error = abs((wa[-1] if wa else 0.0) - predicted)
        missing_ratio = sum(row.get("missing", False) for row in data[max(0, row["sample"] - 12):row["sample"] + 1]) / 12
        evidence = 0.0
        reasons: list[str] = []

        if row.get("missing") or row.get("stale"):
            evidence += 0.45
            reasons.append("missing_or_stale_data")
        if flatline >= 8:
            evidence += 0.35
            reasons.append("flatline")
        if variance > 20:
            evidence += 0.25
            reasons.append("excessive_variance")
        if residual > 15:
            evidence += 0.35
            reasons.append("inter_channel_residual")
        if prediction_error > 12:
            evidence += 0.35
            reasons.append("prediction_error")
        if rate > 12:
            evidence += 0.30
            reasons.append("rapid_change")

        process_like = (rate > 12 and residual < 8) or (
            method == "cross_channel" and len(wa) > 8 and abs(mean_a - mean_b) > 8
        )
        fault_like = evidence >= (0.70 if method in {"threshold", "cross_channel", "naive_adaptive", "trust_gate"} else 0.70)

        if method == "threshold":
            classification: Classification = "LIKELY_SENSOR_FAULT" if (
                row.get("missing") or row.get("stale") or flatline >= 8 or variance > 20
            ) else (
                "LIKELY_PROCESS_CHANGE" if rate > 12 else "NORMAL"
            )
        elif method == "cross_channel":
            classification = "UNCERTAIN" if residual > 15 and rate > 12 else (
                "LIKELY_SENSOR_FAULT" if residual > 15 else (
                    "LIKELY_PROCESS_CHANGE" if rate > 12 else "NORMAL"
                )
            )
        else:
            if evidence >= 0.70:
                classification = "UNCERTAIN" if process_like and residual > 15 else "LIKELY_SENSOR_FAULT"
            elif process_like:
                classification = "LIKELY_PROCESS_CHANGE"
            else:
                classification = "NORMAL"

        trusted = classification not in {"LIKELY_SENSOR_FAULT", "UNCERTAIN"}
        if method in {"naive_adaptive", "threshold", "cross_channel"}:
            _ = naive_baseline.update(float(a if a is not None else mean_a), True, row["sample"])
        else:
            model_baseline.update(float(a if a is not None else mean_a), trusted, row["sample"])

        confidence = min(1.0, evidence)
        results.append({
            "sample": row["sample"],
            "classification": classification,
            "confidence": round(confidence, 4),
            "evidence": reasons,
            "trust": "trusted" if trusted else ("uncertain" if classification == "UNCERTAIN" else "fault_suspected"),
            "gate_enabled": method == "trust_gate",
            "baseline_enabled": trusted,
            "baseline_value": round(model_baseline.value if method == "trust_gate" else naive_baseline.value or 0.0, 4),
            "gate_active": model_baseline.gate_active if method == "trust_gate" else False,
            "gate_reason": model_baseline.gate_reason if method == "trust_gate" else "",
            "healthy_measurement_a": row["healthy_measurement_a"],
            "faulty_measurement_a": row["faulty_measurement_a"],
            "underlying_process_a": row["underlying_process_a"],
        })
    return results


def metrics(results: list[dict]) -> dict:
    labels = ["NORMAL", "PROCESS_CHANGE", "SENSOR_FAULT", "UNCERTAIN"]
    matrix = {actual: {pred: 0 for pred in labels} for actual in labels}
    for row in results:
        actual = row["ground_truth"]
        if actual == "PROCESS_CHANGE":
            actual_label = "PROCESS_CHANGE"
        elif actual == "SENSOR_FAULT":
            actual_label = "SENSOR_FAULT"
        elif actual == "UNCERTAIN":
            actual_label = "UNCERTAIN"
        else:
            actual_label = "NORMAL"
        pred = row["classification"]
        pred_label = "PROCESS_CHANGE" if pred == "LIKELY_PROCESS_CHANGE" else (
            "SENSOR_FAULT" if pred == "LIKELY_SENSOR_FAULT" else pred
        )
        if pred_label not in labels:
            pred_label = "UNCERTAIN"
        matrix[actual_label][pred_label] += 1

    correct = sum(matrix[label][label] for label in labels)
    accuracy = correct / len(results) if results else 0.0
    per_class: dict[str, dict[str, float]] = {}
    for label in labels:
        tp = matrix[label][label]
        fp = sum(matrix[actual][label] for actual in labels if actual != label)
        fn = sum(matrix[label][pred] for pred in labels if pred != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {"precision": precision, "recall": recall, "f1": f1}

    first_fault = next((i for i, row in enumerate(results)
                        if row["ground_truth"] in {"SENSOR_FAULT", "UNCERTAIN"}), None)
    detected_fault = next((i for i, row in enumerate(results[first_fault:], first_fault)
                           if row["classification"] == "LIKELY_SENSOR_FAULT"), None) if first_fault is not None else None
    detection_latency = (detected_fault - first_fault) if first_fault is not None and detected_fault is not None else None
    uncertain = sum(row["classification"] == "UNCERTAIN" for row in results)
    confident_wrong = sum(
        row["classification"] in {"LIKELY_PROCESS_CHANGE", "LIKELY_SENSOR_FAULT"}
        and row["ground_truth"] != ("PROCESS_CHANGE" if row["classification"] == "LIKELY_PROCESS_CHANGE" else "SENSOR_FAULT")
        for row in results
    )
    return {
        "accuracy": accuracy,
        "confusion_matrix": matrix,
        "per_class": per_class,
        "detection_latency_samples": detection_latency,
        "uncertainty_rate": uncertain / len(results) if results else 0.0,
        "incorrect_confident_diagnosis_rate": confident_wrong / len(results) if results else 0.0,
    }


def run_experiment(config: dict, method: Method) -> dict:
    cfg = ScenarioConfig(**config)
    scenario = generate_scenario(cfg)
    observations = [
        {key: value for key, value in row.items() if key != "_ground_truth"}
        for row in scenario
    ]
    results = classify(observations, method)
    for result, scenario_row in zip(results, scenario):
        result["ground_truth"] = scenario_row["_ground_truth"]
    method_metrics = metrics(results)
    gate_events = []
    gate_active = False
    gate_start: int | None = None
    for row in results:
        if row["gate_active"] and not gate_active:
            gate_active = True
            gate_start = row["sample"]
        if not row["gate_active"] and gate_active:
            gate_events.append({"start": gate_start, "end": row["sample"], "duration": row["sample"] - (gate_start or 0)})
            gate_active = False
    if gate_active:
        gate_events.append({"start": gate_start, "end": cfg.samples - 1, "duration": cfg.samples - (gate_start or 0)})
    return {
        "experiment_id": f"{cfg.scenario}-{cfg.seed}-{method}",
        "method": method,
        "configuration": asdict(cfg),
        "sample_count": len(results),
        "results": results,
        "metrics": method_metrics,
        "adaptation": {
            "gate_events": gate_events,
            "gate_activation_count": len(gate_events),
            "gate_duration_samples": sum(event["duration"] for event in gate_events),
        },
        "limitations": [
            "Results describe only the configured synthetic environment.",
            "No physical sensor fault or process change is induced.",
            "Ground truth is generated for evaluation and is not diagnostic input.",
        ],
    }

