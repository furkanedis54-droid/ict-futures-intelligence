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
from scripts.exp0044_causal_semantics import (
    assess_h1_entry,
    first_daily_level_raid,
    latest_daily_direction,
    owned_h1_fvg,
    reversal_confirmation,
)
from scripts.validate_exp0044_causal_semantics import SEMANTICS_PATH, validate


UTC = timezone.utc
T0 = datetime(2025, 1, 1, tzinfo=UTC)


def candle(tf, hour, o, h, l, c):
    duration = {"1h": 1, "4h": 4, "1d": 24}[tf]
    event = T0 + timedelta(hours=hour)
    return Candlestick("BTCUSDT", tf, event, event + timedelta(hours=duration), o, h, l, c, 1.0)


def swing(tf, kind, price, event, confirmed, index=1):
    return SwingPoint("BTCUSDT", tf, kind, price, T0 + timedelta(hours=event), T0 + timedelta(hours=confirmed), index)


def daily_break(direction, confirmed):
    broken = swing("1d", SwingType.SWING_HIGH if direction is MarketTrend.BULLISH else SwingType.SWING_LOW, 110 if direction is MarketTrend.BULLISH else 90, confirmed - 96, confirmed - 48)
    bar = candle("1d", confirmed - 24, 100, 116, 84, 115 if direction is MarketTrend.BULLISH else 85)
    return StructureBreak("BTCUSDT", "1d", StructureBreakType.BOS, direction, broken, bar, bar.event_time, bar.available_at)


def high_level():
    return swing("1d", SwingType.SWING_HIGH, 120, 24, 72, 4)


def bearish_raid():
    return first_daily_level_raid(high_level(), MarketTrend.BULLISH, [candle("4h", 72, 118, 122, 117, 119)], as_of=T0 + timedelta(hours=76))


def bearish_confirmation():
    raid = bearish_raid()
    assert raid is not None
    anchor = swing("4h", SwingType.SWING_LOW, 112, 60, 68, 5)
    confirm = candle("4h", 76, 118, 119, 109, 110)
    fact = reversal_confirmation(raid, [raid.candle, confirm], [anchor], [daily_break(MarketTrend.BULLISH, 48)], as_of=confirm.available_at)
    assert fact is not None
    return fact


def bearish_gap():
    return FairValueGap("BTCUSDT", "1h", FVGType.BEARISH, 117, 115, T0 + timedelta(hours=79))


def test_contract_is_hash_pinned_outcome_blind_and_authority_closed():
    contract = json.loads(SEMANTICS_PATH.read_text(encoding="utf-8"))
    assert all(validate(contract).values())
    assert contract["causality_assurance"]["outcomes_permitted"] is False


def test_validator_rejects_outcome_and_runtime_authority():
    contract = json.loads(SEMANTICS_PATH.read_text(encoding="utf-8"))
    changed = deepcopy(contract)
    changed["causality_assurance"]["outcomes_permitted"] = True
    changed["claim_boundaries"]["forward_shadow_change_authorized"] = True
    checks = validate(changed)
    assert checks["no_outcomes"] is False
    assert checks["all_authority_closed"] is False


def test_daily_direction_uses_only_latest_unique_available_break():
    bullish = daily_break(MarketTrend.BULLISH, 48)
    future = daily_break(MarketTrend.BEARISH, 96)
    assert latest_daily_direction([bullish, future], symbol="BTCUSDT", as_of=T0 + timedelta(hours=72)) is MarketTrend.BULLISH
    conflict = daily_break(MarketTrend.BEARISH, 48)
    assert latest_daily_direction([bullish, conflict], symbol="BTCUSDT", as_of=T0 + timedelta(hours=72)) is None


def test_first_trade_through_is_terminal_and_reclaim_is_strict():
    level = high_level()
    preconfirmation = candle("4h", 68, 118, 125, 117, 119)
    equal_close = candle("4h", 72, 118, 122, 117, 120)
    later_reclaim = candle("4h", 76, 121, 123, 118, 119)
    fact = first_daily_level_raid(level, MarketTrend.BULLISH, [preconfirmation, equal_close, later_reclaim], as_of=later_reclaim.available_at)
    assert fact is not None
    assert fact.candle == equal_close
    assert fact.disposition == "CLOSE_AT_LEVEL_AMBIGUOUS"
    accepted = candle("4h", 72, 118, 123, 117, 121)
    fact = first_daily_level_raid(level, MarketTrend.BULLISH, [accepted, later_reclaim], as_of=later_reclaim.available_at)
    assert fact is not None and fact.disposition == "ACCEPTANCE"
    assert reversal_confirmation(fact, [accepted, later_reclaim], [], [daily_break(MarketTrend.BULLISH, 48)], as_of=later_reclaim.available_at) is None


def test_reversal_uses_pre_raid_anchor_and_exact_24h_boundary():
    raid = bearish_raid()
    assert raid is not None
    known = swing("4h", SwingType.SWING_LOW, 112, 60, 68, 5)
    late_anchor = swing("4h", SwingType.SWING_LOW, 111, 68, 76, 6)
    exact = candle("4h", 96, 118, 119, 108, 109)
    breaks = [daily_break(MarketTrend.BULLISH, 48)]
    assert reversal_confirmation(raid, [raid.candle, exact], [known], breaks, as_of=exact.available_at) is not None
    assert reversal_confirmation(raid, [raid.candle, exact], [late_anchor], breaks, as_of=exact.available_at) is None
    too_late = candle("4h", 100, 118, 119, 107, 108)
    assert reversal_confirmation(raid, [raid.candle, too_late], [known], breaks, as_of=too_late.available_at) is None


