from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json

from scripts.run_forward_checkpoint_bundle import (
    MANIFESTS,
    attach_operational_soak,
    attach_parallel_collectors,
    attach_strategy_portfolio,
    sealed_launch_status,
    summarize,
    supervisor_event_history,
    supervisor_heartbeat,
)
from scripts.run_portfolio_dependence_readiness import panel_freshness


def _freshness(status: str = "FRESH") -> dict:
    return {
        "monitor_only": True,
        "status": status,
        "latest_complete_age_hours": 0.25,
        "changes_readiness_decision": False,
    }


def _reports(*, operational_ready: bool = False) -> dict:
    return {
        "SUPERVISOR": {
            "status": "FRESH",
            "fresh": True,
            "restart_count": 0,
            "journal_backup": {"status": "VERIFIED", "fresh": True},
            "strategy_pipeline": {
                "status": "FRESH",
                "latest_bad_statuses": {},
                "missing_symbols": [],
                "observed_symbol_count": 100,
            },
        },
        "OPERATIONAL": {
            "funnel": {},
            "confirmation_quality": {"LIVE": 0, "RECOVERED": 1, "UNKNOWN": 0},
            "capture": {},
            "data_quality": {
                "issue_count": 0,
                "issues": {},
                "gap_summary": {
                    "total_recorded": 0,
                    "by_status": {},
                    "unresolved": 0,
                },
            },
            "checkpoints": {
                "operational_ready": operational_ready,
                "operational_confirmation_target": 30,
                "edge_closed_trade_target": 50,
            },
        },
        "EXP-0028": {
            "status": "COLLECTING_FORWARD_DEPENDENCE_PANEL",
            "complete_panel_hours": 18,
            "operational_freshness": _freshness(),
        },
        "EXP-0028B": {
            "status": "COLLECTING_FORWARD_DEPENDENCE_PANEL",
            "complete_panel_hours": 17,
            "panel_coverage": 1.0,
            "operational_freshness": _freshness(),
        },
        "EXP-0030": {
            "status": "COLLECTING_FORWARD_EXECUTION_EVIDENCE",
            "genuine_confirmations": 0,
        },
        "EXP-0032": {
            "status": "COLLECTING_FORWARD_EDGE_EVIDENCE",
            "overall": {"count": 0},
        },
        "EXP-0033": {
            "status": "COLLECTING_FORWARD_STRATEGY_METADATA",
            "live_metadata_capture_rate": None,
        },
        "EXP-0034": {
            "status": "COLLECTING_FORWARD_STRATIFIED_EVIDENCE",
            "ready_contrasts": 0,
        },
        "EXP-0035": {
            "status": "SELECTION_RISK_ACCOUNTING_READY_PBO_DEFERRED",
        },
        "EXP-0036": {
            "status": "COLLECTING_FORWARD_CONTEXT_EVIDENCE",
            "ready_dimensions": 0,
        },
        "EXP-0037": {
            "status": "READY_STRATEGY_PIPELINE_LIVENESS",
            "complete_live_hours": 1,
            "latest_symbol_coverage": 1.0,
            "latest_complete_event_time": "2026-09-21T00:00:00+00:00",
            "latest_complete_age_hours": 1.0,
            "latest_observed_missing_symbols": [],
            "live_status_counts": {"PREFILTER_NO_NEW_FVG": 2},
        },
    }


def test_summary_includes_both_dependence_cohorts_and_keeps_authority_closed() -> None:
    report = summarize(_reports(), generated_at="2026-09-21T01:00:00+00:00")

    assert tuple(report["gates"]) == tuple(MANIFESTS)
    assert report["evidence"]["core_60_panel_hours"] == 18
    assert report["evidence"]["cohort_100_panel_hours"] == 17
    assert report["gates"]["EXP-0035"]["ready"] is True
    assert report["overall_status"] == "COLLECTING_FORWARD_EVIDENCE"
    assert report["collector_health"]["fresh"] is True
    assert report["operational"]["confirmation_quality"]["RECOVERED"] == 1
    assert not any(report["authority"].values())


