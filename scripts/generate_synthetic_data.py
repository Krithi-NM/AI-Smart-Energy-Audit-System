"""Generate a reproducible, explicitly synthetic appliance dataset as CSV."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.synthetic import write_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "datasets" / "synthetic_energy.csv")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--interval-minutes", type=int, choices=(1, 5, 15, 60), default=15)
    parser.add_argument("--households", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    frame = write_dataset(
        str(args.output),
        days=args.days,
        interval_minutes=args.interval_minutes,
        household_count=args.households,
        seed=args.seed,
    )
    print(f"Wrote {len(frame):,} synthetic records to {args.output}")


if __name__ == "__main__":
    main()
