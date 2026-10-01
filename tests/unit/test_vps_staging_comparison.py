from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path

import pytest

from data.vps_staging_comparison import evaluate_staging_comparison
from scripts.run_vps_staging_comparison import load_config, main


NOW = datetime(2026, 10, 4, tzinfo=timezone.utc)
START = NOW - timedelta(hours=48)
REVISION = "a" * 40


def _policy() -> dict:
    return load_config()


def _authority() -> dict[str, bool]:
    return {
        "cutover_authorized": False,
        "canonical_role_changed": False,
        "service_stop_authorized": False,
        "data_migration_authorized": False,
        "strategy_decisions_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }


def _digest_map(count: int, step: timedelta, family: str) -> dict[str, str]:
    return {
        (START + step * index).isoformat(): hashlib.sha256(
            f"{family}|{index}".encode()
        ).hexdigest()
        for index in range(1, count + 1)
    }


def _evidence(role: str, host_id: str) -> dict:
    canonical = role == "LOCAL_CANONICAL"
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-evidence-v1",
        "role": role,
        "host_id": host_id,
        "generated_at": NOW.isoformat(),
        "window": {"started_at": START.isoformat(), "ended_at": NOW.isoformat()},
        "code": {"branch": "main", "revision": REVISION},
        "window_attestation": {
            "attestation_sha256": "f" * 64,
            "process_identity_continuous": True,
            "restart_counts_continuous": True,
            "request_counters_monotonic": True,
        },
        "authority": {
            "observation_only": True,
            "canonical_write": canonical,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
        "coverage": {
            "htf_symbol_count": 100,
            "derivative_eligible_count": 99,
            "htf_live_panel_count": 48,
            "derivative_live_panel_count": 576,
            "htf_recovered_panel_count": 0,
            "derivative_recovered_panel_count": 0,
        },
        "health": {
            "shadow_status": "FRESH",
            "strategy_status": "FRESH",
            "derivatives_status": "FRESH",
            "database_quick_check": "ok",
            "backup_status": "VERIFIED",
            "unresolved_gap_count": 0,
            "http_418_count": 0,
            "http_429_count": 0,
            "terminal_failure_count": 0,
            "absolute_clock_offset_seconds": 0.25,
        },
        "digests": {
            "htf_market": _digest_map(48, timedelta(hours=1), "htf"),
            "strategy": _digest_map(48, timedelta(hours=1), "strategy"),
            "derivatives": _digest_map(576, timedelta(minutes=5), "derivatives"),
        },
    }


def _evaluate(*, local=None, vps=None, authority=None, policy=None):
    return evaluate_staging_comparison(
        local=local or _evidence("LOCAL_CANONICAL", "local-host"),
        vps=vps or _evidence("VPS_NON_CANONICAL", "vps-host"),
        authority_flags=authority or _authority(),
        policy=policy or _policy(),
        generated_at=NOW,
    )


def test_exact_48h_semantic_match_reaches_review_only() -> None:
    report = _evaluate()
    assert report["status"] == "READY_FOR_CUTOVER_REVIEW"
    assert report["semantics"]["total_mismatch_count"] == 0
    assert report["authority"]["cutover_authorized"] is False
    assert report["authority"]["canonical_role_changed"] is False
    assert report["authority"]["service_stop_authorized"] is False
    assert report["authority"]["real_orders"] is False


def test_authority_expansion_has_highest_priority() -> None:
    authority = _authority()
    authority["cutover_authorized"] = True
    local = _evidence("LOCAL_CANONICAL", "same-host")
    vps = _evidence("VPS_NON_CANONICAL", "same-host")
    report = _evaluate(local=local, vps=vps, authority=authority)
    assert report["status"] == "AUTHORITY_UNSAFE"


@pytest.mark.parametrize(
    "mutation",
    [
        ("role", "VPS_NON_CANONICAL"),
        ("host_id", "vps-host"),
        ("policy_version", "wrong"),
    ],
)
def test_identity_or_role_drift_invalidates_evidence(mutation) -> None:
    local = _evidence("LOCAL_CANONICAL", "local-host")
    local[mutation[0]] = mutation[1]
    report = _evaluate(local=local)
    assert report["status"] == "EVIDENCE_INVALID"


def test_revision_or_window_mismatch_invalidates_evidence() -> None:
    vps = _evidence("VPS_NON_CANONICAL", "vps-host")
    vps["code"]["revision"] = "b" * 40
    assert _evaluate(vps=vps)["status"] == "EVIDENCE_INVALID"


def test_missing_or_broken_start_attestation_invalidates_evidence() -> None:
    vps = _evidence("VPS_NON_CANONICAL", "vps-host")
    vps.pop("window_attestation")
    assert _evaluate(vps=vps)["status"] == "EVIDENCE_INVALID"

    vps = _evidence("VPS_NON_CANONICAL", "vps-host")
    vps["window_attestation"]["restart_counts_continuous"] = False
    assert _evaluate(vps=vps)["status"] == "EVIDENCE_INVALID"

    vps = _evidence("VPS_NON_CANONICAL", "vps-host")
    vps["window"]["started_at"] = (START + timedelta(minutes=5)).isoformat()
    assert _evaluate(vps=vps)["status"] == "EVIDENCE_INVALID"


def test_short_window_or_recovered_panel_is_incomplete() -> None:
    local = _evidence("LOCAL_CANONICAL", "local-host")
    vps = _evidence("VPS_NON_CANONICAL", "vps-host")
    for evidence in (local, vps):
        evidence["window"]["started_at"] = (START + timedelta(seconds=1)).isoformat()
    assert _evaluate(local=local, vps=vps)["status"] == "WINDOW_INCOMPLETE"

    vps = _evidence("VPS_NON_CANONICAL", "vps-host")
    vps["coverage"]["derivative_recovered_panel_count"] = 1
    assert _evaluate(vps=vps)["status"] == "WINDOW_INCOMPLETE"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("shadow_status", "STALE"),
        ("database_quick_check", "corrupt"),
        ("backup_status", "FAILED"),
        ("unresolved_gap_count", 1),
        ("http_429_count", 1),
        ("absolute_clock_offset_seconds", 2.01),
    ],
)
def test_health_problem_blocks_cutover_review(field: str, value) -> None:
    vps = _evidence("VPS_NON_CANONICAL", "vps-host")
    vps["health"][field] = value
    assert _evaluate(vps=vps)["status"] == "HEALTH_BLOCKED"