def test_parallel_sidecar_warmup_is_visible_without_becoming_an_edge_gate() -> None:
    report = summarize(_reports(), generated_at="2026-09-21T01:00:00+00:00")

    attached = attach_parallel_collectors(
        report,
        {
            "status": "COLLECTING_24H_ATTESTATION",
            "health_ok": True,
            "authority": {"mode": "READ_ONLY_OBSERVATION_AUDIT"},
        },
        reliable_altcoins={
            "status": "COLLECTING",
            "fresh": True,
            "real_order_submission": False,
        },
    )

    assert attached["overall_status"] == "COLLECTING_FORWARD_EVIDENCE"
    assert (
        attached["parallel_collectors"]["derivatives_sidecar"]["status"]
        == "COLLECTING_24H_ATTESTATION"
    )
    assert attached["parallel_collectors"]["reliable_altcoins"]["fresh"] is True


def test_unhealthy_altcoin_discovery_requests_operational_attention() -> None:
    report = summarize(_reports(), generated_at="2026-09-21T01:00:00+00:00")
    attached = attach_parallel_collectors(
        report,
        {"status": "COLLECTING", "health_ok": True},
        reliable_altcoins={"status": "OPERATIONAL_ATTENTION_REQUIRED", "fresh": False},
    )
    assert attached["overall_status"] == "OPERATIONAL_ATTENTION_REQUIRED"


def test_unhealthy_parallel_sidecar_requests_operational_attention() -> None:
    report = summarize(_reports(), generated_at="2026-09-21T01:00:00+00:00")

    attached = attach_parallel_collectors(
        report,
        {"status": "DEGRADED", "health_ok": False},
    )

    assert attached["overall_status"] == "OPERATIONAL_ATTENTION_REQUIRED"


def test_overdue_open_trade_observation_requests_operational_attention() -> None:
    reports = _reports()
    reports["OPERATIONAL"]["lifecycle_health"] = {
        "status": "ATTENTION_REQUIRED",
        "open_trade_count": 1,
        "overdue_count": 1,
        "changes_strategy_decisions": False,
        "real_order_submission": False,
    }

    report = summarize(reports, generated_at="2026-09-21T01:00:00+00:00")

    assert report["overall_status"] == "OPERATIONAL_ATTENTION_REQUIRED"
    assert report["collector_health"]["prospective_lifecycle_healthy"] is False
    assert report["operational"]["lifecycle_health"]["overdue_count"] == 1
    assert report["authority"]["live_order_authorized"] is False


def test_soak_collection_is_visible_without_becoming_an_edge_gate() -> None:
    report = summarize(_reports(), generated_at="2026-09-21T01:00:00+00:00")
    attached = attach_operational_soak(report, {
        "status": "COLLECTING",
        "authority": "READ_ONLY_OBSERVATION_AUDIT",
        "real_order_submission": False,
    })
    assert attached["operational_soak"]["status"] == "COLLECTING"
    assert attached["overall_status"] == "COLLECTING_FORWARD_EVIDENCE"
    assert attached["authority"]["live_order_authorized"] is False


def test_soak_warning_requests_attention_without_restart_or_order_authority() -> None:
    report = summarize(_reports(), generated_at="2026-09-21T01:00:00+00:00")
    attached = attach_operational_soak(report, {
        "status": "WARNING",
        "changes_restart_decisions": False,
        "real_order_submission": False,
    })
    assert attached["overall_status"] == "OPERATIONAL_ATTENTION_REQUIRED"
    assert attached["operational_soak"]["changes_restart_decisions"] is False
    assert attached["operational_soak"]["real_order_submission"] is False


def test_historical_soak_warning_stays_visible_without_current_false_alarm() -> None:
    report = summarize(_reports(), generated_at="2026-09-21T01:00:00+00:00")
    attached = attach_operational_soak(report, {
        "status": "WARNING",
        "current_healthy": True,
        "changes_restart_decisions": False,
        "real_order_submission": False,
    })

    assert attached["overall_status"] == "COLLECTING_FORWARD_EVIDENCE"
    assert attached["operational_soak"]["status"] == "WARNING"
    assert attached["operational_soak"]["current_healthy"] is True
    assert attached["authority"]["live_order_authorized"] is False


