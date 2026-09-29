"""Independent liveness supervisor for the observation-only derivatives sidecar."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from adapters.process_lock import SingleInstanceLock
from adapters.operational_telemetry import (
    ExtendedSoakPolicy,
    build_extended_soak_telemetry,
    collect_process_metrics,
    load_extended_soak_policy,
)
from scripts.prepare_derivative_crowding_launch_manifest import (
    latest_report_path as launch_latest_report_path,
    refresh_launch_manifest,
)
from scripts.run_derivatives_sidecar_checkpoint import (
    append_trend_observation,
    build_checkpoint as build_readiness_checkpoint,
    load_policy as load_readiness_policy,
    write_checkpoint,
)


POLICY_VERSION = "derivatives-sidecar-supervisor-v1"
LOGGER = logging.getLogger("derivatives-sidecar-supervisor")


@dataclass(frozen=True, slots=True)
class SupervisorPolicy:
    authority: str
    sidecar_config: Path
    readiness_config: Path
    sidecar_heartbeat_path: Path
    heartbeat_path: Path
    event_journal_path: Path
    supervisor_log_path: Path
    child_stdout_path: Path
    child_stderr_path: Path
    supervisor_lock_path: Path
    heartbeat_interval_seconds: int
    child_startup_grace_seconds: int
    sidecar_stale_after_seconds: int
    health_attestation_interval_seconds: int
    readiness_attestation_interval_seconds: int
    stale_checks_before_restart: int
    child_stop_grace_seconds: int
    restart_backoff_seconds: int
    extended_soak_policy: ExtendedSoakPolicy
    real_order_submission: bool
    telegram_mutation: bool
    strategy_decisions: bool


def _resolve(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def load_policy(root: Path, path: Path) -> SupervisorPolicy:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("policy_version") != POLICY_VERSION:
        raise ValueError("unexpected sidecar supervisor policy_version")
    if payload.get("authority") != "OBSERVATION_ONLY":
        raise ValueError("supervisor authority must be OBSERVATION_ONLY")
    for forbidden in ("real_order_submission", "telegram_mutation", "strategy_decisions"):
        if payload.get(forbidden) is not False:
            raise ValueError(f"{forbidden} must be false")
    policy = SupervisorPolicy(
        authority=payload["authority"],
        sidecar_config=_resolve(root, payload["sidecar_config"]),
        readiness_config=_resolve(root, payload["readiness_config"]),
        sidecar_heartbeat_path=_resolve(root, payload["sidecar_heartbeat_path"]),
        heartbeat_path=_resolve(root, payload["heartbeat_path"]),
        event_journal_path=_resolve(root, payload["event_journal_path"]),
        supervisor_log_path=_resolve(root, payload["supervisor_log_path"]),
        child_stdout_path=_resolve(root, payload["child_stdout_path"]),
        child_stderr_path=_resolve(root, payload["child_stderr_path"]),
        supervisor_lock_path=_resolve(root, payload["supervisor_lock_path"]),
        heartbeat_interval_seconds=int(payload["heartbeat_interval_seconds"]),
        child_startup_grace_seconds=int(payload["child_startup_grace_seconds"]),
        sidecar_stale_after_seconds=int(payload["sidecar_stale_after_seconds"]),
        health_attestation_interval_seconds=int(payload["health_attestation_interval_seconds"]),
        readiness_attestation_interval_seconds=int(
            payload["readiness_attestation_interval_seconds"]
        ),
        stale_checks_before_restart=int(payload["stale_checks_before_restart"]),
        child_stop_grace_seconds=int(payload["child_stop_grace_seconds"]),
        restart_backoff_seconds=int(payload["restart_backoff_seconds"]),
        extended_soak_policy=load_extended_soak_policy(
            payload["extended_soak_telemetry"]
        ),
        real_order_submission=payload["real_order_submission"],
        telegram_mutation=payload["telegram_mutation"],
        strategy_decisions=payload["strategy_decisions"],
    )
    for required in (policy.sidecar_config, policy.readiness_config):
        if not required.exists():
            raise FileNotFoundError(required)
    if min(
        policy.heartbeat_interval_seconds,
        policy.child_startup_grace_seconds,
        policy.sidecar_stale_after_seconds,
        policy.health_attestation_interval_seconds,
        policy.readiness_attestation_interval_seconds,
        policy.stale_checks_before_restart,
        policy.child_stop_grace_seconds,
        policy.restart_backoff_seconds,
    ) <= 0:
        raise ValueError("all supervisor timing and count values must be positive")
    return policy


def child_command(
    root: Path, policy: SupervisorPolicy, *, python_executable: str
) -> list[str]:
    return [
        python_executable,
        "-B",
        str(root / "scripts" / "run_derivatives_sidecar.py"),
        "--config",
        str(policy.sidecar_config),
    ]


def append_event(
    path: Path,
    *,
    event_type: str,
    session_id: str,
    occurred_at: datetime,
    details: dict[str, Any],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    event = {
        "schema_version": 1,
        "event_type": event_type,
        "session_id": session_id,
        "occurred_at": occurred_at.astimezone(timezone.utc).isoformat(),
        "details": details,
        "authority": "OBSERVATION_ONLY",
        "strategy_decisions": False,
        "telegram_mutation": False,
        "real_order_submission": False,
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, sort_keys=True, separators=(",", ":")) + "\n")


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _optional_utc(value: object) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def sidecar_health(path: Path, *, now: datetime, stale_after_seconds: int) -> dict[str, Any]:
    if not path.exists():
        return {
            "status": "MISSING", "stale": True, "generated_at": None,
            "age_seconds": None, "last_run_status": None,
        }
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        generated_at = datetime.fromisoformat(str(payload["generated_at"]).replace("Z", "+00:00"))
        age_seconds = max(0.0, (now.astimezone(timezone.utc) - generated_at).total_seconds())
        last_run = payload.get("last_run") or {}
        storage = payload.get("storage") or {}
        backup = payload.get("backup") or {}
        authority_safe = bool(
            payload.get("authority") == "OBSERVATION_ONLY"
            and payload.get("strategy_decisions") is False
            and payload.get("telegram_mutation") is False
            and payload.get("paper_orders") is False
            and payload.get("real_order_submission") is False
        )
        last_run_status = last_run.get("status")
        failure_count = int(last_run.get("failure_count", 0))
        unresolved_gap_count = int(storage.get("unresolved_gap_count", 0))
        backup_status = backup.get("status")
        database_quick_check = storage.get("quick_check")
        database_schema_version = storage.get("schema_version")
        stale = bool(
            age_seconds > stale_after_seconds
            or not authority_safe
            or last_run_status not in {"COMPLETE", "DEGRADED"}
        )
        degraded_reasons: list[str] = []
        if last_run_status == "DEGRADED":
            degraded_reasons.append("LAST_RUN_DEGRADED")
        if failure_count > 0:
            degraded_reasons.append("COLLECTION_FAILURES_PRESENT")
        if unresolved_gap_count > 0:
            degraded_reasons.append("UNRESOLVED_GAPS_PRESENT")
        if backup_status != "VERIFIED":
            degraded_reasons.append("BACKUP_NOT_VERIFIED")
        if database_quick_check != "ok":
            degraded_reasons.append("DATABASE_QUICK_CHECK_FAILED")
        if database_schema_version != 2:
            degraded_reasons.append("DATABASE_SCHEMA_MISMATCH")
        operational_degraded = bool(degraded_reasons)
        status = "STALE" if stale else "DEGRADED" if operational_degraded else "FRESH"
        return {
            "status": status,
            "stale": stale,
            "operational_degraded": operational_degraded,
            "degraded_reasons": degraded_reasons,
            "generated_at": generated_at.astimezone(timezone.utc).isoformat(),
            "age_seconds": age_seconds,
            "last_run_status": last_run_status,
            "last_run_id": last_run.get("run_id"),
            "target_event_at": last_run.get("target_event_at"),
            "eligible_size": last_run.get("eligible_size"),
            "failure_count": failure_count,
            "unresolved_gap_count": unresolved_gap_count,
            "authority_safe": authority_safe,
            "backup_status": backup_status,
            "database_quick_check": database_quick_check,
            "database_schema_version": database_schema_version,
            "request_telemetry": payload.get("request_telemetry"),
        }
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {
            "status": "INVALID", "stale": True, "generated_at": None,
            "age_seconds": None, "last_run_status": None,
            "error": f"{type(exc).__name__}: {exc}",
        }


def supervision_action(
    *,
    child_running: bool,
    health_stale: bool,
    consecutive_stale_checks: int,
    stale_checks_before_restart: int,
    within_startup_grace: bool,
) -> str:
    if not child_running:
        return "RESTART_EXITED_CHILD"
    if within_startup_grace:
        return "MONITOR_STARTUP_GRACE"
    if health_stale and consecutive_stale_checks >= stale_checks_before_restart:
        return "RESTART_STALE_CHILD"
    return "MONITOR"


def _stop_child(child: subprocess.Popen[Any], grace_seconds: int) -> None:
    if child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=grace_seconds)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=grace_seconds)


def _configure_logging(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(path, encoding="utf-8")],
        force=True,
    )


def readiness_attestation(
    root: Path, config_path: Path, *, now: datetime
) -> dict[str, Any]:
    """Persist and summarize one read-only checkpoint for durable supervision."""
    policy = load_readiness_policy(root, config_path)
    checkpoint = build_readiness_checkpoint(policy, now=now)
    write_checkpoint(policy.report_path, checkpoint)
    if hasattr(policy, "trend_history_path"):
        append_trend_observation(policy.trend_history_path, checkpoint)
    continuity = checkpoint["continuity"]
    operations = checkpoint["operations"]
    return {
        "checkpoint_status": checkpoint["status"],
        "health_ok": checkpoint["health_ok"],
        "latest_common_target_at": continuity["latest_common_target_at"],
        "complete_panel_count": continuity["complete_panel_count"],
        "missing_or_invalid_panel_count": continuity[
            "missing_or_invalid_panel_count"
        ],
        "non_live_panel_count": continuity["non_live_panel_count"],
        "live_contiguous_suffix_panel_count": continuity[
            "live_contiguous_suffix_panel_count"
        ],
        "unresolved_gap_count": operations["unresolved_gap_count"],
        "post_epoch_non_complete_run_count": operations[
            "post_epoch_non_complete_run_count"
        ],
        "database_quick_check": operations["database_quick_check"],
        "database_user_version": operations["database_user_version"],
        "disk_space_safe": operations["disk_space_safe"],
        "authority": checkpoint["authority"]["mode"],
        "changes_trading_decisions": False,
    }


def launch_dry_run_attestation(root: Path) -> dict[str, Any]:
    """Refresh and summarize metadata-only launch readiness without authority."""
    report = refresh_launch_manifest(root)
    forbidden_true_fields = (
        "annotation_loader_invoked",
        "annotation_rows_read",
        "outcomes_read",
        "annotation_authorized",
        "runtime_changed",
        "order_authority",
    )
    unsafe = [
        name for name in forbidden_true_fields if report.get(name) is not False
    ]
    if unsafe:
        raise ValueError(
            "launch dry run crossed the read-only boundary: " + ",".join(unsafe)
        )
    blockers = report.get("blockers")
    if not isinstance(blockers, list):
        raise ValueError("launch dry run blockers must be a list")
    status = report.get("status")
    if not isinstance(status, str) or not status:
        raise ValueError("launch dry run status must be a non-empty string")
    planned_input = report.get("planned_input") or {}
    return {
        "launch_status": status,
        "blocker_codes": [
            str(item.get("code"))
            for item in blockers
            if isinstance(item, dict) and item.get("code")
        ],
        "planned_cutoff": planned_input.get("cutoff"),
        "database_sha256": planned_input.get("database_sha256"),
        "annotation_loader_invoked": False,
        "annotation_rows_read": False,
        "outcomes_read": False,
        "annotation_authorized": False,
        "runtime_changed": False,
        "order_authority": False,
        "changes_trading_decisions": False,
    }


def previous_launch_status(root: Path) -> str | None:
    """Recover the prior observed state so supervisor restarts do not fake transitions."""
    try:
        payload = json.loads(
            launch_latest_report_path(root).read_text(encoding="utf-8")
        )
        status = payload.get("status")
        return status if isinstance(status, str) and status else None
    except (FileNotFoundError, OSError, TypeError, ValueError, json.JSONDecodeError):
        return None


def launch_status_transition(
    previous_status: str | None, details: dict[str, Any]
) -> dict[str, Any] | None:
    """Return journal details only for a real launch-status transition."""
    current_status = details["launch_status"]
    if current_status == previous_status:
        return None
    return {
        **details,
        "from_status": previous_status,
        "to_status": current_status,
    }


def refresh_and_record_launch_status(
    root: Path,
    *,
    previous_status: str | None,
    event_journal_path: Path,
    session_id: str,
    occurred_at: datetime,
) -> str | None:
    """Refresh the report; journal only state changes or evaluation failures."""
    try:
        details = launch_dry_run_attestation(root)
        transition = launch_status_transition(previous_status, details)
        if transition is not None:
            append_event(
                event_journal_path,
                event_type="LAUNCH_DRY_RUN_STATUS_CHANGED",
                session_id=session_id,
                occurred_at=occurred_at,
                details=transition,
            )
        return details["launch_status"]
    except Exception as exc:
        append_event(
            event_journal_path,
            event_type="LAUNCH_DRY_RUN_FAILED",
            session_id=session_id,
            occurred_at=occurred_at,
            details={
                "error": f"{type(exc).__name__}: {str(exc)[:240]}",
                "changes_trading_decisions": False,
            },
        )
        return previous_status


def run(root: Path, policy: SupervisorPolicy) -> int:
    _configure_logging(policy.supervisor_log_path)
    lock = SingleInstanceLock(policy.supervisor_lock_path)
    lock.acquire()
    session_id = str(uuid4())
    child: subprocess.Popen[Any] | None = None
    stdout_handle: Any = None
    stderr_handle: Any = None
    restart_count = 0
    consecutive_stale = 0
    previous_health_status: str | None = None
    previous_launch_dry_run_status = previous_launch_status(root)
    last_attestation_at: datetime | None = None
    last_readiness_attestation_at: datetime | None = None
    child_started_monotonic = 0.0
    stop_event = "SUPERVISOR_STOPPED"
    append_event(
        policy.event_journal_path,
        event_type="SUPERVISOR_STARTED",
        session_id=session_id,
        occurred_at=datetime.now(timezone.utc),
        details={"supervisor_pid": os.getpid()},
    )
    try:
        while True:
            if child is None:
                policy.child_stdout_path.parent.mkdir(parents=True, exist_ok=True)
                policy.child_stderr_path.parent.mkdir(parents=True, exist_ok=True)
                stdout_handle = policy.child_stdout_path.open("a", encoding="utf-8")
                stderr_handle = policy.child_stderr_path.open("a", encoding="utf-8")
                child = subprocess.Popen(
                    child_command(root, policy, python_executable=sys.executable),
                    cwd=root,
                    stdout=stdout_handle,
                    stderr=stderr_handle,
                    text=True,
                )
                child_started_monotonic = time.monotonic()
                consecutive_stale = 0
                append_event(
                    policy.event_journal_path,
                    event_type="CHILD_STARTED",
                    session_id=session_id,
                    occurred_at=datetime.now(timezone.utc),
                    details={"child_pid": child.pid, "restart_count": restart_count},
                )

            now = datetime.now(timezone.utc)
            child_running = child.poll() is None
            health = sidecar_health(
                policy.sidecar_heartbeat_path,
                now=now,
                stale_after_seconds=policy.sidecar_stale_after_seconds,
            )
            request_metrics = health.get("request_telemetry")
            request_metrics = (
                request_metrics if isinstance(request_metrics, dict) else None
            )
            soak_telemetry = build_extended_soak_telemetry(
                now=now,
                policy=policy.extended_soak_policy,
                process_metrics=collect_process_metrics(child.pid),
                stream_observed_at={
                    "sidecar_heartbeat": _optional_utc(health.get("generated_at")),
                    "venue_request": _optional_utc(
                        request_metrics.get("last_success_at")
                        if request_metrics else None
                    ),
                },
                request_metrics=request_metrics,
                clock_offset_seconds=(
                    request_metrics.get("clock_offset_seconds")
                    if request_metrics else None
                ),
                clock_source=(
                    request_metrics.get("clock_source")
                    if request_metrics else None
                ),
            )
            if health["status"] != previous_health_status:
                append_event(
                    policy.event_journal_path,
                    event_type="SIDECAR_HEALTH_CHANGED",
                    session_id=session_id,
                    occurred_at=now,
                    details={
                        "from_status": previous_health_status,
                        "to_status": health["status"],
                        "child_pid": child.pid,
                    },
                )
                previous_health_status = health["status"]
            within_grace = (
                time.monotonic() - child_started_monotonic
                < policy.child_startup_grace_seconds
            )
            consecutive_stale = consecutive_stale + 1 if health["stale"] else 0
            action = supervision_action(
                child_running=child_running,
                health_stale=bool(health["stale"]),
                consecutive_stale_checks=consecutive_stale,
                stale_checks_before_restart=policy.stale_checks_before_restart,
                within_startup_grace=within_grace,
            )
            if (
                last_attestation_at is None
                or (now - last_attestation_at).total_seconds()
                >= policy.health_attestation_interval_seconds
            ):
                append_event(
                    policy.event_journal_path,
                    event_type="HEALTH_ATTESTATION",
                    session_id=session_id,
                    occurred_at=now,
                    details={
                        "child_pid": child.pid,
                        "child_running": child_running,
                        "health_status": health["status"],
                        "last_run_id": health.get("last_run_id"),
                        "target_event_at": health.get("target_event_at"),
                        "unresolved_gap_count": health.get("unresolved_gap_count"),
                        "backup_status": health.get("backup_status"),
                        "extended_soak_status": soak_telemetry["status"],
                        "extended_soak_reason_codes": soak_telemetry[
                            "reason_codes"
                        ],
                        "extended_soak_telemetry": soak_telemetry,
                    },
                )
                last_attestation_at = now
            _atomic_json(policy.heartbeat_path, {
                "schema_version": 1,
                "policy_version": POLICY_VERSION,
                "generated_at": now.isoformat(),
                "supervisor_pid": os.getpid(),
                "child_pid": child.pid,
                "child_running": child_running,
                "child_return_code": child.poll(),
                "restart_count": restart_count,
                "consecutive_stale_checks": consecutive_stale,
                "within_startup_grace": within_grace,
                "action": action,
                "sidecar_health": health,
                "extended_soak_telemetry": soak_telemetry,
                "authority": "OBSERVATION_ONLY",
                "strategy_decisions": False,
                "telegram_mutation": False,
                "paper_orders": False,
                "real_order_submission": False,
            })
            if (
                last_readiness_attestation_at is None
                or (now - last_readiness_attestation_at).total_seconds()
                >= policy.readiness_attestation_interval_seconds
            ):
                try:
                    details = readiness_attestation(
                        root, policy.readiness_config, now=now
                    )
                    event_type = "READINESS_ATTESTATION"
                except Exception as exc:
                    details = {
                        "error": f"{type(exc).__name__}: {str(exc)[:240]}",
                        "changes_trading_decisions": False,
                    }
                    event_type = "READINESS_ATTESTATION_FAILED"
                append_event(
                    policy.event_journal_path,
                    event_type=event_type,
                    session_id=session_id,
                    occurred_at=now,
                    details=details,
                )
                if event_type == "READINESS_ATTESTATION":
                    previous_launch_dry_run_status = refresh_and_record_launch_status(
                        root,
                        previous_status=previous_launch_dry_run_status,
                        event_journal_path=policy.event_journal_path,
                        session_id=session_id,
                        occurred_at=now,
                    )
                last_readiness_attestation_at = now
            if action.startswith("RESTART_"):
                append_event(
                    policy.event_journal_path,
                    event_type="CHILD_RESTART_REQUESTED",
                    session_id=session_id,
                    occurred_at=now,
                    details={
                        "reason": action,
                        "child_pid": child.pid,
                        "child_return_code": child.poll(),
                        "restart_count_before": restart_count,
                    },
                )
                _stop_child(child, policy.child_stop_grace_seconds)
                stdout_handle.close()
                stderr_handle.close()
                child = None
                stdout_handle = stderr_handle = None
                restart_count += 1
                time.sleep(policy.restart_backoff_seconds)
                continue
            time.sleep(policy.heartbeat_interval_seconds)
    except KeyboardInterrupt:
        stop_event = "SUPERVISOR_INTERRUPTED"
        return 0
    finally:
        if child is not None:
            _stop_child(child, policy.child_stop_grace_seconds)
        if stdout_handle is not None:
            stdout_handle.close()
        if stderr_handle is not None:
            stderr_handle.close()
        append_event(
            policy.event_journal_path,
            event_type=stop_event,
            session_id=session_id,
            occurred_at=datetime.now(timezone.utc),
            details={"supervisor_pid": os.getpid()},
        )
        lock.release()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default="configs/operations/derivatives_sidecar_supervisor_v1.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    policy = load_policy(root, _resolve(root, args.config))
    return run(root, policy)


if __name__ == "__main__":
    raise SystemExit(main())
