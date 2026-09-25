"""Compare EXP-0042 replay-plan construction with the frozen blind counts.

This audit reads only the already-authorized H1 inputs and candidate geometry.
It does not simulate exits, funding, costs, returns, or any outcome metric.
"""

from __future__ import annotations

import json
from pathlib import Path

from cli.main import load_candles

try:
    from scripts.run_exp0042_oos_replay import (
        BLIND_REPORT_PATH,
        ROOT,
        SOURCE_MANIFEST_PATH,
        build_primary_plans,
        sha256,
    )
except ModuleNotFoundError:
    from run_exp0042_oos_replay import (
        BLIND_REPORT_PATH,
        ROOT,
        SOURCE_MANIFEST_PATH,
        build_primary_plans,
        sha256,
    )


DIRECTORY = ROOT / "experiments/EXP-0042-d1-fvg-rebalance-charter"
REPORT_PATH = DIRECTORY / "replay_plan_parity_v1.json"


def build_parity_report() -> dict:
    source = json.loads(SOURCE_MANIFEST_PATH.read_text(encoding="utf-8"))
    blind = json.loads(BLIND_REPORT_PATH.read_text(encoding="utf-8"))
    expected = {item["symbol"]: item["confirmations"] for item in blind["symbols"]}
    rows = []
    total = 0
    for index, symbol in enumerate(source["selection"]["symbols_in_registration_rank_order"], 1):
        dataset = source["datasets"][symbol]
        path = ROOT / dataset["path"]
        if sha256(path) != dataset["sha256"]:
            raise ValueError(f"dataset hash mismatch: {symbol}")
        hourly = tuple(load_candles(path, symbol=symbol, timeframe="1h"))
        plans = build_primary_plans(hourly)
        identifiers = [item.opportunity_id for item in plans]
        actual = len(plans)
        total += actual
        rows.append({
            "rank": index,
            "symbol": symbol,
            "expected": expected[symbol],
            "actual": actual,
            "unique_primary_keys": len(set(identifiers)) == actual,
            "exact_match": actual == expected[symbol],
        })
        print(f"[{index:03d}/100] {symbol} parity={actual}/{expected[symbol]}", flush=True)
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0042",
        "status": "REPLAY_PLAN_PARITY_VALID" if total == 393 and all(item["exact_match"] and item["unique_primary_keys"] for item in rows) else "REPLAY_PLAN_PARITY_INVALID",
        "authority": "OUTCOME_BLIND_PLAN_PARITY_ONLY",
        "expected_total": 393,
        "actual_total": total,
        "symbols": rows,
        "input_hashes": {
            "blind_report": sha256(BLIND_REPORT_PATH),
            "source_manifest": sha256(SOURCE_MANIFEST_PATH),
            "replay_runner": sha256(ROOT / "scripts/run_exp0042_oos_replay.py"),
        },
        "outcomes_accessed": False,
        "exits_simulated": False,
        "funding_accessed": False,
    }


def main() -> int:
    payload = build_parity_report()
    REPORT_PATH.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if payload["status"] != "REPLAY_PLAN_PARITY_VALID":
        raise ValueError("EXP-0042 replay plan parity failed")
    print(json.dumps({"status": payload["status"], "actual_total": payload["actual_total"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
