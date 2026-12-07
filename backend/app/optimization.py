"""Exact small-horizon schedule search for flexible simulated loads."""

from __future__ import annotations

from itertools import product


def optimize_schedule(jobs: list[dict], tariffs: list[float], slot_minutes: int = 60, peak_penalty_per_kw: float = 0.01) -> dict:
    """Find minimum cost plus peak penalty while respecting feasible time windows."""
    if not tariffs or any(rate < 0 for rate in tariffs) or slot_minutes <= 0:
        raise ValueError("Tariffs must be non-negative and slot_minutes positive")
    horizon = len(tariffs)
    candidates: list[list[int]] = []
    normalized = []
    for job in jobs:
        power = float(job["power_w"])
        duration_slots = int(job["duration_slots"])
        earliest, latest = int(job["earliest_start"]), int(job["latest_start"])
        if power <= 0 or duration_slots < 1 or earliest < 0 or latest < earliest or latest + duration_slots > horizon:
            raise ValueError(f"Invalid scheduling constraints for job {job.get('appliance_id', 'unknown')}")
        allowed = list(range(earliest, latest + 1)) if job.get("flexible", True) else [earliest]
        candidates.append(allowed)
        normalized.append(job)

    if not jobs:
        return {"original_schedule": [], "optimized_schedule": [], "cost_before": 0, "cost_after": 0, "estimated_savings": 0, "peak_before_w": 0, "peak_after_w": 0, "assumptions": "Discrete fixed-duration power blocks; recommendation only."}

    combinations = 1
    for options in candidates:
        combinations *= len(options)
        if combinations > 250_000:
            raise ValueError("Scheduling horizon is too large for exact search; reduce jobs or window sizes")

    def evaluate(starts):
        load = [0.0] * horizon
        total_cost = 0.0
        schedule = []
        for job, start in zip(normalized, starts):
            power = float(job["power_w"])
            duration = int(job["duration_slots"])
            for slot in range(start, start + duration):
                load[slot] += power
                total_cost += power / 1000 * (slot_minutes / 60) * tariffs[slot]
            schedule.append({"appliance_id": job["appliance_id"], "start_slot": start, "duration_slots": duration, "power_w": power})
        peak_kw = max(load, default=0.0) / 1000
        return total_cost + peak_penalty_per_kw * peak_kw, total_cost, max(load, default=0.0), schedule

    original_starts = [int(job["earliest_start"]) for job in jobs]
    before = evaluate(original_starts)
    best = None
    for starts in product(*candidates):
        candidate = evaluate(starts)
        if best is None or candidate[0] < best[0]:
            best = candidate
    assert best is not None
    return {
        "original_schedule": before[3],
        "optimized_schedule": best[3],
        "cost_before": before[1],
        "cost_after": best[1],
        "estimated_savings": before[1] - best[1],
        "savings_percent": (before[1] - best[1]) / before[1] * 100 if before[1] else 0.0,
        "peak_before_w": before[2],
        "peak_after_w": best[2],
        "objective": "Estimated tariff cost plus a configurable peak-kW penalty.",
        "assumptions": "Discrete fixed-duration constant-power blocks; appliance schedules are recommendations only and do not control hardware.",
    }
