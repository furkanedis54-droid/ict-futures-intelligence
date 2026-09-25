"""Validate EXP-0041 without opening any additional evidence."""

from __future__ import annotations

import json

try:
    from scripts.run_exp0041_development_postmortem import (
        CONTRACT_PATH, REPORT_PATH, ROOT, analyze, sha256,
    )
except ModuleNotFoundError:
    from run_exp0041_development_postmortem import (
        CONTRACT_PATH, REPORT_PATH, ROOT, analyze, sha256,
    )


def validate() -> dict:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    source_path = ROOT / contract["source_report"]
    assert sha256(source_path) == contract["source_sha256"]
    source = json.loads(source_path.read_text(encoding="utf-8"))
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    assert report == analyze(source, contract)
    assert all(report["checks"].values())
    assert report["held_out_accessed"] is False
    assert report["subgroup_mining_performed"] is False
    assert report["new_rule_tested"] is False
    assert report["challenger_nominated"] is False
    assert report["runtime_change_authorized"] is False
    assert report["live_order_authorized"] is False
    return {
        "status": "VALID_DIAGNOSTIC_ONLY",
        "terminal_decision": report["terminal_decision"],
        "report_sha256": sha256(REPORT_PATH),
    }


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2))
