"""Validate the frozen EXP-0038 blind entry-fact funnel report."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any


DEFAULT_PATH = Path(
    "experiments/EXP-0038-trader-intraday-playbook-specification/entry_funnel_report.json"
)
ROOT = Path(__file__).resolve().parents[1]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def evaluate(report: dict[str, Any]) -> dict[str, Any]:
    base = report.get("base_opportunities", -1)
    counts = report.get("funnel", {}).get("counts", {})
    routes = ("wick_rejection_5m", "wick_rejection_15m", "choch_5m", "choch_1m_legacy")
    any_entry = counts.get("any_entry_fact", -1)
    no_entry = counts.get("no_entry_fact", -1)
    expected_rate = (
        (Decimal(any_entry) / Decimal(base)).quantize(Decimal("0.0001"))
        if base > 0 and any_entry >= 0
        else None
    )
    checks = {
        "identity_matches_exp0038": report.get("experiment_id") == "EXP-0038",
        "authority_is_observation_only": report.get("authority") == "OFFLINE_OBSERVATION_ONLY",
        "input_hashes_match": report.get("input_hashes") == {
            "dataset_sha256": _sha256(ROOT / "data/btc_1m.csv"),
            "definitions_sha256": _sha256(ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/definitions_v1.json"),
            "entry_semantics_sha256": _sha256(ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/entry_semantics_v1.json"),
        },
        "funnel_partitions_base": base > 0 and any_entry + no_entry == base,
        "route_counts_do_not_exceed_base": all(0 <= counts.get(route, -1) <= base for route in routes),
        "location_overlap_is_not_double_counted_as_base": counts.get("opportunities_with_both_location_families", base + 1) <= min(
            counts.get("opportunities_with_fvg_touch", -1),
            counts.get("opportunities_with_order_block_touch", -1),
        ),
        "entry_fact_rate_matches": expected_rate is not None and report.get("entry_fact_rate") == format(expected_rate, "f"),
        "saturation_is_visible": expected_rate is not None and expected_rate >= Decimal("0.90") and report.get("saturation_review_required") is True,
        "no_outcome_or_trade_plan": report.get("outcome_or_trade_plan_outputs_computed") is False,
        "no_variant_selected": report.get("variant_selected") is False,
        "no_runtime_authority": report.get("strategy_decisions_changed") is False
        and report.get("forward_shadow_changed") is False
        and report.get("production_authorized") is False,
    }
    passed = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": "BLIND_ENTRY_FACT_FUNNEL_COMPLETE_SATURATION_REVIEW_REQUIRED" if passed else "ENTRY_FUNNEL_REPORT_INVALID",
        "checks": checks,
        "base_opportunities": base,
        "entry_fact_rate": format(expected_rate, "f") if expected_rate is not None else None,
        "outcome_replay_authorized": False,
        "production_authorized": False,
    }


def main() -> None:
    print(json.dumps(evaluate(json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
