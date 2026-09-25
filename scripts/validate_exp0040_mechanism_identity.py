"""Validate the outcome-blind EXP-0040 MI-01 mechanism charter."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT_DIR = ROOT / "experiments" / "EXP-0040-mi01-mechanism-identity-charter"
MANIFEST_PATH = EXPERIMENT_DIR / "manifest.json"
CONTRACT_PATH = EXPERIMENT_DIR / "mechanism_identity_v1.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(manifest: dict[str, Any], contract: dict[str, Any], root: Path) -> dict[str, bool]:
    source_pins = contract["source_pins"]
    source_hashes_match = all(
        sha256(root / item["path"]) == item["sha256"]
        for item in source_pins.values()
    )
    thesis = contract["causal_thesis"]
    separation = contract["separation_matrix"]
    gates = contract["ordered_gates"]
    authority_values = [
        contract["outcomes_accessed"],
        contract["implementation_authorized"],
        contract["promotion_authorized"],
        contract["runtime_change_authorized"],
        contract["live_order_authorized"],
        manifest["outcomes_accessed"],
        manifest["implementation_authorized"],
        manifest["baseline_change_authorized"],
        manifest["forward_shadow_change_authorized"],
        manifest["production_authorized"],
        manifest["live_order_authorized"],
    ]
    return {
        "manifest_contract_match": manifest["contract"].endswith(CONTRACT_PATH.name),
        "identity_match": manifest["nominated_identity"] == contract["research_identity"],
        "source_hashes_match": source_hashes_match,
        "causal_thesis_complete": len(thesis) == 7,
        "incumbent_separation_explicit": "INCUMBENT_TREND_CONTINUATION" in separation,
        "reversal_separation_explicit": "HTF_LIQUIDITY_REVERSAL" in separation,
        "failed_intraday_separation_explicit": "EXP0038_LONDON_ASIA_REVERSAL" in separation,
        "collision_fails_closed": "DATA_UNAVAILABLE" in separation["DUPLICATE_COLLISION"],
        "falsification_registered": len(contract["falsification_rules"]) >= 6,
        "reason_attribution_registered": len(contract["reason_codes"]) >= 10,
        "semantics_precede_outcomes": gates.index("CAUSAL_SEMANTICS_V1") < gates.index("ONE_OUTCOME_REPLAY"),
        "blind_feasibility_precedes_outcomes": gates.index("OUTCOME_BLIND_MULTI_SYMBOL_FEASIBILITY") < gates.index("ONE_OUTCOME_REPLAY"),
        "user_review_precedes_baseline_change": gates[-1] == "USER_REVIEW_BEFORE_ANY_BASELINE_CHANGE",
        "all_authority_closed": not any(authority_values),
    }


def main() -> int:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    checks = validate(manifest, contract, ROOT)
    if not all(checks.values()):
        raise ValueError(f"EXP-0040 charter invalid: {checks}")
    print(json.dumps({
        "status": "VALID",
        "identity": contract["research_identity"],
        "next_gate": manifest["next_gate"],
        "checks": checks,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
