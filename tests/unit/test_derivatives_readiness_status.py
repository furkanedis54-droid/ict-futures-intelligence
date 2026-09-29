from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

from adapters.derivatives_readiness_status import read_derivatives_readiness_status


NOW = datetime(2026, 9, 28, 1, tzinfo=timezone.utc)


def _write_fixture(root: Path) -> Path:
    operations = root / "configs" / "operations"
    operations.mkdir(parents=True)
    docs = root / "docs"
    docs.mkdir(parents=True)
    artifacts = root / "artifacts"
    artifacts.mkdir(parents=True)
    (operations / "derivatives_sidecar_readiness_v1.json").write_text(
        json.dumps({
            "policy_version": "derivatives-sidecar-readiness-v1",
            "authority": "READ_ONLY_OBSERVATION_AUDIT",
            "report_path": "artifacts/readiness.json",
            "trend_history_path": "data/readiness-trend.jsonl",
            "interval_seconds": 300,
            "attestation_24h_required_panels": 288,
            "warmup_30d_required_panels": 8653,
            "funding_required_per_symbol": 91,
            "strategy_decisions": False,
            "telegram_mutation": False,
            "paper_orders": False,
            "real_order_submission": False,
            "annotation_authorized": False,
        }),
        encoding="utf-8",
    )
    (operations / "derivatives_sidecar_supervisor_v1.json").write_text(
        json.dumps({
            "authority": "OBSERVATION_ONLY",
            "readiness_config": "configs/operations/derivatives_sidecar_readiness_v1.json",
            "readiness_attestation_interval_seconds": 900,
            "heartbeat_interval_seconds": 60,
        }),
        encoding="utf-8",
    )
    (docs / "DERIVATIVE_CROWDING_BLIND_PREFLIGHT_V1.json").write_text(
        json.dumps({
            "readiness_lock": {
                "all_eligible_symbols_require_volume_bars_per_candidate": 2017,
            }
        }),
        encoding="utf-8",
    )
    report_path = artifacts / "readiness.json"
    report_path.write_text(
        json.dumps({
            "schema_version": 1,
            "policy_version": "derivatives-sidecar-readiness-v1",
            "generated_at": "2026-09-28T00:55:00+00:00",
            "status": "DEGRADED",
            "health_ok": False,
            "continuity": {
                "complete_panel_count": 400,
                "expected_panel_count": 400,
                "missing_or_invalid_panel_count": 0,
                "live_contiguous_suffix_panel_count": 24,
                "contiguous_prefix_panel_count": 400,
            },
            "funding_warmup": {
                "minimum_observed_per_eligible_symbol": 10,
            },
            "operations": {
                "unresolved_gap_count": 0,
                "database_quick_check": "ok",
                "supervisor": {"status": "FRESH"},
                "sidecar": {"status": "FRESH"},
                "backup": {
                    "status": "FRESH",
                    "verified": True,
                    "generated_at": "2026-09-28T00:50:00+00:00",
                    "minimum_candidate_volume_bars": 397,
                },
            },
            "authority": {
                "mode": "READ_ONLY_OBSERVATION_AUDIT",
                "strategy_decisions": False,
                "telegram_mutation": False,
                "paper_orders": False,
                "real_order_submission": False,
                "annotation_authorized": False,
            },
        }),
        encoding="utf-8",
    )
    return report_path


def test_persisted_readiness_is_compact_fresh_and_non_authorizing(
    tmp_path: Path,
) -> None:
    _write_fixture(tmp_path)

    status = read_derivatives_readiness_status(tmp_path, now=NOW)

    assert status["status"] == "DEGRADED"
    assert status["fresh"] is True
    assert status["complete_panels"] == {
        "observed": 400,
        "expected": 400,
        "missing": 0,
    }
    assert status["live_24h"]["observed"] == 24
    assert status["oi_30d"]["required"] == 8653
    assert status["volume"] == {
        "observed": 397,
        "required": 2017,
        "progress": 397 / 2017,
        "ready": False,
    }
    assert status["funding"]["observed"] == 10
    assert status["continuity_backlog_trend"]["status"] == "INSUFFICIENT_HISTORY"
    assert status["operations"]["unresolved_gap_count"] == 0
    assert status["annotation_authorized"] is False
    assert status["order_authority"] is False
    assert status["changes_trading_decisions"] is False


