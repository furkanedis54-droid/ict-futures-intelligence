from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from adapters.operational_soak_trend import (
    SoakTrendPolicy,
    build_soak_trend_report,
    evaluate_collector,
    load_attestations,
)
from scripts.run_operational_soak_checkpoint import load_policy


UTC = timezone.utc


def _policy() -> SoakTrendPolicy:
    return SoakTrendPolicy(
        minimum_span_seconds=86400,
        minimum_samples_per_collector=5,
        minimum_same_process_deltas=3,
        maximum_attestation_gap_seconds=6 * 3600 + 180,
        rss_growth_warning_bytes_per_day=512 * 1024 * 1024,
        handle_growth_warning_per_day=512,
        clock_offset_warning_seconds=2.0,
    )


def _sample(
    at: datetime,
    *,
    session: str,
    pid: int,
    rss: int,
    handles: int,
    attempts: int,
    http_429: int = 0,
    clock: float = 0.5,
    status: str = "INCOMPLETE",
) -> dict:
    return {
        "occurred_at": at,
        "session_id": session,
        "telemetry": {
            "status": status,
            "process": {
                "pid": pid,
                "rss_bytes": rss,
                "handle_count": handles,
            },
            "clock": {"offset_seconds": clock},
            "requests": {
                "attempt_count": attempts,
                "http_418_count": 0,
                "http_429_count": http_429,
                "other_http_error_count": 0,
                "network_retry_count": 0,
                "terminal_failure_count": 0,
            },
        },
    }


def _ready_samples(*, rss_step: int = 1024, final_429: int = 0) -> list[dict]:
    start = datetime(2026, 9, 28, tzinfo=UTC)
    return [
        _sample(
            start,
            session="old",
            pid=10,
            rss=10_000,
            handles=10,
            attempts=20,
        ),
        *[
            _sample(
                start + timedelta(hours=6 * index),
                session="new",
                pid=20,
                rss=20_000 + rss_step * (index - 1),
                handles=20 + index - 1,
                attempts=100 * index,
                http_429=final_429 if index == 4 else 0,
            )
            for index in range(1, 5)
        ],
    ]


def test_local_soak_ready_requires_span_samples_same_process_and_restart() -> None:
    report = evaluate_collector(
        "DERIVATIVES",
        _ready_samples(),
        invalid_line_count=0,
        policy=_policy(),
    )
    assert report["status"] == "LOCAL_SOAK_READY_OFF_HOST_GAP"
    assert report["ready"] is True
    assert report["sample_count"] == 5
    assert report["span_seconds"] == 86400
    assert report["same_process_delta_count"] == 3
    assert report["session_count"] == 2
    assert all(report["collection_gates"].values())
    assert report["reason_codes"] == []


def test_insufficient_real_history_stays_collecting_without_fake_interpolation() -> None:
    samples = _ready_samples()[:2]
    report = evaluate_collector(
        "HTF", samples, invalid_line_count=0, policy=_policy()
    )
    assert report["status"] == "COLLECTING"
    assert report["ready"] is False
    assert "MINIMUM_SPAN_INCOMPLETE" in report["reason_codes"]
    assert "MINIMUM_SAMPLE_COUNT_INCOMPLETE" in report["reason_codes"]
    assert "SAME_PROCESS_TREND_INCOMPLETE" in report["reason_codes"]


def test_resource_growth_and_request_increment_create_warning() -> None:
    report = evaluate_collector(
        "DERIVATIVES",
        _ready_samples(rss_step=200 * 1024 * 1024, final_429=1),
        invalid_line_count=0,
        policy=_policy(),
    )
    assert report["status"] == "WARNING"
    assert report["ready"] is False
    assert "RSS_GROWTH_WARNING" in report["reason_codes"]
    assert "HTTP_429_INCREMENT_OBSERVED" in report["reason_codes"]
    assert report["request_counter_increments"]["http_429_count"] == 1
    assert report["current_healthy"] is True


