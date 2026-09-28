"""Supervise the observation-only forward collector and emit an atomic heartbeat."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
from typing import Any, Sequence
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from adapters.process_lock import SingleInstanceLock
from adapters.public_request_telemetry import read_public_request_telemetry
from adapters.operational_telemetry import (
    ExtendedSoakPolicy,
    build_extended_soak_telemetry,
    collect_process_metrics,
    load_extended_soak_policy,
)
from scripts.shadow_journal_backup import create_verified_backup


LOGGER = logging.getLogger("forward_shadow_supervisor")


@dataclass(frozen=True)
class SupervisorPolicy:
    collector_config: Path
    journal_path: Path
    cohort_id: str
    interval: str
    heartbeat_path: Path
    event_journal_path: Path
    backup_directory: Path
    backup_status_path: Path
    supervisor_log_path: Path
    collector_stdout_path: Path
    collector_stderr_path: Path
    supervisor_lock_path: Path
    request_telemetry_path: Path
    request_resilience_config: Path
    heartbeat_interval_seconds: int
    collector_startup_grace_seconds: int
    strategy_pipeline_startup_grace_seconds: int
    panel_stale_after_seconds: int
    coverage_settle_seconds: int
    health_attestation_interval_seconds: int
    backup_interval_seconds: int
    backup_retry_seconds: int
    backup_retention_count: int
    stale_checks_before_restart: int
    collector_stop_grace_seconds: int
    restart_backoff_seconds: int
    extended_soak_policy: ExtendedSoakPolicy


def _resolve(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def load_policy(root: Path, config_path: Path) -> SupervisorPolicy:
    payload = json.loads(config_path.read_text(encoding="utf-8"))
    if payload.get("policy_version") != "forward-shadow-supervisor-v1":
        raise ValueError("unsupported supervisor policy_version")
    if payload.get("authority") != "OBSERVATION_ONLY":
        raise ValueError("supervisor authority must remain OBSERVATION_ONLY")
    if payload.get("real_order_submission") is not False:
        raise ValueError("real_order_submission must be false")
    if payload.get("telegram_mutation") is not False:
        raise ValueError("telegram_mutation must be false")
    numeric = (
        "heartbeat_interval_seconds",
        "collector_startup_grace_seconds",
        "strategy_pipeline_startup_grace_seconds",
        "panel_stale_after_seconds",
        "coverage_settle_seconds",
        "health_attestation_interval_seconds",
        "backup_interval_seconds",
        "backup_retry_seconds",
        "backup_retention_count",
        "stale_checks_before_restart",
        "collector_stop_grace_seconds",
        "restart_backoff_seconds",
    )
    if any(int(payload[name]) <= 0 for name in numeric):
        raise ValueError("supervisor timing values must be positive")
    return SupervisorPolicy(
        collector_config=_resolve(root, payload["collector_config"]),
        journal_path=_resolve(root, payload["journal_path"]),
        cohort_id=str(payload["cohort_id"]),
        interval=str(payload["interval"]),
        heartbeat_path=_resolve(root, payload["heartbeat_path"]),
        event_journal_path=_resolve(root, payload["event_journal_path"]),
        backup_directory=_resolve(root, payload["backup_directory"]),
        backup_status_path=_resolve(root, payload["backup_status_path"]),
        supervisor_log_path=_resolve(root, payload["supervisor_log_path"]),
        collector_stdout_path=_resolve(root, payload["collector_stdout_path"]),
        collector_stderr_path=_resolve(root, payload["collector_stderr_path"]),
        supervisor_lock_path=_resolve(root, payload["supervisor_lock_path"]),
        request_telemetry_path=_resolve(root, payload["request_telemetry_path"]),
        request_resilience_config=_resolve(
            root, payload["request_resilience_config"]
        ),
        heartbeat_interval_seconds=int(payload["heartbeat_interval_seconds"]),
        collector_startup_grace_seconds=int(payload["collector_startup_grace_seconds"]),
        strategy_pipeline_startup_grace_seconds=int(
            payload["strategy_pipeline_startup_grace_seconds"]
        ),
        panel_stale_after_seconds=int(payload["panel_stale_after_seconds"]),
        coverage_settle_seconds=int(payload["coverage_settle_seconds"]),
        health_attestation_interval_seconds=int(
            payload["health_attestation_interval_seconds"]
        ),
        backup_interval_seconds=int(payload["backup_interval_seconds"]),
        backup_retry_seconds=int(payload["backup_retry_seconds"]),
        backup_retention_count=int(payload["backup_retention_count"]),
        stale_checks_before_restart=int(payload["stale_checks_before_restart"]),
        collector_stop_grace_seconds=int(payload["collector_stop_grace_seconds"]),
        restart_backoff_seconds=int(payload["restart_backoff_seconds"]),
        extended_soak_policy=load_extended_soak_policy(
            payload["extended_soak_telemetry"]
        ),
    )


def collector_command(
    root: Path, policy: SupervisorPolicy, *, python_executable: str
) -> list[str]:
    config = json.loads(policy.collector_config.read_text(encoding="utf-8"))
    symbols = [str(item) for item in config["htf_model"]["universe_symbols"]]
    if not symbols:
        raise ValueError("collector universe cannot be empty")
    if config.get("cohort_id") != policy.cohort_id:
        raise ValueError("supervisor and collector cohort_id differ")
    return [
        python_executable,
        "-B",
        "-m",
        "src.cli.live_runner",
        "--symbols",
        *symbols,
        "--interval",
        policy.interval,
        "--htf-shadow-config",
        str(policy.collector_config.relative_to(root)),
        "--request-telemetry-path",
        str(policy.request_telemetry_path.relative_to(root)),
        "--request-resilience-config",
        str(policy.request_resilience_config.relative_to(root)),
        "--htf-shadow-only",
    ]


def panel_health(
    journal_path: Path,
    cohort_id: str,
    expected_symbols: Sequence[str],
    *,
    now: datetime,
    stale_after_seconds: int,
    coverage_settle_seconds: int,
) -> dict[str, Any]:
    expected = tuple(dict.fromkeys(str(symbol) for symbol in expected_symbols))
    if not expected:
        raise ValueError("expected_symbols cannot be empty")
    placeholders = ",".join("?" for _ in expected)
    base = {
        "cohort_id": cohort_id,
        "expected_symbols": len(expected),
        "stale_after_seconds": stale_after_seconds,
        "coverage_settle_seconds": coverage_settle_seconds,
    }
    if not journal_path.exists():
        return {**base, "status": "NO_JOURNAL", "stale": True}
    connection = sqlite3.connect(
        f"file:{journal_path.as_posix()}?mode=ro", uri=True, timeout=5
    )
    connection.row_factory = sqlite3.Row
    try:
        table = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='portfolio_return_observations'"
        ).fetchone()
        if table is None:
            return {**base, "status": "NO_TABLE", "stale": True}
        latest_observed = connection.execute(
            f"""SELECT event_time, MAX(available_at) AS available_at
                FROM portfolio_return_observations
                WHERE cohort_id=? AND symbol IN ({placeholders})
                GROUP BY event_time ORDER BY event_time DESC LIMIT 1""",
            (cohort_id, *expected),
        ).fetchone()
        latest_symbols: set[str] = set()
        if latest_observed is not None:
            latest_symbols = {
                str(item["symbol"])
                for item in connection.execute(
                    f"""SELECT DISTINCT symbol
                        FROM portfolio_return_observations
                        WHERE cohort_id=? AND event_time=?
                          AND symbol IN ({placeholders})""",
                    (cohort_id, latest_observed["event_time"], *expected),
                )
            }
        row = connection.execute(
            f"""SELECT event_time, MAX(available_at) AS available_at,
                      COUNT(DISTINCT symbol) AS symbol_count,
                      SUM(CASE WHEN quality='LIVE' THEN 1 ELSE 0 END) AS live_rows
               FROM portfolio_return_observations
               WHERE cohort_id=? AND symbol IN ({placeholders})
               GROUP BY event_time
               HAVING COUNT(DISTINCT symbol)>=?
               ORDER BY event_time DESC LIMIT 1""",
            (cohort_id, *expected, len(expected)),
        ).fetchone()
    finally:
        connection.close()
    latest_observed_age_seconds = None
    latest_observed_settled = False
    if latest_observed is not None:
        latest_observed_available_at = datetime.fromisoformat(
            str(latest_observed["available_at"]).replace("Z", "+00:00")
        )
        latest_observed_age_seconds = max(
            0.0, (now - latest_observed_available_at).total_seconds()
        )
        latest_observed_settled = (
            latest_observed_age_seconds >= coverage_settle_seconds
        )
    if row is None:
        return {
            **base,
            "status": "NO_COMPLETE_PANEL",
            "stale": True,
            "latest_observed_event_time": (
                str(latest_observed["event_time"])
                if latest_observed is not None else None
            ),
            "latest_observed_missing_symbols": sorted(set(expected) - latest_symbols),
            "latest_observed_symbol_count": len(latest_symbols),
            "latest_observed_coverage": len(latest_symbols) / len(expected),
            "latest_observed_age_seconds": latest_observed_age_seconds,
            "latest_observed_settled": latest_observed_settled,
        }
    available_at = datetime.fromisoformat(
        str(row["available_at"]).replace("Z", "+00:00")
    )
    age_seconds = max(0.0, (now - available_at).total_seconds())
    stale = age_seconds > stale_after_seconds
    return {
        **base,
        "status": "STALE" if stale else "FRESH",
        "stale": stale,
        "latest_complete_event_time": str(row["event_time"]),
        "latest_complete_available_at": str(row["available_at"]),
        "latest_complete_age_seconds": age_seconds,
        "latest_observed_event_time": (
            str(latest_observed["event_time"])
            if latest_observed is not None else None
        ),
        "latest_observed_missing_symbols": sorted(set(expected) - latest_symbols),
        "latest_observed_symbol_count": len(latest_symbols),
        "latest_observed_coverage": len(latest_symbols) / len(expected),
        "latest_observed_age_seconds": latest_observed_age_seconds,
        "latest_observed_settled": latest_observed_settled,
        "symbol_count": int(row["symbol_count"]),
        "all_rows_live": int(row["live_rows"]) >= len(expected),
    }


def strategy_pipeline_health(
    journal_path: Path,
    cohort_id: str,
    expected_symbols: Sequence[str],
    *,
    policy_version: str,
    strategy_policy_version: str,
    now: datetime,
    stale_after_seconds: int,
) -> dict[str, Any]:
    """Require a recent healthy LIVE strategy visit for every cohort symbol."""
    expected = tuple(dict.fromkeys(str(symbol) for symbol in expected_symbols))
    if not expected:
        raise ValueError("expected_symbols cannot be empty")
    placeholders = ",".join("?" for _ in expected)
    base = {
        "cohort_id": cohort_id,
        "expected_symbols": len(expected),
        "stale_after_seconds": stale_after_seconds,
        "policy_version": policy_version,
        "strategy_policy_version": strategy_policy_version,
    }
    if not journal_path.exists():
        return {**base, "status": "NO_JOURNAL", "stale": True}
    connection = sqlite3.connect(
        f"file:{journal_path.as_posix()}?mode=ro", uri=True, timeout=5
    )
    connection.row_factory = sqlite3.Row
    try:
        table = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='htf_strategy_evaluations'"
        ).fetchone()
        if table is None:
            return {**base, "status": "NO_TABLE", "stale": True}
        parameters = (
            cohort_id, policy_version, strategy_policy_version, *expected,
        )
        latest = connection.execute(
            f"""SELECT event_time, MAX(available_at) AS available_at
                FROM htf_strategy_evaluations
                WHERE cohort_id=? AND policy_version=?
                  AND strategy_policy_version=?
                  AND symbol IN ({placeholders})
                GROUP BY event_time ORDER BY event_time DESC LIMIT 1""",
            parameters,
        ).fetchone()
        latest_rows = [] if latest is None else list(connection.execute(
            f"""SELECT symbol, quality, status
                FROM htf_strategy_evaluations
                WHERE cohort_id=? AND policy_version=?
                  AND strategy_policy_version=? AND event_time=?
                  AND symbol IN ({placeholders})""",
            (
                cohort_id, policy_version, strategy_policy_version,
                latest["event_time"], *expected,
            ),
        ))
        row = connection.execute(
            f"""SELECT event_time, MAX(available_at) AS available_at,
                       COUNT(DISTINCT symbol) AS symbol_count,
                       SUM(CASE WHEN quality='LIVE' THEN 1 ELSE 0 END) AS live_rows,
                       SUM(CASE WHEN status IN (
                           'EVALUATED','PREFILTER_NO_NEW_FVG'
                       ) THEN 1 ELSE 0 END) AS healthy_rows
                FROM htf_strategy_evaluations
                WHERE cohort_id=? AND policy_version=?
                  AND strategy_policy_version=?
                  AND symbol IN ({placeholders})
                GROUP BY event_time
                HAVING COUNT(DISTINCT symbol)>=?
                   AND SUM(CASE WHEN quality='LIVE' THEN 1 ELSE 0 END)>=?
                   AND SUM(CASE WHEN status IN (
                       'EVALUATED','PREFILTER_NO_NEW_FVG'
                   ) THEN 1 ELSE 0 END)>=?
                ORDER BY event_time DESC LIMIT 1""",
            (*parameters, len(expected), len(expected), len(expected)),
        ).fetchone()
    finally:
        connection.close()
    latest_symbols = {str(item["symbol"]) for item in latest_rows}
    latest_bad_statuses = Counter(
        str(item["status"])
        for item in latest_rows
        if item["status"] not in {"EVALUATED", "PREFILTER_NO_NEW_FVG"}
    )
    if row is None:
        return {
            **base,
            "status": "NO_HEALTHY_COMPLETE_EVALUATION",
            "stale": True,
            "latest_observed_event_time": (
                str(latest["event_time"]) if latest is not None else None
            ),
            "latest_observed_missing_symbols": sorted(set(expected) - latest_symbols),
            "latest_observed_symbol_count": len(latest_symbols),
            "latest_bad_statuses": dict(sorted(latest_bad_statuses.items())),
        }
    available_at = datetime.fromisoformat(
        str(row["available_at"]).replace("Z", "+00:00")
    )
    age_seconds = max(0.0, (now - available_at).total_seconds())
    stale = age_seconds > stale_after_seconds
    return {
        **base,
        "status": "STALE" if stale else "FRESH",
        "stale": stale,
        "latest_complete_event_time": str(row["event_time"]),
        "latest_complete_available_at": str(row["available_at"]),
        "latest_complete_age_seconds": age_seconds,
        "latest_observed_event_time": (
            str(latest["event_time"]) if latest is not None else None
        ),
        "latest_observed_missing_symbols": sorted(set(expected) - latest_symbols),
        "latest_observed_symbol_count": len(latest_symbols),
        "latest_bad_statuses": dict(sorted(latest_bad_statuses.items())),
        "symbol_count": int(row["symbol_count"]),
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
        return "WAIT_STARTUP"
    if health_stale and consecutive_stale_checks >= stale_checks_before_restart:
        return "RESTART_STALE_CHILD"
    return "MONITOR"


def _atomic_heartbeat(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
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


def append_supervisor_event(
    path: Path,
    *,
    event_type: str,
    session_id: str,
    occurred_at: datetime,
    details: dict[str, Any] | None = None,
) -> None:
    """Durably append one sparse operational fact; never affects decisions."""
    payload = {
        "schema_version": 1,
        "occurred_at": occurred_at.astimezone(timezone.utc).isoformat(),
        "event_type": event_type,
        "session_id": session_id,
        "authority": "OBSERVATION_ONLY",
        "details": details or {},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _stop_child(child: subprocess.Popen[Any], grace_seconds: int) -> None:
    if child.poll() is not None:
        return
    child.terminate()
    try:
        child.wait(timeout=grace_seconds)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=10)


def run(root: Path, policy: SupervisorPolicy) -> int:
    config = json.loads(policy.collector_config.read_text(encoding="utf-8"))
    expected_symbols = tuple(config["htf_model"]["universe_symbols"])
    evaluation_config = config.get("strategy_evaluation_observation", {})
    if not evaluation_config.get("enabled", False):
        raise ValueError("strategy_evaluation_observation must be enabled")
    evaluation_policy_version = str(evaluation_config["policy_version"])
    strategy_policy_version = "exp0022-htf-strong-reclaim-v1"
    command = collector_command(root, policy, python_executable=sys.executable)
    policy.supervisor_log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(policy.supervisor_log_path, encoding="utf-8")],
    )
    lock = SingleInstanceLock(policy.supervisor_lock_path)
    lock.acquire()
    session_id = str(uuid4())
    child: subprocess.Popen[Any] | None = None
    stdout_handle = None
    stderr_handle = None
    restart_count = 0
    consecutive_stale = 0
    child_started = 0.0
    child_launch_id: str | None = None
    previous_health_status: str | None = None
    previous_strategy_health_status: str | None = None
    previous_missing_symbols: tuple[str, ...] | None = None
    last_health_attestation_at: datetime | None = None
    next_backup_attempt = 0.0
    backup_status: dict[str, Any] = {"status": "NOT_ATTEMPTED"}
    stop_event = "SUPERVISOR_STOPPED"
    append_supervisor_event(
        policy.event_journal_path,
        event_type="SUPERVISOR_STARTED",
        session_id=session_id,
        occurred_at=datetime.now(timezone.utc),
        details={"supervisor_pid": os.getpid(), "cohort_id": policy.cohort_id},
    )
    try:
        while True:
            if child is None:
                policy.collector_stdout_path.parent.mkdir(parents=True, exist_ok=True)
                stdout_handle = policy.collector_stdout_path.open("a", encoding="utf-8")
                stderr_handle = policy.collector_stderr_path.open("a", encoding="utf-8")
                creationflags = (
                    subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                )
                child_launch_id = str(uuid4())
                child_environment = os.environ.copy()
                child_environment[
                    "ICT_HTF_REQUEST_TELEMETRY_LAUNCH_ID"
                ] = child_launch_id
                child = subprocess.Popen(
                    command,
                    cwd=root,
                    stdout=stdout_handle,
                    stderr=stderr_handle,
                    creationflags=creationflags,
                    env=child_environment,
                )
                child_started = time.monotonic()
                consecutive_stale = 0
                last_health_attestation_at = None
                LOGGER.info("Collector started; pid=%s restart_count=%s", child.pid, restart_count)
                append_supervisor_event(
                    policy.event_journal_path,
                    event_type="COLLECTOR_STARTED",
                    session_id=session_id,
                    occurred_at=datetime.now(timezone.utc),
                    details={
                        "collector_pid": child.pid,
                        "restart_count_in_session": restart_count,
                        "cohort_id": policy.cohort_id,
                    },
                )

            now = datetime.now(timezone.utc)
            try:
                health = panel_health(
                    policy.journal_path,
                    policy.cohort_id,
                    expected_symbols,
                    now=now,
                    stale_after_seconds=policy.panel_stale_after_seconds,
                    coverage_settle_seconds=policy.coverage_settle_seconds,
                )
            except Exception as exc:
                health = {
                    "cohort_id": policy.cohort_id,
                    "status": "HEALTH_CHECK_ERROR",
                    "stale": True,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            try:
                strategy_health = strategy_pipeline_health(
                    policy.journal_path,
                    policy.cohort_id,
                    expected_symbols,
                    policy_version=evaluation_policy_version,
                    strategy_policy_version=strategy_policy_version,
                    now=now,
                    stale_after_seconds=policy.panel_stale_after_seconds,
                )
            except Exception as exc:
                strategy_health = {
                    "cohort_id": policy.cohort_id,
                    "status": "HEALTH_CHECK_ERROR",
                    "stale": True,
                    "error": f"{type(exc).__name__}: {exc}",
                }
            child_running = child.poll() is None
            request_snapshot = read_public_request_telemetry(
                policy.request_telemetry_path,
                expected_launch_id=child_launch_id or "MISSING_LAUNCH_ID",
                now=now,
                stale_after_seconds=(
                    policy.extended_soak_policy.stream_stale_after_seconds
                ),
            )
            request_metrics = None
            clock_offset_seconds = None
            clock_source = None
            clock_observed_at = None
            clock_uncertainty_seconds = None
            if request_snapshot["status"] in {"AVAILABLE", "STALE"}:
                request_metrics = dict(request_snapshot["requests"])
                request_metrics["telemetry_status"] = request_snapshot["status"]
                request_metrics["telemetry_age_seconds"] = request_snapshot[
                    "age_seconds"
                ]
                request_clock = request_snapshot["clock"]
                if request_clock.get("offset_seconds") is not None:
                    clock_offset_seconds = float(request_clock["offset_seconds"])
                    clock_source = request_clock.get("source")
                    clock_observed_at = _optional_utc(
                        request_clock.get("observed_at")
                    )
                    clock_uncertainty_seconds = float(
                        request_clock["uncertainty_seconds"]
                    )
            soak_telemetry = build_extended_soak_telemetry(
                now=now,
                policy=policy.extended_soak_policy,
                process_metrics=collect_process_metrics(child.pid),
                stream_observed_at={
                    "market_panel": _optional_utc(
                        health.get("latest_complete_available_at")
                    ),
                    "strategy_pipeline": _optional_utc(
                        strategy_health.get("latest_complete_available_at")
                    ),
                },
                request_metrics=request_metrics,
                clock_offset_seconds=clock_offset_seconds,
                clock_source=clock_source,
                clock_observed_at=clock_observed_at,
                clock_uncertainty_seconds=clock_uncertainty_seconds,
            )
            soak_telemetry["request_telemetry_source"] = {
                "status": request_snapshot["status"],
                "path": str(policy.request_telemetry_path),
                "age_seconds": request_snapshot.get("age_seconds"),
                "launcher_process_id": child.pid,
                "expected_launch_id": child_launch_id,
                "observed_launch_id": request_snapshot.get("launch_id"),
                "observed_process_id": request_snapshot.get("process_id"),
            }
            health_status = str(health["status"])
            if health_status != previous_health_status:
                append_supervisor_event(
                    policy.event_journal_path,
                    event_type="PANEL_HEALTH_CHANGED",
                    session_id=session_id,
                    occurred_at=now,
                    details={
                        "from_status": previous_health_status,
                        "to_status": health_status,
                        "stale": bool(health["stale"]),
                    },
                )
                previous_health_status = health_status
            strategy_health_status = str(strategy_health["status"])
            if strategy_health_status != previous_strategy_health_status:
                append_supervisor_event(
                    policy.event_journal_path,
                    event_type="STRATEGY_PIPELINE_HEALTH_CHANGED",
                    session_id=session_id,
                    occurred_at=now,
                    details={
                        "from_status": previous_strategy_health_status,
                        "to_status": strategy_health_status,
                        "stale": bool(strategy_health["stale"]),
                        "latest_complete_event_time": strategy_health.get(
                            "latest_complete_event_time"
                        ),
                        "missing_symbols": strategy_health.get(
                            "latest_observed_missing_symbols", []
                        ),
                        "bad_statuses": strategy_health.get(
                            "latest_bad_statuses", {}
                        ),
                    },
                )
                previous_strategy_health_status = strategy_health_status
            if health.get("latest_observed_settled"):
                missing_symbols = tuple(health["latest_observed_missing_symbols"])
                if missing_symbols != previous_missing_symbols:
                    append_supervisor_event(
                        policy.event_journal_path,
                        event_type="SYMBOL_COVERAGE_CHANGED",
                        session_id=session_id,
                        occurred_at=now,
                        details={
                            "latest_observed_event_time": health.get(
                                "latest_observed_event_time"
                            ),
                            "missing_symbols": list(missing_symbols),
                            "missing_count": len(missing_symbols),
                            "observed_symbol_count": health.get(
                                "latest_observed_symbol_count"
                            ),
                            "coverage": health.get("latest_observed_coverage"),
                        },
                    )
                    previous_missing_symbols = missing_symbols
            if time.monotonic() >= next_backup_attempt:
                try:
                    backup_status = create_verified_backup(
                        policy.journal_path,
                        policy.backup_directory,
                        policy.backup_status_path,
                        now=now,
                        retention_count=policy.backup_retention_count,
                    )
                    next_backup_attempt = (
                        time.monotonic() + policy.backup_interval_seconds
                    )
                    append_supervisor_event(
                        policy.event_journal_path,
                        event_type="JOURNAL_BACKUP_SUCCEEDED",
                        session_id=session_id,
                        occurred_at=now,
                        details={
                            "backup_path": backup_status["backup_path"],
                            "size_bytes": backup_status["size_bytes"],
                            "page_count": backup_status["page_count"],
                            "quick_check": backup_status["quick_check"],
                            "file_sha256": backup_status["file_sha256"],
                            "restore_probe": backup_status["restore_probe"],
                            "required_table_count": backup_status[
                                "required_table_count"
                            ],
                            "retained_backups": backup_status["retained_backups"],
                            "removed_backups": backup_status["removed_backups"],
                        },
                    )
                    LOGGER.info(
                        "Verified journal backup created: %s",
                        backup_status["backup_path"],
                    )
                except Exception as exc:
                    next_backup_attempt = time.monotonic() + policy.backup_retry_seconds
                    backup_status = {
                        "schema_version": 2,
                        "generated_at": now.isoformat(),
                        "status": "FAILED",
                        "error": f"{type(exc).__name__}: {exc}",
                        "authority": "OBSERVATION_ONLY",
                        "source_mutated": False,
                    }
                    _atomic_heartbeat(policy.backup_status_path, backup_status)
                    append_supervisor_event(
                        policy.event_journal_path,
                        event_type="JOURNAL_BACKUP_FAILED",
                        session_id=session_id,
                        occurred_at=now,
                        details={"error": backup_status["error"]},
                    )
                    LOGGER.exception("Journal backup failed; collector remains active")
            if (
                last_health_attestation_at is None
                or (now - last_health_attestation_at).total_seconds()
                >= policy.health_attestation_interval_seconds
            ):
                append_supervisor_event(
                    policy.event_journal_path,
                    event_type="HEALTH_ATTESTATION",
                    session_id=session_id,
                    occurred_at=now,
                    details={
                        "collector_pid": child.pid,
                        "collector_running": child_running,
                        "panel_health_status": health_status,
                        "panel_stale": bool(health["stale"]),
                        "strategy_pipeline_health_status": strategy_health_status,
                        "strategy_pipeline_stale": bool(strategy_health["stale"]),
                        "strategy_pipeline_latest_complete_event_time": (
                            strategy_health.get("latest_complete_event_time")
                        ),
                        "latest_complete_event_time": health.get(
                            "latest_complete_event_time"
                        ),
                        "latest_observed_event_time": health.get(
                            "latest_observed_event_time"
                        ),
                        "observed_symbol_count": health.get(
                            "latest_observed_symbol_count"
                        ),
                        "missing_symbol_count": len(
                            health.get("latest_observed_missing_symbols", [])
                        ),
                        "coverage": health.get("latest_observed_coverage"),
                        "journal_backup_status": backup_status.get("status"),
                        "journal_backup_generated_at": backup_status.get(
                            "generated_at"
                        ),
                        "extended_soak_status": soak_telemetry["status"],
                        "extended_soak_reason_codes": soak_telemetry[
                            "reason_codes"
                        ],
                        "extended_soak_telemetry": soak_telemetry,
                    },
                )
                last_health_attestation_at = now
            child_age_seconds = time.monotonic() - child_started
            strategy_within_startup_grace = (
                child_age_seconds < policy.strategy_pipeline_startup_grace_seconds
            )
            strategy_stale_for_restart = bool(
                strategy_health["stale"] and not strategy_within_startup_grace
            )
            combined_stale = bool(health["stale"] or strategy_stale_for_restart)
            consecutive_stale = consecutive_stale + 1 if combined_stale else 0
            action = supervision_action(
                child_running=child_running,
                health_stale=combined_stale,
                consecutive_stale_checks=consecutive_stale,
                stale_checks_before_restart=policy.stale_checks_before_restart,
                within_startup_grace=(
                    child_age_seconds < policy.collector_startup_grace_seconds
                ),
            )
            _atomic_heartbeat(policy.heartbeat_path, {
                "schema_version": 1,
                "policy_version": "forward-shadow-supervisor-v1",
                "generated_at": now.isoformat(),
                "supervisor_pid": os.getpid(),
                "collector_pid": child.pid,
                "collector_running": child_running,
                "collector_return_code": child.poll(),
                "restart_count": restart_count,
                "consecutive_stale_checks": consecutive_stale,
                "action": action,
                "panel_health": health,
                "strategy_pipeline_health": strategy_health,
                "strategy_pipeline_within_startup_grace": (
                    strategy_within_startup_grace
                ),
                "journal_backup": backup_status,
                "extended_soak_telemetry": soak_telemetry,
                "authority": "OBSERVATION_ONLY",
                "real_order_submission": False,
                "telegram_mutation": False,
            })
            if action.startswith("RESTART_"):
                LOGGER.warning("%s; health=%s", action, health)
                append_supervisor_event(
                    policy.event_journal_path,
                    event_type="COLLECTOR_RESTART_REQUESTED",
                    session_id=session_id,
                    occurred_at=now,
                    details={
                        "reason": action,
                        "collector_pid": child.pid,
                        "collector_return_code": child.poll(),
                        "panel_health_status": health_status,
                        "strategy_pipeline_health_status": strategy_health_status,
                        "consecutive_stale_checks": consecutive_stale,
                        "restart_count_before": restart_count,
                    },
                )
                _stop_child(child, policy.collector_stop_grace_seconds)
                if stdout_handle is not None:
                    stdout_handle.close()
                if stderr_handle is not None:
                    stderr_handle.close()
                child = None
                child_launch_id = None
                stdout_handle = stderr_handle = None
                restart_count += 1
                time.sleep(policy.restart_backoff_seconds)
                continue
            time.sleep(policy.heartbeat_interval_seconds)
    except KeyboardInterrupt:
        LOGGER.info("Supervisor interrupted")
        stop_event = "SUPERVISOR_INTERRUPTED"
        return 0
    finally:
        if child is not None:
            _stop_child(child, policy.collector_stop_grace_seconds)
        if stdout_handle is not None:
            stdout_handle.close()
        if stderr_handle is not None:
            stderr_handle.close()
        append_supervisor_event(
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
        default="configs/operations/forward_shadow_supervisor_v1.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    policy = load_policy(root, _resolve(root, args.config))
    return run(root, policy)


if __name__ == "__main__":
    raise SystemExit(main())