def test_stale_or_unsafe_readiness_fails_closed(tmp_path: Path) -> None:
    report_path = _write_fixture(tmp_path)
    stale = read_derivatives_readiness_status(
        tmp_path, now=datetime(2026, 9, 28, 2, tzinfo=timezone.utc)
    )
    assert stale["status"] == "DEGRADED"
    assert stale["fresh"] is False

    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["authority"]["real_order_submission"] = True
    report_path.write_text(json.dumps(report), encoding="utf-8")
    unsafe = read_derivatives_readiness_status(tmp_path, now=NOW)
    assert unsafe["status"] == "REPORT_MISSING_OR_INVALID"
    assert unsafe["fresh"] is False
    assert unsafe["annotation_authorized"] is False
    assert unsafe["order_authority"] is False


def test_backlog_trend_reports_net_burn_without_promising_readiness(tmp_path: Path) -> None:
    _write_fixture(tmp_path)
    history = tmp_path / "data" / "readiness-trend.jsonl"
    history.parent.mkdir(parents=True)
    rows = [
        {
            "schema_version": 1,
            "generated_at": "2026-09-28T00:00:00+00:00",
            "expected_panel_count": 200,
            "complete_panel_count": 100,
            "missing_or_invalid_panel_count": 100,
            "contiguous_prefix_panel_count": 50,
            "live_contiguous_suffix_panel_count": 10,
            "minimum_funding_count": 10,
            "authority": "READ_ONLY_OBSERVATION_AUDIT",
            "changes_trading_decisions": False,
            "real_order_submission": False,
        },
        {
            "schema_version": 1,
            "generated_at": "2026-09-28T01:00:00+00:00",
            "expected_panel_count": 220,
            "complete_panel_count": 140,
            "missing_or_invalid_panel_count": 80,
            "contiguous_prefix_panel_count": 70,
            "live_contiguous_suffix_panel_count": 15,
            "minimum_funding_count": 11,
            "authority": "READ_ONLY_OBSERVATION_AUDIT",
            "changes_trading_decisions": False,
            "real_order_submission": False,
        },
    ]
    history.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")

    status = read_derivatives_readiness_status(tmp_path, now=NOW)
    trend = status["continuity_backlog_trend"]
    assert trend["status"] == "SHRINKING"
    assert trend["net_missing_panel_change"] == -20
    assert trend["net_backlog_burn_panels_per_hour"] == 20.0
    assert trend["linear_zero_backlog_eta_hours"] == 4.0
    assert trend["counter_deltas"] == {
        "expected_panel_count": 20,
        "complete_panel_count": 40,
        "contiguous_prefix_panel_count": 20,
        "live_contiguous_suffix_panel_count": 5,
        "minimum_funding_count": 1,
    }
    assert trend["live_suffix_segment"] == {
        "status": "GROWING",
        "reset_count": 0,
        "sample_count": 2,
        "started_at": "2026-09-28T00:00:00+00:00",
        "window_hours": 1.0,
        "first_panel_count": 10,
        "latest_panel_count": 15,
        "panel_delta": 5,
        "pace": {
            "status": "LAGGING",
            "expected_new_panel_count": 20,
            "observed_live_suffix_growth": 5,
            "panel_deficit": 15,
        },
        "minimum_span_projection": {
            "required_panel_count": 288,
            "remaining_panel_count": 273,
            "interval_seconds": 300,
            "projected_at_perfect_future_pace": "2026-09-28T23:45:00+00:00",
            "projection_is_not_readiness_guarantee": True,
            "does_not_cover_oi_volume_or_funding_gates": True,
        },
        "genuine_24h_requirement_unchanged": True,
    }
    assert trend["estimate_is_not_readiness_guarantee"] is True


def test_backlog_trend_refuses_sub_interval_rate_estimate(tmp_path: Path) -> None:
    _write_fixture(tmp_path)
    history = tmp_path / "data" / "readiness-trend.jsonl"
    history.parent.mkdir(parents=True)
    rows = [
        {
            "schema_version": 1,
            "generated_at": "2026-09-28T00:00:00+00:00",
            "expected_panel_count": 200,
            "complete_panel_count": 100,
            "missing_or_invalid_panel_count": 100,
            "contiguous_prefix_panel_count": 50,
            "live_contiguous_suffix_panel_count": 10,
            "minimum_funding_count": 10,
            "authority": "READ_ONLY_OBSERVATION_AUDIT",
            "changes_trading_decisions": False,
            "real_order_submission": False,
        },
        {
            "schema_version": 1,
            "generated_at": "2026-09-28T00:00:30+00:00",
            "expected_panel_count": 220,
            "complete_panel_count": 140,
            "missing_or_invalid_panel_count": 80,
            "contiguous_prefix_panel_count": 70,
            "live_contiguous_suffix_panel_count": 15,
            "minimum_funding_count": 11,
            "authority": "READ_ONLY_OBSERVATION_AUDIT",
            "changes_trading_decisions": False,
            "real_order_submission": False,
        },
    ]
    history.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")

    trend = read_derivatives_readiness_status(
        tmp_path, now=NOW
    )["continuity_backlog_trend"]
    assert trend["status"] == "INSUFFICIENT_HISTORY"
    assert trend["minimum_window_hours"] == 0.25
    assert "linear_zero_backlog_eta_hours" not in trend


