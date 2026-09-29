from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from data.reliable_altcoin_execution_quality import (
    aggregate_execution_quality,
    bucket_coverage_status,
    expected_execution_bucket_keys,
    load_execution_quality_policy,
    summarize_scan_position_diagnostics,
    summarize_bucket_stability_diagnostics,
    summarize_bucket_sample,
    validate_bucket_sample,
)
import pytest


ROOT = Path(__file__).resolve().parents[2]
POLICY = load_execution_quality_policy(
    ROOT / "configs/operations/reliable_altcoin_execution_quality_v1.json"
)
SYMBOLS = tuple(f"ALT{index:03d}USDT" for index in range(135))


def _sample(day: str, bucket: str, *, failed_symbol: str | None = None, unfilled_symbol: str | None = None):
    rows = []
    for collection_index, symbol in enumerate(SYMBOLS):
        captured = symbol != failed_symbol
        fillable = captured and symbol != unfilled_symbol
        rows.append({
            "symbol": symbol,
            "collection_index": collection_index,
            "capture_started_at": f"{day}T{bucket}:10+00:00",
            "capture_completed_at": f"{day}T{bucket}:10+00:00",
            "quote_captured": captured,
            "l1_captured": captured,
            "depth_captured": captured,
            "depth_fully_fillable": fillable,
            "spread_bps": 4.0 if captured else None,
            "depth_slippage_bps": 8.0 if fillable else None,
            "reason_codes": [] if fillable else ["DEPTH_NOT_FULLY_FILLABLE"],
        })
    return {
        "schema_version": 1,
        "policy_version": POLICY.policy_version,
        "source_plan_sha256": POLICY.source_plan_sha256,
        "utc_day": day,
        "utc_bucket": bucket,
        "observed_at": f"{day}T{bucket}:10+00:00",
        "started_at": f"{day}T{bucket}:10+00:00",
        "task_start_lateness_seconds": 10,
        "configured_symbol_count": len(SYMBOLS),
        "symbols": rows,
        "request_telemetry": {
            "rate_budget": {"status": "CONFIGURED", "capacity": 60}
        },
        "authority": "OBSERVATION_ONLY",
        "real_order_submission": False,
    }


def test_policy_is_bounded_and_has_no_order_authority():
    assert POLICY.request_weight_capacity_per_minute == 60
    assert POLICY.maximum_collection_duration_seconds == 1_200
    assert POLICY.depth_notional_usdt == 10_000
    assert len(POLICY.utc_buckets) == 4
    assert POLICY.collection_epoch_at == datetime(2026, 9, 29, 12, 30, tzinfo=timezone.utc)


def test_closed_bucket_coverage_exposes_missing_without_backfill():
    report = bucket_coverage_status(
        now=datetime(2026, 9, 29, 18, 45, tzinfo=timezone.utc),
        window_days=["2026-09-28", "2026-09-29"],
        captured_keys={("2026-09-29", "12:30")},
        policy=POLICY,
    )
    assert report["closed_bucket_count"] == 2
    assert report["captured_closed_bucket_count"] == 1
    assert report["missing_closed_bucket_count"] == 1
    assert report["status"] == "MISSING_BUCKETS_DETECTED"
    assert report["missing_days_are_backfilled"] is False
    assert report["real_order_submission"] is False

    before_epoch = bucket_coverage_status(
        now=datetime(2026, 9, 29, 11, 15, tzinfo=timezone.utc),
        window_days=["2026-09-28", "2026-09-29"],
        captured_keys=set(),
        policy=POLICY,
    )
    assert before_epoch["status"] == "COMPLETE_TO_CLOSED_WINDOW"
    assert before_epoch["closed_bucket_count"] == 0


def test_epoch_bound_denominator_starts_at_first_real_bucket_and_caps_at_56():
    first = expected_execution_bucket_keys(
        now=datetime(2026, 9, 29, 12, 43, tzinfo=timezone.utc),
        captured_keys={("2026-09-29", "12:30")},
        policy=POLICY,
    )
    assert first == (("2026-09-29", "12:30"),)

    complete = expected_execution_bucket_keys(
        now=datetime(2026, 10, 30, tzinfo=timezone.utc),
        captured_keys=set(),
        policy=POLICY,
    )
    assert len(complete) == 56
    assert complete[0] == ("2026-09-29", "12:30")
    assert ("2026-09-29", "00:30") not in complete


