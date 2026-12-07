"""Send explicitly simulated appliance readings to the FastAPI ingestion endpoint."""

from __future__ import annotations

import argparse
import logging
import os
import random
import time
from datetime import datetime, timezone

import requests

from backend.app.synthetic import PROFILES

LOGGER = logging.getLogger("energy_simulator")


def build_payload(
    rng: random.Random,
    device_id: str,
    uptime_seconds: int,
    interval_seconds: int,
    anomaly_rate: float,
) -> dict:
    profile = rng.choice(PROFILES)
    hour = datetime.now(timezone.utc).hour
    active = profile.category == "refrigerator" and rng.random() < 0.45
    if not active and profile.category != "refrigerator":
        active = profile.start_hour <= hour < profile.end_hour and rng.random() < 0.45
    power_w = profile.rated_power_w if active else profile.standby_power_w
    power_w = max(0.0, power_w * rng.gauss(1.0, 0.04))
    is_anomaly = rng.random() < anomaly_rate
    if is_anomaly:
        power_w *= rng.uniform(1.8, 3.0)
    return {
        "device_id": device_id,
        "appliance_id": f"{device_id}-{profile.category.upper()}",
        "appliance_category": profile.category,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": "simulated",
        "power_w": round(power_w, 3),
        "energy_kwh": round(power_w / 1000 * interval_seconds / 3600, 9),
        "operating": active,
        "is_anomaly": is_anomaly,
        "uptime_seconds": uptime_seconds,
        "status": "online",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--api-url",
        default=os.getenv("ENERGY_API_URL", "http://127.0.0.1:8000/api/readings"),
        help="Telemetry ingestion URL (or set ENERGY_API_URL)",
    )
    parser.add_argument("--device-id", default="SIM-LAPTOP-001")
    parser.add_argument("--interval", type=float, default=5.0, help="Send interval in seconds")
    parser.add_argument("--count", type=int, default=0, help="Number of readings; 0 runs until Ctrl+C")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--anomaly-rate", type=float, default=0.01)
    args = parser.parse_args()
    if args.interval <= 0 or args.count < 0 or not 0 <= args.anomaly_rate < 1:
        parser.error("interval must be positive, count non-negative, and anomaly-rate in [0, 1)")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    rng = random.Random(args.seed)
    started = time.monotonic()
    sent = 0
    session = requests.Session()
    LOGGER.info("Sending simulated readings to %s as %s", args.api_url, args.device_id)

    try:
        while args.count == 0 or sent < args.count:
            cycle_started = time.monotonic()
            payload = build_payload(rng, args.device_id, int(cycle_started - started), max(1, round(args.interval)), args.anomaly_rate)
            try:
                response = session.post(args.api_url, json=payload, timeout=5)
                response.raise_for_status()
            except requests.RequestException:
                LOGGER.exception("Telemetry delivery failed; will retry on the next interval")
            else:
                sent += 1
                LOGGER.info(
                    "Accepted reading %d: %s %.1f W%s",
                    sent,
                    payload["appliance_category"],
                    payload["power_w"],
                    " (synthetic anomaly)" if payload["is_anomaly"] else "",
                )
            delay = args.interval - (time.monotonic() - cycle_started)
            if delay > 0 and (args.count == 0 or sent < args.count):
                time.sleep(delay)
    except KeyboardInterrupt:
        LOGGER.info("Stopped after %d accepted readings", sent)
    finally:
        session.close()


if __name__ == "__main__":
    main()
