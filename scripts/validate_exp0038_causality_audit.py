"""Validate the committed EXP-0038 RA-01 causality audit."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification"
CONTRACT_PATH = EXPERIMENT / "causality_audit_v1.json"
REPORT_PATH = EXPERIMENT / "causality_audit_report.json"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluate(report: dict[str, Any]) -> dict[str, Any]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    comparisons = report.get("comparisons", [])
    coverage = report.get("coverage", {})
    checks = {
        "identity_and_authority": report.get("risk_package") == "RA-01"
        and report.get("authority") == "OFFLINE_CAUSALITY_AUDIT_ONLY",
        "contract_hash_matches": report.get("input_hashes", {}).get("contract_sha256")
        == _sha256(CONTRACT_PATH),
        "all_registered_cutoffs_present": [item.get("cutoff_days") for item in comparisons]
        == contract["prefix_cutoff_days"],
        "every_prefix_exactly_matches": bool(comparisons)
        and all(item.get("exact_match") is True for item in comparisons)
        and all(item.get("mismatch_count") == 0 for item in comparisons)
        and report.get("future_suffix_mismatch_count") == 0,
        "complete_chain_declared": report.get("required_chain") == contract["required_chain"],
        "all_routes_exercised": set(coverage.get("routes", {})) == {
            "WICK_REJECTION_5M", "WICK_REJECTION_15M", "CHOCH_5M", "CHOCH_1M_LEGACY"
        },
        "all_daily_states_exercised": set(coverage.get("daily_states", {}))
        == {"BULLISH", "BEARISH", "UNRESOLVED"},
        "outcomes_and_runtime_closed": all(
            report.get(key) is False
            for key in (
                "outcomes_computed", "execution_simulated", "route_or_target_selected",
                "strategy_decisions_changed", "production_authorized",
            )
        ),
    }
    passed = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "risk_package": "RA-01",
        "status": "RA_01_CAUSALITY_VALID" if passed else "RA_01_CAUSALITY_INVALID",
        "checks": checks,
        "outcome_replay_authorized": False,
        "production_authorized": False,
    }


def main() -> None:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    print(json.dumps(evaluate(report), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