def test_digest_mismatch_or_missing_panel_is_semantic_failure() -> None:
    vps = _evidence("VPS_NON_CANONICAL", "vps-host")
    first = next(iter(vps["digests"]["strategy"]))
    vps["digests"]["strategy"][first] = "f" * 64
    report = _evaluate(vps=vps)
    assert report["status"] == "SEMANTIC_MISMATCH"
    assert report["semantics"]["total_mismatch_count"] == 1

    vps = _evidence("VPS_NON_CANONICAL", "vps-host")
    vps["digests"]["derivatives"].pop(next(iter(vps["digests"]["derivatives"])))
    assert _evaluate(vps=vps)["status"] == "SEMANTIC_MISMATCH"

    vps = _evidence("VPS_NON_CANONICAL", "vps-host")
    digest = vps["digests"]["htf_market"].pop(next(iter(vps["digests"]["htf_market"])))
    vps["digests"]["htf_market"][(START - timedelta(hours=1)).isoformat()] = digest
    assert _evaluate(vps=vps)["status"] == "SEMANTIC_MISMATCH"


def test_config_rejects_cutover_authority(tmp_path: Path) -> None:
    config = _policy()
    config["cutover_authorized"] = True
    path = tmp_path / "unsafe.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError, match="cutover_authorized"):
        load_config(path)


def test_runner_fails_closed_when_evidence_files_do_not_exist(tmp_path: Path) -> None:
    config = _policy()
    config["local_evidence_path"] = str(tmp_path / "missing-local.json")
    config["vps_evidence_path"] = str(tmp_path / "missing-vps.json")
    output = tmp_path / "report.json"
    config["output_path"] = str(output)
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    assert main(["--config", str(config_path)]) == 1
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["status"] == "EVIDENCE_INVALID"
    assert report["authority"]["cutover_authorized"] is False
