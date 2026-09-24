"""Validate the EXP-0038 frozen minute-cohort contract and materialization."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:
    from scripts.register_exp0038_minute_cohort import (
        CONTRACT_PATH,
        DEFAULT_MANIFEST,
        ROOT,
        audit_csv,
        parse_utc,
        sha256,
    )
except ModuleNotFoundError:
    from register_exp0038_minute_cohort import (
        CONTRACT_PATH,
        DEFAULT_MANIFEST,
        ROOT,
        audit_csv,
        parse_utc,
        sha256,
    )


EXPECTED_SYMBOLS = {
    "BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT",
    "ADAUSDT", "DOGEUSDT", "LINKUSDT", "AVAXUSDT", "LTCUSDT",
}


def evaluate_contract(contract: dict[str, Any]) -> dict[str, bool]:
    selection = contract.get("selection", {})
    symbols = selection.get("symbols", [])
    development = set(selection.get("development_symbols", []))
    held_out = set(selection.get("held_out_symbols", []))
    window = contract.get("window", {})
    try:
        start = parse_utc(window["start_utc"])
        end = parse_utc(window["end_utc"])
        actual_minutes = int((end - start).total_seconds() // 60)
        minute_aligned = start.second == end.second == 0 and start.microsecond == end.microsecond == 0
    except (KeyError, TypeError, ValueError):
        actual_minutes = -1
        minute_aligned = False
    gates = contract.get("gates", {})
    return {
        "identity_matches_exp0038": contract.get("experiment_id") == "EXP-0038",
        "authority_is_data_only": contract.get("authority") == "RESEARCH_DATA_ACQUISITION_ONLY",
        "venue_and_timeframe_are_frozen": contract.get("venue") == "BINANCE_USD_M_FUTURES" and contract.get("timeframe") == "1m",
        "ten_unique_registered_symbols": set(symbols) == EXPECTED_SYMBOLS and len(symbols) == len(EXPECTED_SYMBOLS),
        "development_and_held_out_partition_cohort": development.isdisjoint(held_out) and development | held_out == EXPECTED_SYMBOLS,
        "membership_is_frozen": selection.get("membership_frozen") is True,
        "window_is_aligned_and_exact": minute_aligned and actual_minutes == window.get("expected_minutes_per_symbol") == 525600,
        "zero_gap_policy_is_explicit": contract.get("quality_requirements", {}).get("missing_minutes_allowed") == 0,
        "outcomes_and_runtime_are_closed": gates.get("outcome_replay_authorized") is False
        and gates.get("entry_route_ablation_authorized") is False
        and gates.get("forward_shadow_authorized") is False
        and gates.get("production_authorized") is False,
    }


def evaluate(contract: dict[str, Any], manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    checks = evaluate_contract(contract)
    materialized = manifest is not None
    if materialized:
        start = parse_utc(contract["window"]["start_utc"])
        end = parse_utc(contract["window"]["end_utc"])
        datasets = manifest.get("datasets", {})
        local_audits: dict[str, Any] = {}
        safe_paths = True
        for symbol, item in datasets.items():
            try:
                path = (ROOT / item["path"]).resolve()
                path.relative_to(ROOT.resolve())
                local_audits[symbol] = audit_csv(path, start, end)
            except (KeyError, OSError, ValueError):
                safe_paths = False
        checks.update({
            "manifest_contract_hash_matches": manifest.get("contract_sha256") == sha256(CONTRACT_PATH),
            "manifest_contains_exact_cohort": set(datasets) == EXPECTED_SYMBOLS,
            "dataset_paths_are_repository_scoped": safe_paths,
            "all_local_datasets_pass_quality": set(local_audits) == EXPECTED_SYMBOLS and all(item["valid"] for item in local_audits.values()),
            "manifest_hashes_match_local_files": set(local_audits) == EXPECTED_SYMBOLS and all(
                datasets[symbol].get("sha256") == item["sha256"] for symbol, item in local_audits.items()
            ),
            "manifest_has_no_outcome_or_runtime_authority": manifest.get("outcomes_computed") is False
            and manifest.get("strategy_decisions_changed") is False
            and manifest.get("forward_shadow_changed") is False
            and manifest.get("production_authorized") is False,
        })
    passed = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": (
            "MATERIALIZED_MINUTE_COHORT_VALID"
            if passed and materialized
            else "ACQUISITION_READY_NOT_MATERIALIZED"
            if passed
            else "MINUTE_COHORT_INVALID"
        ),
        "checks": checks,
        "materialized": materialized,
        "outcome_replay_authorized": False,
        "production_authorized": False,
    }


def main() -> None:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(DEFAULT_MANIFEST.read_text(encoding="utf-8")) if DEFAULT_MANIFEST.exists() else None
    print(json.dumps(evaluate(contract, manifest), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
