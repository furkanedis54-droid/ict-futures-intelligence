from datetime import datetime, timezone
import json

from adapters.reliable_altcoin_status import read_reliable_altcoin_status


NOW = datetime(2026, 9, 29, 11, 20, tzinfo=timezone.utc)


def _write(root, relative, payload):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _artifacts(root):
    _write(root, "artifacts/universe/reliable-altcoin-shard-soak-latest.json", {
        "status": "COLLECTING",
        "generated_at": "2026-09-29T11:18:00+00:00",
        "configured_symbols": 135,
        "sample_count": 24,
        "historical_attestation_gap_count": 1,
        "historical_process_restart_count": 1,
        "span_seconds": 21600,
        "connection_error_count": 0,
        "silence_reconnect_count": 0,
        "gates": {"minimum_span": False},
        "latest": {"symbol_coverage": 1.0, "message_count": 1000, "closed_h1_rows": 135},
        "authority": {"real_order_submission": False},
    })
    _write(root, "artifacts/universe/reliable-altcoin-longitudinal-latest.json", {
        "status": "COLLECTING_LONGITUDINAL_CENSUS",
        "window": {"days": ["2026-09-28", "2026-09-29"], "observed_distinct_utc_days": 2, "required_distinct_utc_days": 14},
        "counts": {
            "non_core_symbols_observed": 2,
            "liquidity_ready": 0,
            "execution_quality_pending": 0,
            "admission_ready": 0,
        },
        "symbols": [
            {"symbol": "ALTUSDT", "reason_codes": ["LONGITUDINAL_WINDOW_INCOMPLETE"]},
            {"symbol": "ALT2USDT", "reason_codes": ["LONGITUDINAL_WINDOW_INCOMPLETE"]},
        ],
        "liquidity_pass_day_projection": {
            "status": "PROVISIONAL",
            "required_passing_days": 12,
            "observed_window_days": 2,
            "remaining_window_days": 12,
            "current_window_gate_still_possible": 2,
            "current_window_gate_mathematically_impossible": 0,
            "does_not_predict_median_volume_or_execution_quality": True,
            "changes_admission_decisions": False,
            "real_order_submission": False,
        },
        "universe_stability": {
            "status": "PROVISIONAL",
            "observed_window_days": 2,
            "distinct_non_core_symbols": 2,
            "present_every_observed_day": 2,
            "intermittently_observed": 0,
            "daily_populations": [],
            "transitions": [{}],
            "total_appeared": 0,
            "total_disappeared": 0,
            "total_bucket_changes": 0,
            "changes_membership_decisions": False,
            "real_order_submission": False,
        },
        "calendar_coverage": {
            "status": "COMPLETE_TO_OBSERVED_SPAN",
            "first_observed_utc_day": "2026-09-28",
            "last_observed_utc_day": "2026-09-29",
            "calendar_span_days": 2,
            "observed_distinct_utc_days": 2,
            "missing_utc_day_count": 0,
            "missing_utc_days": [],
            "latest_consecutive_observed_days": 2,
            "missing_days_are_backfilled": False,
            "changes_admission_decisions": False,
            "real_order_submission": False,
        },
        "authority": {"real_order_submission": False},
    })
    _write(root, "artifacts/universe/reliable-altcoin-execution-quality-coverage-status.json", {
        "status": "COMPLETE_TO_CLOSED_WINDOW",
        "observed_at": "2026-09-29T11:15:00+00:00",
        "closed_bucket_count": 0,
        "captured_closed_bucket_count": 0,
        "missing_closed_bucket_count": 0,
        "authority": "OBSERVATION_ONLY",
        "real_order_submission": False,
    })
    _write(root, "artifacts/universe/reliable-altcoin-execution-quality-task-status.json", {
        "status": "SMOKE_COMPLETE",
        "observed_at": "2026-09-29T10:50:00+00:00",
        "authority": "OBSERVATION_ONLY",
        "real_order_submission": False,
    })
    _write(root, "configs/operations/reliable_altcoin_execution_quality_v1.json", {
        "collection_epoch_at": "2026-09-29T12:30:00+00:00",
        "utc_buckets": ["00:30", "06:30", "12:30", "18:30"],
        "maximum_task_start_lateness_seconds": 900,
        "maximum_collection_duration_seconds": 1200,
    })
    _write(root, "configs/operations/reliable_altcoin_shard_soak_v1.json", {
        "minimum_span_seconds": 86400,
        "changes_strategy_decisions": False,
        "changes_core_100_membership": False,
        "paper_orders": False,
        "real_order_submission": False,
    })