def test_explicit_epoch_bucket_keys_remove_impossible_pre_activation_penalty():
    sample = _sample("2026-09-29", "12:30")
    report = aggregate_execution_quality(
        [sample],
        window_days=["2026-09-28", "2026-09-29"],
        symbols=SYMBOLS,
        h1_counts={symbol: (0, 0) for symbol in SYMBOLS},
        policy=POLICY,
        expected_bucket_keys=(("2026-09-29", "12:30"),),
    )
    row = report["symbols"][SYMBOLS[0]]
    assert row["expected_bucket_samples"] == 1
    assert row["quote_capture_rate"] == 1.0
    assert report["window_days"] == ["2026-09-29"]


def test_missing_buckets_are_failed_capture_attempts():
    days = ["2026-09-01"]
    report = aggregate_execution_quality(
        [_sample(days[0], POLICY.utc_buckets[0])],
        window_days=days,
        symbols=SYMBOLS,
        h1_counts={symbol: (24, 24) for symbol in SYMBOLS},
        policy=POLICY,
    )
    row = report["symbols"][SYMBOLS[0]]
    assert row["expected_bucket_samples"] == 4
    assert row["quote_capture_rate"] == 0.25
    assert report["real_order_submission"] is False


def test_depth_capture_and_full_fill_are_not_conflated():
    samples = [
        _sample("2026-09-01", bucket, unfilled_symbol=SYMBOLS[0])
        for bucket in POLICY.utc_buckets
    ]
    report = aggregate_execution_quality(
        samples,
        window_days=["2026-09-01"],
        symbols=SYMBOLS,
        h1_counts={symbol: (23, 24) for symbol in SYMBOLS},
        policy=POLICY,
    )
    row = report["symbols"][SYMBOLS[0]]
    assert row["depth_capture_rate"] == 1.0
    assert row["depth_full_fill_rate"] == 0.0
    assert "p90_depth_slippage_bps" not in row
    assert row["h1_completeness"] == 23 / 24


def test_bucket_validation_fails_closed_on_authority_or_fill_inconsistency():
    sample = _sample("2026-09-01", POLICY.utc_buckets[0])
    sample["real_order_submission"] = True
    with pytest.raises(ValueError, match="forbidden authority"):
        validate_bucket_sample(sample, symbols=SYMBOLS, policy=POLICY)

    sample = _sample("2026-09-01", POLICY.utc_buckets[0])
    sample["symbols"][0]["depth_fully_fillable"] = True
    sample["symbols"][0]["depth_slippage_bps"] = None
    with pytest.raises(ValueError, match="slippage presence"):
        validate_bucket_sample(sample, symbols=SYMBOLS, policy=POLICY)

    sample = _sample("2026-09-01", POLICY.utc_buckets[0])
    sample["utc_day"] = "2026-09-02"
    with pytest.raises(ValueError, match="bucket timing is inconsistent"):
        validate_bucket_sample(sample, symbols=SYMBOLS, policy=POLICY)


def test_latest_bucket_health_separates_capture_from_fillability():
    sample = _sample(
        "2026-09-01", POLICY.utc_buckets[0], unfilled_symbol=SYMBOLS[0]
    )
    sample["request_telemetry"].update({
        "attempt_count": 540,
        "success_count": 540,
        "terminal_failure_count": 0,
    })
    summary = summarize_bucket_sample(sample, symbols=SYMBOLS, policy=POLICY)
    assert summary["status"] == "HEALTHY"
    assert summary["capture_counts"]["depth"] == 135
    assert summary["capture_counts"]["depth_full_fill"] == 134
    assert summary["reason_counts"] == {"DEPTH_NOT_FULLY_FILLABLE": 1}
    assert summary["symbol_capture_span_seconds"] == 0
    assert summary["maximum_symbol_capture_duration_seconds"] == 0
    assert summary["request_health"]["failure_event_count"] == 0
    assert summary["changes_admission_decisions"] is False

    report = aggregate_execution_quality(
        [sample],
        window_days=["2026-09-01"],
        symbols=SYMBOLS,
        h1_counts={symbol: (24, 24) for symbol in SYMBOLS},
        policy=POLICY,
    )
    assert report["observed_bucket_count"] == 1
    assert report["latest_bucket"] == summary


