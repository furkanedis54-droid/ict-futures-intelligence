import asyncio
from datetime import datetime, timedelta, timezone

from adapters.database import SQLiteTradeJournal
from cli.live_runner import LiveRunner
from core.domain import (
    Candlestick,
    DepthExecutionSnapshot,
    DepthLevel,
    EntryPolicy,
    L1ExecutionSnapshot,
    MarketDeliveryReason,
    OpportunityStage,
    SignalSide,
    TradeSignal,
)
from engine.strategy import MarketConfirmationDeliveryPolicy


START = datetime(2026, 9, 18, 10, 0, tzinfo=timezone.utc)


def signal(*, entry=100.0, created_at=START):
    trigger = Candlestick(
        "BTCUSDT", "1h", created_at - timedelta(hours=1), created_at,
        99.0, 105.0, 98.0, entry, 1.0,
    )
    return TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY,
        entry, 90.0, 130.0, (130.0 - entry) / (entry - 90.0),
        trigger, created_at,
        entry_policy=EntryPolicy.MARKET_CONFIRMATION,
    )


def policy():
    return MarketConfirmationDeliveryPolicy(
        max_adverse_entry_drift_r=0.1,
        max_confirmation_age=timedelta(seconds=60),
        min_live_rr=1.5,
        policy_version="test-market-delivery-v1",
    )


def test_fresh_quote_at_drift_boundary_is_actionable() -> None:
    result = policy().assess(
        base_signal_id="base",
        signal=signal(),
        current_price=101.0,
        evaluated_at=START + timedelta(seconds=1),
        quote_latency_ms=20.0,
    )

    assert result.stage is OpportunityStage.ACTIONABLE
    assert result.reason_code is MarketDeliveryReason.MARKET_ENTRY_ACTIONABLE
    assert result.adverse_entry_drift_r == 0.1


def test_adverse_drift_is_missed_when_live_rr_remains_valid() -> None:
    result = policy().assess(
        base_signal_id="base",
        signal=signal(),
        current_price=102.0,
        evaluated_at=START + timedelta(seconds=1),
        quote_latency_ms=20.0,
    )

    assert result.stage is OpportunityStage.MISSED
    assert result.reason_code is MarketDeliveryReason.ADVERSE_ENTRY_DRIFT_EXCEEDED
    assert result.live_rr > 1.5


def test_live_rr_failure_has_priority_over_drift() -> None:
    result = policy().assess(
        base_signal_id="base",
        signal=signal(),
        current_price=108.0,
        evaluated_at=START + timedelta(seconds=1),
        quote_latency_ms=20.0,
    )

    assert result.stage is OpportunityStage.MISSED
    assert result.reason_code is MarketDeliveryReason.LIVE_RR_BELOW_MINIMUM


