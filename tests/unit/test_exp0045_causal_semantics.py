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
from scripts.exp0045_causal_semantics import (
    assess_h1_entry,
    candidate_key,
    causal_daily_dealing_range,
    confirm_internal_displacement,
    fvg_in_correct_value_half,
    latest_daily_direction,
    owned_four_hour_fvg,
)
from scripts.validate_exp0045_causal_semantics import SEMANTICS_PATH, validate


UTC = timezone.utc
T0 = datetime(2025, 1, 1, tzinfo=UTC)


def candle(tf, hour, o, h, l, c):
    duration = {"1h": 1, "4h": 4, "1d": 24}[tf]
    event = T0 + timedelta(hours=hour)
    return Candlestick("BTCUSDT", tf, event, event + timedelta(hours=duration), o, h, l, c, 1.0)


def swing(tf, kind, price, event, confirmed, index=1):
    return SwingPoint("BTCUSDT", tf, kind, price, T0 + timedelta(hours=event), T0 + timedelta(hours=confirmed), index)


def daily_break(direction, confirmed=48):
    kind = SwingType.SWING_HIGH if direction is MarketTrend.BULLISH else SwingType.SWING_LOW
    price = 85 if direction is MarketTrend.BULLISH else 115
    broken = swing("1d", kind, price, confirmed - 96, confirmed - 48, 0)
    if direction is MarketTrend.BULLISH:
        bar = candle("1d", confirmed - 24, 84, 92, 82, 90)
    else:
        bar = candle("1d", confirmed - 24, 116, 118, 108, 110)
    return StructureBreak("BTCUSDT", "1d", StructureBreakType.BOS, direction, broken, bar, bar.event_time, bar.available_at)


def daily_swings(direction=MarketTrend.BULLISH):
    if direction is MarketTrend.BULLISH:
        return [
            swing("1d", SwingType.SWING_LOW, 90, 0, 24, 1),
            swing("1d", SwingType.SWING_HIGH, 110, 24, 48, 2),
        ]
    return [
        swing("1d", SwingType.SWING_HIGH, 110, 0, 24, 1),
        swing("1d", SwingType.SWING_LOW, 90, 24, 48, 2),
    ]


def displacement(direction=MarketTrend.BULLISH):
    swings = daily_swings(direction)
    range_ = causal_daily_dealing_range(swings, direction, symbol="BTCUSDT", as_of=T0 + timedelta(hours=72))
    assert range_ is not None
    if direction is MarketTrend.BULLISH:
        anchor = swing("4h", SwingType.SWING_HIGH, 97, 60, 68, 5)
        bar = candle("4h", 72, 95, 101, 94, 99)
    else:
        anchor = swing("4h", SwingType.SWING_LOW, 103, 60, 68, 5)
        bar = candle("4h", 72, 105, 106, 99, 101)
    fact = confirm_internal_displacement(bar, range_, direction, [anchor], [daily_break(direction)], as_of=bar.available_at)
    assert fact is not None
    return fact


def gap(direction=MarketTrend.BULLISH):
    return FairValueGap(
        "BTCUSDT",
        "4h",
        FVGType.BULLISH if direction is MarketTrend.BULLISH else FVGType.BEARISH,
        98 if direction is MarketTrend.BULLISH else 104,
        96 if direction is MarketTrend.BULLISH else 102,
        T0 + timedelta(hours=80),
    )


def test_contract_is_hash_pinned_outcome_blind_and_authority_closed():
    contract = json.loads(SEMANTICS_PATH.read_text(encoding="utf-8"))
    assert all(validate(contract).values())
    assert contract["causality_assurance"]["outcomes_permitted"] is False


def test_validator_rejects_annotation_outcome_and_runtime_authority():
    contract = json.loads(SEMANTICS_PATH.read_text(encoding="utf-8"))
    changed = deepcopy(contract)
    changed["claim_boundaries"]["cohort_annotation_authorized"] = True
    changed["causality_assurance"]["outcomes_permitted"] = True
    checks = validate(changed)
    assert checks["no_outcomes"] is False
    assert checks["all_authority_closed"] is False


def test_daily_range_uses_only_confirmed_directional_pair_and_rejects_tie():
    late_unconfirmed = swing("1d", SwingType.SWING_HIGH, 120, 48, 96, 3)
    range_ = causal_daily_dealing_range([*daily_swings(), late_unconfirmed], MarketTrend.BULLISH, symbol="BTCUSDT", as_of=T0 + timedelta(hours=72))
    assert range_ is not None
    assert range_.low_swing.price == 90 and range_.high_swing.price == 110
    conflicting = swing("1d", SwingType.SWING_HIGH, 111, 24, 60, 4)
    assert causal_daily_dealing_range([*daily_swings(), conflicting], MarketTrend.BULLISH, symbol="BTCUSDT", as_of=T0 + timedelta(hours=72)) is None


