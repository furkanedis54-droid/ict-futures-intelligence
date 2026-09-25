"""Validate the preregistered EXP-0038 replay implementation and report."""

from __future__ import annotations

import json
from pathlib import Path

try:
    from scripts.run_exp0038_oos_replay import (
        ROOT,
        REPORT_PATH,
        PROTOCOL_PATH,
        FAMILY_PATH,
        MINUTE_MANIFEST_PATH,
        FUNDING_MANIFEST_PATH,
        ANOMALY_REPORT_PATH,
        DEFINITIONS_PATH,
        sha256,
    )
except ModuleNotFoundError:
    from run_exp0038_oos_replay import (
        ROOT,
        REPORT_PATH,
        PROTOCOL_PATH,
        FAMILY_PATH,
        MINUTE_MANIFEST_PATH,
        FUNDING_MANIFEST_PATH,
        ANOMALY_REPORT_PATH,
        DEFINITIONS_PATH,
        sha256,
    )


CONTRACT_PATH = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/oos_replay_implementation_v1.json"


def validate_implementation() -> dict:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    assert contract["registered_before_real_outcome_access"] is True
    assert contract["authority"] == "OFFLINE_OOS_REPLAY_ONLY"
    assert contract["runtime_authority_changed"] is False
    assert contract["production_authorized"] is False
    assert contract["immutability"]["report_write_once"] is True
    assert (ROOT / contract["runner"]).is_file()
    assert (ROOT / contract["validator"]).is_file()
    return {"status": "VALID", "contract_sha256": sha256(CONTRACT_PATH)}


def validate_report() -> dict:
    validate_implementation()
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    expected_hashes = {
        "protocol": sha256(PROTOCOL_PATH),
        "family": sha256(FAMILY_PATH),
        "minute_manifest": sha256(MINUTE_MANIFEST_PATH),
        "funding_manifest": sha256(FUNDING_MANIFEST_PATH),
        "anomaly_report": sha256(ANOMALY_REPORT_PATH),
        "definitions": sha256(DEFINITIONS_PATH),
    }
    assert report["status"] == "OOS_REPLAY_COMPLETE"
    assert report["authority"] == "OFFLINE_OOS_REPLAY_ONLY"
    assert report["input_hashes"] == expected_hashes
    assert report["source_sha256"] == sha256(ROOT / "scripts/run_exp0038_oos_replay.py")
    assert len(report["development_oos"]["cells"]) == 10
    locked = report["development_oos"]["locked_candidate"]
    assert report["held_out_accessed"] is (locked is not None)
    if locked is None:
        assert report["held_out_confirmation"] is None
        assert report["decision"] == "INCONCLUSIVE"
    assert report["decision"] in {
        "ACCEPT_FOR_SEPARATE_FORWARD_SHADOW", "REJECT", "INCONCLUSIVE"
    }
    assert report["baseline_changed"] is False
    assert report["forward_shadow_changed"] is False
    assert report["production_authorized"] is False
    assert report["live_order_authorized"] is False
    return {"status": "VALID", "decision": report["decision"]}


if __name__ == "__main__":
    value = validate_report() if REPORT_PATH.exists() else validate_implementation()
    print(json.dumps(value, indent=2))
