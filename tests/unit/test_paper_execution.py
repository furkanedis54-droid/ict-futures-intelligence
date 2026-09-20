from datetime import datetime, timedelta, timezone

from core.domain import (
    DepthExecutionSnapshot,
    DepthLevel,
    HTFShadowTradePlan,
    PaperOrderStatus,
    SignalSide,
)
from execution import PaperMarketOrderSimulator


START = datetime(2026, 9, 18, 10, tzinfo=timezone.utc)


def plan():
    return HTFShadowTradePlan(
        "trade", "base", "confirmation", "BTCUSDT", SignalSide.BUY,
        100.0, 90.0, 120.0, START, 0.0004, "plan-v1",
    )


def depth():
    at = START + timedelta(seconds=1)
    return DepthExecutionSnapshot(
        "BTCUSDT", "BINANCE_USDM", at, at, at, 42,
        (DepthLevel(99.9, 2), DepthLevel(99.8, 3)),
        (DepthLevel(100.1, 2), DepthLevel(100.2, 3)), 5,
    )


def test_full_visible_market_order_transitions_new_to_filled() -> None:
    events = PaperMarketOrderSimulator().simulate(
        plan(), 100.0, created_at=START, terminal_at=depth().captured_at,
        depth=depth(),
    )

    assert [event.status for event in events] == [
        PaperOrderStatus.NEW, PaperOrderStatus.FILLED
    ]
    assert events[-1].cumulative_filled_base_quantity == events[-1].requested_base_quantity
    assert events[-1].depth_update_id == 42


def test_insufficient_visible_depth_partially_fills_then_cancels_remainder() -> None:
    events = PaperMarketOrderSimulator().simulate(
        plan(), 1000.0, created_at=START, terminal_at=depth().captured_at,
        depth=depth(),
    )

    assert [event.status for event in events] == [
        PaperOrderStatus.NEW,
        PaperOrderStatus.PARTIALLY_FILLED,
        PaperOrderStatus.CANCELED,
    ]
    assert events[-1].cumulative_filled_base_quantity < events[-1].requested_base_quantity


def test_missing_depth_rejects_without_inventing_a_fill() -> None:
    events = PaperMarketOrderSimulator().simulate(
        plan(), 1000.0, created_at=START,
        terminal_at=START + timedelta(seconds=1), depth=None,
    )

    assert [event.status for event in events] == [
        PaperOrderStatus.NEW, PaperOrderStatus.REJECTED
    ]
    assert events[-1].cumulative_filled_base_quantity == 0


def test_pre_order_depth_cannot_fill_paper_order() -> None:
    old = depth()
    from dataclasses import replace
    old = replace(old, captured_at=START - timedelta(seconds=1))
    import pytest
    with pytest.raises(ValueError, match="cannot predate"):
        PaperMarketOrderSimulator().simulate(
            plan(), 100.0, created_at=START,
            terminal_at=START + timedelta(seconds=1), depth=old,
        )


def test_state_machine_rejects_transition_after_terminal_fill() -> None:
    simulator = PaperMarketOrderSimulator()
    events = simulator.simulate(
        plan(), 100.0, created_at=START,
        terminal_at=depth().captured_at, depth=depth(),
    )
    from dataclasses import replace
    invalid = events + (replace(events[-1], sequence=2, status=PaperOrderStatus.CANCELED),)

    import pytest
    with pytest.raises(ValueError, match="invalid paper order status transition"):
        simulator.validate_history(invalid)
