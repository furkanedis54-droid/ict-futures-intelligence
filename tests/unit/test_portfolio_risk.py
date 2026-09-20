from datetime import datetime, timezone

from core.domain import (
    HTFShadowTradePlan,
    PortfolioExposure,
    PortfolioRiskReason,
    PortfolioRiskVerdict,
    SignalSide,
)
from risk import PortfolioRiskPolicy


NOW = datetime(2026, 9, 18, 16, tzinfo=timezone.utc)


def policy():
    return PortfolioRiskPolicy(
        symbol_clusters={"BTCUSDT": "CRYPTO_BETA", "ETHUSDT": "CRYPTO_BETA", "BNBUSDT": "CRYPTO_BETA"},
        proposed_risk_r=1.0, max_total_risk_r=3.0,
        max_directional_risk_r=2.0, max_cluster_risk_r=2.0,
        max_symbol_risk_r=1.0, policy_version="test-portfolio-v1",
    )


def plan(symbol="BTCUSDT", side=SignalSide.BUY):
    stop, target = ((90.0, 120.0) if side is SignalSide.BUY else (110.0, 80.0))
    return HTFShadowTradePlan(
        f"trade-{symbol}-{side.value}", "base", "confirmation", symbol, side,
        100.0, stop, target, NOW, 0.0004, "plan-v1",
    )


def exposure(trade_id, symbol, side):
    return PortfolioExposure(trade_id, symbol, side, "CRYPTO_BETA", 1.0)


def test_empty_portfolio_approves_normalized_one_r_thesis() -> None:
    result = policy().evaluate(plan(), (), decision_at=NOW)
    assert result.verdict is PortfolioRiskVerdict.APPROVE
    assert result.reason_code is PortfolioRiskReason.WITHIN_LIMITS


def test_same_symbol_second_thesis_is_vetoed_first() -> None:
    open_items = (exposure("existing", "BTCUSDT", SignalSide.SELL),)
    result = policy().evaluate(plan(), open_items, decision_at=NOW)
    assert result.verdict is PortfolioRiskVerdict.VETO
    assert result.reason_code is PortfolioRiskReason.SYMBOL_RISK_LIMIT


def test_same_direction_inventory_is_capped_at_two_r() -> None:
    open_items = (
        exposure("one", "ETHUSDT", SignalSide.BUY),
        exposure("two", "BNBUSDT", SignalSide.BUY),
    )
    result = policy().evaluate(plan(), open_items, decision_at=NOW)
    assert result.reason_code is PortfolioRiskReason.DIRECTIONAL_RISK_LIMIT


def test_unmapped_symbol_fails_closed() -> None:
    result = policy().evaluate(plan(symbol="XRPUSDT"), (), decision_at=NOW)
    assert result.verdict is PortfolioRiskVerdict.VETO
    assert result.reason_code is PortfolioRiskReason.MISSING_CLUSTER


def test_opposite_direction_still_respects_shared_beta_cluster_cap() -> None:
    open_items = (
        exposure("one", "ETHUSDT", SignalSide.BUY),
        exposure("two", "BNBUSDT", SignalSide.BUY),
    )
    result = policy().evaluate(
        plan(symbol="BTCUSDT", side=SignalSide.SELL), open_items,
        decision_at=NOW,
    )
    assert result.reason_code is PortfolioRiskReason.CLUSTER_RISK_LIMIT