def test_strategy_portfolio_is_visible_without_changing_the_baseline() -> None:
    report = summarize(_reports(), generated_at="2026-09-21T01:00:00+00:00")
    attached = attach_strategy_portfolio(report, {
        "status": "VALID_OBSERVATION_ONLY",
        "champion_strategy_id": "HTF_FROZEN_BASELINE_V1",
        "changes_baseline": False,
        "real_order_submission": False,
    })

    assert attached["overall_status"] == "COLLECTING_FORWARD_EVIDENCE"
    assert attached["strategy_portfolio"]["champion_strategy_id"] == (
        "HTF_FROZEN_BASELINE_V1"
    )
    assert attached["strategy_portfolio"]["changes_baseline"] is False
    assert attached["authority"]["live_order_authorized"] is False


def test_invalid_strategy_portfolio_requests_attention_without_authority() -> None:
    report = summarize(_reports(), generated_at="2026-09-21T01:00:00+00:00")
    attached = attach_strategy_portfolio(report, {
        "status": "REPORT_MISSING_OR_INVALID",
        "changes_baseline": False,
        "real_order_submission": False,
    })

    assert attached["overall_status"] == "OPERATIONAL_ATTENTION_REQUIRED"
    assert attached["authority"]["live_order_authorized"] is False


def test_sealed_launch_status_is_visible_without_becoming_an_edge_gate(
    tmp_path,
) -> None:
    policy_path = tmp_path / "docs" / "DERIVATIVE_CROWDING_LAUNCH_MANIFEST_V1.json"
    policy_path.parent.mkdir(parents=True)
    report_path = tmp_path / "artifacts" / "launch.json"
    report_path.parent.mkdir(parents=True)
    policy_path.write_text(
        json.dumps({
            "authority": "READ_ONLY_DRY_RUN_NO_LAUNCH_AUTHORITY",
            "paths": {"latest_dry_run_report": "artifacts/launch.json"},
            "freshness": {"maximum_checkpoint_age_seconds": 1200},
            "blocked_status": "BLOCKED",
            "ready_status": "READY_FOR_EXPLICIT_ANNOTATION_REVIEW",
        }),
        encoding="utf-8",
    )
    report_path.write_text(
        json.dumps({
            "generated_at": "2026-09-21T00:55:00+00:00",
            "status": "BLOCKED",
            "blockers": [{"code": "OI_WARMUP_INCOMPLETE"}],
            "planned_input": {"cutoff": "2026-09-21T00:50:00+00:00"},
            "annotation_loader_invoked": False,
            "annotation_rows_read": False,
            "outcomes_read": False,
            "annotation_authorized": False,
            "runtime_changed": False,
            "order_authority": False,
        }),
        encoding="utf-8",
    )

    launch = sealed_launch_status(
        tmp_path, now=datetime(2026, 9, 21, 1, tzinfo=timezone.utc)
    )
    report = summarize(_reports(), generated_at="2026-09-21T01:00:00+00:00")
    attached = attach_parallel_collectors(
        report,
        {"status": "COLLECTING", "health_ok": True},
        launch_status=launch,
    )

    assert launch["status"] == "BLOCKED"
    assert launch["fresh"] is True
    assert launch["blocker_codes"] == ["OI_WARMUP_INCOMPLETE"]
    assert attached["overall_status"] == "COLLECTING_FORWARD_EVIDENCE"
    assert (
        attached["parallel_collectors"]["derivatives_sidecar"]["sealed_launch"]
        ["order_authority"]
        is False
    )