def test_live_runner_persists_fresh_htf_quote_without_notification() -> None:
    class Notifier:
        calls = 0

        def send_signal(self, _signal):
            self.calls += 1
            return True

    now = datetime.now(timezone.utc)
    confirmed = signal(created_at=now)
    base_trigger = Candlestick(
        "BTCUSDT", "1h", now - timedelta(hours=2), now - timedelta(hours=1),
        105.0, 108.0, 102.0, 106.0, 1.0,
    )
    base = TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY,
        98.0, 90.0, 130.0, 4.0,
        base_trigger, base_trigger.available_at,
    )
    journal = SQLiteTradeJournal(":memory:")
    notifier = Notifier()
    runner = LiveRunner(
        streamer=type("Streamer", (), {"symbols": ["BTCUSDT"]})(),
        notifier=notifier,
        journal=journal,
        quote_fetcher=lambda _symbol: 100.5,
        l1_snapshot_fetcher=lambda _symbol: L1ExecutionSnapshot(
            symbol="BTCUSDT", venue="BINANCE_USDM", captured_at=now,
            book_event_at=now, mark_event_at=now,
            bid_price=100.4, bid_quantity=2.0,
            ask_price=100.6, ask_quantity=3.0,
            mark_price=100.5, index_price=100.45,
            funding_rate=0.0001, next_funding_at=now + timedelta(hours=1),
        ),
        depth_snapshot_fetcher=lambda _symbol: DepthExecutionSnapshot(
            symbol="BTCUSDT", venue="BINANCE_USDM",
            captured_at=now + timedelta(seconds=5),
            event_at=now + timedelta(seconds=5),
            transaction_at=now + timedelta(seconds=5), last_update_id=42,
            bids=(DepthLevel(100.4, 20), DepthLevel(100.3, 30)),
            asks=(DepthLevel(100.6, 20), DepthLevel(100.7, 30)),
            requested_limit=5,
        ),
        depth_reference_notionals=(100.0, 1000.0, 10000.0),
        htf_shadow_only=True,
    )

    asyncio.run(runner._capture_htf_confirmation_quote(base, confirmed))

    rows = journal.all_htf_shadow_quote_assessments()
    assert len(rows) == 1
    assert rows[0]["stage"] == "ACTIONABLE"
    assert rows[0]["current_price"] == 100.5
    assert rows[0]["live_rr"] > 1.5
    open_trades = journal.open_htf_shadow_trade_states()
    assert len(open_trades) == 1
    assert open_trades[0]["entry_price"] == 100.5
    l1_rows = journal.all_htf_l1_execution_snapshots()
    assert len(l1_rows) == 1
    assert l1_rows[0]["spread_bps"] > 0
    assert l1_rows[0]["funding_rate"] == 0.0001
    depth_rows = journal.all_htf_depth_execution_snapshots()
    estimates = journal.all_htf_depth_book_walk_estimates()
    assert len(depth_rows) == 1
    assert len(estimates) == 6
    assert {row["side"] for row in estimates} == {"BUY", "SELL"}
    assert any(row["fill_fraction"] < 1 for row in estimates)
    paper_events = journal.all_paper_order_events()
    assert len(paper_events) == 7
    terminal_statuses = {
        row["requested_quote_notional"]: row["status"]
        for row in paper_events if row["status"] in {"FILLED", "CANCELED", "REJECTED"}
    }
    assert terminal_statuses == {100.0: "FILLED", 1000.0: "FILLED", 10000.0: "CANCELED"}
    portfolio_rows = journal.all_portfolio_risk_decisions()
    assert len(portfolio_rows) == 1
    assert portfolio_rows[0]["verdict"] == "APPROVE"
    assert portfolio_rows[0]["reason_code"] == "WITHIN_LIMITS"
    assert len(journal.open_portfolio_exposures()) == 1
    scheduling = journal.all_execution_scheduling_decisions()
    assert len(scheduling) == 3
    assert {row["verdict"] for row in scheduling} == {
        "DIRECT_MARKET", "TWAP_CANDIDATE", "VETO_INSUFFICIENT_DEPTH"
    }
    assert notifier.calls == 0

    closing = Candlestick(
        "BTCUSDT", "1h", now + timedelta(hours=1),
        now + timedelta(hours=2), 120.0, 131.0, 100.0, 130.0, 1.0,
    )
    runner._advance_htf_shadow_positions(closing)
    stress = journal.all_htf_cost_stress_results()
    assert len(stress) == 9
    assert {row["multiplier"] for row in stress} == {1, 2, 3}
    assert sum(row["status"] == "PARTIAL_VISIBLE_FILL" for row in stress) == 3
    runner._reconcile_htf_cost_stress()
    assert len(journal.all_htf_cost_stress_results()) == 9


