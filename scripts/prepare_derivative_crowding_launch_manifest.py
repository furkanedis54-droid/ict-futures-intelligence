"""Build a sealed derivative-crowding launch dry run without reading rows."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_derivative_crowding_blind_preflight import (
    assert_real_run_readiness,
)
from scripts.run_derivative_crowding_locked_runner import (
    load_frozen_registration_order,
    validate_runner_policy,
)
from scripts.validate_derivative_crowding_blind_preflight import validate


ROOT = Path(__file__).resolve().parents[1]
POLICY_PATH = ROOT / "docs" / "DERIVATIVE_CROWDING_LAUNCH_MANIFEST_V1.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("launch timestamps must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def _block(
    blockers: list[dict[str, Any]],
    code: str,
    observed: Any,
    required: Any,
) -> None:
    blockers.append({"code": code, "observed": observed, "required": required})


def derive_readiness_attestation(
    checkpoint: dict[str, Any],
    backup_status: dict[str, Any],
    *,
    interval_seconds: int,
) -> dict[str, Any]:
    operations = checkpoint.get("operations", {})
    return {
        "minimum_contiguous_oi_panels": backup_status.get(
            "minimum_contiguous_oi_panels", -1
        ),
        "minimum_raw_funding_settlements": backup_status.get(
            "minimum_raw_funding_settlements", -1
        ),
        "minimum_candidate_volume_bars": backup_status.get(
            "minimum_candidate_volume_bars", -1
        ),
        "contiguous_live_hours": backup_status.get("contiguous_live_hours", -1),
        "unresolved_gaps": backup_status.get("unresolved_gaps"),
        "sqlite_quick_check": backup_status.get("quick_check"),
        "worker_status": operations.get("sidecar", {}).get("status"),
        "supervisor_status": operations.get("supervisor", {}).get("status"),
        "authority": backup_status.get("authority"),
        "input_cutoff": backup_status.get("input_cutoff"),
        "database_sha256": backup_status.get("sha256"),
    }


def evaluate_launch_manifest(
    *,
    checkpoint: dict[str, Any],
    backup_status: dict[str, Any],
    contract: dict[str, Any],
    runner_policy: dict[str, Any],
    launch_policy: dict[str, Any],
    observed_source_hashes: dict[str, str | None],
    backup_actual_sha256: str | None,
    backup_actual_size: int | None,
    backup_path_scoped: bool,
    backup_sidecars_absent: bool,
    planned_report_exists: bool,
    disk_free_bytes: int,
    generated_at: datetime,
) -> dict[str, Any]:
    """Evaluate only attestations, hashes, paths, and resource metadata."""
    blockers: list[dict[str, Any]] = []
    interval_seconds = 300
    attestation = derive_readiness_attestation(
        checkpoint,
        backup_status,
        interval_seconds=interval_seconds,
    )

    try:
        checkpoint_age = max(
            0.0,
            (generated_at.astimezone(timezone.utc) - _utc(checkpoint["generated_at"]))
            .total_seconds(),
        )
    except (KeyError, TypeError, ValueError):
        checkpoint_age = None
    checkpoint_identity_valid = bool(
        checkpoint.get("schema_version") == 1
        and checkpoint.get("policy_version") == "derivatives-sidecar-readiness-v1"
        and checkpoint.get("inventory", {}).get("matches_frozen_expectation") is True
        and checkpoint.get("authority", {}).get("mode")
        == "READ_ONLY_OBSERVATION_AUDIT"
        and checkpoint.get("authority", {}).get("annotation_authorized") is False
        and checkpoint_age is not None
        and checkpoint_age
        <= launch_policy["freshness"]["maximum_checkpoint_age_seconds"]
    )
    if not checkpoint_identity_valid:
        _block(
            blockers,
            "READINESS_CHECKPOINT_IDENTITY_OR_FRESHNESS_INVALID",
            {
                "schema_version": checkpoint.get("schema_version"),
                "policy_version": checkpoint.get("policy_version"),
                "inventory_matches": checkpoint.get("inventory", {}).get(
                    "matches_frozen_expectation"
                ),
                "authority": checkpoint.get("authority", {}).get("mode"),
                "annotation_authorized": checkpoint.get("authority", {}).get(
                    "annotation_authorized"
                ),
                "age_seconds": checkpoint_age,
            },
            "FRESH_CANONICAL_READ_ONLY_CHECKPOINT",
        )

    for name, pin in launch_policy["frozen_sources"].items():
        observed = observed_source_hashes.get(name)
        if observed != pin["sha256"]:
            _block(blockers, "FROZEN_SOURCE_HASH_MISMATCH", {name: observed}, pin["sha256"])

    try:
        assert_real_run_readiness(attestation, contract)
    except (PermissionError, TypeError, ValueError):
        lock = contract["readiness_lock"]
        gates = {
            "OI_WARMUP_INCOMPLETE": (
                attestation["minimum_contiguous_oi_panels"],
                lock["all_eligible_symbols_require_contiguous_oi_panels"],
            ),
            "FUNDING_WARMUP_INCOMPLETE": (
                attestation["minimum_raw_funding_settlements"],
                lock["all_eligible_symbols_require_raw_funding_settlements"],
            ),
            "VOLUME_WARMUP_INCOMPLETE": (
                attestation["minimum_candidate_volume_bars"],
                lock["all_eligible_symbols_require_volume_bars_per_candidate"],
            ),
            "LIVE_CONTINUITY_INCOMPLETE": (
                attestation["contiguous_live_hours"],
                lock["minimum_contiguous_live_hours"],
            ),
        }
        for code, (observed, required) in gates.items():
            if not isinstance(observed, (int, float)) or observed < required:
                _block(blockers, code, observed, required)
        exact = {
            "UNRESOLVED_GAPS_PRESENT": (
                attestation["unresolved_gaps"], lock["unresolved_gaps_must_equal"]
            ),
            "SQLITE_QUICK_CHECK_FAILED": (
                attestation["sqlite_quick_check"], lock["sqlite_quick_check_must_equal"]
            ),
            "WORKER_NOT_FRESH": (attestation["worker_status"], "FRESH"),
            "SUPERVISOR_NOT_FRESH": (attestation["supervisor_status"], "FRESH"),
            "AUTHORITY_NOT_OBSERVATION_ONLY": (
                attestation["authority"], "OBSERVATION_ONLY"
            ),
        }
        for code, (observed, required) in exact.items():
            if observed != required:
                _block(blockers, code, observed, required)

    reported_hash = backup_status.get("sha256")
    reported_size = backup_status.get("size_bytes")
    checkpoint_backup = checkpoint.get("operations", {}).get("backup", {})
    checkpoint_backup_reconciled = bool(
        checkpoint_backup.get("backup_path") == backup_status.get("backup_path")
        and checkpoint_backup.get("generated_at") == backup_status.get("generated_at")
        and checkpoint_backup.get("verified") is True
        and checkpoint_backup.get("fresh") is True
        and checkpoint_backup.get("hash_matches") is True
        and checkpoint_backup.get("size_matches") is True
    )
    if not checkpoint_backup_reconciled:
        _block(
            blockers,
            "READINESS_BACKUP_RECONCILIATION_FAILED",
            checkpoint_backup,
            "SAME_FRESH_VERIFIED_BACKUP_IDENTITY",
        )
    try:
        backup_age = max(
            0.0,
            (generated_at.astimezone(timezone.utc) - _utc(backup_status["generated_at"]))
            .total_seconds(),
        )
    except (KeyError, TypeError, ValueError):
        backup_age = None
    backup_valid = (
        backup_status.get("schema_version") == 2
        and backup_status.get("status") == "VERIFIED"
        and backup_status.get("cutoff_attestation_source")
        == "CLOSED_BACKUP_CONTENT_V1"
        and backup_status.get("quick_check") == "ok"
        and backup_status.get("restore_probe") == "PASS"
        and backup_status.get("authority") == "OBSERVATION_ONLY"
        and backup_actual_sha256 == reported_hash
        and backup_actual_size == reported_size
        and backup_path_scoped
        and backup_sidecars_absent
        and backup_age is not None
        and backup_age <= launch_policy["freshness"]["maximum_backup_age_seconds"]
    )
    if not backup_valid:
        _block(blockers, "IMMUTABLE_BACKUP_IDENTITY_INVALID", {
            "reported_sha256": reported_hash,
            "actual_sha256": backup_actual_sha256,
            "reported_size": reported_size,
            "actual_size": backup_actual_size,
            "path_scoped": backup_path_scoped,
            "sidecars_absent": backup_sidecars_absent,
            "age_seconds": backup_age,
        }, "VERIFIED_EXACT_CLOSED_BACKUP")

    planned_cutoff = attestation.get("input_cutoff")
    panel_target_at = backup_status.get("panel_target_at")
    try:
        cutoff_not_after_backup = bool(
            planned_cutoff
            and panel_target_at
            and _utc(panel_target_at) <= _utc(planned_cutoff)
            and _utc(planned_cutoff) <= _utc(backup_status["generated_at"])
        )
    except (KeyError, TypeError, ValueError):
        cutoff_not_after_backup = False
    if (
        not planned_cutoff or not cutoff_not_after_backup
    ):
        _block(
            blockers,
            "BACKUP_CUTOFF_ATTESTATION_MISMATCH",
            {
                "panel_target_at": panel_target_at,
                "input_cutoff": planned_cutoff,
                "backup_generated_at": backup_status.get("generated_at"),
            },
            "PANEL_TARGET_AT <= INPUT_CUTOFF <= BACKUP_GENERATED_AT",
        )
    if planned_report_exists:
        _block(blockers, "WRITE_ONCE_REPORT_ALREADY_EXISTS", True, False)

    resource = launch_policy["resource_headroom"]
    maximum_database_bytes = runner_policy["resource_limits"][
        "maximum_database_bytes"
    ]
    if backup_actual_size is None or backup_actual_size > maximum_database_bytes:
        _block(
            blockers,
            "DATABASE_RESOURCE_LIMIT_EXCEEDED",
            backup_actual_size,
            maximum_database_bytes,
        )
    required_free = max(
        resource["minimum_free_bytes"],
        (backup_actual_size or maximum_database_bytes)
        * resource["minimum_free_bytes_as_database_multiple"],
    )
    if disk_free_bytes < required_free:
        _block(blockers, "INSUFFICIENT_DISK_HEADROOM", disk_free_bytes, required_free)

    status = (
        launch_policy["blocked_status"]
        if blockers
        else launch_policy["ready_status"]
    )
    return {
        "schema_version": 1,
        "policy_id": launch_policy["policy_id"],
        "generated_at": generated_at.astimezone(timezone.utc).isoformat(),
        "status": status,
        "blockers": blockers,
        "planned_input": {
            "cutoff": planned_cutoff,
            "database_sha256": reported_hash,
            "backup_path": backup_status.get("backup_path"),
        },
        "readiness_attestation": attestation,
        "resource_evidence": {
            "database_bytes": backup_actual_size,
            "maximum_database_bytes": maximum_database_bytes,
            "disk_free_bytes": disk_free_bytes,
            "required_free_bytes": required_free,
            "checkpoint_age_seconds": checkpoint_age,
            "backup_age_seconds": backup_age,
        },
        "frozen_source_hashes": observed_source_hashes,
        "annotation_loader_invoked": False,
        "annotation_rows_read": False,
        "outcomes_read": False,
        "annotation_authorized": False,
        "runtime_changed": False,
        "order_authority": False,
    }


def build_launch_manifest(root: Path = ROOT) -> dict[str, Any]:
    """Read metadata only; never open the SQLite backup or annotation rows."""
    launch_policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    canonical = json.loads((root / POLICY_PATH.relative_to(ROOT)).read_text(encoding="utf-8"))
    if launch_policy != canonical:
        raise ValueError("launch dry run requires the canonical frozen policy")
    if (
        launch_policy["authority"] != "READ_ONLY_DRY_RUN_NO_LAUNCH_AUTHORITY"
        or launch_policy["requirements"]["annotation_loader_invoked"] is not False
        or launch_policy["requirements"]["annotation_rows_read"] is not False
        or launch_policy["requirements"]["outcomes_read"] is not False
    ):
        raise ValueError("launch policy crosses the read-only boundary")

    paths = launch_policy["paths"]
    checkpoint = json.loads((root / paths["readiness_checkpoint"]).read_text(encoding="utf-8"))
    backup_status = json.loads((root / paths["backup_status"]).read_text(encoding="utf-8"))
    contract = json.loads(
        (root / launch_policy["frozen_sources"]["blind_preflight_contract"]["path"])
        .read_text(encoding="utf-8")
    )
    runner_policy = json.loads(
        (root / launch_policy["frozen_sources"]["runner_policy"]["path"])
        .read_text(encoding="utf-8")
    )
    if not all(validate(contract).values()):
        raise ValueError("frozen blind preflight contract is invalid")
    validate_runner_policy(runner_policy, contract)
    load_frozen_registration_order(contract)

    observed_hashes = {
        name: _sha256(root / pin["path"])
        if (root / pin["path"]).is_file()
        else None
        for name, pin in launch_policy["frozen_sources"].items()
    }
    backup_path = Path(str(backup_status.get("backup_path", "")))
    allowed_directory = (root / paths["allowed_backup_directory"]).resolve()
    resolved_backup = backup_path.resolve() if backup_path else None
    scoped = bool(resolved_backup and resolved_backup.parent == allowed_directory)
    actual_hash = _sha256(resolved_backup) if scoped and resolved_backup.is_file() else None
    actual_size = resolved_backup.stat().st_size if scoped and resolved_backup.is_file() else None
    sidecars_absent = bool(
        resolved_backup
        and all(
            not Path(str(resolved_backup) + suffix).exists()
            for suffix in ("-wal", "-shm", "-journal")
        )
    )
    report_path = (root / paths["planned_write_once_report"]).resolve()
    if report_path.parent != (root / paths["planned_write_once_report"]).parent.resolve():
        raise ValueError("planned report path resolution is unstable")
    disk_free = shutil.disk_usage(
        allowed_directory if allowed_directory.is_dir() else root
    ).free
    return evaluate_launch_manifest(
        checkpoint=checkpoint,
        backup_status=backup_status,
        contract=contract,
        runner_policy=runner_policy,
        launch_policy=launch_policy,
        observed_source_hashes=observed_hashes,
        backup_actual_sha256=actual_hash,
        backup_actual_size=actual_size,
        backup_path_scoped=scoped,
        backup_sidecars_absent=sidecars_absent,
        planned_report_exists=report_path.exists(),
        disk_free_bytes=disk_free,
        generated_at=datetime.now(timezone.utc),
    )


def latest_report_path(root: Path = ROOT) -> Path:
    """Resolve the replaceable dry-run report without granting launch authority."""
    policy = json.loads(
        (root / POLICY_PATH.relative_to(ROOT)).read_text(encoding="utf-8")
    )
    return root / policy["paths"]["latest_dry_run_report"]


def write_launch_manifest(path: Path, report: dict[str, Any]) -> None:
    """Atomically replace only the non-authoritative latest dry-run report."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def refresh_launch_manifest(root: Path = ROOT) -> dict[str, Any]:
    """Evaluate metadata-only launch readiness and refresh its latest report."""
    report = build_launch_manifest(root)
    write_launch_manifest(latest_report_path(root), report)
    return report


def main() -> int:
    report = refresh_launch_manifest(ROOT)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