def test_direction_change_or_raid_extreme_breach_invalidates_confirmation():
    raid = bearish_raid()
    assert raid is not None
    anchor = swing("4h", SwingType.SWING_LOW, 112, 60, 68, 5)
    confirm = candle("4h", 76, 118, 123, 109, 110)
    assert reversal_confirmation(raid, [raid.candle, confirm], [anchor], [daily_break(MarketTrend.BULLISH, 48)], as_of=confirm.available_at) is None
    normal = candle("4h", 76, 118, 119, 109, 110)
    changed = [daily_break(MarketTrend.BULLISH, 48), daily_break(MarketTrend.BEARISH, 80)]
    assert reversal_confirmation(raid, [raid.candle, normal], [anchor], changed, as_of=normal.available_at) is None


def test_h1_fvg_ownership_is_directional_and_inside_confirmation_bar():
    confirmation = bearish_confirmation()
    too_early = FairValueGap("BTCUSDT", "1h", FVGType.BEARISH, 118, 116, confirmation.candle.event_time)
    owned = bearish_gap()
    wrong = FairValueGap("BTCUSDT", "1h", FVGType.BULLISH, 114, 112, T0 + timedelta(hours=78))
    later = FairValueGap("BTCUSDT", "1h", FVGType.BEARISH, 116, 114, T0 + timedelta(hours=80))
    assert owned_h1_fvg(confirmation, [too_early, wrong, later, owned]) == owned


def test_entry_requires_contiguous_partial_touch_rejection_and_live_room():
    confirmation = bearish_confirmation()
    gap = bearish_gap()
    untouched = candle("1h", 80, 113, 114, 111, 112)
    reject = candle("1h", 81, 116, 116.5, 113, 114)
    destination = swing("1d", SwingType.SWING_LOW, 90, 0, 48, 2)
    breaks = [daily_break(MarketTrend.BULLISH, 48)]
    result = assess_h1_entry(confirmation, gap, [untouched, reject], [destination], breaks, as_of=reject.available_at)
    assert result.lifecycle == "EXECUTABLE_REFERENCE"
    assert result.reason == "ENTRY_CONFIRMED"
    assert result.live_rr is not None and result.live_rr >= 1.5
    missing = candle("1h", 81, 113, 114, 111, 112)
    result = assess_h1_entry(confirmation, gap, [missing], [destination], breaks, as_of=missing.available_at)
    assert result.reason == "DATA_UNAVAILABLE"


def test_full_mitigation_precedes_rejection_and_low_room_is_no_trade():
    confirmation = bearish_confirmation()
    gap = bearish_gap()
    full = candle("1h", 80, 118, 119, 113, 114)
    destination = swing("1d", SwingType.SWING_LOW, 90, 0, 48, 2)
    breaks = [daily_break(MarketTrend.BULLISH, 48)]
    result = assess_h1_entry(confirmation, gap, [full], [destination], breaks, as_of=full.available_at)
    assert result.reason == "H1_FVG_FULLY_MITIGATED"
    reject = candle("1h", 80, 116, 116.5, 114, 114.5)
    near = swing("1d", SwingType.SWING_LOW, 111, 0, 48, 2)
    result = assess_h1_entry(confirmation, gap, [reject], [near], breaks, as_of=reject.available_at)
    assert result.reason == "INSUFFICIENT_NET_TARGET_ROOM"


def test_h1_entry_window_includes_exact_24_hour_boundary_only():
    confirmation = bearish_confirmation()
    gap = bearish_gap()
    destination = swing("1d", SwingType.SWING_LOW, 90, 0, 48, 2)
    breaks = [daily_break(MarketTrend.BULLISH, 48)]
    untouched = [
        candle("1h", hour, 113, 114, 111, 112)
        for hour in range(80, 103)
    ]
    exact_boundary = candle("1h", 103, 116, 116.5, 113, 114)
    result = assess_h1_entry(
        confirmation,
        gap,
        [*untouched, exact_boundary],
        [destination],
        breaks,
        as_of=exact_boundary.available_at,
    )
    assert result.reason == "ENTRY_CONFIRMED"

    after_boundary = candle("1h", 104, 116, 116.5, 113, 114)
    result = assess_h1_entry(
        confirmation,
        gap,
        [*untouched, candle("1h", 103, 113, 114, 111, 112), after_boundary],
        [destination],
        breaks,
        as_of=after_boundary.available_at,
    )
    assert result.reason == "THESIS_EXPIRED"


def test_future_suffix_cannot_rewrite_raid_confirmation_or_entry():
    confirmation = bearish_confirmation()
    raid = confirmation.raid
    cutoff = confirmation.candle.available_at
    future_raid = candle("4h", 84, 110, 130, 100, 105)
    assert first_daily_level_raid(raid.level, raid.original_direction, [raid.candle], as_of=raid.candle.available_at) == first_daily_level_raid(raid.level, raid.original_direction, [raid.candle, future_raid], as_of=raid.candle.available_at)
    anchor = confirmation.broken_swing
    breaks = [daily_break(MarketTrend.BULLISH, 48)]
    assert reversal_confirmation(raid, [raid.candle, confirmation.candle], [anchor], breaks, as_of=cutoff) == reversal_confirmation(raid, [raid.candle, confirmation.candle, future_raid], [anchor], breaks, as_of=cutoff)
    gap = bearish_gap()
    reject = candle("1h", 80, 116, 116.5, 113, 114)
    future = candle("1h", 81, 114, 125, 80, 100)
    destination = swing("1d", SwingType.SWING_LOW, 90, 0, 48, 2)
    prefix = assess_h1_entry(confirmation, gap, [reject], [destination], breaks, as_of=reject.available_at)
    full = assess_h1_entry(confirmation, gap, [reject, future], [destination], breaks, as_of=reject.available_at)
    assert prefix == full
