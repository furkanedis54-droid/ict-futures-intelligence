from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from data.reliable_altcoin_soak import evaluate_shard_soak, load_shard_soak_policy, stream_silence_requires_reconnect, validate_shard_soak_policy


ROOT = Path(__file__).resolve().parents[2]
POLICY, _ = load_shard_soak_policy(ROOT / "configs/operations/reliable_altcoin_shard_soak_v1.json")


def _sample(minute: int, **changes):
    row = {
        "observed_at": (datetime(2026, 9, 1, tzinfo=timezone.utc) + timedelta(minutes=minute)).isoformat(),
        "symbol_coverage": 1.0,
        "unexpected_symbol_count": 0,
        "connection_error_count": 0,
        "reconnect_count": 1,
        "rss_bytes": 100_000_000,
        "handle_count": 50,
        "closed_h1_rows": 100,
        "rest_request_count": 0,
    }
    row.update(changes)
    return row


def test_soak_cannot_pass_before_real_elapsed_day():
    report = evaluate_shard_soak([_sample(0), _sample(60)], configured_symbols=135, policy=POLICY)
    assert report["status"] == "COLLECTING"
    assert report["gates"]["minimum_span"] is False
    assert report["authority"]["deploy_discovery_shadow"] is False


def test_complete_soak_can_only_request_review():
    samples = [_sample(minute) for minute in range(0, 1441, 5)]
    report = evaluate_shard_soak(samples, configured_symbols=135, policy=POLICY)
    assert report["status"] == "LOCAL_SOAK_READY_FOR_REVIEW"
    assert report["ready"] is True
    assert report["authority"]["real_order_submission"] is False


def test_silent_symbols_fail_visible():
    samples = [_sample(minute, symbol_coverage=.98) for minute in range(0, 1441, 5)]
    report = evaluate_shard_soak(samples, configured_symbols=135, policy=POLICY)
    assert report["ready"] is False
    assert "SYMBOL_COVERAGE_INCOMPLETE" in report["reason_codes"]


def test_old_outage_does_not_poison_new_contiguous_day():
    old = [_sample(0), _sample(5)]
    fresh = [_sample(2000 + minute) for minute in range(0, 1441, 5)]
    report = evaluate_shard_soak(old + fresh, configured_symbols=135, policy=POLICY)
    assert report["ready"] is True
    assert report["historical_attestation_gap_count"] == 1
    assert report["sample_count"] == len(fresh)


def test_process_restart_starts_a_new_evidence_suffix_without_deleting_history():
    old = [_sample(0, run_id="old"), _sample(5, run_id="old", symbol_coverage=0)]
    fresh = [_sample(10 + minute, run_id="fresh") for minute in range(0, 1441, 5)]
    report = evaluate_shard_soak(old + fresh, configured_symbols=135, policy=POLICY)
    assert report["ready"] is True
    assert report["sample_count"] == len(fresh)
    assert report["total_sample_count"] == len(old) + len(fresh)
    assert report["historical_process_restart_count"] == 1


def test_stream_silence_reconnect_boundary_is_deterministic():
    assert stream_silence_requires_reconnect(last_message_monotonic=100, now_monotonic=159.999, threshold_seconds=60) is False
    assert stream_silence_requires_reconnect(last_message_monotonic=100, now_monotonic=160, threshold_seconds=60) is True


def test_stream_silence_reconnect_must_precede_symbol_staleness():
    with pytest.raises(ValueError, match="must precede symbol staleness"):
        validate_shard_soak_policy(replace(POLICY, stream_silence_reconnect_seconds=900))


def test_report_exposes_silence_reconnects_without_treating_them_as_errors():
    policy = replace(POLICY, minimum_span_seconds=60, symbol_stale_after_seconds=30)
    report = evaluate_shard_soak(
        [_sample(0, silence_reconnect_count=0), _sample(1, silence_reconnect_count=2)],
        configured_symbols=135,
        policy=policy,
    )
    assert report["silence_reconnect_count"] == 2
    assert report["connection_error_count"] == 0