def test_actionable_quote_and_plan_rollback_together_on_plan_failure() -> None:
    now = datetime.now(timezone.utc)
    confirmed = signal(created_at=now)
    assessment = policy().assess(
        base_signal_id="base", signal=confirmed, current_price=100.5,
        evaluated_at=now + timedelta(seconds=1), quote_latency_ms=5.0,
    )
    from core.domain import HTFShadowTradePlan

    plan = HTFShadowTradePlan(
        trade_id=f"{assessment.confirmation_signal_id}:{assessment.policy_version}",
        base_signal_id="base",
        confirmation_signal_id=assessment.confirmation_signal_id,
        symbol="BTCUSDT",
        side=SignalSide.BUY,
        entry_price=100.5,
        stop_loss=90.0,
        take_profit=130.0,
        opened_at=assessment.evaluated_at,
        commission_rate=0.0004,
        policy_version="test-outcome-v1",
    )
    journal = SQLiteTradeJournal(":memory:")
    journal.connection.execute(
        """CREATE TRIGGER fail_plan BEFORE INSERT ON htf_shadow_trade_plans
           BEGIN SELECT RAISE(ABORT, 'simulated crash'); END"""
    )
    journal.connection.commit()

    import pytest
    with pytest.raises(Exception, match="simulated crash"):
        journal.save_htf_shadow_delivery_bundle(
            "BTCUSDT", assessment, plan,
            L1ExecutionSnapshot(
                symbol="BTCUSDT", venue="BINANCE_USDM", captured_at=now,
                book_event_at=now, mark_event_at=now,
                bid_price=100.4, bid_quantity=2.0,
                ask_price=100.6, ask_quantity=3.0,
                mark_price=100.5, index_price=100.45,
                funding_rate=0.0001,
                next_funding_at=now + timedelta(hours=1),
            ),
        )

    assert journal.all_htf_shadow_quote_assessments() == []
    assert journal.open_htf_shadow_trade_states() == []
    assert journal.all_htf_l1_execution_snapshots() == []


def test_concurrent_confirmations_cannot_bypass_portfolio_risk_budget() -> None:
    now = datetime.now(timezone.utc)

    def make_signal(symbol):
        trigger = Candlestick(
            symbol, "1h", now - timedelta(hours=1), now,
            99.0, 105.0, 98.0, 100.0, 1.0,
        )
        return TradeSignal(
            symbol, "1h", SignalSide.BUY, 100.0, 90.0, 130.0, 3.0,
            trigger, now, entry_policy=EntryPolicy.MARKET_CONFIRMATION,
        )

    def make_base(symbol):
        trigger = Candlestick(
            symbol, "1h", now - timedelta(hours=2), now - timedelta(hours=1),
            100.0, 105.0, 95.0, 101.0, 1.0,
        )
        return TradeSignal(
            symbol, "1h", SignalSide.BUY, 98.0, 90.0, 130.0, 4.0,
            trigger, trigger.available_at,
        )

    def depth_for(symbol):
        at = now + timedelta(seconds=5)
        return DepthExecutionSnapshot(
            symbol, "BINANCE_USDM", at, at, at, 42,
            (DepthLevel(100.4, 20),), (DepthLevel(100.6, 20),), 5,
        )

    journal = SQLiteTradeJournal(":memory:")
    runner = LiveRunner(
        streamer=type("Streamer", (), {"symbols": ["BTCUSDT", "ETHUSDT"]})(),
        notifier=type("Notifier", (), {})(), journal=journal,
        quote_fetcher=lambda _symbol: 100.5,
        depth_snapshot_fetcher=depth_for,
        depth_reference_notionals=(100.0,),
        portfolio_risk_config={
            "policy_version": "test-concurrent-portfolio-v1",
            "proposed_risk_r": 1.0,
            "max_total_open_risk_r": 1.0,
            "max_same_direction_open_risk_r": 1.0,
            "max_cluster_open_risk_r": 1.0,
            "max_symbol_open_risk_r": 1.0,
            "symbol_clusters": {
                "BTCUSDT": "CRYPTO_BETA", "ETHUSDT": "CRYPTO_BETA"
            },
        },
        htf_shadow_only=True,
    )

    async def capture_both():
        await asyncio.gather(
            runner._capture_htf_confirmation_quote(
                make_base("BTCUSDT"), make_signal("BTCUSDT")
            ),
            runner._capture_htf_confirmation_quote(
                make_base("ETHUSDT"), make_signal("ETHUSDT")
            ),
        )

    asyncio.run(capture_both())

    decisions = journal.all_portfolio_risk_decisions()
    assert sorted(row["verdict"] for row in decisions) == ["APPROVE", "VETO"]
    assert len(journal.open_portfolio_exposures()) == 1
    assert len(journal.all_paper_order_events()) == 2
    assert len(journal.open_htf_shadow_trade_states()) == 2
