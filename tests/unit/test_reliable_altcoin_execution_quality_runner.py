from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import pytest

from core.domain import DepthExecutionSnapshot, DepthLevel
from scripts.run_reliable_altcoin_execution_quality import (
    _h1_counts,
    bucket_path,
    collect_rows,
    rotated_symbols,
    scheduled_bucket,
)
from data.reliable_altcoin_execution_quality import load_execution_quality_policy
from pathlib import Path
import sqlite3


ROOT = Path(__file__).resolve().parents[2]
POLICY = load_execution_quality_policy(ROOT / "configs/operations/reliable_altcoin_execution_quality_v1.json")


def test_bucket_selection_is_utc_and_lateness_bounded():
    assert scheduled_bucket(datetime(2026, 9, 29, 6, 40, tzinfo=timezone.utc), POLICY) == (
        "2026-09-29", "06:30", 600.0
    )
    assert scheduled_bucket(datetime(2026, 9, 29, 6, 45, tzinfo=timezone.utc), POLICY) is None
    assert scheduled_bucket(datetime(2026, 9, 29, 6, 46, tzinfo=timezone.utc), POLICY) is None


def test_rotation_is_deterministic_and_preserves_membership():
    symbols = ("A", "B", "C", "D")
    first = rotated_symbols(symbols, utc_day="2026-09-29", utc_bucket="06:30")
    assert first == rotated_symbols(symbols, utc_day="2026-09-29", utc_bucket="06:30")
    assert set(first) == set(symbols)


def test_frozen_56_bucket_rotation_exposes_every_symbol_to_all_position_thirds():
    frozen = json.loads(
        (ROOT / POLICY.plan_lock_path).read_text(encoding="utf-8")
    )
    symbols = tuple(
        symbol
        for shard in frozen["plan"]["shards"]
        for symbol in shard["symbols"]
    )
    exposures = {symbol: set() for symbol in symbols}
    keys = []
    day = POLICY.collection_epoch_at.date()
    target = POLICY.required_window_days * len(POLICY.utc_buckets)
    while len(keys) < target:
        for bucket in POLICY.utc_buckets:
            start = datetime.fromisoformat(f"{day.isoformat()}T{bucket}:00+00:00")
            if start >= POLICY.collection_epoch_at and len(keys) < target:
                keys.append((day.isoformat(), bucket))
        day += timedelta(days=1)

    labels = ("EARLY", "MIDDLE", "LATE")
    for utc_day, utc_bucket in keys:
        for index, symbol in enumerate(
            rotated_symbols(symbols, utc_day=utc_day, utc_bucket=utc_bucket)
        ):
            exposures[symbol].add(labels[min(2, index * 3 // len(symbols))])

    assert len(keys) == 56
    assert all(positions == set(labels) for positions in exposures.values())


def test_bucket_path_is_immutable_and_bucket_specific(tmp_path):
    path = bucket_path(tmp_path, POLICY, "2026-09-29", "12:30")
    assert path == tmp_path / POLICY.raw_directory / "2026-09-29" / "1230.json"
    path.parent.mkdir(parents=True)
    path.write_text("evidence", encoding="utf-8")
    assert path.exists()


def test_collection_separates_depth_receipt_from_full_fillability():
    now = datetime(2026, 9, 29, tzinfo=timezone.utc)
    l1 = SimpleNamespace(bid_price=99.0, ask_price=101.0)
    depth = DepthExecutionSnapshot(
        symbol="ALTUSDT", venue="BINANCE_USDM", captured_at=now,
        event_at=now, transaction_at=now, last_update_id=1,
        bids=(DepthLevel(99.0, 1.0),), asks=(DepthLevel(101.0, 1.0),),
        requested_limit=20,
    )
    clock_values = iter((now, now.replace(second=1)))
    rows = collect_rows(
        ["ALTUSDT"], depth_notional=10_000, depth_limit=20,
        quote_fetcher=lambda _symbol: 100.0,
        l1_fetcher=lambda _symbol: l1,
        depth_fetcher=lambda _symbol, limit: depth,
        utc_clock=lambda: next(clock_values),
    )
    assert rows[0]["quote_captured"] is True
    assert rows[0]["depth_captured"] is True
    assert rows[0]["depth_fully_fillable"] is False
    assert rows[0]["depth_slippage_bps"] is None
    assert rows[0]["reason_codes"] == ["DEPTH_NOT_FULLY_FILLABLE"]
    assert rows[0]["collection_index"] == 0
    assert rows[0]["capture_started_at"] == "2026-09-29T00:00:00+00:00"
    assert rows[0]["capture_completed_at"] == "2026-09-29T00:00:01+00:00"


def test_collection_deadline_fails_before_starting_another_symbol():
    calls = []
    with pytest.raises(TimeoutError, match="COLLECTION_DEADLINE_EXCEEDED"):
        collect_rows(
            ["ALTUSDT"],
            depth_notional=10_000,
            depth_limit=20,
            quote_fetcher=lambda symbol: calls.append(symbol),
            deadline_monotonic=10.0,
            monotonic_clock=lambda: 10.0,
        )
    assert calls == []


def test_h1_completeness_uses_exact_epoch_interval(tmp_path):
    database = tmp_path / "h1.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE closed_h1 (symbol TEXT, close_time_ms INTEGER)")
        connection.executemany(
            "INSERT INTO closed_h1 VALUES (?, ?)",
            [
                ("ALTUSDT", int(datetime(2026, 9, 29, 12, 59, 59, 999000, tzinfo=timezone.utc).timestamp() * 1000)),
                ("ALTUSDT", int(datetime(2026, 9, 29, 13, 59, 59, 999000, tzinfo=timezone.utc).timestamp() * 1000)),
                ("ALTUSDT", int(datetime(2026, 9, 29, 11, 59, 59, 999000, tzinfo=timezone.utc).timestamp() * 1000)),
            ],
        )
    counts = _h1_counts(
        database,
        ["ALTUSDT"],
        start_at=datetime(2026, 9, 29, 12, 30, tzinfo=timezone.utc),
        end_at=datetime(2026, 9, 29, 14, 43, tzinfo=timezone.utc),
    )
    assert counts == {"ALTUSDT": (2, 2)}
