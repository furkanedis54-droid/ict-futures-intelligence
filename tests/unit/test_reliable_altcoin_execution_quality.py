from pathlib import Path

from data.reliable_altcoin_execution_quality import (
    aggregate_execution_quality,
    load_execution_quality_policy,
)


ROOT = Path(__file__).resolve().parents[2]
POLICY = load_execution_quality_policy(
    ROOT / "configs/operations/reliable_altcoin_execution_quality_v1.json"
)
SYMBOLS = tuple(f"ALT{index:03d}USDT" for index in range(135))


def _sample(day: str, bucket: str, *, failed_symbol: str | None = None, unfilled_symbol: str | None = None):
    rows = []
    for symbol in SYMBOLS:
        captured = symbol != failed_symbol
        fillable = captured and symbol != unfilled_symbol
        rows.append({
            "symbol": symbol,
            "quote_captured": captured,
            "l1_captured": captured,
            "depth_captured": captured,
            "depth_fully_fillable": fillable,
            "spread_bps": 4.0 if captured else None,
            "depth_slippage_bps": 8.0 if fillable else None,
        })
    return {
        "schema_version": 1,
        "policy_version": POLICY.policy_version,
        "source_plan_sha256": POLICY.source_plan_sha256,
        "utc_day": day,
        "utc_bucket": bucket,
        "symbols": rows,
    }


def test_policy_is_bounded_and_has_no_order_authority():
    assert POLICY.request_weight_capacity_per_minute == 60
    assert POLICY.depth_notional_usdt == 10_000
    assert len(POLICY.utc_buckets) == 4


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
