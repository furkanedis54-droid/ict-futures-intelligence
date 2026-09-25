from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json

from core.domain import (
    Candlestick,
    FVGType,
    FairValueGap,
    MarketTrend,
    StructureBreak,
    StructureBreakType,
    SwingPoint,
    SwingType,
)
from scripts.exp0042_causal_semantics import (
    daily_thesis_invalidated,
    first_touch,
    next_h1_entry,
    owning_daily_break,
    redisplacement_confirmation,
    structural_invalidation,
)
from scripts.validate_exp0042_causal_semantics import SEMANTICS_PATH, validate


UTC = timezone.utc
T0 = datetime(2025, 1, 1, tzinfo=UTC)


def candle(tf: str, event_hours: int, o: float, h: float, l: float, c: float) -> Candlestick:
    duration = {"1h": 1, "4h": 4, "1d": 24}[tf]
    event = T0 + timedelta(hours=event_hours)
    return Candlestick("BTCUSDT", tf, event, event + timedelta(hours=duration), o, h, l, c, 1.0)


def swing(tf: str, kind: SwingType, price: float, event_hours: int, confirmed_hours: int, index: int = 1) -> SwingPoint:
    return SwingPoint("BTCUSDT", tf, kind, price, T0 + timedelta(hours=event_hours), T0 + timedelta(hours=confirmed_hours), index)


def daily_break(direction: MarketTrend, confirmed_hours: int) -> StructureBreak:
    breaking = candle("1d", confirmed_hours - 24, 100, 116, 90, 115 if direction is MarketTrend.BULLISH else 85)
    broken = swing(
        "1d",
        SwingType.SWING_HIGH if direction is MarketTrend.BULLISH else SwingType.SWING_LOW,
        110 if direction is MarketTrend.BULLISH else 90,
        confirmed_hours - 96,
        confirmed_hours - 48,
    )
    return StructureBreak("BTCUSDT", "1d", StructureBreakType.BOS, direction, broken, breaking, breaking.event_time, breaking.available_at)


def bullish_gap(created_hours: int = 96) -> FairValueGap:
    return FairValueGap("BTCUSDT", "1d", FVGType.BULLISH, 105, 100, T0 + timedelta(hours=created_hours))


def test_frozen_semantics_contract_is_hash_pinned_and_closed() -> None:
    contract = json.loads(SEMANTICS_PATH.read_text(encoding="utf-8"))
    assert all(validate(contract).values())
    assert contract["claim_boundaries"]["live_order_authorized"] is False


def test_validator_rejects_outcome_or_runtime_authority() -> None:
    contract = json.loads(SEMANTICS_PATH.read_text(encoding="utf-8"))
    changed = deepcopy(contract)
    changed["causality_assurance"]["outcomes_permitted"] = True
    changed["claim_boundaries"]["forward_shadow_change_authorized"] = True
    checks = validate(changed)
    assert checks["no_outcomes"] is False
    assert checks["all_authority_closed"] is False


def test_owner_is_latest_unique_precreation_break_in_same_direction() -> None:
    gap = bullish_gap()
    owner = daily_break(MarketTrend.BULLISH, 72)
    later_future = daily_break(MarketTrend.BEARISH, 120)
    assert owning_daily_break(gap, [owner, later_future]) == owner
    assert owning_daily_break(gap, [daily_break(MarketTrend.BEARISH, 72)]) is None


def test_touch_requires_a_wholly_post_creation_bar_and_preserves_first_partial() -> None:
    gap = bullish_gap()
    straddling = candle("4h", 92, 108, 109, 101, 104)  # closes at creation
    partial = candle("4h", 96, 107, 108, 103, 106)
    later_full = candle("4h", 100, 106, 107, 99, 101)
    fact = first_touch(gap, [straddling, partial, later_full], as_of=later_full.available_at)
    assert fact is not None
    assert fact.candle == partial
    assert fact.depth == "PARTIAL"


def test_full_first_touch_is_classified_and_cannot_confirm() -> None:
    gap = bullish_gap()
    full = candle("4h", 96, 107, 108, 99, 104)
    fact = first_touch(gap, [full], as_of=full.available_at)
    assert fact is not None and fact.depth == "FULL"
    assert redisplacement_confirmation(gap, fact, [full], [], as_of=full.available_at) is None


