"""Validate the committed EXP-0038 blind trade-plan feasibility report."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification"
REPORT_PATH = EXPERIMENT / "trade_plan_feasibility_report.json"
COHORT_PATH = EXPERIMENT / "minute_cohort_v1.json"


def _contains_forbidden_key(value: Any) -> bool:
    forbidden = {
        "expectancy",
        "profit_factor",
        "pnl",
        "win_rate",
        "mfe",
        "mae",
        "realized_return",
        "trade_outcome",
    }
    if isinstance(value, dict):
        return any(key.lower() in forbidden or _contains_forbidden_key(item) for key, item in value.items())
    if isinstance(value, list):
        return any(_contains_forbidden_key(item) for item in value)
    return False


def _sum(items: list[dict[str, Any]], key: str) -> dict[str, int]:
    total: Counter[str] = Counter()
    for item in items:
        total.update(item[key])
    return dict(sorted(total.items()))


def _partition_reconciles(
    report: dict[str, Any], partition: str, symbols: list[str]
) -> bool:
    summary = report.get("partitions", {}).get(partition, {})
    per_symbol = report.get("per_symbol", {})
    try:
        items = [per_symbol[symbol] for symbol in symbols]
    except KeyError:
        return False
    mapping_keys = (
        "stage_counts",
        "direction_counts",
        "daily_trend_counts",
        "entry_fact_variants_by_route",
        "valid_plan_variants_by_route",
        "plan_lifecycle_counts",
        "opportunity_terminal_counts",
        "target_room_labels",
        "reason_codes",
    )
    return (
        summary.get("symbols") == symbols
        and summary.get("symbol_count") == len(symbols)
        and all(summary.get(key) == _sum(items, key) for key in mapping_keys)
        and summary.get("plan_variant_count") == sum(item["plan_variant_count"] for item in items)
        and summary.get("structurally_valid_plan_variants")
        == sum(item["structurally_valid_plan_variants"] for item in items)
        and summary.get("frequency", {}).get("distinct_feasible_opportunities")
        == sum(item["frequency"]["distinct_feasible_opportunities"] for item in items)
    )


def evaluate(report: dict[str, Any]) -> dict[str, Any]:
    cohort = json.loads(COHORT_PATH.read_text(encoding="utf-8"))
    symbols = cohort["selection"]["symbols"]
    development = cohort["selection"]["development_symbols"]
    held_out = cohort["selection"]["held_out_symbols"]
    per_symbol = report.get("per_symbol", {})
    stage_invariants = True
    lifecycle_invariants = True
    for symbol in symbols:
        item = per_symbol.get(symbol, {})
        stage = item.get("stage_counts", {})
        base = stage.get("base_opportunities", 0)
        stage_invariants = stage_invariants and (
            base
            == stage.get("daily_unresolved", 0)
            + stage.get("daily_misaligned", 0)
            + stage.get("daily_aligned", 0)
        ) and (
            stage.get("daily_aligned", 0)
            == stage.get("aligned_without_entry_fact", 0)
            + stage.get("aligned_with_entry_fact", 0)
        ) and (
            stage.get("aligned_with_entry_fact", 0)
            == stage.get("aligned_with_structurally_valid_plan", 0)
            + stage.get("aligned_without_structurally_valid_plan", 0)
        )
        lifecycle_invariants = lifecycle_invariants and (
            sum(item.get("plan_lifecycle_counts", {}).values())
            == item.get("plan_variant_count", -1)
        ) and (
            sum(item.get("opportunity_terminal_counts", {}).values()) == base
        )
    checks = {
        "identity_and_authority": report.get("experiment_id") == "EXP-0038"
        and report.get("authority") == "OFFLINE_BLIND_FEASIBILITY_ONLY",
        "exact_frozen_cohort": set(per_symbol) == set(symbols)
        and len(per_symbol) == len(symbols)
        and all(per_symbol[symbol].get("symbol") == symbol for symbol in symbols),
        "development_summary_reconciles": _partition_reconciles(report, "DEVELOPMENT", development),
        "held_out_summary_reconciles": _partition_reconciles(report, "HELD_OUT", held_out),
        "all_summary_reconciles": _partition_reconciles(report, "ALL", symbols),
        "stage_invariants_hold": stage_invariants,
        "lifecycle_invariants_hold": lifecycle_invariants,
        "causality_matrix_complete": set(report.get("causality_matrix", {})) == {
            "session_range", "raid", "location", "swing", "choch_mss",
            "daily_trend", "reference_entry", "invalidation", "targets",
        },
        "no_outcome_fields": not _contains_forbidden_key(report),
        "reference_is_not_fill": report.get("reference_entry_is_fill_claim") is False
        and report.get("historical_execution_costs_available") is False,
        "selection_and_runtime_closed": all(
            report.get(key) is False
            for key in (
                "outcomes_computed", "pnl_computed", "route_selected",
                "target_selected", "clock_selected", "quality_label_selected",
                "symbol_selected", "risk_sizing_authorized",
                "strategy_decisions_changed", "forward_shadow_changed",
                "production_authorized",
            )
        ),
        "risk_audit_is_next_gate": report.get("next_gate")
        == "ROADMAP_WIDE_RISK_AUDIT_BEFORE_OUTCOME_PROTOCOL",
    }
    passed = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": "BLIND_TRADE_PLAN_FEASIBILITY_VALID" if passed else "BLIND_TRADE_PLAN_FEASIBILITY_INVALID",
        "checks": checks,
        "outcome_replay_authorized": False,
        "production_authorized": False,
    }


def main() -> None:
    print(json.dumps(evaluate(json.loads(REPORT_PATH.read_text(encoding="utf-8"))), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