def test_invalid_or_stale_launch_report_requests_observability_attention(
    tmp_path,
) -> None:
    policy_path = tmp_path / "docs" / "DERIVATIVE_CROWDING_LAUNCH_MANIFEST_V1.json"
    policy_path.parent.mkdir(parents=True)
    report_path = tmp_path / "artifacts" / "launch.json"
    report_path.parent.mkdir(parents=True)
    policy_path.write_text(
        json.dumps({
            "authority": "READ_ONLY_DRY_RUN_NO_LAUNCH_AUTHORITY",
            "paths": {"latest_dry_run_report": "artifacts/launch.json"},
            "freshness": {"maximum_checkpoint_age_seconds": 1200},
            "blocked_status": "BLOCKED",
            "ready_status": "READY_FOR_EXPLICIT_ANNOTATION_REVIEW",
        }),
        encoding="utf-8",
    )
    report_path.write_text(
        json.dumps({
            "generated_at": "2026-09-20T23:00:00+00:00",
            "status": "BLOCKED",
            "blockers": [],
            "annotation_loader_invoked": False,
            "annotation_rows_read": False,
            "outcomes_read": False,
            "annotation_authorized": False,
            "runtime_changed": False,
            "order_authority": False,
        }),
        encoding="utf-8",
    )

    stale = sealed_launch_status(
        tmp_path, now=datetime(2026, 9, 21, 1, tzinfo=timezone.utc)
    )
    report = summarize(_reports(), generated_at="2026-09-21T01:00:00+00:00")
    attached = attach_parallel_collectors(
        report,
        {"status": "COLLECTING", "health_ok": True},
        launch_status=stale,
    )

    assert stale["fresh"] is False
    assert attached["overall_status"] == "OPERATIONAL_ATTENTION_REQUIRED"

    payload = json.loads(report_path.read_text(encoding="utf-8"))
    payload["order_authority"] = True
    report_path.write_text(json.dumps(payload), encoding="utf-8")
    unsafe = sealed_launch_status(
        tmp_path, now=datetime(2026, 9, 21, 1, tzinfo=timezone.utc)
    )
    assert unsafe["status"] == "REPORT_MISSING_OR_INVALID"
    assert unsafe["order_authority"] is False


def test_summary_does_not_claim_joint_readiness_from_one_ready_gate() -> None:
    reports = _reports(operational_ready=True)
    reports["EXP-0033"]["status"] = "READY_FOR_FORWARD_STRATIFIED_ANALYSIS"

    report = summarize(reports, generated_at="2026-09-21T01:00:00+00:00")

    assert report["gates"]["EXP-0033"]["ready"] is True
    assert report["overall_status"] == "COLLECTING_FORWARD_EVIDENCE"


def test_stale_panel_requests_attention_without_changing_authority() -> None:
    reports = _reports()
    reports["EXP-0028B"]["operational_freshness"] = _freshness("STALE")

    report = summarize(reports, generated_at="2026-09-21T01:00:00+00:00")

    assert report["overall_status"] == "OPERATIONAL_ATTENTION_REQUIRED"
    assert report["collector_health"]["fresh"] is False
    assert not any(report["authority"].values())


def test_initial_strategy_panel_within_startup_grace_is_not_false_attention() -> None:
    reports = _reports()
    reports["EXP-0037"]["status"] = "COLLECTING_STRATEGY_PIPELINE_LIVENESS"
    reports["EXP-0037"]["complete_live_hours"] = 0
    reports["SUPERVISOR"]["strategy_pipeline_within_startup_grace"] = True
    reports["SUPERVISOR"]["strategy_pipeline"]["status"] = "INITIALIZING"

    report = summarize(reports, generated_at="2026-09-21T01:00:00+00:00")

    assert report["overall_status"] == "COLLECTING_FORWARD_EVIDENCE"
    assert report["collector_health"]["fresh"] is True
    assert report["collector_health"]["strategy_pipeline_fresh"] is False
    assert report["collector_health"]["strategy_pipeline_initializing"] is True


