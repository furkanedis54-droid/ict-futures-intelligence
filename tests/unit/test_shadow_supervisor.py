from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3

from scripts.run_shadow_supervisor import (
    append_supervisor_event,
    collector_command,
    load_policy,
    panel_health,
    strategy_pipeline_health,
    supervision_action,
)


def _policy_tree(tmp_path: Path) -> tuple[Path, object]:
    collector = tmp_path / "collector.json"
    collector.write_text(json.dumps({
        "cohort_id": "COHORT",
        "htf_model": {"universe_symbols": ["BTCUSDT", "ETHUSDT"]},
    }), encoding="utf-8")
    config = tmp_path / "supervisor.json"
    config.write_text(json.dumps({
        "policy_version": "forward-shadow-supervisor-v1",
        "authority": "OBSERVATION_ONLY",
        "collector_config": "collector.json",
        "journal_path": "journal.sqlite3",
        "cohort_id": "COHORT",
        "interval": "1h",
        "heartbeat_path": "heartbeat.json",
        "event_journal_path": "events.jsonl",
        "backup_directory": "backups",
        "backup_status_path": "backup-status.json",
        "supervisor_log_path": "supervisor.log",
        "collector_stdout_path": "stdout.log",
        "collector_stderr_path": "stderr.log",
        "supervisor_lock_path": "supervisor.lock",
        "request_telemetry_path": "request-telemetry.json",
        "request_resilience_config": "request-resilience.json",
        "heartbeat_interval_seconds": 60,
        "collector_startup_grace_seconds": 1800,
        "strategy_pipeline_startup_grace_seconds": 4500,
        "panel_stale_after_seconds": 9000,
        "coverage_settle_seconds": 180,
        "health_attestation_interval_seconds": 21600,
        "backup_interval_seconds": 86400,
        "backup_retry_seconds": 3600,
        "backup_retention_count": 14,
        "stale_checks_before_restart": 3,
        "collector_stop_grace_seconds": 30,
        "restart_backoff_seconds": 15,
        "extended_soak_telemetry": {
            "enabled": True,
            "process_rss_warning_bytes": 2147483648,
            "process_handle_warning_count": 4096,
            "stream_stale_after_seconds": 9000,
            "clock_offset_warning_seconds": 2.0,
            "off_host_dead_man_configured": False,
        },
        "real_order_submission": False,
        "telegram_mutation": False,
    }), encoding="utf-8")
    return config, load_policy(tmp_path, config)


def test_supervisor_event_journal_is_append_only_and_versioned(tmp_path: Path) -> None:
    journal = tmp_path / "events" / "supervisor.jsonl"
    occurred_at = datetime(2026, 9, 24, 1, 2, tzinfo=timezone.utc)

    append_supervisor_event(
        journal,
        event_type="SUPERVISOR_STARTED",
        session_id="session-1",
        occurred_at=occurred_at,
        details={"supervisor_pid": 10},
    )
    append_supervisor_event(
        journal,
        event_type="COLLECTOR_RESTART_REQUESTED",
        session_id="session-1",
        occurred_at=occurred_at + timedelta(minutes=2),
        details={"reason": "RESTART_EXITED_CHILD"},
    )

    events = [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()]
    assert [event["event_type"] for event in events] == [
        "SUPERVISOR_STARTED",
        "COLLECTOR_RESTART_REQUESTED",
    ]
    assert all(event["schema_version"] == 1 for event in events)
    assert all(event["authority"] == "OBSERVATION_ONLY" for event in events)
    assert events[1]["details"]["reason"] == "RESTART_EXITED_CHILD"


def test_command_uses_frozen_universe_and_shadow_only(tmp_path: Path) -> None:
    _config, policy = _policy_tree(tmp_path)

    command = collector_command(tmp_path, policy, python_executable="python")

    assert policy.strategy_pipeline_startup_grace_seconds == 4500
    assert command[:6] == [
        "python", "-B", "-m", "src.cli.live_runner", "--symbols",
        "BTCUSDT",
    ]
    assert "ETHUSDT" in command
    assert command[-1] == "--htf-shadow-only"
    assert command[-5:-3] == [
        "--request-telemetry-path",
        str(policy.request_telemetry_path.relative_to(tmp_path)),
    ]
    assert command[-3:-1] == [
        "--request-resilience-config",
        str(policy.request_resilience_config.relative_to(tmp_path)),
    ]
    assert "--top-volume" not in command


