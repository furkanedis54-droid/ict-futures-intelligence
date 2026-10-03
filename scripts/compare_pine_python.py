"""Compare real Pine golden CSV evidence with deterministic Phase 5C output."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from research.scalper.parity import compare_rows, load_csv_rows, write_parity_report


KEYS = {
    "events": ("symbol", "decision_time", "event_type", "entity_id"),
    "series": ("symbol", "bar_index", "time_close"),
    "plans": ("symbol", "plan_id"),
    "outcomes": ("symbol", "plan_id"),
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pine", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--kind", choices=sorted(KEYS), required=True)
    parser.add_argument("--tick-size", type=float, required=True)
    parser.add_argument("--ratio-tolerance", type=float, default=1e-9)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = compare_rows(load_csv_rows(args.pine), load_csv_rows(args.python), key_fields=KEYS[args.kind], tick_size=args.tick_size, ratio_tolerance=args.ratio_tolerance)
    write_parity_report(args.output, report)
    print(f"parity status: {report.status.value}")
    print(f"compared rows: {report.compared_rows}")
    print(f"mismatches: {len(report.mismatches)}")
    print(f"report: {args.output.resolve()}")
    return 0 if not report.mismatches else 1


if __name__ == "__main__":
    raise SystemExit(main())
