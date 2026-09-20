from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from adapters.database import SQLiteTradeJournal
from cli.live_runner import LiveRunner
from core.domain import (
    Candlestick,
    PortfolioReturnObservation,
    PortfolioReturnQuality,
)


START = datetime(2026, 9, 20, tzinfo=timezone.utc)


def observation(quality=PortfolioReturnQuality.LIVE):
    return PortfolioReturnObservation(
        cohort_id="FORWARD-60", venue="BINANCE_USDM", symbol="BTCUSDT",
        timeframe="1h", event_time=START,
        available_at=START + timedelta(hours=1),
        observed_at=START + timedelta(hours=1, seconds=2),
        previous_close=100.0, close=101.0, return_fraction=0.01,
        quality=quality, policy_version="portfolio-dependence-observation-v1",
    )


def candle(index, close):
    event = START + timedelta(hours=index)
    return Candlestick(
        "BTCUSDT", "1h", event, event + timedelta(hours=1),
        close, close + 1.0, close - 1.0, close, 10.0,
    )


def test_return_contract_rejects_inconsistent_return() -> None:
    with pytest.raises(ValueError, match="must match"):
        replace(observation(), return_fraction=0.02)


def test_journal_is_idempotent_and_preserves_quality() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        first_id, first_inserted = journal.save_portfolio_return_observation(
            observation(PortfolioReturnQuality.RECOVERED)
        )
        second_id, second_inserted = journal.save_portfolio_return_observation(
            replace(
                observation(PortfolioReturnQuality.RECOVERED),
                observed_at=START + timedelta(hours=1, seconds=5),
            )
        )
        rows = journal.all_portfolio_return_observations()
        assert first_id == second_id
        assert first_inserted is True
        assert second_inserted is False
        assert len(rows) == 1
        assert rows[0]["quality"] == "RECOVERED"
        assert rows[0]["shadow"] == 1
    finally:
        journal.close()


def test_runner_records_metadata_without_portfolio_decision() -> None:
    journal = SQLiteTradeJournal(":memory:")
    runner = LiveRunner(
        streamer=type("Streamer", (), {"symbols": ["BTCUSDT"]})(),
        notifier=object(), journal=journal, htf_shadow_only=True,
        portfolio_dependence_config={
            "enabled": True, "cohort_id": "FORWARD-60",
            "venue": "BINANCE_USDM", "timeframe": "1h",
            "policy_version": "portfolio-dependence-observation-v1",
        },
    )
    try:
        runner._record_portfolio_return_observation(
            candle(1, 101.0), candle(0, 100.0), recovery_mode=False
        )
        rows = journal.all_portfolio_return_observations()
        assert len(rows) == 1
        assert rows[0]["quality"] == "LIVE"
        assert journal.all_portfolio_risk_decisions() == []
        assert runner.diagnostics["portfolio_return_observations"] == 1
    finally:
        journal.close()


def test_runner_mirrors_nested_core_return_without_relabeling_cohorts() -> None:
    journal = SQLiteTradeJournal(":memory:")
    runner = LiveRunner(
        streamer=type("Streamer", (), {"symbols": ["BTCUSDT", "ALTUSDT"]})(),
        notifier=object(), journal=journal, htf_shadow_only=True,
        portfolio_dependence_config={
            "enabled": True, "cohort_id": "FORWARD-100",
            "venue": "BINANCE_USDM", "timeframe": "1h",
            "policy_version": "portfolio-dependence-observation-v1",
            "cohort_memberships": [
                {"cohort_id": "FORWARD-60", "symbols": ["BTCUSDT"]},
                {
                    "cohort_id": "FORWARD-100",
                    "symbols": ["BTCUSDT", "ALTUSDT"],
                },
            ],
        },
    )
    try:
        runner._record_portfolio_return_observation(
            candle(1, 101.0), candle(0, 100.0), recovery_mode=False
        )
        rows = journal.all_portfolio_return_observations()
        assert {row["cohort_id"] for row in rows} == {
            "FORWARD-60", "FORWARD-100"
        }
        assert len({row["id"] for row in rows}) == 2
        assert runner.diagnostics["portfolio_return_observations"] == 2
    finally:
        journal.close()
