"""Measure frozen HTF scan cost without changing journal or runtime state."""

from __future__ import annotations

import argparse
from datetime import timedelta
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cli.main import load_candles
from data.aggregation import TimeframeAggregator
from engine.imbalance import FVGDetector
from engine.strategy import HTFSwingStrategyEngine


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        raise ValueError("values must not be empty")
    ordered = sorted(values)
    index = min(int((len(ordered) - 1) * fraction), len(ordered) - 1)
    return ordered[index]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        default="configs/execution/exp0022b_delivery_shadow_60_v1.json",
    )
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument(
        "--latest-only",
        action="store_true",
        help="Use the causal latest-entry fast path used during steady-state collection.",
    )
    parser.add_argument(
        "--steady-state",
        action="store_true",
        help="Apply the live new-FVG prefilter before invoking the strategy.",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / args.config).read_text(encoding="utf-8"))
    manifest = json.loads(
        (root / config["htf_history_manifest"]).read_text(encoding="utf-8")
    )
    model = config["htf_model"]
    symbols = list(model["universe_symbols"])
    if args.limit:
        symbols = symbols[: args.limit]
    if not symbols:
        raise ValueError("capacity audit requires at least one symbol")

    engine = HTFSwingStrategyEngine(
        min_rr=model["min_rr"],
        min_displacement_body_fraction=model["min_displacement_body_fraction"],
        min_break_extension_fraction=model["min_break_extension_fraction"],
        max_mss_delay=timedelta(hours=model["max_mss_delay_hours"]),
        max_entry_delay=timedelta(hours=model["max_entry_delay_hours"]),
        daily_context_is_hard_gate=model["daily_context_is_hard_gate"],
        min_sweep_reclaim_ratio=model["min_sweep_reclaim_ratio"],
    )
    aggregator = TimeframeAggregator()
    rows = []
    audit_started = perf_counter()
    for symbol in symbols:
        started = perf_counter()
        hourly = load_candles(
            root / manifest["datasets"][symbol]["path"],
            symbol=symbol,
            timeframe="1h",
        )
        loaded_at = perf_counter()
        has_new_gap = any(
            gap.created_at == hourly[-1].available_at
            for gap in FVGDetector().detect_fvgs(
                hourly[-3:], as_of=hourly[-1].available_at
            )
        )
        if args.steady_state and not has_new_gap:
            signals = ()
        else:
            daily = aggregator.aggregate_candles(hourly, "1d")
            four_hour = aggregator.aggregate_candles(hourly, "4h")
            signals = engine.generate_signals(
                daily,
                four_hour,
                hourly,
                new_entry_at=hourly[-1].available_at if args.latest_only else None,
            )
        finished = perf_counter()
        rows.append({
            "symbol": symbol,
            "bars": len(hourly),
            "load_seconds": loaded_at - started,
            "scan_seconds": finished - loaded_at,
            "total_seconds": finished - started,
            "signals": len(signals),
            "new_entry_gap": has_new_gap,
        })
    elapsed = perf_counter() - audit_started
    scan = [row["scan_seconds"] for row in rows]
    total = [row["total_seconds"] for row in rows]
    payload = {
        "symbols": len(rows),
        "bars": sum(row["bars"] for row in rows),
        "wall_seconds": elapsed,
        "scan_seconds": {
            "sum": sum(scan),
            "median": median(scan),
            "p95": percentile(scan, 0.95),
            "max": max(scan),
        },
        "total_seconds": {
            "sum": sum(total),
            "median": median(total),
            "p95": percentile(total, 0.95),
            "max": max(total),
        },
        "projected_serial_scan_seconds": {
            "60_symbols": median(scan) * 60,
            "80_symbols": median(scan) * 80,
            "100_symbols": median(scan) * 100,
        },
        "slowest": sorted(rows, key=lambda item: item["scan_seconds"], reverse=True)[:10],
        "authority": "READ_ONLY_CAPACITY_AUDIT",
        "mode": (
            "STEADY_STATE_PREFILTERED" if args.steady_state else
            "LATEST_ENTRY_ONLY" if args.latest_only else "FULL_REPLAY"
        ),
        "strategy_scans": sum(
            not args.steady_state or row["new_entry_gap"] for row in rows
        ),
    }
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
