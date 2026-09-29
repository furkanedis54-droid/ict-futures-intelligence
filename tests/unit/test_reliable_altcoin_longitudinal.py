from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from data.reliable_universe import (
    evaluate_longitudinal_admission,
    load_reliable_universe_policy,
)


ROOT = Path(__file__).resolve().parents[2]
POLICY = load_reliable_universe_policy(
    ROOT / "configs/operations/reliable_altcoin_discovery_v1.json"
)


def _snapshot(day: int, volume: str = "12000000") -> dict:
    observed = datetime(2026, 9, 1, tzinfo=timezone.utc) + timedelta(days=day)
    return {
        "schema_version": 1,
        "policy_version": POLICY.policy_version,
        "mode": "POINT_IN_TIME_DISCOVERY_CENSUS",
        "observed_at": observed.isoformat(),
        "symbols": [
            {
                "symbol": "BTCUSDT",
                "bucket": "CORE_100_FIXED",
                "listing_age_days": 2000,
                "quote_volume_24h_usdt": "1000000000",
            },
            {
                "symbol": "ALTUSDT",
                "bucket": "PROVISIONAL_EXTENSION",
                "listing_age_days": 300 + day,
                "quote_volume_24h_usdt": volume,
            },
        ],
    }


def _quality(**changes) -> dict:
    result = {
        "observed_days": 14,
        "h1_completeness": 0.999,
        "quote_capture_rate": 0.95,
        "l1_capture_rate": 0.95,
        "depth_capture_rate": 0.95,
        "depth_full_fill_rate": 0.95,
        "median_spread_bps": 5.0,
        "p90_spread_bps": 10.0,
        "depth_notional_usdt": "10000",
        "p90_depth_slippage_bps": 12.0,
    }
    result.update(changes)
    return result


def test_longitudinal_window_collects_without_fabricating_days() -> None:
    report = evaluate_longitudinal_admission(
        [_snapshot(0)], policy=POLICY
    )
    assert report["status"] == "COLLECTING_LONGITUDINAL_CENSUS"
    assert report["window"]["observed_distinct_utc_days"] == 1
    assert report["window"]["missing_days_are_backfilled"] is False
    assert report["counts"]["admission_ready"] == 0
    projection = report["liquidity_pass_day_projection"]
    assert projection["status"] == "PROVISIONAL"
    assert projection["remaining_window_days"] == 13
    assert projection["current_window_gate_still_possible"] == 1
    assert projection["current_window_gate_mathematically_impossible"] == 0
    assert projection["changes_admission_decisions"] is False
    coverage = report["calendar_coverage"]
    assert coverage["status"] == "COMPLETE_TO_OBSERVED_SPAN"
    assert coverage["calendar_span_days"] == 1
    assert coverage["missing_utc_days"] == []
    assert coverage["latest_consecutive_observed_days"] == 1
    assert coverage["changes_admission_decisions"] is False


def test_calendar_gaps_are_visible_but_never_fabricated_or_auto_backfilled() -> None:
    report = evaluate_longitudinal_admission(
        [_snapshot(0), _snapshot(2)], policy=POLICY
    )
    coverage = report["calendar_coverage"]

    assert report["status"] == "COLLECTING_LONGITUDINAL_CENSUS"
    assert report["window"]["observed_distinct_utc_days"] == 2
    assert coverage["status"] == "GAPS_DETECTED"
    assert coverage["calendar_span_days"] == 3
    assert coverage["observed_distinct_utc_days"] == 2
    assert coverage["missing_utc_day_count"] == 1
    assert coverage["missing_utc_days"] == ["2026-09-02"]
    assert coverage["latest_consecutive_observed_days"] == 1
    assert coverage["missing_days_are_backfilled"] is False
    assert coverage["changes_admission_decisions"] is False