def test_projection_is_fresh_before_first_bucket_without_edge_authority(tmp_path):
    _artifacts(tmp_path)
    report = read_reliable_altcoin_status(tmp_path, now=NOW)
    assert report["status"] == "COLLECTING"
    assert report["fresh"] is True
    assert report["soak"]["symbol_coverage"] == 1.0
    assert report["soak"]["span_progress"] == 0.25
    assert report["soak"]["remaining_span_seconds"] == 64800
    assert report["soak"]["projected_minimum_span_at"] == "2026-09-30T05:18:00+00:00"
    assert report["soak"]["projection_is_not_readiness_guarantee"] is True
    assert report["census"]["observed_days"] == 2
    assert report["census"]["reason_counts"] == {
        "LONGITUDINAL_WINDOW_INCOMPLETE": 2
    }
    projection = report["census"]["liquidity_pass_day_projection"]
    assert projection["current_window_gate_still_possible"] == 2
    assert projection["changes_admission_decisions"] is False
    stability = report["census"]["universe_stability"]
    assert stability["present_every_observed_day"] == 2
    assert stability["changes_membership_decisions"] is False
    calendar = report["census"]["calendar_coverage"]
    assert calendar["missing_utc_day_count"] == 0
    assert calendar["latest_consecutive_observed_days"] == 2
    assert report["execution_quality"]["aggregate_present"] is False
    assert report["execution_quality"]["next_bucket"] == {
        "phase": "UPCOMING",
        "utc_bucket": "12:30",
        "scheduled_at": "2026-09-29T12:30:00+00:00",
        "start_window_closes_at": "2026-09-29T12:45:00+00:00",
        "hard_completion_deadline_at": "2026-09-29T13:05:00+00:00",
        "seconds_until_scheduled": 4200.0,
        "projection_is_not_capture_evidence": True,
    }
    assert report["changes_strategy_decisions"] is False
    assert report["real_order_submission"] is False


def test_missing_bucket_or_unsafe_authority_fails_visible(tmp_path):
    _artifacts(tmp_path)
    coverage_path = tmp_path / "artifacts/universe/reliable-altcoin-execution-quality-coverage-status.json"
    coverage = json.loads(coverage_path.read_text(encoding="utf-8"))
    coverage.update({"status": "MISSING_BUCKETS_DETECTED", "missing_closed_bucket_count": 1})
    coverage_path.write_text(json.dumps(coverage), encoding="utf-8")
    assert read_reliable_altcoin_status(tmp_path, now=NOW)["status"] == "OPERATIONAL_ATTENTION_REQUIRED"

    coverage["real_order_submission"] = True
    coverage_path.write_text(json.dumps(coverage), encoding="utf-8")
    unsafe = read_reliable_altcoin_status(tmp_path, now=NOW)
    assert unsafe["status"] == "REPORT_MISSING_OR_INVALID"
    assert unsafe["real_order_submission"] is False


def test_recovered_historical_reconnect_does_not_poison_current_health(tmp_path):
    _artifacts(tmp_path)
    soak_path = tmp_path / "artifacts/universe/reliable-altcoin-shard-soak-latest.json"
    soak = json.loads(soak_path.read_text(encoding="utf-8"))
    soak.update({"connection_error_count": 1, "silence_reconnect_count": 0})
    soak["latest"].update({"symbol_coverage": 1.0, "reconnect_count": 1})
    soak_path.write_text(json.dumps(soak), encoding="utf-8")
    report = read_reliable_altcoin_status(tmp_path, now=NOW)
    assert report["status"] == "COLLECTING"
    assert report["fresh"] is True
    assert report["soak"]["connection_error_count"] == 1


def test_completed_soak_is_healthy_while_other_discovery_gates_collect(tmp_path):
    _artifacts(tmp_path)
    soak_path = tmp_path / "artifacts/universe/reliable-altcoin-shard-soak-latest.json"
    soak = json.loads(soak_path.read_text(encoding="utf-8"))
    soak.update({
        "status": "LOCAL_SOAK_READY_FOR_REVIEW",
        "span_seconds": 90000,
        "gates": {
            "minimum_span": True,
            "attestation_continuity": True,
            "symbol_coverage": True,
            "reconnect_observed": True,
            "no_unexpected_symbols": True,
            "resource_growth": True,
            "closed_h1_storage_observed": True,
            "rest_request_budget_preserved": True,
        },
    })
    soak_path.write_text(json.dumps(soak), encoding="utf-8")

    report = read_reliable_altcoin_status(tmp_path, now=NOW)

    assert report["status"] == "COLLECTING"
    assert report["fresh"] is True
    assert report["soak"]["status"] == "LOCAL_SOAK_READY_FOR_REVIEW"
    assert report["soak"]["remaining_span_seconds"] == 0
    assert report["census"]["observed_days"] == 2
    assert report["changes_admission_decisions"] is False
    assert report["real_order_submission"] is False


def test_unknown_soak_status_requires_operational_attention(tmp_path):
    _artifacts(tmp_path)
    soak_path = tmp_path / "artifacts/universe/reliable-altcoin-shard-soak-latest.json"
    soak = json.loads(soak_path.read_text(encoding="utf-8"))
    soak["status"] = "UNRECOGNIZED"
    soak_path.write_text(json.dumps(soak), encoding="utf-8")

    report = read_reliable_altcoin_status(tmp_path, now=NOW)

    assert report["status"] == "OPERATIONAL_ATTENTION_REQUIRED"
    assert report["fresh"] is False


