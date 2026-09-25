"""Validate the user-nominated derivative-crowding strategy intake."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
INTAKE_PATH = ROOT / "docs/DERIVATIVE_CROWDING_STRATEGY_INTAKE.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate(intake: dict[str, Any], root: Path = ROOT) -> dict[str, bool]:
    pins = intake["source_pins"]
    budget = intake["experiment_budget"]
    claims = intake["claim_boundaries"]
    branch = intake["branch_control"]
    slot = intake["candidate_slot"]
    return {
        "source_hashes_match": all(
            (root / pin["path"]).is_file()
            and _sha256(root / pin["path"]) == pin["sha256"]
            for pin in pins.values()
        ),
        "single_user_slot_reserved": (
            slot["source"] == "USER_NOMINATED"
            and slot["reserved"] is True
            and slot["slots_consumed"] == slot["slots_allowed"] == 1
        ),
        "no_premature_experiment_id": intake["experiment_id_assigned"] is False,
        "ict_identity_preserved": intake["novelty"]["ict_remains_primary"] is True,
        "single_branch_no_union": (
            branch["primary_branch_recommended"]
            == "POST_SQUEEZE_EXHAUSTION_REVERSAL"
            and branch["union_authorized"] is False
            and branch["outcome_based_branch_selection_authorized"] is False
        ),
        "semantics_not_overclaimed": not any(
            intake["semantic_corrections"].values()
        ),
        "data_contract_not_vendor_locked": (
            intake["data_contract"]["visivero_canonical_source_authorized"]
            is False
            and intake["data_contract"]["existing_continuous_history_sufficient"]
            is False
        ),
        "bounded_controls": (
            budget["primary_configurations"] == 1
            and budget["maximum_falsification_controls"] <= 2
            and len(budget["controls"]) <= 2
            and budget["parameter_grid_authorized"] is False
            and budget["continuation_reversal_union_authorized"] is False
        ),
        "forbidden_core_inputs_explicit": set(intake["forbidden_core_inputs"])
        >= {"RSI", "STOCHASTIC_RSI", "NADARAYA_WATSON"},
        "registration_blockers_visible": len(
            intake["unresolved_before_registration"]
        ) >= 6,
        "all_authority_closed": not any(claims.values()),
    }


def main() -> int:
    intake = json.loads(INTAKE_PATH.read_text(encoding="utf-8"))
    checks = validate(intake)
    if not all(checks.values()):
        raise ValueError(f"derivative-crowding intake invalid: {checks}")
    print(
        json.dumps(
            {
                "status": intake["status"],
                "recommended_primary_identity": intake[
                    "recommended_primary_identity"
                ],
                "next_gate": intake["next_gate"],
                "checks": checks,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
