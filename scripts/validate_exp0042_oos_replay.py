"""Validate the EXP-0042 replay implementation seal without outcomes."""

from __future__ import annotations

import argparse
import json

try:
    from scripts.run_exp0042_oos_replay import (
        IMPLEMENTATION_PATH,
        REPORT_PATH,
        ROOT,
        sha256,
    )
except ModuleNotFoundError:
    from run_exp0042_oos_replay import (
        IMPLEMENTATION_PATH,
        REPORT_PATH,
        ROOT,
        sha256,
    )


def validate_implementation(*, require_report_absent: bool = True) -> dict:
    contract = json.loads(IMPLEMENTATION_PATH.read_text(encoding="utf-8"))
    checks = {
        "registered_before_outcomes": contract["registered_before_real_outcome_access"] is True,
        "synthetic_tests_only": contract["synthetic_tests_only_before_seal"] is True,
        "plan_parity_is_outcome_blind": contract["plan_parity"]["outcomes_accessed"] is False and contract["plan_parity"]["actual_total"] == contract["plan_parity"]["expected_total"] == 393,
        "held_out_lock": contract["held_out_files_loaded_only_after_development_passes"] is True,
        "write_once": contract["immutability"]["report_write_once"] is True and contract["immutability"]["overwrite_forbidden"] is True,
        "outcome_report_state_allowed": (
            not REPORT_PATH.exists() if require_report_absent else True
        ),
        "all_source_hashes_match": all(
            (ROOT / item["path"]).is_file()
            and sha256(ROOT / item["path"]) == item["sha256"]
            for item in contract["source_pins"].values()
        ),
        "authority_closed": not any(contract["authority"].values()),
        "next_gate_is_single_replay": contract["next_gate"] == "USER_REVIEW_BEFORE_SINGLE_WRITE_ONCE_REAL_REPLAY",
    }
    if not all(checks.values()):
        raise ValueError(f"EXP-0042 replay implementation seal invalid: {checks}")
    return {
        "status": (
            "VALID_PREOUTCOME_IMPLEMENTATION_SEAL"
            if require_report_absent
            else "VALID_SEALED_IMPLEMENTATION"
        ),
        "implementation_sha256": sha256(IMPLEMENTATION_PATH),
        "checks": checks,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--allow-existing-result",
        action="store_true",
        help="Validate sealed sources after the immutable replay result exists.",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            validate_implementation(
                require_report_absent=not args.allow_existing_result
            ),
            indent=2,
        )
    )
