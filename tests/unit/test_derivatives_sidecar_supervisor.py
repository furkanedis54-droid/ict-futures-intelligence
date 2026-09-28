from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest
import scripts.run_derivatives_sidecar_supervisor as supervisor_module

from scripts.run_derivatives_sidecar_supervisor import (
    append_event,
    child_command,
    launch_dry_run_attestation,
    launch_status_transition,
    load_policy,
    previous_launch_status,
    readiness_attestation,
    refresh_and_record_launch_status,
    sidecar_health,
    supervision_action,
)


UTC = timezone.utc


def _policy_tree(tmp_path: Path) -> tuple[Path, object]:
    sidecar = tmp_path / "sidecar.json"
    sidecar.write_text("{}", encoding="utf-8")
    readiness = tmp_path / "readiness.json"
    readiness.write_text("{}", encoding="utf-8")
    config = tmp_path / "supervisor.json"
    config.write_text(json.dumps({
        "policy_version": "derivatives-sidecar-supervisor-v1",
        "authority": "OBSERVATION_ONLY",
        "sidecar_config": "sidecar.json",
        "readiness_config": "readiness.json",
        "sidecar_heartbeat_path": "sidecar-heartbeat.json",
        "heartbeat_path": "supervisor-heartbeat.json",
        "event_journal_path": "events.jsonl",
        "supervisor_log_path": "supervisor.log",
        "child_stdout_path": "stdout.log",
        "child_stderr_path": "stderr.log",
        "supervisor_lock_path": "supervisor.lock",
        "heartbeat_interval_seconds": 60,
        "child_startup_grace_seconds": 600,
        "sidecar_stale_after_seconds": 480,
        "health_attestation_interval_seconds": 21600,
        "readiness_attestation_interval_seconds": 900,
        "stale_checks_before_restart": 3,
        "child_stop_grace_seconds": 30,
        "restart_backoff_seconds": 15,
        "extended_soak_telemetry": {
            "enabled": True,
            "process_rss_warning_bytes": 2147483648,
            "process_handle_warning_count": 4096,
            "stream_stale_after_seconds": 480,
            "clock_offset_warning_seconds": 2.0,
            "off_host_dead_man_configured": False,
        },
        "strategy_decisions": False,
        "telegram_mutation": False,
        "real_order_submission": False,
    }), encoding="utf-8")
    return config, load_policy(tmp_path, config)


def test_supervisor_command_is_scoped_to_sidecar_without_once(tmp_path: Path) -> None:
    _config, policy = _policy_tree(tmp_path)
    command = child_command(tmp_path, policy, python_executable="python")
    assert command == [
        "python", "-B", str(tmp_path / "scripts" / "run_derivatives_sidecar.py"),
        "--config", str(tmp_path / "sidecar.json"),
    ]
    assert "--once" not in command
    assert "live_runner" not in " ".join(command)


def test_supervisor_policy_rejects_every_mutating_authority(tmp_path: Path) -> None:
    config, _policy = _policy_tree(tmp_path)
    baseline = json.loads(config.read_text(encoding="utf-8"))
    for field in ("strategy_decisions", "telegram_mutation", "real_order_submission"):
        config.write_text(json.dumps({**baseline, field: True}), encoding="utf-8")
        with pytest.raises(ValueError, match=field):
            load_policy(tmp_path, config)


