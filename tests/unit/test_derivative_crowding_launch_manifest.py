from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json

from scripts.prepare_derivative_crowding_launch_manifest import (
    POLICY_PATH,
    evaluate_launch_manifest,
    write_launch_manifest,
)
from scripts.run_derivative_crowding_locked_runner import (
    POLICY_PATH as RUNNER_POLICY_PATH,
)
from scripts.validate_derivative_crowding_blind_preflight import CONTRACT_PATH


NOW = datetime(2026, 10, 27, 12, tzinfo=timezone.utc)
HASH = "a" * 64


def _inputs():
    launch = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    runner = json.loads(RUNNER_POLICY_PATH.read_text(encoding="utf-8"))
    hashes = {
        name: pin["sha256"] for name, pin in launch["frozen_sources"].items()
    }
    cutoff = "2026-10-27T11:55:00+00:00"
    checkpoint = {
        "schema_version": 1,
        "policy_version": "derivatives-sidecar-readiness-v1",
        "generated_at": "2026-10-27T11:59:00+00:00",
        "inventory": {"matches_frozen_expectation": True},
        "authority": {
            "mode": "READ_ONLY_OBSERVATION_AUDIT",
            "annotation_authorized": False,
        },
        "continuity": {
            "contiguous_prefix_panel_count": 8653,
            "live_contiguous_suffix_panel_count": 288,
            "latest_common_target_at": cutoff,
        },
        "funding_warmup": {"minimum_observed_per_eligible_symbol": 91},
        "operations": {
            "unresolved_gap_count": 0,
            "database_quick_check": "ok",
            "sidecar": {"status": "FRESH"},
            "supervisor": {"status": "FRESH"},
            "backup": {
                "backup_path": "data/backups/derivatives_sidecar/test.sqlite3",
                "generated_at": "2026-10-27T11:58:00+00:00",
                "verified": True,
                "fresh": True,
                "hash_matches": True,
                "size_matches": True,
            },
        },
    }
    backup = {
        "schema_version": 2,
        "status": "VERIFIED",
        "cutoff_attestation_source": "CLOSED_BACKUP_CONTENT_V1",
        "quick_check": "ok",
        "restore_probe": "PASS",
        "authority": "OBSERVATION_ONLY",
        "backup_path": "data/backups/derivatives_sidecar/test.sqlite3",
        "sha256": HASH,
        "size_bytes": 1_000_000,
        "input_cutoff": cutoff,
        "panel_target_at": "2026-10-27T11:50:00+00:00",
        "minimum_contiguous_oi_panels": 8653,
        "minimum_raw_funding_settlements": 91,
        "minimum_candidate_volume_bars": 8653,
        "contiguous_live_hours": 24.0,
        "unresolved_gaps": 0,
        "generated_at": "2026-10-27T11:58:00+00:00",
    }
    return launch, contract, runner, hashes, checkpoint, backup


def _evaluate(**overrides):
    launch, contract, runner, hashes, checkpoint, backup = _inputs()
    values = {
        "checkpoint": checkpoint,
        "backup_status": backup,
        "contract": contract,
        "runner_policy": runner,
        "launch_policy": launch,
        "observed_source_hashes": hashes,
        "backup_actual_sha256": HASH,
        "backup_actual_size": 1_000_000,
        "backup_path_scoped": True,
        "backup_sidecars_absent": True,
        "planned_report_exists": False,
        "disk_free_bytes": 20_000_000_000,
        "generated_at": NOW,
    }
    values.update(overrides)
    return evaluate_launch_manifest(**values)


def test_ready_manifest_is_still_non_authorizing_and_row_blind() -> None:
    report = _evaluate()
    assert report["status"] == "READY_FOR_EXPLICIT_ANNOTATION_REVIEW"
    assert report["blockers"] == []
    assert report["annotation_loader_invoked"] is False
    assert report["annotation_rows_read"] is False
    assert report["outcomes_read"] is False
    assert report["annotation_authorized"] is False
    assert report["order_authority"] is False


def test_natural_warmup_and_exact_backup_cutoff_fail_closed() -> None:
    launch, contract, runner, hashes, checkpoint, backup = _inputs()
    backup["minimum_contiguous_oi_panels"] = 355
    backup["minimum_candidate_volume_bars"] = 355
    backup["contiguous_live_hours"] = 139 * 5 / 60
    backup["minimum_raw_funding_settlements"] = 9
    backup.pop("input_cutoff")
    report = _evaluate(
        checkpoint=checkpoint,
        backup_status=backup,
        contract=contract,
        runner_policy=runner,
        launch_policy=launch,
        observed_source_hashes=hashes,
    )
    codes = {item["code"] for item in report["blockers"]}
    assert report["status"] == "BLOCKED"
    assert {
        "OI_WARMUP_INCOMPLETE",
        "FUNDING_WARMUP_INCOMPLETE",
        "VOLUME_WARMUP_INCOMPLETE",
        "LIVE_CONTINUITY_INCOMPLETE",
        "BACKUP_CUTOFF_ATTESTATION_MISMATCH",
    } <= codes


def test_tampered_backup_existing_output_and_low_disk_all_block() -> None:
    report = _evaluate(
        backup_actual_sha256="b" * 64,
        backup_sidecars_absent=False,
        planned_report_exists=True,
        disk_free_bytes=1,
    )
    codes = {item["code"] for item in report["blockers"]}
    assert {
        "IMMUTABLE_BACKUP_IDENTITY_INVALID",
        "WRITE_ONCE_REPORT_ALREADY_EXISTS",
        "INSUFFICIENT_DISK_HEADROOM",
    } <= codes


def test_any_frozen_source_hash_drift_blocks_review() -> None:
    launch, contract, runner, hashes, checkpoint, backup = _inputs()
    changed = deepcopy(hashes)
    changed["locked_runner"] = "0" * 64
    report = _evaluate(
        checkpoint=checkpoint,
        backup_status=backup,
        contract=contract,
        runner_policy=runner,
        launch_policy=launch,
        observed_source_hashes=changed,
    )
    assert report["status"] == "BLOCKED"
    assert any(
        item["code"] == "FROZEN_SOURCE_HASH_MISMATCH"
        for item in report["blockers"]
    )


def test_latest_launch_report_is_replaced_atomically(tmp_path) -> None:
    output = tmp_path / "latest.json"
    output.write_text("stale", encoding="utf-8")

    write_launch_manifest(output, {"status": "BLOCKED", "order_authority": False})

    assert json.loads(output.read_text(encoding="utf-8")) == {
        "status": "BLOCKED",
        "order_authority": False,
    }
    assert not output.with_suffix(".json.tmp").exists()