def test_latest_daily_direction_is_unique_and_prefix_causal():
    bullish = daily_break(MarketTrend.BULLISH, 48)
    future = daily_break(MarketTrend.BEARISH, 96)
    assert latest_daily_direction([bullish, future], symbol="BTCUSDT", as_of=T0 + timedelta(hours=72)) is MarketTrend.BULLISH
    conflict = daily_break(MarketTrend.BEARISH, 48)
    assert latest_daily_direction([bullish, conflict], symbol="BTCUSDT", as_of=T0 + timedelta(hours=72)) is None


def test_displacement_uses_pre_open_anchor_and_strict_inside_close():
    range_ = causal_daily_dealing_range(daily_swings(), MarketTrend.BULLISH, symbol="BTCUSDT", as_of=T0 + timedelta(hours=72))
    assert range_ is not None
    known = swing("4h", SwingType.SWING_HIGH, 97, 60, 68, 5)
    late = swing("4h", SwingType.SWING_HIGH, 98, 68, 76, 6)
    bar = candle("4h", 72, 95, 112, 94, 99)
    breaks = [daily_break(MarketTrend.BULLISH)]
    assert confirm_internal_displacement(bar, range_, MarketTrend.BULLISH, [known], breaks, as_of=bar.available_at) is not None
    assert confirm_internal_displacement(bar, range_, MarketTrend.BULLISH, [late], breaks, as_of=bar.available_at) is None
    boundary = candle("4h", 72, 95, 112, 94, 110)
    assert confirm_internal_displacement(boundary, range_, MarketTrend.BULLISH, [known], breaks, as_of=boundary.available_at) is None


def test_owned_fvg_waits_for_exact_third_bar_close_and_is_unique():
    fact = displacement()
    owned = gap()
    assert owned_four_hour_fvg(fact, [owned], as_of=T0 + timedelta(hours=79)) is None
    assert owned_four_hour_fvg(fact, [owned], as_of=T0 + timedelta(hours=80)) == owned
    later = FairValueGap("BTCUSDT", "4h", FVGType.BULLISH, 99, 97, T0 + timedelta(hours=84))
    assert owned_four_hour_fvg(fact, [owned, later], as_of=later.created_at) == owned
    conflict = FairValueGap("BTCUSDT", "4h", FVGType.BULLISH, 97, 95, owned.created_at)
    assert owned_four_hour_fvg(fact, [owned, conflict], as_of=owned.created_at) is None


def test_value_half_requires_whole_fvg_and_treats_equilibrium_symmetrically():
    bull = displacement(MarketTrend.BULLISH)
    assert fvg_in_correct_value_half(gap(), bull.dealing_range, MarketTrend.BULLISH)
    touching = FairValueGap("BTCUSDT", "4h", FVGType.BULLISH, 100, 98, T0 + timedelta(hours=80))
    spanning = FairValueGap("BTCUSDT", "4h", FVGType.BULLISH, 101, 99, T0 + timedelta(hours=80))
    assert fvg_in_correct_value_half(touching, bull.dealing_range, MarketTrend.BULLISH)
    assert not fvg_in_correct_value_half(spanning, bull.dealing_range, MarketTrend.BULLISH)
    below_range = FairValueGap("BTCUSDT", "4h", FVGType.BULLISH, 92, 88, T0 + timedelta(hours=80))
    assert not fvg_in_correct_value_half(below_range, bull.dealing_range, MarketTrend.BULLISH)
    bear = displacement(MarketTrend.BEARISH)
    assert fvg_in_correct_value_half(gap(MarketTrend.BEARISH), bear.dealing_range, MarketTrend.BEARISH)
    above_range = FairValueGap("BTCUSDT", "4h", FVGType.BEARISH, 112, 108, T0 + timedelta(hours=80))
    assert not fvg_in_correct_value_half(above_range, bear.dealing_range, MarketTrend.BEARISH)


def test_first_partial_touch_rejection_uses_distal_stop_and_causal_target():
    fact = displacement()
    owned = gap()
    reject = candle("1h", 80, 97.5, 100, 97, 99)
    result = assess_h1_entry(fact, owned, [reject], [fact.candle], daily_swings(), [daily_break(MarketTrend.BULLISH)], as_of=reject.available_at)
    assert result.lifecycle == "EXECUTABLE_REFERENCE"
    assert result.reason == "ENTRY_CONFIRMED"
    assert result.invalidation == 96 and result.destination == 110
    assert result.live_rr is not None and result.live_rr >= 1.5


def test_full_mitigation_and_first_non_rejecting_touch_are_terminal():
    fact = displacement()
    owned = gap()
    full = candle("1h", 80, 97.5, 100, 95, 99)
    result = assess_h1_entry(fact, owned, [full], [fact.candle], daily_swings(), [daily_break(MarketTrend.BULLISH)], as_of=full.available_at)
    assert result.reason == "4H_FVG_FULLY_MITIGATED"
    no_reject = candle("1h", 80, 99, 100, 97, 97.5)
    later_reject = candle("1h", 81, 97.5, 100, 97, 99)
    result = assess_h1_entry(fact, owned, [no_reject, later_reject], [fact.candle], daily_swings(), [daily_break(MarketTrend.BULLISH)], as_of=later_reject.available_at)
    assert result.reason == "H1_REJECTION_NOT_CONFIRMED"