def test_historical_pipeline_errors_do_not_poison_current_operational_health() -> None:
    reports = _reports()
    reports["EXP-0037"]["status"] = "COLLECTING_STRATEGY_PIPELINE_LIVENESS"
    reports["EXP-0037"]["live_status_counts"] = {
        "PIPELINE_ERROR": 36,
        "EVALUATED": 100,
    }

    report = summarize(reports, generated_at="2026-09-21T01:00:00+00:00")

    assert report["collector_health"]["strategy_pipeline_fresh"] is True
    assert report["collector_health"]["strategy_pipeline_evidence_ready"] is False
    assert report["overall_status"] == "COLLECTING_FORWARD_EVIDENCE"


def test_current_pipeline_error_requests_attention_even_if_history_gate_is_ready() -> None:
    reports = _reports()
    reports["SUPERVISOR"]["strategy_pipeline"]["latest_bad_statuses"] = {
        "PIPELINE_ERROR": 1
    }

    report = summarize(reports, generated_at="2026-09-21T01:00:00+00:00")

    assert report["collector_health"]["strategy_pipeline_fresh"] is False
    assert report["overall_status"] == "OPERATIONAL_ATTENTION_REQUIRED"


def test_missing_supervisor_heartbeat_requests_attention() -> None:
    reports = _reports()
    reports["SUPERVISOR"] = {"status": "HEARTBEAT_MISSING", "fresh": False}

    report = summarize(reports, generated_at="2026-09-21T01:00:00+00:00")

    assert report["overall_status"] == "OPERATIONAL_ATTENTION_REQUIRED"
    assert report["collector_health"]["panels_fresh"] is True
    assert report["collector_health"]["fresh"] is False


def test_failed_journal_backup_requests_attention_without_trading_authority() -> None:
    reports = _reports()
    reports["SUPERVISOR"]["journal_backup"] = {
        "status": "FAILED",
        "fresh": False,
    }

    report = summarize(reports, generated_at="2026-09-21T01:00:00+00:00")

    assert report["overall_status"] == "OPERATIONAL_ATTENTION_REQUIRED"
    assert report["collector_health"]["journal_backup_fresh"] is False
    assert not any(report["authority"].values())


def test_panel_freshness_requires_complete_and_all_live_panels() -> None:
    available = datetime(2026, 9, 21, 1, tzinfo=timezone.utc)
    rows = [
        {
            "symbol": "BTCUSDT",
            "event_time": "2026-09-21T00:00:00+00:00",
            "available_at": available.isoformat(),
            "quality": "LIVE",
        },
        {
            "symbol": "ETHUSDT",
            "event_time": "2026-09-21T00:00:00+00:00",
            "available_at": available.isoformat(),
            "quality": "LIVE",
        },
        {
            "symbol": "BTCUSDT",
            "event_time": "2026-09-21T01:00:00+00:00",
            "available_at": (available + timedelta(hours=1)).isoformat(),
            "quality": "LIVE",
        },
    ]

    report = panel_freshness(
        rows,
        ["BTCUSDT", "ETHUSDT"],
        now=available + timedelta(hours=1, minutes=30),
    )

    assert report["status"] == "FRESH"
    assert report["latest_complete_event_time"] == "2026-09-21T00:00:00+00:00"
    assert report["latest_live_complete_event_time"] == "2026-09-21T00:00:00+00:00"
    assert report["latest_complete_age_hours"] == 1.5
    assert report["latest_observed_missing_symbols"] == ["ETHUSDT"]
    assert report["changes_readiness_decision"] is False


