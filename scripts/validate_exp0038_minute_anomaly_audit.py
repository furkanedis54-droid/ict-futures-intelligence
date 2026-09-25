"""Validate the frozen RA-02 contract and generated report."""

from __future__ import annotations

import json
from pathlib import Path

try:
    from scripts.run_exp0038_minute_anomaly_audit import ROOT, CONTRACT_PATH, REPORT_PATH, sha256
except ModuleNotFoundError:
    from run_exp0038_minute_anomaly_audit import ROOT, CONTRACT_PATH, REPORT_PATH, sha256


def validate() -> dict:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    manifest_path = ROOT / contract["input_cohort_manifest"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert contract["risk_package"] == report["risk_package"] == "RA-02"
    assert contract["authority"] == report["authority"] == "OFFLINE_DATA_QUALITY_ONLY"
    assert report["contract_sha256"] == sha256(CONTRACT_PATH)
    assert report["input_manifest_sha256"] == sha256(manifest_path)
    assert report["symbols"] == len(manifest["selection"]["symbols"]) == 10
    assert report["rows"] == sum(item["rows"] for item in manifest["datasets"].values())
    assert set(report["per_symbol"]) == set(manifest["selection"]["symbols"])
    for symbol, result in report["per_symbol"].items():
        assert result["sha256"] == manifest["datasets"][symbol]["sha256"]
        assert result["rows"] == manifest["datasets"][symbol]["rows"]
    assert report["raw_rows_deleted_or_rewritten"] is False
    assert report["outcomes_computed"] is False
    assert report["pnl_computed"] is False
    assert report["strategy_decisions_changed"] is False
    assert report["production_authorized"] is False
    if report["hard_fail_total"] == 0:
        assert report["status"] == "VALID_WITH_SUSPECT_LABELS"
        assert report["next_gate"] == "RA-03_EXPERIMENT_FAMILY_AND_INTERACTION_FREEZE"
    else:
        assert report["status"] == "BLOCKED_HARD_DATA_FAILURE"
    return report


if __name__ == "__main__":
    value = validate()
    print(json.dumps({"status": "VALID", "audit_status": value["status"]}, indent=2))
