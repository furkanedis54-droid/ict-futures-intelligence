"""Validate the frozen EXP-0038 outcome-blind quality-label report."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification"
DEFAULT_PATH = EXPERIMENT / "quality_label_report.json"
EXPECTED_STRATA = {
    "CAUSAL_FVG_V1:5m",
    "CAUSAL_FVG_V1:15m",
    "STRUCTURE_BREAK_ORDER_BLOCK_V1:5m",
    "STRUCTURE_BREAK_ORDER_BLOCK_V1:15m",
}
EXPECTED_CLOCKS = {"LONDON_OPEN_HOUR_V1", "TURKEY_1100_1200_V1"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _partition_matches(values: Any, total: int) -> bool:
    return (
        isinstance(values, dict)
        and values
        and all(isinstance(value, int) and value >= 0 for value in values.values())
        and sum(values.values()) == total
    )


def evaluate(report: dict[str, Any]) -> dict[str, Any]:
    strata = report.get("strata", {})
    input_hashes = {
        "dataset_sha256": _sha256(ROOT / "data/btc_1m.csv"),
        "definitions_sha256": _sha256(EXPERIMENT / "definitions_v1.json"),
        "entry_semantics_sha256": _sha256(EXPERIMENT / "entry_semantics_v1.json"),
        "quality_contract_sha256": _sha256(EXPERIMENT / "quality_labels_v1.json"),
    }
    partitions_valid = True
    clocks_valid = True
    touches_within_base = True
    for item in strata.values() if isinstance(strata, dict) else ():
        touches = item.get("opportunities_with_first_touch", -1)
        touches_within_base &= isinstance(touches, int) and 0 <= touches <= report.get("base_opportunities", -1)
        partitions_valid &= all(
            _partition_matches(item.get(dimension), touches)
            for dimension in ("freshness_age_bands", "displacement_bands", "prior_liquidity")
        )
        clock_partitions = item.get("dr_idr_relationship", {})
        clocks_valid &= set(clock_partitions) == EXPECTED_CLOCKS and all(
            _partition_matches(values, touches) for values in clock_partitions.values()
        )
    checks = {
        "identity_matches_exp0038": report.get("experiment_id") == "EXP-0038",
        "authority_is_descriptive_only": report.get("authority") == "OFFLINE_DESCRIPTIVE_LABELS_ONLY",
        "input_hashes_match": report.get("input_hashes") == input_hashes,
        "base_is_frozen": report.get("base_opportunities") == 43,
        "all_registered_strata_present": set(strata) == EXPECTED_STRATA,
        "touch_counts_do_not_exceed_base": touches_within_base,
        "label_dimensions_partition_each_stratum": partitions_valid,
        "clock_variants_are_separate_partitions": clocks_valid,
        "no_gate_or_composite": report.get("hard_gate_applied") is False
        and report.get("composite_score_computed") is False,
        "no_outcomes": report.get("outcomes_computed") is False,
        "no_runtime_authority": report.get("strategy_decisions_changed") is False
        and report.get("forward_shadow_changed") is False
        and report.get("production_authorized") is False,
    }
    passed = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": "BLIND_QUALITY_LABELS_COMPLETE" if passed else "QUALITY_LABEL_REPORT_INVALID",
        "checks": checks,
        "outcome_replay_authorized": False,
        "production_authorized": False,
    }


def main() -> None:
    report = json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))
    print(json.dumps(evaluate(report), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
