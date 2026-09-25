"""Run the frozen EXP-0040 mechanism over the 100-symbol cohort without outcomes."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

from cli.main import load_candles
from scripts.run_exp0040_blind_feasibility import annotate_symbol
from scripts.run_pending_order_lifecycle_ablation import sha256


DIRECTORY = Path("experiments/EXP-0040-mi01-mechanism-identity-charter")


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _concentration(items):
    counts = Counter(item["symbol"] for item in items)
    total = sum(counts.values())
    return {
        "symbol_count": len(counts),
        "maximum_single_symbol_share": max(counts.values(), default=0) / total if total else None,
        "by_symbol": dict(sorted(counts.items())),
    }


def run(root: Path) -> dict:
    directory = root / DIRECTORY
    contract_path = directory / "cohort_100_blind_contract_v1.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    source_path = root / contract["source_manifest"]["path"]
    semantics_path = root / contract["causal_semantics"]["path"]
    if sha256(source_path) != contract["source_manifest"]["sha256"]:
        raise ValueError("100-symbol source manifest hash mismatch")
    if sha256(semantics_path) != contract["causal_semantics"]["sha256"]:
        raise ValueError("causal semantics hash mismatch")
    source = json.loads(source_path.read_text(encoding="utf-8"))
    semantics = json.loads(semantics_path.read_text(encoding="utf-8"))
    ordered = source["selection"]["symbols_in_registration_rank_order"]
    development = contract["development_symbols"]
    held_out = contract["held_out_symbols"]
    if development != [symbol for rank, symbol in enumerate(ordered, 1) if rank % 5 != 0]:
        raise ValueError("development partition differs from frozen rank rule")
    if held_out != [symbol for rank, symbol in enumerate(ordered, 1) if rank % 5 == 0]:
        raise ValueError("held-out partition differs from frozen rank rule")

    dev_start = _time(contract["count_windows"]["development_oos_start_utc"])
    held_start = _time(contract["count_windows"]["held_out_start_utc"])
    entry_end = _time(contract["count_windows"]["entry_end_utc_exclusive"])
    rows = []
    all_plans = []
    dev_confirmed = []
    held_confirmed = []
    aggregate_funnel = Counter()
    aggregate_lifecycles = Counter()
    starts = []
    ends = []

    for index, symbol in enumerate(ordered, 1):
        dataset = source["datasets"][symbol]
        path = root / dataset["path"]
        if sha256(path) != dataset["sha256"]:
            raise ValueError(f"dataset hash differs from registration: {symbol}")
        hourly = load_candles(path, symbol=symbol, timeframe="1h")
        result = annotate_symbol(hourly, semantics)
        partition = "DEVELOPMENT" if symbol in set(development) else "HELD_OUT"
        confirmed = [item for item in result["plans"] if item["lifecycle"] == "CONFIRMED"]
        windowed = [
            item for item in confirmed
            if (dev_start if partition == "DEVELOPMENT" else held_start) <= item["created_at"] < entry_end
        ]
        (dev_confirmed if partition == "DEVELOPMENT" else held_confirmed).extend(windowed)
        aggregate_funnel.update(result["funnel"])
        aggregate_lifecycles.update(result["lifecycles"])
        all_plans.extend(result["plans"])
        starts.append(result["window"]["start"])
        ends.append(result["window"]["end"])
        rows.append({
            "rank": index,
            "symbol": symbol,
            "partition": partition,
            "plans": result["funnel"].get("PLANS", 0),
            "full_window_confirmations": len(confirmed),
            "count_window_confirmations": len(windowed),
        })
        print(f"[{index:03d}/100] {symbol} {partition} plans={rows[-1]['plans']} count_window={len(windowed)}", flush=True)

    times = sorted({item["created_at"] for item in all_plans})
    intervals = [(current - prior).total_seconds() / 3600 for prior, current in zip(times, times[1:])]
    gates = contract["sample_gates_for_protocol_v2"]
    dev_concentration = _concentration(dev_confirmed)
    held_concentration = _concentration(held_confirmed)
    checks = {
        "development_count": len(dev_confirmed) >= gates["development_oos_confirmations_gte"],
        "development_symbols": dev_concentration["symbol_count"] >= gates["development_symbol_count_gte"],
        "development_concentration": dev_concentration["maximum_single_symbol_share"] is not None and dev_concentration["maximum_single_symbol_share"] <= float(gates["development_max_single_symbol_share_lte"]),
        "held_out_count": len(held_confirmed) >= gates["held_out_confirmations_gte"],
        "held_out_symbols": held_concentration["symbol_count"] >= gates["held_out_symbol_count_gte"],
        "held_out_concentration": held_concentration["maximum_single_symbol_share"] is not None and held_concentration["maximum_single_symbol_share"] <= float(gates["held_out_max_single_symbol_share_lte"]),
    }
    ready = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0040",
        "status": "READY_FOR_PROTOCOL_V2" if ready else "SAMPLE_PREFLIGHT_BLOCKED",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "counts_only": True,
        "price_results_accessed": False,
        "common_window": {"start": max(starts).isoformat(), "end": min(ends).isoformat()},
        "aggregate": {
            "funnel": dict(sorted(aggregate_funnel.items())),
            "lifecycles": dict(sorted(aggregate_lifecycles.items())),
            "plans": len(all_plans),
            "distinct_plan_timestamps": len(times),
            "median_interarrival_hours": median(intervals) if intervals else None,
            "maximum_drought_hours": max(intervals, default=None),
        },
        "sample_preflight": {
            "development_oos_confirmations": len(dev_confirmed),
            "held_out_confirmations": len(held_confirmed),
            "development_concentration": dev_concentration,
            "held_out_concentration": held_concentration,
            "checks": checks,
        },
        "symbols": rows,
        "input_hashes": {
            "contract": sha256(contract_path),
            "source_manifest": sha256(source_path),
            "causal_semantics": sha256(semantics_path),
            "datasets": {symbol: source["datasets"][symbol]["sha256"] for symbol in ordered},
        },
        "authority": {"outcome_replay": False, "runtime_change": False, "live_orders": False},
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    payload = run(root)
    output = root / DIRECTORY / "cohort_100_blind_report_v1.json"
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": payload["status"], **payload["sample_preflight"], **payload["aggregate"]}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