def test_scan_position_diagnostics_are_observational_and_not_premature():
    sample = _sample("2026-09-01", POLICY.utc_buckets[0])
    for row in sample["symbols"][:45]:
        row["depth_fully_fillable"] = False
        row["depth_slippage_bps"] = None
        row["reason_codes"] = ["DEPTH_NOT_FULLY_FILLABLE"]

    diagnostic = summarize_scan_position_diagnostics(
        [sample], symbols=SYMBOLS, policy=POLICY
    )

    assert diagnostic["status"] == "COLLECTING"
    assert diagnostic["required_bucket_count"] == 56
    assert diagnostic["cohorts"]["EARLY"]["row_count"] == 45
    assert diagnostic["cohorts"]["MIDDLE"]["row_count"] == 45
    assert diagnostic["cohorts"]["LATE"]["row_count"] == 45
    assert diagnostic["cohorts"]["EARLY"]["depth_full_fill_rate"] == 0.0
    assert diagnostic["cohorts"]["MIDDLE"]["depth_full_fill_rate"] == 1.0
    assert diagnostic["depth_full_fill_rate_range"] == 1.0
    assert diagnostic["symbols_seen_in_all_position_cohorts"] == 0
    assert diagnostic["confounding_status"] == "SYMBOL_AND_SCAN_POSITION_NOT_YET_SEPARABLE"
    assert diagnostic["changes_admission_decisions"] is False
    assert diagnostic["real_order_submission"] is False


def test_aggregate_exposes_scan_position_diagnostics():
    sample = _sample("2026-09-01", POLICY.utc_buckets[0])
    report = aggregate_execution_quality(
        [sample],
        window_days=["2026-09-01"],
        symbols=SYMBOLS,
        h1_counts={symbol: (24, 24) for symbol in SYMBOLS},
        policy=POLICY,
    )

    diagnostic = report["scan_position_diagnostics"]
    assert diagnostic["observed_bucket_count"] == 1
    assert diagnostic["cohorts"]["EARLY"]["quote_capture_rate"] == 1.0
    assert diagnostic["status"] == "COLLECTING"


def test_bucket_stability_reports_latest_symbol_transitions_without_authority():
    first = _sample("2026-09-01", POLICY.utc_buckets[0])
    second = _sample("2026-09-01", POLICY.utc_buckets[1])
    for row in first["symbols"][:10]:
        row["depth_fully_fillable"] = False
        row["depth_slippage_bps"] = None
        row["reason_codes"] = ["DEPTH_NOT_FULLY_FILLABLE"]
    for row in second["symbols"][5:15]:
        row["depth_fully_fillable"] = False
        row["depth_slippage_bps"] = None
        row["reason_codes"] = ["DEPTH_NOT_FULLY_FILLABLE"]

    diagnostic = summarize_bucket_stability_diagnostics(
        [first, second], symbols=SYMBOLS, policy=POLICY
    )

    assert diagnostic["status"] == "COLLECTING"
    assert diagnostic["observed_bucket_count"] == 2
    assert diagnostic["series"][0]["depth_full_fill_count"] == 125
    assert diagnostic["series"][1]["depth_full_fill_count"] == 125
    assert diagnostic["latest_rate_change"] == 0.0
    assert diagnostic["latest_symbol_transitions"] == {
        "persistently_fillable": 120,
        "became_fillable": 5,
        "became_unfillable": 5,
        "persistently_unfillable": 5,
    }
    assert diagnostic["provisional_symbol_persistence"] == {
        "observed_in_every_bucket": 120,
        "intermittently_observed": 10,
        "never_observed": 5,
    }
    assert diagnostic["execution_gate_feasibility"] == {
        "status": "PROVISIONAL",
        "minimum_capture_rate": 0.9,
        "required_passing_bucket_count": 51,
        "elapsed_bucket_count": 2,
        "remaining_bucket_count": 54,
        "current_window_gate_still_possible": 135,
        "current_window_gate_mathematically_impossible": 0,
        "already_locked_pass": 0,
        "mathematically_impossible_symbols": [],
        "already_locked_pass_symbols": [],
        "maximum_allowed_failures": 5,
        "minimum_remaining_failure_budget_histogram": {
            "3": 5,
            "4": 10,
            "5": 120,
        },
        "at_risk_symbol_count": 0,
        "at_risk_symbols": [],
        "mathematically_impossible_by_gate": {
            "quote_captured": [],
            "l1_captured": [],
            "depth_captured": [],
            "depth_fully_fillable": [],
        },
        "does_not_predict_future_fillability": True,
        "changes_admission_decisions": False,
        "real_order_submission": False,
    }
    assert diagnostic["does_not_establish_symbol_reliability"] is True
    assert diagnostic["changes_admission_decisions"] is False
    assert diagnostic["real_order_submission"] is False