def test_direction_change_external_acceptance_and_missing_h1_invalidate():
    fact = displacement()
    owned = gap()
    reject = candle("1h", 80, 97.5, 100, 97, 99)
    changed = [daily_break(MarketTrend.BULLISH), daily_break(MarketTrend.BEARISH, 81)]
    result = assess_h1_entry(fact, owned, [reject], [fact.candle], daily_swings(), changed, as_of=reject.available_at)
    assert result.reason == "DAILY_DIRECTION_CHANGED_BEFORE_ENTRY"
    untouched = [candle("1h", hour, 99, 100, 98.5, 99.5) for hour in range(80, 84)]
    acceptance = candle("4h", 76, 105, 112, 104, 110)
    late_reject = candle("1h", 84, 97.5, 100, 97, 99)
    result = assess_h1_entry(fact, owned, [*untouched, late_reject], [fact.candle, acceptance], daily_swings(), [daily_break(MarketTrend.BULLISH)], as_of=late_reject.available_at)
    assert result.reason == "EXTERNAL_RANGE_ACCEPTANCE_INVALIDATED"
    missing = candle("1h", 81, 97.5, 100, 97, 99)
    result = assess_h1_entry(fact, owned, [missing], [fact.candle], daily_swings(), [daily_break(MarketTrend.BULLISH)], as_of=missing.available_at)
    assert result.reason == "DATA_UNAVAILABLE"


def test_exact_24_hour_boundary_and_long_short_symmetry():
    bull = displacement()
    bull_gap = gap()
    untouched = [candle("1h", hour, 99, 100, 98.5, 99.5) for hour in range(80, 103)]
    exact = candle("1h", 103, 97.5, 100, 97, 99)
    result = assess_h1_entry(bull, bull_gap, [*untouched, exact], [bull.candle], daily_swings(), [daily_break(MarketTrend.BULLISH)], as_of=exact.available_at)
    assert result.reason == "ENTRY_CONFIRMED"
    bear = displacement(MarketTrend.BEARISH)
    bear_gap = gap(MarketTrend.BEARISH)
    bearish_reject = candle("1h", 80, 103, 103, 100, 101)
    result = assess_h1_entry(bear, bear_gap, [bearish_reject], [bear.candle], daily_swings(MarketTrend.BEARISH), [daily_break(MarketTrend.BEARISH)], as_of=bearish_reject.available_at)
    assert result.reason == "ENTRY_CONFIRMED"
    assert result.invalidation == 104 and result.destination == 90


def test_low_room_is_no_trade_and_candidate_key_is_stable():
    fact = displacement()
    owned = gap()
    reject = candle("1h", 80, 97.5, 100, 97, 99)
    near = [swing("1d", SwingType.SWING_HIGH, 101, 24, 48, 2), swing("1d", SwingType.SWING_LOW, 90, 0, 24, 1)]
    result = assess_h1_entry(fact, owned, [reject], [fact.candle], near, [daily_break(MarketTrend.BULLISH)], as_of=reject.available_at)
    assert result.reason == "INSUFFICIENT_NET_TARGET_ROOM"
    assert candidate_key(fact, owned) == candidate_key(fact, owned)


def test_future_suffix_cannot_rewrite_range_impulse_fvg_or_entry():
    fact = displacement()
    owned = gap()
    cutoff = T0 + timedelta(hours=80)
    future_swing = swing("1d", SwingType.SWING_HIGH, 120, 96, 144, 9)
    assert causal_daily_dealing_range(daily_swings(), MarketTrend.BULLISH, symbol="BTCUSDT", as_of=T0 + timedelta(hours=72)) == causal_daily_dealing_range([*daily_swings(), future_swing], MarketTrend.BULLISH, symbol="BTCUSDT", as_of=T0 + timedelta(hours=72))
    future_gap = FairValueGap("BTCUSDT", "4h", FVGType.BULLISH, 99, 97, T0 + timedelta(hours=84))
    assert owned_four_hour_fvg(fact, [owned], as_of=cutoff) == owned_four_hour_fvg(fact, [owned, future_gap], as_of=cutoff)
    reject = candle("1h", 80, 97.5, 100, 97, 99)
    future_bar = candle("1h", 81, 99, 120, 80, 110)
    prefix = assess_h1_entry(fact, owned, [reject], [fact.candle], daily_swings(), [daily_break(MarketTrend.BULLISH)], as_of=reject.available_at)
    full = assess_h1_entry(fact, owned, [reject, future_bar], [fact.candle], [*daily_swings(), future_swing], [daily_break(MarketTrend.BULLISH)], as_of=reject.available_at)
    assert prefix == full