def test_supervisor_heartbeat_must_be_recent_and_observation_only(tmp_path) -> None:
    config_dir = tmp_path / "configs" / "operations"
    config_dir.mkdir(parents=True)
    heartbeat_dir = tmp_path / "artifacts" / "shadow-supervisor"
    heartbeat_dir.mkdir(parents=True)
    backup_dir = tmp_path / "data" / "shadow-journal-backups"
    backup_dir.mkdir(parents=True)
    backup_path = backup_dir / "trade_journal-20260921T003000Z.sqlite3"
    backup_path.write_bytes(b"verified-backup")
    (config_dir / "forward_shadow_supervisor_v1.json").write_text(
        '{"heartbeat_path":"artifacts/shadow-supervisor/heartbeat.json",'
        '"heartbeat_interval_seconds":60,"backup_interval_seconds":86400,'
        '"backup_directory":"data/shadow-journal-backups"}',
        encoding="utf-8",
    )
    (heartbeat_dir / "heartbeat.json").write_text(
        json.dumps({
            "generated_at": "2026-09-21T01:00:00+00:00",
            "collector_running": True,
            "authority": "OBSERVATION_ONLY",
            "real_order_submission": False,
            "supervisor_pid": 10,
            "collector_pid": 11,
            "restart_count": 0,
            "action": "MONITOR",
            "journal_backup": {
                "schema_version": 2,
                "generated_at": "2026-09-21T00:30:00+00:00",
                "status": "VERIFIED",
                "quick_check": "ok",
                "restore_probe": "PASS",
                "source_mutated": False,
                "backup_path": str(backup_path),
                "size_bytes": backup_path.stat().st_size,
                "file_sha256": hashlib.sha256(backup_path.read_bytes()).hexdigest(),
            },
        }),
        encoding="utf-8",
    )

    health = supervisor_heartbeat(
        tmp_path, now=datetime(2026, 9, 21, 1, 2, tzinfo=timezone.utc)
    )

    assert health["status"] == "FRESH"
    assert health["age_seconds"] == 120
    assert health["journal_backup"]["fresh"] is True
    assert health["journal_backup"]["hash_matches"] is True

    backup_path.write_bytes(b"tampered-backup")
    tampered = supervisor_heartbeat(
        tmp_path, now=datetime(2026, 9, 21, 1, 2, tzinfo=timezone.utc)
    )
    assert tampered["journal_backup"]["fresh"] is False
    assert tampered["journal_backup"]["hash_matches"] is False


