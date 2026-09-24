"""Validate the EXP-0038 multi-symbol outcome-blind funnel report."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification"
REPORT_PATH = EXPERIMENT / "multisymbol_blind_funnel_report.json"
CONTRACT_PATH = EXPERIMENT / "minute_cohort_v1.json"
MANIFEST_PATH = EXPERIMENT / "minute_cohort_manifest_v1.json"
DEFINITIONS_PATH = EXPERIMENT / "definitions_v1.json"
SEMANTICS_PATH = EXPERIMENT / "entry_semantics_v1.json"
QUALITY_PATH = EXPERIMENT / "quality_labels_v1.json"
EXPECTED_STRATA = {
    "CAUSAL_FVG_V1:5m",
    "CAUSAL_FVG_V1:15m",
    "STRUCTURE_BREAK_ORDER_BLOCK_V1:5m",
    "STRUCTURE_BREAK_ORDER_BLOCK_V1:15m",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _partition(values: Any, total: int) -> bool:
    return (
        isinstance(values, dict)
        and values
        and all(isinstance(value, int) and value >= 0 for value in values.values())
        and sum(values.values()) == total
    )


def _quality_valid(strata: Any) -> bool:
    if not isinstance(strata, dict) or set(strata) != EXPECTED_STRATA:
        return False
    for item in strata.values():
        touches = item.get("opportunities_with_first_touch", -1)
        if not isinstance(touches, int) or touches < 0:
            return False
        if not all(
            _partition(item.get(key), touches)
            for key in ("freshness_age_bands", "displacement_bands", "prior_liquidity")
        ):
            return False
        clocks = item.get("dr_idr_relationship", {})
        if set(clocks) != {"LONDON_OPEN_HOUR_V1", "TURKEY_1100_1200_V1"}:
            return False
        if not all(_partition(values, touches) for values in clocks.values()):
            return False
    return True


def _summary_matches(
    summary: dict[str, Any], symbols: list[str], per_symbol: dict[str, Any]
) -> bool:
    if summary.get("symbols") != symbols or summary.get("symbol_count") != len(symbols):
        return False
    base = sum(per_symbol[symbol]["base_opportunities"] for symbol in symbols)
    counts: dict[str, int] = {}
    excluded: dict[str, int] = {}
    raids: dict[str, int] = {}
    for symbol in symbols:
        item = per_symbol[symbol]
        for source, target in (
            (item["entry_funnel_counts"], counts),
            (item["excluded_dates"], excluded),
            (item["raid_day_classes"], raids),
        ):
            for key, value in source.items():
                target[key] = target.get(key, 0) + value
    rate = format(counts.get("any_entry_fact", 0) / base, ".4f") if base else None
    return (
        summary.get("base_opportunities") == base
        and summary.get("entry_funnel_counts") == dict(sorted(counts.items()))
        and summary.get("excluded_dates") == dict(sorted(excluded.items()))
        and summary.get("raid_day_classes") == dict(sorted(raids.items()))
        and summary.get("entry_fact_rate") == rate
        and _quality_valid(summary.get("quality_strata"))
    )


def evaluate(report: dict[str, Any]) -> dict[str, Any]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    symbols = contract["selection"]["symbols"]
    development = contract["selection"]["development_symbols"]
    held_out = contract["selection"]["held_out_symbols"]
    per_symbol = report.get("per_symbol", {})
    symbol_funnels_valid = True
    symbol_quality_valid = True
    partitions = report.get("partitions", {})
    for symbol, item in per_symbol.items():
        base = item.get("base_opportunities", -1)
        counts = item.get("entry_funnel_counts", {})
        symbol_funnels_valid &= (
            isinstance(base, int)
            and base > 0
            and counts.get("any_entry_fact", -1) + counts.get("no_entry_fact", -1) == base
            and item.get("entry_fact_rate") == format(counts.get("any_entry_fact", 0) / base, ".4f")
        )
        symbol_quality_valid &= _quality_valid(item.get("quality_strata"))
    expected_hashes = {
        "cohort_contract_sha256": _sha256(CONTRACT_PATH),
        "cohort_manifest_sha256": _sha256(MANIFEST_PATH),
        "definitions_sha256": _sha256(DEFINITIONS_PATH),
        "entry_semantics_sha256": _sha256(SEMANTICS_PATH),
        "quality_contract_sha256": _sha256(QUALITY_PATH),
    }
    checks = {
        "identity_and_authority_match": report.get("experiment_id") == "EXP-0038"
        and report.get("authority") == "OFFLINE_OBSERVATION_ONLY",
        "input_hashes_match": report.get("input_hashes") == expected_hashes,
        "exact_frozen_cohort_present": set(per_symbol) == set(symbols) and len(per_symbol) == 10,
        "dataset_hashes_match_manifest": set(per_symbol) == set(symbols) and all(
            per_symbol[symbol].get("dataset_sha256") == manifest["datasets"][symbol]["sha256"]
            for symbol in symbols
        ),
        "symbol_partitions_match_contract": set(per_symbol) == set(symbols) and all(
            per_symbol[symbol].get("partition")
            == ("DEVELOPMENT" if symbol in development else "HELD_OUT")
            for symbol in symbols
        ),
        "symbol_funnels_partition_base": symbol_funnels_valid,
        "symbol_quality_dimensions_partition_touches": symbol_quality_valid,
        "development_summary_reconciles": _summary_matches(
            partitions.get("DEVELOPMENT", {}), development, per_symbol
        ),
        "held_out_summary_reconciles": _summary_matches(
            partitions.get("HELD_OUT", {}), held_out, per_symbol
        ),
        "all_summary_reconciles": _summary_matches(
            partitions.get("ALL", {}), symbols, per_symbol
        ),
        "held_out_remains_observability_only": report.get("held_out_usage")
        == "BLIND_OBSERVABILITY_ONLY_NO_OUTCOMES_NO_THRESHOLD_CHANGES",
        "no_gate_composite_outcome_or_trade_plan": report.get("hard_gate_applied") is False
        and report.get("composite_score_computed") is False
        and report.get("outcomes_computed") is False
        and report.get("trade_plans_computed") is False
        and report.get("variant_selected") is False,
        "no_runtime_authority": report.get("strategy_decisions_changed") is False
        and report.get("forward_shadow_changed") is False
        and report.get("production_authorized") is False,
    }
    passed = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": "MULTI_SYMBOL_BLIND_FUNNEL_COMPLETE" if passed else "MULTI_SYMBOL_BLIND_FUNNEL_INVALID",
        "checks": checks,
        "outcome_replay_authorized": False,
        "production_authorized": False,
    }


def main() -> None:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    print(json.dumps(evaluate(report), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