def test_backlog_trend_segments_live_suffix_after_latest_reset(tmp_path: Path) -> None:
    _write_fixture(tmp_path)
    history = tmp_path / "data" / "readiness-trend.jsonl"
    history.parent.mkdir(parents=True)
    rows = []
    for generated_at, expected, complete, missing, prefix, live in (
        ("2026-09-28T00:00:00+00:00", 200, 100, 100, 50, 76),
        ("2026-09-28T00:15:00+00:00", 203, 105, 98, 53, 1),
        ("2026-09-28T00:30:00+00:00", 206, 110, 96, 56, 4),
        ("2026-09-28T00:45:00+00:00", 209, 115, 94, 59, 7),
    ):
        rows.append({
            "schema_version": 1,
            "generated_at": generated_at,
            "expected_panel_count": expected,
            "complete_panel_count": complete,
            "missing_or_invalid_panel_count": missing,
            "contiguous_prefix_panel_count": prefix,
            "live_contiguous_suffix_panel_count": live,
            "minimum_funding_count": 10,
            "authority": "READ_ONLY_OBSERVATION_AUDIT",
            "changes_trading_decisions": False,
            "real_order_submission": False,
        })
    history.write_text(
        "\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8"
    )

    trend = read_derivatives_readiness_status(
        tmp_path, now=NOW
    )["continuity_backlog_trend"]

    assert trend["counter_deltas"]["live_contiguous_suffix_panel_count"] == -69
    assert trend["live_suffix_segment"] == {
        "status": "GROWING",
        "reset_count": 1,
        "sample_count": 3,
        "started_at": "2026-09-28T00:15:00+00:00",
        "window_hours": 0.5,
        "first_panel_count": 1,
        "latest_panel_count": 7,
        "panel_delta": 6,
        "pace": {
            "status": "MATCHED",
            "expected_new_panel_count": 6,
            "observed_live_suffix_growth": 6,
            "panel_deficit": 0,
        },
        "minimum_span_projection": {
            "required_panel_count": 288,
            "remaining_panel_count": 281,
            "interval_seconds": 300,
            "projected_at_perfect_future_pace": "2026-09-29T00:10:00+00:00",
            "projection_is_not_readiness_guarantee": True,
            "does_not_cover_oi_volume_or_funding_gates": True,
        },
        "genuine_24h_requirement_unchanged": True,
    }


def test_backlog_trend_rejects_regressing_non_reset_counters(tmp_path: Path) -> None:
    _write_fixture(tmp_path)
    history = tmp_path / "data" / "readiness-trend.jsonl"
    history.parent.mkdir(parents=True)
    rows = [
        {
            "schema_version": 1,
            "generated_at": "2026-09-28T00:00:00+00:00",
            "expected_panel_count": 200,
            "complete_panel_count": 100,
            "missing_or_invalid_panel_count": 100,
            "contiguous_prefix_panel_count": 50,
            "live_contiguous_suffix_panel_count": 10,
            "minimum_funding_count": 10,
            "authority": "READ_ONLY_OBSERVATION_AUDIT",
            "changes_trading_decisions": False,
            "real_order_submission": False,
        },
        {
            "schema_version": 1,
            "generated_at": "2026-09-28T01:00:00+00:00",
            "expected_panel_count": 199,
            "complete_panel_count": 100,
            "missing_or_invalid_panel_count": 99,
            "contiguous_prefix_panel_count": 50,
            "live_contiguous_suffix_panel_count": 11,
            "minimum_funding_count": 10,
            "authority": "READ_ONLY_OBSERVATION_AUDIT",
            "changes_trading_decisions": False,
            "real_order_submission": False,
        },
    ]
    history.write_text(
        "\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8"
    )

    status = read_derivatives_readiness_status(tmp_path, now=NOW)

    assert status["status"] == "REPORT_MISSING_OR_INVALID"
    assert "unordered or invalid" in status["error"]
    assert status["order_authority"] is False