def test_supervisor_event_history_counts_durable_restart_windows(tmp_path) -> None:
    journal = tmp_path / "events.jsonl"
    now = datetime(2026, 9, 24, 12, tzinfo=timezone.utc)
    events = [
        {
            "schema_version": 1,
            "occurred_at": (now - timedelta(hours=2)).isoformat(),
            "event_type": "COLLECTOR_RESTART_REQUESTED",
            "session_id": "session-1",
            "authority": "OBSERVATION_ONLY",
            "details": {"reason": "RESTART_EXITED_CHILD"},
        },
        {
            "schema_version": 1,
            "occurred_at": (now - timedelta(days=3)).isoformat(),
            "event_type": "COLLECTOR_RESTART_REQUESTED",
            "session_id": "session-1",
            "authority": "OBSERVATION_ONLY",
            "details": {"reason": "RESTART_STALE_CHILD"},
        },
        {
            "schema_version": 1,
            "occurred_at": (now - timedelta(days=10)).isoformat(),
            "event_type": "SUPERVISOR_STARTED",
            "session_id": "session-0",
            "authority": "OBSERVATION_ONLY",
            "details": {},
        },
        {
            "schema_version": 1,
            "occurred_at": (now - timedelta(hours=3)).isoformat(),
            "event_type": "SYMBOL_COVERAGE_CHANGED",
            "session_id": "session-1",
            "authority": "OBSERVATION_ONLY",
            "details": {
                "latest_observed_event_time": "2026-09-24T08:00:00+00:00",
                "missing_symbols": ["ETHUSDT"],
                "missing_count": 1,
                "observed_symbol_count": 1,
                "coverage": 0.5,
            },
        },
        {
            "schema_version": 1,
            "occurred_at": (now - timedelta(hours=1)).isoformat(),
            "event_type": "SYMBOL_COVERAGE_CHANGED",
            "session_id": "session-1",
            "authority": "OBSERVATION_ONLY",
            "details": {
                "latest_observed_event_time": "2026-09-24T10:00:00+00:00",
                "missing_symbols": [],
                "missing_count": 0,
                "observed_symbol_count": 2,
                "coverage": 1.0,
            },
        },
        {
            "schema_version": 1,
            "occurred_at": (now - timedelta(hours=7)).isoformat(),
            "event_type": "HEALTH_ATTESTATION",
            "session_id": "session-1",
            "authority": "OBSERVATION_ONLY",
            "details": {
                "collector_running": True,
                "panel_health_status": "FRESH",
                "latest_complete_event_time": "2026-09-24T04:00:00+00:00",
                "observed_symbol_count": 2,
                "missing_symbol_count": 0,
                "coverage": 1.0,
            },
        },
        {
            "schema_version": 1,
            "occurred_at": (now - timedelta(minutes=30)).isoformat(),
            "event_type": "HEALTH_ATTESTATION",
            "session_id": "session-1",
            "authority": "OBSERVATION_ONLY",
            "details": {
                "collector_running": True,
                "panel_health_status": "FRESH",
                "latest_complete_event_time": "2026-09-24T11:00:00+00:00",
                "observed_symbol_count": 2,
                "missing_symbol_count": 0,
                "coverage": 1.0,
            },
        },
        {
            "schema_version": 1,
            "occurred_at": (now - timedelta(days=2)).isoformat(),
            "event_type": "JOURNAL_BACKUP_SUCCEEDED",
            "session_id": "session-0",
            "authority": "OBSERVATION_ONLY",
            "details": {"quick_check": "ok", "size_bytes": 100},
        },
        {
            "schema_version": 1,
            "occurred_at": (now - timedelta(hours=4)).isoformat(),
            "event_type": "JOURNAL_BACKUP_SUCCEEDED",
            "session_id": "session-1",
            "authority": "OBSERVATION_ONLY",
            "details": {"quick_check": "ok", "size_bytes": 120},
        },
        {
            "schema_version": 1,
            "occurred_at": (now - timedelta(hours=1)).isoformat(),
            "event_type": "JOURNAL_BACKUP_FAILED",
            "session_id": "session-1",
            "authority": "OBSERVATION_ONLY",
            "details": {"error": "disk unavailable"},
        },
    ]
    journal.write_text(
        "\n".join(json.dumps(event) for event in events) + "\nnot-json\n",
        encoding="utf-8",
    )

    summary = supervisor_event_history(
        journal,
        now=now,
        attestation_interval_seconds=21600,
        backup_interval_seconds=86400,
        heartbeat_interval_seconds=60,
    )

    assert summary["status"] == "INVALID_LINES_PRESENT"
    assert summary["event_count"] == 10
    assert summary["invalid_line_count"] == 1
    assert summary["restart_requests_total"] == 2
    assert summary["restart_requests_24h"] == 1
    assert summary["restart_requests_7d"] == 2
    assert summary["session_count"] == 2
    assert summary["coverage_disruptions_total"] == 1
    assert summary["coverage_disruptions_24h"] == 1
    assert summary["coverage_disruptions_7d"] == 1
    assert summary["last_symbol_coverage"]["missing_symbols"] == []
    assert summary["last_symbol_coverage"]["coverage"] == 1.0
    assert summary["attestations_24h"] == 2
    assert summary["attestations_7d"] == 2
    assert summary["attestation_status"] == "FRESH"
    assert summary["last_attestation_age_seconds"] == 1800
    assert summary["maximum_attestation_age_seconds"] == 21780
    assert summary["maximum_attestation_gap_seconds"] == 23400
    assert summary["overdue_attestation_gap_count"] == 1
    assert summary["last_attestation"]["coverage"] == 1.0
    assert summary["backup_successes_total"] == 2
    assert summary["backup_successes_24h"] == 1
    assert summary["backup_failures_total"] == 1
    assert summary["backup_failures_24h"] == 1
    assert summary["maximum_backup_gap_seconds"] == 158400
    assert summary["overdue_backup_gap_count"] == 1
    assert summary["last_backup_event"]["event_type"] == "JOURNAL_BACKUP_FAILED"
    assert summary["last_event"]["event_type"] == "HEALTH_ATTESTATION"