def test_bucket_stability_empty_history_reconciles_as_never_observed():
    diagnostic = summarize_bucket_stability_diagnostics(
        [], symbols=SYMBOLS, policy=POLICY
    )

    assert diagnostic["status"] == "COLLECTING"
    assert diagnostic["observed_bucket_count"] == 0
    assert diagnostic["latest_symbol_transitions"] is None
    assert diagnostic["provisional_symbol_persistence"] == {
        "observed_in_every_bucket": 0,
        "intermittently_observed": 0,
        "never_observed": 135,
    }


def test_bucket_feasibility_counts_missing_elapsed_buckets_as_failures():
    short_policy = replace(POLICY, required_window_days=1, minimum_capture_rate=0.75)
    sample = _sample("2026-09-01", POLICY.utc_buckets[0])
    for row in sample["symbols"][:2]:
        row["depth_fully_fillable"] = False
        row["depth_slippage_bps"] = None
        row["reason_codes"] = ["DEPTH_NOT_FULLY_FILLABLE"]

    diagnostic = summarize_bucket_stability_diagnostics(
        [sample],
        symbols=SYMBOLS,
        policy=short_policy,
        expected_bucket_count=2,
    )
    feasibility = diagnostic["execution_gate_feasibility"]

    assert feasibility["required_passing_bucket_count"] == 3
    assert feasibility["remaining_bucket_count"] == 2
    assert feasibility["current_window_gate_still_possible"] == 133
    assert feasibility["current_window_gate_mathematically_impossible"] == 2
    assert feasibility["mathematically_impossible_symbols"] == list(SYMBOLS[:2])
    assert feasibility["maximum_allowed_failures"] == 1
    assert feasibility["minimum_remaining_failure_budget_histogram"] == {
        "-1": 2,
        "0": 133,
    }
    assert feasibility["at_risk_symbol_count"] == 133
    assert feasibility["at_risk_symbols"] == sorted(SYMBOLS[2:])
    assert feasibility["mathematically_impossible_by_gate"] == {
        "quote_captured": [],
        "l1_captured": [],
        "depth_captured": [],
        "depth_fully_fillable": list(SYMBOLS[:2]),
    }
    assert feasibility["changes_admission_decisions"] is False


def test_bucket_health_is_degraded_by_capture_or_request_failure():
    sample = _sample("2026-09-01", POLICY.utc_buckets[0])
    for row in sample["symbols"][:14]:
        row.update({
            "quote_captured": False,
            "l1_captured": False,
            "depth_captured": False,
            "depth_fully_fillable": False,
            "spread_bps": None,
            "depth_slippage_bps": None,
            "reason_codes": ["DEPTH_TIMEOUTERROR"],
        })
    assert summarize_bucket_sample(sample, symbols=SYMBOLS, policy=POLICY)["status"] == "DEGRADED"

    sample = _sample("2026-09-01", POLICY.utc_buckets[0])
    sample["request_telemetry"]["http_429_count"] = 1
    assert summarize_bucket_sample(sample, symbols=SYMBOLS, policy=POLICY)["status"] == "DEGRADED"


def test_bucket_validation_rejects_overlapping_or_out_of_bounds_row_times():
    sample = _sample("2026-09-01", POLICY.utc_buckets[0])
    sample["symbols"][1]["capture_started_at"] = "2026-09-01T00:30:09+00:00"
    with pytest.raises(ValueError, match="outside sample bounds"):
        validate_bucket_sample(sample, symbols=SYMBOLS, policy=POLICY)

    sample = _sample("2026-09-01", POLICY.utc_buckets[0])
    sample["symbols"][0]["capture_completed_at"] = "2026-09-01T00:30:11+00:00"
    sample["observed_at"] = "2026-09-01T00:30:12+00:00"
    with pytest.raises(ValueError, match="overlap"):
        validate_bucket_sample(sample, symbols=SYMBOLS, policy=POLICY)