def test_policy_rejects_trading_authority(tmp_path: Path) -> None:
    config, _policy = _policy_tree(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["real_order_submission"] = True
    config.write_text(json.dumps(payload), encoding="utf-8")

    try:
        load_policy(tmp_path, config)
    except ValueError as exc:
        assert "real_order_submission" in str(exc)
    else:
        raise AssertionError("trading authority must fail closed")


def test_panel_health_uses_latest_complete_panel(tmp_path: Path) -> None:
    journal = tmp_path / "journal.sqlite3"
    connection = sqlite3.connect(journal)
    connection.execute(
        """CREATE TABLE portfolio_return_observations (
            cohort_id TEXT, symbol TEXT, event_time TEXT, available_at TEXT,
            quality TEXT
        )"""
    )
    available = datetime(2026, 9, 21, 1, tzinfo=timezone.utc)
    rows = [
        ("COHORT", "BTCUSDT", "2026-09-21T00:00:00+00:00", available.isoformat(), "LIVE"),
        ("COHORT", "ETHUSDT", "2026-09-21T00:00:00+00:00", available.isoformat(), "LIVE"),
        ("COHORT", "BTCUSDT", "2026-09-21T01:00:00+00:00", (available + timedelta(hours=1)).isoformat(), "LIVE"),
    ]
    connection.executemany(
        "INSERT INTO portfolio_return_observations VALUES (?,?,?,?,?)", rows
    )
    connection.commit()
    connection.close()

    health = panel_health(
        journal,
        "COHORT",
        ("BTCUSDT", "ETHUSDT"),
        now=available + timedelta(hours=2),
        stale_after_seconds=9000,
        coverage_settle_seconds=180,
    )

    assert health["status"] == "FRESH"
    assert health["latest_complete_event_time"] == "2026-09-21T00:00:00+00:00"
    assert health["symbol_count"] == 2
    assert health["all_rows_live"] is True
    assert health["latest_observed_event_time"] == "2026-09-21T01:00:00+00:00"
    assert health["latest_observed_missing_symbols"] == ["ETHUSDT"]
    assert health["latest_observed_symbol_count"] == 1
    assert health["latest_observed_coverage"] == 0.5
    assert health["latest_observed_settled"] is True

    unsettled = panel_health(
        journal,
        "COHORT",
        ("BTCUSDT", "ETHUSDT"),
        now=available + timedelta(hours=1, minutes=2),
        stale_after_seconds=9000,
        coverage_settle_seconds=180,
    )
    assert unsettled["latest_observed_missing_symbols"] == ["ETHUSDT"]
    assert unsettled["latest_observed_age_seconds"] == 120
    assert unsettled["latest_observed_settled"] is False


def test_strategy_pipeline_health_requires_live_healthy_full_coverage(
    tmp_path: Path,
) -> None:
    journal = tmp_path / "journal.sqlite3"
    connection = sqlite3.connect(journal)
    connection.execute(
        """CREATE TABLE htf_strategy_evaluations (
            cohort_id TEXT, symbol TEXT, event_time TEXT, available_at TEXT,
            quality TEXT, status TEXT, policy_version TEXT,
            strategy_policy_version TEXT
        )"""
    )
    available = datetime(2026, 9, 21, 1, tzinfo=timezone.utc)
    rows = [
        (
            "COHORT", "BTCUSDT", "2026-09-21T00:00:00+00:00",
            available.isoformat(), "LIVE", "EVALUATED", "liveness-v1",
            "strategy-v1",
        ),
        (
            "COHORT", "ETHUSDT", "2026-09-21T00:00:00+00:00",
            available.isoformat(), "LIVE", "PREFILTER_NO_NEW_FVG", "liveness-v1",
            "strategy-v1",
        ),
        (
            "COHORT", "BTCUSDT", "2026-09-21T01:00:00+00:00",
            (available + timedelta(hours=1)).isoformat(), "LIVE", "PIPELINE_ERROR",
            "liveness-v1", "strategy-v1",
        ),
    ]
    connection.executemany(
        "INSERT INTO htf_strategy_evaluations VALUES (?,?,?,?,?,?,?,?)", rows
    )
    connection.commit()
    connection.close()

    health = strategy_pipeline_health(
        journal,
        "COHORT",
        ("BTCUSDT", "ETHUSDT"),
        policy_version="liveness-v1",
        strategy_policy_version="strategy-v1",
        now=available + timedelta(hours=2),
        stale_after_seconds=9000,
    )

    assert health["status"] == "FRESH"
    assert health["latest_complete_event_time"] == "2026-09-21T00:00:00+00:00"
    assert health["latest_observed_missing_symbols"] == ["ETHUSDT"]
    assert health["latest_bad_statuses"] == {"PIPELINE_ERROR": 1}


def test_supervisor_restarts_only_after_persistent_staleness() -> None:
    assert supervision_action(
        child_running=True,
        health_stale=True,
        consecutive_stale_checks=2,
        stale_checks_before_restart=3,
        within_startup_grace=False,
    ) == "MONITOR"
    assert supervision_action(
        child_running=True,
        health_stale=True,
        consecutive_stale_checks=3,
        stale_checks_before_restart=3,
        within_startup_grace=False,
    ) == "RESTART_STALE_CHILD"
    assert supervision_action(
        child_running=False,
        health_stale=False,
        consecutive_stale_checks=0,
        stale_checks_before_restart=3,
        within_startup_grace=False,
    ) == "RESTART_EXITED_CHILD"
