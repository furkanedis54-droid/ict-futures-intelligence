from datetime import datetime, timezone

import pytest

from adapters import binance_client
from adapters.database import SQLiteTradeJournal
from core.domain import L1ExecutionSnapshot


def snapshot() -> L1ExecutionSnapshot:
    at = datetime(2026, 9, 18, 15, 0, tzinfo=timezone.utc)
    return L1ExecutionSnapshot(
        symbol="BTCUSDT", venue="BINANCE_USDM", captured_at=at,
        book_event_at=at, mark_event_at=at,
        bid_price=100.0, bid_quantity=2.5,
        ask_price=100.1, ask_quantity=3.0,
        mark_price=100.05, index_price=100.02,
        funding_rate=0.0001, next_funding_at=at,
    )


def test_l1_snapshot_derives_spread_without_rounding_source_facts() -> None:
    item = snapshot()

    assert item.mid_price == pytest.approx(100.05)
    assert item.spread == pytest.approx(0.1)
    assert item.spread_bps == pytest.approx(9.99500249875)


def test_l1_snapshot_rejects_crossed_book() -> None:
    item = snapshot()
    with pytest.raises(ValueError, match="ask cannot be below bid"):
        L1ExecutionSnapshot(
            symbol=item.symbol, venue=item.venue, captured_at=item.captured_at,
            book_event_at=item.book_event_at, mark_event_at=item.mark_event_at,
            bid_price=101.0, bid_quantity=1.0,
            ask_price=100.0, ask_quantity=1.0,
            mark_price=item.mark_price, index_price=item.index_price,
            funding_rate=item.funding_rate, next_funding_at=item.next_funding_at,
        )


def test_binance_l1_adapter_preserves_exchange_timestamps(monkeypatch) -> None:
    responses = [
        {"symbol": "BTCUSDT", "bidPrice": "100", "bidQty": "2.5",
         "askPrice": "100.1", "askQty": "3", "time": 1_789_742_400_000},
        {"symbol": "BTCUSDT", "markPrice": "100.05", "indexPrice": "100.02",
         "lastFundingRate": "0.0001", "nextFundingTime": 1_789_771_200_000,
         "time": 1_789_742_400_010},
    ]
    monkeypatch.setattr(binance_client, "_read_json", lambda *_a, **_k: responses.pop(0))

    item = binance_client.fetch_l1_execution_snapshot("btcusdt")

    assert item.symbol == "BTCUSDT"
    assert item.book_event_at.timestamp() == 1_789_742_400
    assert item.mark_event_at.timestamp() == pytest.approx(1_789_742_400.01)
    assert item.ask_quantity == 3.0


def test_l1_table_is_created_for_existing_journal_schema() -> None:
    journal = SQLiteTradeJournal(":memory:")
    assert journal.all_htf_l1_execution_snapshots() == []