def test_provisional_pass_day_impossibility_does_not_become_early_rejection() -> None:
    report = evaluate_longitudinal_admission(
        [_snapshot(day, volume="1000000") for day in range(3)], policy=POLICY
    )
    row = report["symbols"][0]
    projection = report["liquidity_pass_day_projection"]

    assert row["liquidity_passing_days"] == 0
    assert row["maximum_possible_liquidity_passing_days"] == 11
    assert row["liquidity_pass_day_gate_still_possible"] is False
    assert row["reason_codes"] == ["LONGITUDINAL_WINDOW_INCOMPLETE"]
    assert row["admission_ready"] is False
    assert projection["current_window_gate_mathematically_impossible"] == 1
    assert projection["status"] == "PROVISIONAL"


def test_universe_stability_attributes_bucket_churn_without_changing_admission() -> None:
    first = _snapshot(0)
    second = _snapshot(1)
    second["symbols"][1]["bucket"] = "OBSERVE_ONLY"
    second["symbols"].append({
        "symbol": "NEWUSDT",
        "bucket": "PROVISIONAL_EXTENSION",
        "listing_age_days": 200,
        "quote_volume_24h_usdt": "9000000",
    })

    report = evaluate_longitudinal_admission([first, second], policy=POLICY)
    stability = report["universe_stability"]
    transition = stability["transitions"][0]

    assert stability["status"] == "PROVISIONAL"
    assert stability["distinct_non_core_symbols"] == 2
    assert stability["present_every_observed_day"] == 1
    assert stability["intermittently_observed"] == 1
    assert stability["total_appeared"] == 1
    assert stability["total_disappeared"] == 0
    assert stability["total_bucket_changes"] == 1
    assert transition["appeared_symbols"] == ["NEWUSDT"]
    assert transition["bucket_changes"] == [{
        "symbol": "ALTUSDT",
        "from_bucket": "PROVISIONAL_EXTENSION",
        "to_bucket": "OBSERVE_ONLY",
    }]
    assert stability["changes_membership_decisions"] is False
    assert report["counts"]["admission_ready"] == 0


def test_liquidity_ready_still_waits_for_execution_quality() -> None:
    report = evaluate_longitudinal_admission(
        [_snapshot(day) for day in range(14)], policy=POLICY
    )
    assert report["status"] == "EXECUTION_QUALITY_PENDING"
    assert report["counts"]["liquidity_ready"] == 1
    assert report["symbols"][0]["reason_codes"] == ["EXECUTION_QUALITY_MISSING"]


def test_complete_quality_can_only_request_fixed_epoch_review() -> None:
    report = evaluate_longitudinal_admission(
        [_snapshot(day) for day in range(14)],
        policy=POLICY,
        execution_quality={"ALTUSDT": _quality()},
    )
    assert report["status"] == "READY_FOR_FIXED_EPOCH_REVIEW"
    assert report["counts"]["admission_ready"] == 1
    assert report["authority"]["deploy_collector"] is False


def test_execution_failure_is_attributed_without_partial_acceptance() -> None:
    report = evaluate_longitudinal_admission(
        [_snapshot(day) for day in range(14)],
        policy=POLICY,
        execution_quality={"ALTUSDT": _quality(p90_spread_bps=50.0)},
    )
    row = report["symbols"][0]
    assert report["status"] == "EXECUTION_QUALITY_PENDING"
    assert row["admission_ready"] is False
    assert row["reason_codes"] == ["P90_SPREAD_EXCESSIVE"]


def test_depth_response_without_full_fillability_is_rejected() -> None:
    report = evaluate_longitudinal_admission(
        [_snapshot(day) for day in range(14)],
        policy=POLICY,
        execution_quality={"ALTUSDT": _quality(depth_full_fill_rate=0.85)},
    )
    assert report["symbols"][0]["reason_codes"] == [
        "DEPTH_FULL_FILL_RATE_INSUFFICIENT"
    ]


def test_duplicate_utc_day_is_rejected() -> None:
    duplicate = deepcopy(_snapshot(0))
    duplicate["observed_at"] = "2026-09-01T20:00:00+00:00"
    with pytest.raises(ValueError, match="one immutable census"):
        evaluate_longitudinal_admission(
            [_snapshot(0), duplicate], policy=POLICY
        )