def test_redisplacement_uses_only_a_swing_known_at_confirmation_bar_open() -> None:
    gap = bullish_gap()
    touch_bar = candle("4h", 108, 106, 107, 103, 104)
    confirmation = candle("4h", 112, 104, 111, 102, 110)
    touch = first_touch(gap, [touch_bar], as_of=touch_bar.available_at)
    assert touch is not None
    known = swing("4h", SwingType.SWING_HIGH, 108, 100, 112, 2)
    late = swing("4h", SwingType.SWING_HIGH, 109, 104, 116, 3)
    assert redisplacement_confirmation(gap, touch, [touch_bar, confirmation], [known], as_of=confirmation.available_at) == confirmation
    assert redisplacement_confirmation(gap, touch, [touch_bar, confirmation], [late], as_of=confirmation.available_at) is None


def test_redisplacement_accepts_exact_24_hour_boundary_but_not_later() -> None:
    gap = bullish_gap()
    touch_bar = candle("4h", 96, 106, 107, 103, 104)
    exact = candle("4h", 120, 104, 111, 102, 110)  # available 24h after touch close
    late = candle("4h", 124, 104, 112, 102, 111)
    known = swing("4h", SwingType.SWING_HIGH, 108, 96, 104, 2)
    touch = first_touch(gap, [touch_bar], as_of=touch_bar.available_at)
    assert touch is not None
    assert redisplacement_confirmation(gap, touch, [touch_bar, exact], [known], as_of=exact.available_at) == exact
    assert redisplacement_confirmation(gap, touch, [touch_bar, late], [known], as_of=late.available_at) is None


def test_daily_invalidation_and_next_contiguous_h1_entry_are_timestamp_bounded() -> None:
    gap = bullish_gap()
    owner = daily_break(MarketTrend.BULLISH, 72)
    touch_bar = candle("4h", 108, 106, 107, 103, 104)
    confirmation = candle("4h", 112, 104, 111, 102, 110)
    touch = first_touch(gap, [touch_bar], as_of=touch_bar.available_at)
    assert touch is not None
    invalidation = structural_invalidation(gap, touch, confirmation, [touch_bar, confirmation])
    assert invalidation == 100
    invalidating_daily = candle("1d", 120, 103, 105, 98, 99)
    assert daily_thesis_invalidated(gap, owner, [invalidating_daily], [], as_of=T0 + timedelta(hours=120)) is False
    assert daily_thesis_invalidated(gap, owner, [invalidating_daily], [], as_of=invalidating_daily.available_at) is True
    destination = swing("1d", SwingType.SWING_HIGH, 125, 24, 72, 4)
    contiguous = candle("1h", 116, 110, 112, 109, 111)
    entry = next_h1_entry(gap, confirmation, invalidation, [destination], [contiguous], as_of=contiguous.available_at)
    assert entry is not None
    assert entry.lifecycle == "EXECUTABLE_REFERENCE"
    assert entry.gross_rr == 1.5
    missing = candle("1h", 117, 110, 112, 109, 111)
    assert next_h1_entry(gap, confirmation, invalidation, [destination], [missing], as_of=missing.available_at) is None


def test_future_suffix_cannot_rewrite_terminal_touch_or_confirmation() -> None:
    gap = bullish_gap()
    touch_bar = candle("4h", 108, 106, 107, 103, 104)
    confirmation = candle("4h", 112, 104, 111, 102, 110)
    future_full = candle("4h", 116, 110, 112, 98, 99)
    known = swing("4h", SwingType.SWING_HIGH, 108, 100, 112, 2)
    cutoff = confirmation.available_at
    prefix_touch = first_touch(gap, [touch_bar, confirmation], as_of=cutoff)
    full_touch = first_touch(gap, [touch_bar, confirmation, future_full], as_of=cutoff)
    assert prefix_touch == full_touch
    assert prefix_touch is not None
    prefix_confirmation = redisplacement_confirmation(gap, prefix_touch, [touch_bar, confirmation], [known], as_of=cutoff)
    full_confirmation = redisplacement_confirmation(gap, full_touch, [touch_bar, confirmation, future_full], [known], as_of=cutoff)
    assert prefix_confirmation == full_confirmation == confirmation
