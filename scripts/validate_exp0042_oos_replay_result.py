"""Validate an immutable EXP-0042 replay result without rerunning outcomes."""

from __future__ import annotations

import json

try:
    from scripts.run_exp0042_oos_replay import (
        BLIND_REPORT_PATH,
        CONTRACT_PATH,
        FUNDING_MANIFEST_PATH,
        PROTOCOL_PATH,
        REPORT_PATH,
        ROOT,
        SEMANTICS_PATH,
        SOURCE_MANIFEST_PATH,
        _adequate,
        passes_gates,
        sha256,
    )
except ModuleNotFoundError:
    from run_exp0042_oos_replay import (
        BLIND_REPORT_PATH,
        CONTRACT_PATH,
        FUNDING_MANIFEST_PATH,
        PROTOCOL_PATH,
        REPORT_PATH,
        ROOT,
        SEMANTICS_PATH,
        SOURCE_MANIFEST_PATH,
        _adequate,
        passes_gates,
        sha256,
    )


RUNNER_PATH = ROOT / "scripts/run_exp0042_oos_replay.py"


def validate_payload(report: dict, protocol: dict) -> dict[str, bool]:
    development = report["development_oos"]
    dev_summary = development["primary_summary"]
    dev_gates = protocol["gates"]["development"]
    dev_pass = passes_gates(dev_summary, dev_gates)
    held = report["held_out_confirmation"]
    if dev_pass:
        held_summary = held["primary_summary"] if held else None
        held_pass = bool(
            held_summary
            and passes_gates(
                held_summary, protocol["gates"]["held_out"], held_out=True
            )
        )
        expected_decision = (
            "ACCEPT_FOR_ISOLATED_FORWARD_SHADOW"
            if held_pass
            else (
                "REJECT"
                if held_summary and _adequate(held_summary, protocol["gates"]["held_out"])
                else "INCONCLUSIVE"
            )
        )
    else:
        held_pass = False
        expected_decision = (
            "REJECT" if _adequate(dev_summary, dev_gates) else "INCONCLUSIVE"
        )
    expected_hashes = {
        "protocol": sha256(PROTOCOL_PATH),
        "semantics": sha256(SEMANTICS_PATH),
        "blind_contract": sha256(CONTRACT_PATH),
        "blind_report": sha256(BLIND_REPORT_PATH),
        "source_manifest": sha256(SOURCE_MANIFEST_PATH),
        "funding_manifest": sha256(FUNDING_MANIFEST_PATH),
    }
    exit_count = sum(dev_summary["exit_reasons"].values())
    return {
        "identity_and_authority": report["experiment_id"] == "EXP-0042" and report["status"] == "OOS_REPLAY_COMPLETE" and report["authority"] == "OFFLINE_OOS_REPLAY_ONLY",
        "runner_hash_matches": report["source_sha256"] == sha256(RUNNER_PATH),
        "input_hashes_match": report["input_hashes"] == expected_hashes,
        "development_gate_recomputes": development["passes_all_gates"] is dev_pass,
        "development_exit_count_reconciles": exit_count == dev_summary["trade_count"],
        "held_out_lock_reconciles": report["held_out_accessed"] is dev_pass and (held is not None) is dev_pass,
        "held_out_gate_recomputes": (not dev_pass) or (held["passes_all_gates"] is held_pass),
        "decision_recomputes": report["decision"] == expected_decision,
        "all_runtime_authority_closed": report["baseline_changed"] is False and report["forward_shadow_changed"] is False and report["production_authorized"] is False and report["live_order_authorized"] is False,
    }


def validate_result() -> dict:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    checks = validate_payload(report, protocol)
    if not all(checks.values()):
        raise ValueError(f"EXP-0042 immutable result invalid: {checks}")
    return {
        "status": "VALID_IMMUTABLE_RESULT",
        "decision": report["decision"],
        "held_out_accessed": report["held_out_accessed"],
        "report_sha256": sha256(REPORT_PATH),
        "checks": checks,
    }


if __name__ == "__main__":
    print(json.dumps(validate_result(), indent=2))