def test_scan_position_diagnostic_is_visible_without_becoming_an_alarm(tmp_path):
    _artifacts(tmp_path)
    _write(tmp_path, "artifacts/universe/reliable-altcoin-execution-quality-latest.json", {
        "authority": "OBSERVATION_ONLY",
        "real_order_submission": False,
        "latest_bucket": {"status": "HEALTHY"},
        "scan_position_diagnostics": {
            "status": "COLLECTING",
            "observed_bucket_count": 1,
            "required_bucket_count": 56,
            "symbols_seen_in_all_position_cohorts": 0,
            "configured_symbol_count": 135,
            "cohorts": {
                "EARLY": {"depth_full_fill_rate": 0.58},
                "MIDDLE": {"depth_full_fill_rate": 0.62},
                "LATE": {"depth_full_fill_rate": 0.69},
            },
            "changes_admission_decisions": False,
            "real_order_submission": False,
        },
    })

    report = read_reliable_altcoin_status(tmp_path, now=NOW)
    diagnostic = report["execution_quality"]["scan_position_diagnostics"]
    assert report["status"] == "COLLECTING"
    assert diagnostic["observed_bucket_count"] == 1
    assert diagnostic["cohorts"]["LATE"]["depth_full_fill_rate"] == 0.69


def test_scan_position_diagnostic_fails_closed_if_it_gains_authority(tmp_path):
    _artifacts(tmp_path)
    _write(tmp_path, "artifacts/universe/reliable-altcoin-execution-quality-latest.json", {
        "authority": "OBSERVATION_ONLY",
        "real_order_submission": False,
        "latest_bucket": {"status": "HEALTHY"},
        "scan_position_diagnostics": {
            "changes_admission_decisions": True,
            "real_order_submission": False,
        },
    })

    report = read_reliable_altcoin_status(tmp_path, now=NOW)
    assert report["status"] == "REPORT_MISSING_OR_INVALID"
    assert report["real_order_submission"] is False


def test_malformed_longitudinal_reason_attribution_fails_closed(tmp_path):
    _artifacts(tmp_path)
    census_path = tmp_path / "artifacts/universe/reliable-altcoin-longitudinal-latest.json"
    census = json.loads(census_path.read_text(encoding="utf-8"))
    census["symbols"][0]["reason_codes"] = "NOT_A_LIST"
    census_path.write_text(json.dumps(census), encoding="utf-8")

    report = read_reliable_altcoin_status(tmp_path, now=NOW)
    assert report["status"] == "REPORT_MISSING_OR_INVALID"
    assert report["real_order_submission"] is False


def test_unreconciled_pass_day_projection_fails_closed(tmp_path):
    _artifacts(tmp_path)
    census_path = tmp_path / "artifacts/universe/reliable-altcoin-longitudinal-latest.json"
    census = json.loads(census_path.read_text(encoding="utf-8"))
    census["liquidity_pass_day_projection"][
        "current_window_gate_mathematically_impossible"
    ] = 1
    census_path.write_text(json.dumps(census), encoding="utf-8")

    report = read_reliable_altcoin_status(tmp_path, now=NOW)
    assert report["status"] == "REPORT_MISSING_OR_INVALID"
    assert report["real_order_submission"] is False


def test_unreconciled_universe_stability_fails_closed(tmp_path):
    _artifacts(tmp_path)
    census_path = tmp_path / "artifacts/universe/reliable-altcoin-longitudinal-latest.json"
    census = json.loads(census_path.read_text(encoding="utf-8"))
    census["universe_stability"]["intermittently_observed"] = 1
    census_path.write_text(json.dumps(census), encoding="utf-8")

    report = read_reliable_altcoin_status(tmp_path, now=NOW)
    assert report["status"] == "REPORT_MISSING_OR_INVALID"
    assert report["real_order_submission"] is False


def test_unreconciled_calendar_coverage_fails_closed(tmp_path):
    _artifacts(tmp_path)
    census_path = tmp_path / "artifacts/universe/reliable-altcoin-longitudinal-latest.json"
    census = json.loads(census_path.read_text(encoding="utf-8"))
    census["calendar_coverage"]["missing_utc_day_count"] = 1
    census_path.write_text(json.dumps(census), encoding="utf-8")

    report = read_reliable_altcoin_status(tmp_path, now=NOW)
    assert report["status"] == "REPORT_MISSING_OR_INVALID"
    assert report["real_order_submission"] is False


def test_execution_bucket_schedule_projects_open_start_window(tmp_path):
    _artifacts(tmp_path)

    report = read_reliable_altcoin_status(
        tmp_path, now=datetime(2026, 9, 29, 12, 40, tzinfo=timezone.utc)
    )

    bucket = report["execution_quality"]["next_bucket"]
    assert bucket["phase"] == "START_WINDOW_OPEN"
    assert bucket["scheduled_at"] == "2026-09-29T12:30:00+00:00"
    assert bucket["seconds_until_scheduled"] == 0.0
    assert bucket["projection_is_not_capture_evidence"] is True
