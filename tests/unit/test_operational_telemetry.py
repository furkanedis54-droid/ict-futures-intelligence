from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from adapters.operational_telemetry import (
    ExtendedSoakPolicy,
    build_extended_soak_telemetry,
    collect_process_metrics,
    load_extended_soak_policy,
)


UTC = timezone.utc


def _policy(*, off_host: bool = False) -> ExtendedSoakPolicy:
    return ExtendedSoakPolicy(
        process_rss_warning_bytes=1_000_000,
        process_handle_warning_count=100,
        stream_stale_after_seconds=120,
        clock_offset_warning_seconds=2.0,
        off_host_dead_man_configured=off_host,
    )


def test_policy_is_versioned_by_explicit_positive_thresholds() -> None:
    policy = load_extended_soak_policy({
        "enabled": True,
        "process_rss_warning_bytes": 1_000,
        "process_handle_warning_count": 20,
        "stream_stale_after_seconds": 60,
        "clock_offset_warning_seconds": 1.5,
        "off_host_dead_man_configured": False,
    })
    assert policy.stream_stale_after_seconds == 60
    assert policy.off_host_dead_man_configured is False

    with pytest.raises(ValueError, match="enabled"):
        load_extended_soak_policy({"enabled": False})
    with pytest.raises(ValueError, match="positive"):
        ExtendedSoakPolicy(0, 1, 1, 1.0, False)


def test_healthy_local_metrics_still_disclose_missing_off_host_observer() -> None:
    now = datetime(2026, 9, 28, 0, 0, tzinfo=UTC)
    result = build_extended_soak_telemetry(
        now=now,
        policy=_policy(),
        process_metrics={
            "status": "AVAILABLE",
            "pid": 10,
            "rss_bytes": 100_000,
            "handle_count": 10,
        },
        stream_observed_at={"market": now - timedelta(seconds=10)},
        request_metrics={
            "attempt_count": 10,
            "success_count": 10,
            "http_418_count": 0,
            "http_429_count": 0,
            "terminal_failure_count": 0,
        },
        clock_offset_seconds=0.25,
        clock_source="HTTP_DATE_HEADER_COARSE",
    )

    assert result["status"] == "INCOMPLETE"
    assert result["process"]["evaluation"] == "WITHIN_LIMIT"
    assert result["streams"]["market"]["status"] == "FRESH"
    assert result["clock"]["status"] == "WITHIN_LIMIT"
    assert result["requests"]["status"] == "NO_REJECTION_OBSERVED"
    assert result["dead_man"]["status"] == "LOCAL_ONLY"
    assert result["reason_codes"] == ["OFF_HOST_DEAD_MAN_ABSENT"]
    assert result["changes_restart_decisions"] is False
    assert result["real_order_submission"] is False


def test_threshold_breaches_are_observable_but_never_restart_authority() -> None:
    now = datetime(2026, 9, 28, 0, 0, tzinfo=UTC)
    result = build_extended_soak_telemetry(
        now=now,
        policy=_policy(off_host=True),
        process_metrics={
            "status": "AVAILABLE",
            "pid": 10,
            "rss_bytes": 1_000_000,
            "handle_count": 101,
        },
        stream_observed_at={"market": now - timedelta(seconds=121)},
        request_metrics={
            "http_418_count": 0,
            "http_429_count": 2,
            "terminal_failure_count": 1,
        },
        clock_offset_seconds=-2.1,
        clock_source="HTTP_DATE_HEADER_COARSE",
    )

    assert result["status"] == "WARNING"
    assert result["process"]["evaluation"] == "WARNING"
    assert result["streams"]["market"]["status"] == "STALE"
    assert result["clock"]["status"] == "OUT_OF_BOUNDS"
    assert result["requests"]["status"] == "REJECTIONS_OR_FAILURES_OBSERVED"
    assert "PROCESS_RSS_WARNING" in result["reason_codes"]
    assert "PROCESS_HANDLE_WARNING" in result["reason_codes"]
    assert "STREAM_STALE:market" in result["reason_codes"]
    assert "HTTP_429_OBSERVED" in result["reason_codes"]
    assert result["changes_restart_decisions"] is False


def test_missing_sources_are_not_misreported_as_healthy() -> None:
    now = datetime(2026, 9, 28, 0, 0, tzinfo=UTC)
    result = build_extended_soak_telemetry(
        now=now,
        policy=_policy(),
        process_metrics={"status": "UNAVAILABLE", "pid": 999},
        stream_observed_at={"market": None},
    )
    assert result["status"] == "INCOMPLETE"
    assert "PROCESS_METRICS_UNAVAILABLE" in result["reason_codes"]
    assert "STREAM_UNAVAILABLE:market" in result["reason_codes"]
    assert "CLOCK_OFFSET_UNAVAILABLE" in result["reason_codes"]
    assert "REQUEST_METRICS_UNAVAILABLE" in result["reason_codes"]


def test_current_process_sampler_is_best_effort_and_typed() -> None:
    sample = collect_process_metrics(__import__("os").getpid())
    assert sample["status"] in {"AVAILABLE", "UNAVAILABLE"}
    assert sample["pid"] > 0
    assert sample["observed_at"].endswith("+00:00")
    if sample["status"] == "AVAILABLE":
        assert sample["rss_bytes"] > 0
        assert sample["handle_count"] >= 0
