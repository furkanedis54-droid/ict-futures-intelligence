"""Validate the frozen EXP-0043 contract or its immutable result."""

from __future__ import annotations

import argparse
import json

try:
    from scripts.run_exp0043_execution_geometry import (
        CONTRACT_PATH, REPORT_PATH, ROOT, sha256, validate_contract,
    )
except ModuleNotFoundError:
    from run_exp0043_execution_geometry import (
        CONTRACT_PATH, REPORT_PATH, ROOT, sha256, validate_contract,
    )


def validate_result() -> dict:
    validate_contract()
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    reconciliation = report["reconciliation"]
    checks = {
        "identity": report["experiment_id"] == "EXP-0043" and report["status"] == "BOUNDED_DIAGNOSTIC_COMPLETE",
        "source_hashes": report["source_hashes"] == {
            name: item["sha256"]
            for name, item in json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))["source_pins"].items()
        },
        "candidate_reconciles": reconciliation["actual_candidate_count"] == reconciliation["expected_candidate_count"] == 43,
        "rr_veto_reconciles": reconciliation["actual_rr_veto_count"] == reconciliation["expected_rr_veto_count"] == 41,
        "pass_reconciles": reconciliation["actual_execution_pass_count"] == reconciliation["expected_execution_pass_count"] == 2,
        "row_count": len(report["rows"]) == 43,
        "held_out_closed": report["population"]["held_out_files_opened"] is False,
        "outcomes_closed": report["population"]["funding_files_opened"] is False and report["population"]["exit_paths_simulated"] is False,
        "authority_closed": not any(report["authority"].values()),
    }
    if not all(checks.values()):
        raise RuntimeError(f"EXP-0043 result invalid: {checks}")
    return {
        "status": "VALID_IMMUTABLE_BOUNDED_DIAGNOSTIC",
        "report_sha256": sha256(REPORT_PATH),
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", action="store_true")
    args = parser.parse_args()
    if args.result:
        payload = validate_result()
    else:
        payload = {
            "status": "VALID_PRE_DIAGNOSTIC_CONTRACT",
            "checks": validate_contract(),
            "report_absent": not REPORT_PATH.exists(),
        }
        if not payload["report_absent"]:
            raise RuntimeError("EXP-0043 result already exists; use --result")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
