"""Validate the immutable EXP-0040 result without rerunning the replay."""

from __future__ import annotations

import json

try:
    from scripts.run_exp0040_oos_replay import (
        CONTRACT_PATH, FUNDING_MANIFEST_PATH, PROTOCOL_PATH, REPORT_PATH,
        SEMANTICS_PATH, SOURCE_MANIFEST_PATH, passes_gates, sha256,
    )
except ModuleNotFoundError:
    from run_exp0040_oos_replay import (
        CONTRACT_PATH, FUNDING_MANIFEST_PATH, PROTOCOL_PATH, REPORT_PATH,
        SEMANTICS_PATH, SOURCE_MANIFEST_PATH, passes_gates, sha256,
    )


def validate_result() -> dict:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    assert report["status"] == "OOS_REPLAY_COMPLETE"
    assert report["authority"] == "OFFLINE_OOS_REPLAY_ONLY"
    assert report["source_sha256"] == sha256(REPORT_PATH.parents[2] / "scripts/run_exp0040_oos_replay.py")
    assert report["input_hashes"] == {
        "protocol": sha256(PROTOCOL_PATH),
        "cohort": sha256(CONTRACT_PATH),
        "semantics": sha256(SEMANTICS_PATH),
        "source_manifest": sha256(SOURCE_MANIFEST_PATH),
        "funding_manifest": sha256(FUNDING_MANIFEST_PATH),
    }
    development = report["development_oos"]
    recomputed = passes_gates(development["summary"], protocol["unchanged_gates"]["development"])
    assert development["passes_all_gates"] is recomputed
    assert sum(development["summary"]["exit_reasons"].values()) == development["summary"]["trade_count"]
    assert report["held_out_accessed"] is recomputed
    assert (report["held_out_confirmation"] is not None) is recomputed
    assert report["decision"] == ("INCONCLUSIVE" if not recomputed else report["decision"])
    assert report["baseline_changed"] is False
    assert report["forward_shadow_changed"] is False
    assert report["production_authorized"] is False
    assert report["live_order_authorized"] is False
    return {
        "status": "VALID_IMMUTABLE_RESULT",
        "decision": report["decision"],
        "development_passed": recomputed,
        "held_out_accessed": report["held_out_accessed"],
        "report_sha256": sha256(REPORT_PATH),
    }


if __name__ == "__main__":
    print(json.dumps(validate_result(), indent=2))