def test_counter_reset_across_process_restart_is_not_a_regression() -> None:
    samples = _ready_samples()
    samples[0]["telemetry"]["requests"]["attempt_count"] = 10_000
    report = evaluate_collector(
        "DERIVATIVES", samples, invalid_line_count=0, policy=_policy()
    )
    assert report["counter_regression_count"] == 0
    assert report["status"] == "LOCAL_SOAK_READY_OFF_HOST_GAP"


def test_combined_report_never_grants_restart_or_order_authority() -> None:
    sources = {
        "HTF": (_ready_samples(), 0),
        "DERIVATIVES": (_ready_samples(), 0),
    }
    report = build_soak_trend_report(
        sources,
        policy=_policy(),
        now=datetime(2026, 9, 29, 1, tzinfo=UTC),
    )
    assert report["status"] == "LOCAL_SOAK_READY_OFF_HOST_GAP"
    assert report["current_healthy"] is True
    assert report["off_host_dead_man_ready"] is False
    assert report["changes_strategy_decisions"] is False
    assert report["changes_restart_decisions"] is False
    assert report["real_order_submission"] is False


def test_stale_latest_attestation_is_a_current_health_failure() -> None:
    samples = _ready_samples()
    report = evaluate_collector(
        "DERIVATIVES",
        samples,
        invalid_line_count=0,
        policy=_policy(),
        now=samples[-1]["occurred_at"] + timedelta(hours=7),
    )

    assert report["status"] == "LOCAL_SOAK_READY_OFF_HOST_GAP"
    assert report["current_healthy"] is False
    assert report["current_health_reason_codes"] == [
        "LATEST_ATTESTATION_STALE"
    ]


def test_latest_telemetry_warning_remains_a_current_alarm() -> None:
    samples = _ready_samples()
    samples[-1]["telemetry"]["status"] = "WARNING"

    report = evaluate_collector(
        "DERIVATIVES", samples, invalid_line_count=0, policy=_policy()
    )

    assert report["current_healthy"] is False
    assert report["current_health_reason_codes"] == [
        "LATEST_TELEMETRY_WARNING"
    ]


def test_jsonl_loader_keeps_only_typed_soak_attestations(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    at = datetime(2026, 9, 28, tzinfo=UTC)
    event = {
        "event_type": "HEALTH_ATTESTATION",
        "session_id": "s1",
        "occurred_at": at.isoformat(),
        "details": {"extended_soak_telemetry": _sample(
            at, session="s1", pid=1, rss=1, handles=1, attempts=1
        )["telemetry"]},
    }
    path.write_text(
        json.dumps({"event_type": "SUPERVISOR_STARTED"})
        + "\n"
        + json.dumps(event)
        + "\n{broken\n",
        encoding="utf-8",
    )
    samples, invalid = load_attestations(path)
    assert len(samples) == 1
    assert samples[0]["occurred_at"] == at
    assert invalid == 1


def test_config_rejects_any_authority_expansion(tmp_path: Path) -> None:
    source = tmp_path / "events.jsonl"
    source.write_text("", encoding="utf-8")
    payload = {
        "policy_version": "operational-soak-trend-v1",
        "authority": "READ_ONLY_OBSERVATION_AUDIT",
        "sources": {"HTF": str(source)},
        "report_path": "report.json",
        "minimum_span_seconds": 86400,
        "minimum_samples_per_collector": 5,
        "minimum_same_process_deltas": 3,
        "maximum_attestation_gap_seconds": 21960,
        "rss_growth_warning_bytes_per_day": 536870912,
        "handle_growth_warning_per_day": 512,
        "clock_offset_warning_seconds": 2.0,
        "off_host_dead_man_configured": False,
        "changes_strategy_decisions": False,
        "changes_restart_decisions": False,
        "real_order_submission": False,
    }
    config = tmp_path / "config.json"
    config.write_text(json.dumps(payload), encoding="utf-8")
    policy, sources, report = load_policy(tmp_path, config)
    assert policy.minimum_samples_per_collector == 5
    assert sources["HTF"] == source
    assert report == tmp_path / "report.json"

    config.write_text(
        json.dumps({**payload, "real_order_submission": True}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="real_order_submission"):
        load_policy(tmp_path, config)
