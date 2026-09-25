"""Count EXP-0040 replay-eligible confirmations without reading trade outcomes."""

from __future__ import annotations

import json
from datetime import datetime
from hashlib import sha256 as digest
from pathlib import Path

from cli.main import load_candles
from scripts.run_exp0040_blind_feasibility import annotate_symbol
from scripts.run_pending_order_lifecycle_ablation import sha256


DIRECTORY = Path("experiments/EXP-0040-mi01-mechanism-identity-charter")


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _identity_hash(items) -> str:
    lines = [
        f"{item['symbol']}|{item['side']}|{item['created_at'].isoformat()}|{item['decided_at'].isoformat()}"
        for item in sorted(items, key=lambda row: (row["created_at"], row["symbol"], row["side"]))
    ]
    return digest(("\n".join(lines) + ("\n" if lines else "")).encode()).hexdigest()


def run(root: Path) -> dict:
    directory = root / DIRECTORY
    semantics_path = directory / "causal_semantics_v1.json"
    protocol_path = directory / "oos_protocol_v1.json"
    semantics = json.loads(semantics_path.read_text(encoding="utf-8"))
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    source_path = root / semantics["data"]["source_manifest"]
    source = json.loads(source_path.read_text(encoding="utf-8"))
    partitions = protocol["partitions"]
    dev_start = _time(partitions["development_oos_start_utc"])
    dev_end = _time(partitions["development_oos_entry_end_utc_exclusive"])
    held_start = _time(partitions["held_out_entry_start_utc"])
    held_end = _time(partitions["held_out_entry_end_utc_exclusive"])
    rows = []
    selected = {"DEVELOPMENT_OOS": [], "HELD_OUT": []}

    for partition, symbols, start, end in (
        ("DEVELOPMENT_OOS", partitions["development_symbols"], dev_start, dev_end),
        ("HELD_OUT", partitions["held_out_symbols"], held_start, held_end),
    ):
        for symbol in symbols:
            dataset = source["datasets"][symbol]
            path = root / dataset["path"]
            if sha256(path) != dataset["sha256"]:
                raise ValueError(f"dataset hash differs from registration: {symbol}")
            hourly = load_candles(path, symbol=symbol, timeframe="1h")
            annotated = annotate_symbol(hourly, semantics)
            eligible = [
                item for item in annotated["plans"]
                if item["lifecycle"] == "CONFIRMED" and start <= item["created_at"] < end
            ]
            selected[partition].extend(eligible)
            rows.append({
                "partition": partition,
                "symbol": symbol,
                "eligible_confirmations": len(eligible),
                "identity_sha256": _identity_hash(eligible),
            })

    development = selected["DEVELOPMENT_OOS"]
    held_out = selected["HELD_OUT"]
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0040",
        "status": "INSUFFICIENT_SAMPLE_KEEP_PRICE_RESULTS_CLOSED",
        "policy_version": semantics["policy_version"],
        "counts_only": True,
        "price_results_accessed": False,
        "rows": rows,
        "summary": {
            "development_oos_confirmations_available": len(development),
            "development_oos_symbol_count": len({item["symbol"] for item in development}),
            "held_out_confirmations_available": len(held_out),
            "held_out_symbol_count": len({item["symbol"] for item in held_out}),
            "development_minimum_required": protocol["development_gates"]["minimum_distinct_executed_opportunities"],
            "held_out_minimum_required": protocol["held_out_gates"]["minimum_distinct_executed_opportunities"],
        },
        "identity_sha256": {
            "DEVELOPMENT_OOS": _identity_hash(development),
            "HELD_OUT": _identity_hash(held_out),
        },
        "input_hashes": {
            "causal_semantics": sha256(semantics_path),
            "oos_protocol": sha256(protocol_path),
            "source_manifest": sha256(source_path),
        },
        "authority": {
            "outcome_replay": False,
            "runtime_change": False,
            "live_orders": False,
        },
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    output = run(root)
    path = root / DIRECTORY / "sample_preflight_v1.json"
    path.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(output["summary"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
