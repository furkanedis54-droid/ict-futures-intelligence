from datetime import datetime, timezone

import pytest

from adapters import binance_client
from core.domain import DepthExecutionSnapshot, DepthLevel, SignalSide


def snapshot() -> DepthExecutionSnapshot:
    at = datetime(2026, 9, 18, 15, 0, tzinfo=timezone.utc)
    return DepthExecutionSnapshot(
        symbol="BTCUSDT", venue="BINANCE_USDM", captured_at=at,
        event_at=at, transaction_at=at, last_update_id=42,
        bids=(DepthLevel(99.9, 1.0), DepthLevel(99.8, 2.0)),
        asks=(DepthLevel(100.1, 1.0), DepthLevel(100.2, 2.0)),
        requested_limit=5,
    )


def test_book_walk_uses_correct_side_and_reports_partial_visible_fill() -> None:
    item = snapshot()
    buy = item.estimate(SignalSide.BUY, 200.2)
    partial = item.estimate(SignalSide.BUY, 1000.0)

    assert buy.consumed_levels == 2
    assert buy.average_price > buy.top_price
    assert buy.slippage_bps > 0
    assert partial.fill_fraction < 1
    assert partial.visible_quote_notional == pytest.approx(300.5)


def test_sell_book_walk_slippage_is_non_negative() -> None:
    result = snapshot().estimate(SignalSide.SELL, 200.0)
    assert result.average_price < result.top_price
    assert result.slippage_bps > 0


def test_depth_snapshot_rejects_unsorted_levels() -> None:
    item = snapshot()
    with pytest.raises(ValueError, match="asks must be strictly ascending"):
        DepthExecutionSnapshot(
            symbol=item.symbol, venue=item.venue, captured_at=item.captured_at,
            event_at=item.event_at, transaction_at=item.transaction_at,
            last_update_id=1, bids=item.bids,
            asks=(DepthLevel(100.2, 1), DepthLevel(100.1, 1)),
            requested_limit=5,
        )


def test_binance_depth_adapter_preserves_update_and_exchange_times(monkeypatch) -> None:
    payload = {
        "lastUpdateId": 123, "E": 1_789_742_400_000,
        "T": 1_789_742_399_999,
        "bids": [["100", "2"], ["99.9", "3"]],
        "asks": [["100.1", "4"], ["100.2", "5"]],
    }
    monkeypatch.setattr(binance_client, "_read_json", lambda *_a, **_k: payload)

    item = binance_client.fetch_depth_execution_snapshot("btcusdt", limit=5)

    assert item.last_update_id == 123
    assert item.bids[0].quantity == 2.0
    assert item.event_at.timestamp() == 1_789_742_400