def test_sidecar_health_requires_fresh_safe_terminal_heartbeat(tmp_path: Path) -> None:
    now = datetime(2026, 9, 26, 12, 0, tzinfo=UTC)
    path = tmp_path / "heartbeat.json"
    payload = {
        "generated_at": (now - timedelta(seconds=30)).isoformat(),
        "authority": "OBSERVATION_ONLY",
        "strategy_decisions": False,
        "telegram_mutation": False,
        "real_order_submission": False,
        "last_run": {
            "status": "COMPLETE", "run_id": "run-1",
            "target_event_at": "2026-09-26T11:50:00+00:00",
            "eligible_size": 99, "failure_count": 0,
        },
        "storage": {
            "unresolved_gap_count": 0,
            "quick_check": "ok",
            "schema_version": 2,
        },
        "backup": {"status": "VERIFIED"},
        "paper_orders": False,
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    health = sidecar_health(path, now=now, stale_after_seconds=480)
    assert health["status"] == "FRESH"
    assert health["operational_degraded"] is False
    assert health["degraded_reasons"] == []
    assert health["authority_safe"] is True
    assert health["unresolved_gap_count"] == 0

    path.write_text(json.dumps({**payload, "real_order_submission": True}), encoding="utf-8")
    assert sidecar_health(path, now=now, stale_after_seconds=480)["status"] == "STALE"

    path.write_text(json.dumps({**payload, "paper_orders": True}), encoding="utf-8")
    assert sidecar_health(path, now=now, stale_after_seconds=480)["status"] == "STALE"


def test_sidecar_health_surfaces_data_degradation_without_restart_loop(
    tmp_path: Path,
) -> None:
    now = datetime(2026, 9, 26, 12, 0, tzinfo=UTC)
    path = tmp_path / "heartbeat.json"
    payload = {
        "generated_at": now.isoformat(),
        "authority": "OBSERVATION_ONLY",
        "strategy_decisions": False,
        "telegram_mutation": False,
        "paper_orders": False,
        "real_order_submission": False,
        "last_run": {
            "status": "DEGRADED",
            "run_id": "run-2",
            "target_event_at": "2026-09-26T11:50:00+00:00",
            "eligible_size": 99,
            "failure_count": 1,
        },
        "storage": {
            "unresolved_gap_count": 2,
            "quick_check": "ok",
            "schema_version": 2,
        },
        "backup": {"status": "FAILED"},
    }
    path.write_text(json.dumps(payload), encoding="utf-8")

    health = sidecar_health(path, now=now, stale_after_seconds=480)

    assert health["status"] == "DEGRADED"
    assert health["stale"] is False
    assert health["operational_degraded"] is True
    assert health["degraded_reasons"] == [
        "LAST_RUN_DEGRADED",
        "COLLECTION_FAILURES_PRESENT",
        "UNRESOLVED_GAPS_PRESENT",
        "BACKUP_NOT_VERIFIED",
    ]
    assert supervision_action(
        child_running=True,
        health_stale=health["stale"],
        consecutive_stale_checks=0,
        stale_checks_before_restart=3,
        within_startup_grace=False,
    ) == "MONITOR"

    path.write_text(json.dumps({
        **payload, "generated_at": (now - timedelta(seconds=481)).isoformat()
    }), encoding="utf-8")
    assert sidecar_health(path, now=now, stale_after_seconds=480)["status"] == "STALE"


def test_restart_requires_persistent_staleness_and_respects_startup_grace() -> None:
    assert supervision_action(
        child_running=True, health_stale=True, consecutive_stale_checks=3,
        stale_checks_before_restart=3, within_startup_grace=True,
    ) == "MONITOR_STARTUP_GRACE"
    assert supervision_action(
        child_running=True, health_stale=True, consecutive_stale_checks=2,
        stale_checks_before_restart=3, within_startup_grace=False,
    ) == "MONITOR"
    assert supervision_action(
        child_running=True, health_stale=True, consecutive_stale_checks=3,
        stale_checks_before_restart=3, within_startup_grace=False,
    ) == "RESTART_STALE_CHILD"
    assert supervision_action(
        child_running=False, health_stale=False, consecutive_stale_checks=0,
        stale_checks_before_restart=3, within_startup_grace=False,
    ) == "RESTART_EXITED_CHILD"


def test_supervisor_event_journal_is_append_only_and_authority_bounded(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    now = datetime(2026, 9, 26, 12, 0, tzinfo=UTC)
    append_event(
        path, event_type="SUPERVISOR_STARTED", session_id="session",
        occurred_at=now, details={"supervisor_pid": 1},
    )
    append_event(
        path, event_type="CHILD_STARTED", session_id="session",
        occurred_at=now, details={"child_pid": 2},
    )
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [event["event_type"] for event in events] == [
        "SUPERVISOR_STARTED", "CHILD_STARTED"
    ]
    assert all(event["authority"] == "OBSERVATION_ONLY" for event in events)
    assert all(event["real_order_submission"] is False for event in events)


def test_readiness_attestation_persists_and_summarizes_without_authority(
    tmp_path: Path, monkeypatch,
) -> None:
    report_path = tmp_path / "checkpoint.json"
    policy = type("Policy", (), {"report_path": report_path})()
    checkpoint = {
        "status": "COLLECTING_24H_ATTESTATION",
        "health_ok": True,
        "continuity": {
            "latest_common_target_at": "2026-09-26T16:00:00+00:00",
            "complete_panel_count": 25,
            "missing_or_invalid_panel_count": 0,
            "non_live_panel_count": 3,
            "live_contiguous_suffix_panel_count": 3,
        },
        "operations": {
            "unresolved_gap_count": 0,
            "post_epoch_non_complete_run_count": 0,
            "database_quick_check": "ok",
            "database_user_version": 2,
            "disk_space_safe": True,
        },
        "authority": {"mode": "READ_ONLY_OBSERVATION_AUDIT"},
    }
    monkeypatch.setattr(
        supervisor_module, "load_readiness_policy", lambda _root, _path: policy
    )
    monkeypatch.setattr(
        supervisor_module,
        "build_readiness_checkpoint",
        lambda _policy, now: checkpoint,
    )
    monkeypatch.setattr(
        supervisor_module,
        "write_checkpoint",
        lambda path, payload: path.write_text(json.dumps(payload), encoding="utf-8"),
    )

    summary = readiness_attestation(
        tmp_path,
        tmp_path / "readiness.json",
        now=datetime(2026, 9, 26, 16, 1, tzinfo=UTC),
    )

    assert json.loads(report_path.read_text(encoding="utf-8")) == checkpoint
    assert summary["checkpoint_status"] == "COLLECTING_24H_ATTESTATION"
    assert summary["health_ok"] is True
    assert summary["live_contiguous_suffix_panel_count"] == 3
    assert summary["changes_trading_decisions"] is False


def _safe_launch_report(status: str = "BLOCKED") -> dict:
    return {
        "status": status,
        "blockers": [{"code": "OI_WARMUP_INCOMPLETE"}],
        "planned_input": {
            "cutoff": "2026-09-26T16:00:00+00:00",
            "database_sha256": "a" * 64,
        },
        "annotation_loader_invoked": False,
        "annotation_rows_read": False,
        "outcomes_read": False,
        "annotation_authorized": False,
        "runtime_changed": False,
        "order_authority": False,
    }


def test_launch_dry_run_attestation_is_compact_and_fails_closed(
    tmp_path: Path, monkeypatch,
) -> None:
    report = _safe_launch_report()
    monkeypatch.setattr(
        supervisor_module, "refresh_launch_manifest", lambda _root: report
    )

    summary = launch_dry_run_attestation(tmp_path)

    assert summary["launch_status"] == "BLOCKED"
    assert summary["blocker_codes"] == ["OI_WARMUP_INCOMPLETE"]
    assert summary["annotation_loader_invoked"] is False
    assert summary["order_authority"] is False
    assert summary["changes_trading_decisions"] is False

    report["annotation_loader_invoked"] = True
    with pytest.raises(ValueError, match="read-only boundary"):
        launch_dry_run_attestation(tmp_path)


def test_previous_launch_status_and_transition_survive_supervisor_restart(
    tmp_path: Path, monkeypatch,
) -> None:
    latest = tmp_path / "latest.json"
    latest.write_text(json.dumps({"status": "BLOCKED"}), encoding="utf-8")
    monkeypatch.setattr(
        supervisor_module, "launch_latest_report_path", lambda _root: latest
    )

    assert previous_launch_status(tmp_path) == "BLOCKED"
    details = {"launch_status": "BLOCKED", "blocker_codes": []}
    assert launch_status_transition("BLOCKED", details) is None
    transition = launch_status_transition(None, details)
    assert transition is not None
    assert transition["from_status"] is None
    assert transition["to_status"] == "BLOCKED"


def test_launch_refresh_journals_only_transitions_or_failures(
    tmp_path: Path, monkeypatch,
) -> None:
    journal = tmp_path / "events.jsonl"
    now = datetime(2026, 9, 26, 16, 1, tzinfo=UTC)
    details = {
        "launch_status": "BLOCKED",
        "blocker_codes": ["OI_WARMUP_INCOMPLETE"],
        "changes_trading_decisions": False,
    }
    monkeypatch.setattr(
        supervisor_module, "launch_dry_run_attestation", lambda _root: details
    )

    status = refresh_and_record_launch_status(
        tmp_path,
        previous_status="BLOCKED",
        event_journal_path=journal,
        session_id="session",
        occurred_at=now,
    )
    assert status == "BLOCKED"
    assert not journal.exists()

    status = refresh_and_record_launch_status(
        tmp_path,
        previous_status=None,
        event_journal_path=journal,
        session_id="session",
        occurred_at=now,
    )
    assert status == "BLOCKED"
    events = [
        json.loads(line)
        for line in journal.read_text(encoding="utf-8").splitlines()
    ]
    assert [event["event_type"] for event in events] == [
        "LAUNCH_DRY_RUN_STATUS_CHANGED"
    ]
    assert events[0]["real_order_submission"] is False

    def fail(_root):
        raise RuntimeError("synthetic evaluation failure")

    monkeypatch.setattr(supervisor_module, "launch_dry_run_attestation", fail)
    status = refresh_and_record_launch_status(
        tmp_path,
        previous_status="BLOCKED",
        event_journal_path=journal,
        session_id="session",
        occurred_at=now,
    )
    assert status == "BLOCKED"
    events = [
        json.loads(line)
        for line in journal.read_text(encoding="utf-8").splitlines()
    ]
    assert events[-1]["event_type"] == "LAUNCH_DRY_RUN_FAILED"
    assert events[-1]["details"]["changes_trading_decisions"] is False
