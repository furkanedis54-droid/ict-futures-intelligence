from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from research.scalper.config import load_frozen_config
from research.scalper.data import DataContractError, LocalCsvProvider, aggregate_complete, parse_utc, validate_candles
from research.scalper.engine import Candidate, HtfPublication, ScalperResearchEngine, SetupA, SetupB, _raw_pivots, build_htf_publications, resolve_concurrency
from research.scalper.indicators import cost_geometry, directional_efficiency, momentum_vote, nearest_target, pine_rma, prior_rvol, strong_quality, true_range, vote
from research.scalper.models import Candle, Dataset, Direction, DirectionalState, Outcome, OutcomeStatus, Plan, SetupState, VolatilityState
from research.scalper.parity import compare_rows
from research.scalper.reporting import dataset_manifest, export_run, research_summary


UTC = timezone.utc
BASE = datetime(2024, 1, 1, tzinfo=UTC)
CONFIG = load_frozen_config()


def candle(index: int, *, open_: float = 100.0, high: float = 101.0, low: float = 99.0, close: float = 100.0, volume: float | None = 100.0, symbol: str = "BTCUSDT") -> Candle:
    opened = BASE + timedelta(minutes=5 * index)
    return Candle(opened, opened + timedelta(minutes=5), open_, high, low, close, volume, symbol)


def htf(index: int, *, close: float = 100.0, de: float | None = 0.5, high: float | None = None, low: float | None = None, event_ms: int | None = None) -> HtfPublication:
    opened = BASE + timedelta(minutes=15 * index)
    source = Candle(opened, opened + timedelta(minutes=15), close, close + 1, close - 1, close, 300.0, "BTCUSDT", "15m")
    return HtfPublication(source, de, high, low, event_ms if high is not None else None, event_ms if low is not None else None)


def plan(*, plan_id: str = "P", direction: Direction = Direction.LONG, plan_bar: int = 0, target: float = 105.0, stop: float = 95.0, rr: float = 2.0) -> Plan:
    return Plan(1, plan_id, "BTCUSDT", "A", direction, "VALID", 0, candle(0).timestamp_close, 0, candle(0).timestamp_close, plan_bar, candle(plan_bar).timestamp_close, 100.0, stop, target, 1, 5.0, 5.0, 4.8, 5.2, rr, 0, 0, 0, DirectionalState.UP, VolatilityState.NORMAL, 1, CONFIG.fingerprint)


def candidate(setup: str, rr: float, *, direction: Direction = Direction.LONG, target_id: int = 7) -> Candidate:
    geometry = cost_geometry(direction, 100.0, 98.0 if direction == Direction.LONG else 102.0, 100.0 + 5 * int(direction), CONFIG.entry_cost_rate, CONFIG.exit_cost_rate)
    geometry = replace(geometry, net_rr=rr)
    return Candidate(setup, setup, direction, 100.0, 98.0, 105.0, target_id, geometry, 1, 0, 0, False, 0, candle(0).timestamp_close, 1, candle(1).timestamp_close)


def primed_engine() -> ScalperResearchEngine:
    engine = ScalperResearchEngine(CONFIG, symbol="BTCUSDT", tick_size=0.01)
    engine._bars = [candle(i) for i in range(80)]
    return engine


def step(engine: ScalperResearchEngine, index: int, bar: Candle, *, volatility: VolatilityState = VolatilityState.NORMAL, shock: bool = False, upper: float = 100.0, lower: float = 99.0):
    engine._bars[index] = bar
    return engine._step_setups(index, bar, 1.0, volatility, shock, upper, lower, 1.0)


@pytest.mark.parametrize(
    ("field", "expected"),
    [("execution_timeframe_minutes", 5), ("structure_timeframe_minutes", 15), ("context_timeframe_minutes", 60), ("atr_fast_length", 14), ("atr_slow_length", 56), ("setup_ttl_bars", 6), ("outcome_horizon_bars", 48)],
)
def test_frozen_contract_values(field: str, expected: int) -> None:
    assert getattr(CONFIG, field) == expected


def test_config_fingerprint_is_stable() -> None:
    assert CONFIG.fingerprint == "edb17e7676021e7e6b71951a4e4db2efbcc898c8ffbcfc9b04a550e1806a2e33"


def test_data_duplicate_and_missing_detection() -> None:
    rows = [candle(0), candle(0), candle(2)]
    codes = [issue.code for issue in validate_candles(rows)]
    assert "DUPLICATE_BAR" in codes and "MISSING_BAR" in codes


@pytest.mark.parametrize(
    "bad",
    [
        candle(0, open_=100, high=99, low=98, close=100),
        candle(0, open_=-1, high=1, low=-2, close=1),
        candle(0, volume=-1),
    ],
)
def test_invalid_candle_detection(bad: Candle) -> None:
    assert validate_candles([bad])


def test_utc_normalization_and_naive_rejection() -> None:
    assert parse_utc("2024-01-01T03:00:00+03:00") == BASE
    with pytest.raises(DataContractError):
        parse_utc("2024-01-01T00:00:00")


def test_unaligned_execution_bar_is_rejected() -> None:
    shifted = replace(candle(0), timestamp_open=BASE + timedelta(minutes=1), timestamp_close=BASE + timedelta(minutes=6))
    assert any(issue.code == "INVALID_ALIGNMENT" for issue in validate_candles([shifted]))


def test_csv_provider_contract_and_hash(tmp_path: Path) -> None:
    path = tmp_path / "bars.csv"
    path.write_text("timestamp_open,timestamp_close,open,high,low,close,volume,symbol,timeframe\n2024-01-01T00:00:00Z,2024-01-01T00:05:00Z,100,101,99,100,10,BTCUSDT,5m\n", encoding="utf-8")
    dataset = LocalCsvProvider(path).load()
    assert len(dataset.candles) == 1 and dataset.source_hashes


def test_htf_boundary_alignment_and_incomplete_drop() -> None:
    rows = [candle(i, close=100 + i) for i in range(4)]
    aggregated = aggregate_complete(rows, 15)
    assert len(aggregated) == 1
    assert aggregated[0].timestamp_open == BASE and aggregated[0].timestamp_close == BASE + timedelta(minutes=15)
    assert aggregated[0].close == 102


@pytest.mark.parametrize(
    ("previous", "expected"),
    [(None, None), (100.0, 2.0), (103.0, 3.0)],
)
def test_true_range(previous: float | None, expected: float | None) -> None:
    assert true_range(candle(0, high=102, low=100, close=101), previous) == expected


def test_pine_rma_seed_and_recursion() -> None:
    values = [None, 1.0, 2.0, 3.0, 4.0]
    assert pine_rma(values, 3) == [None, None, None, 2.0, pytest.approx(2.6666666666666665)]


def test_directional_efficiency_straight_and_flat() -> None:
    assert directional_efficiency([1, 2, 3, 4], 3)[-1] == 1.0
    assert directional_efficiency([1, 1, 1, 1], 3)[-1] == 0.0


def test_prior_rvol_uses_only_prior_baseline() -> None:
    assert prior_rvol([1.0, 1.0, 1.0, 2.0], 3) == [None, None, None, 2.0]


def test_prior_rvol_missing_volume_stays_neutral_without_zero_fill() -> None:
    result = prior_rvol([1.0, 1.0, 1.0, None, 2.0], 3)
    assert result[3] is None and result[4] == 2.0


@pytest.mark.parametrize("ratio,state", [(0.8, VolatilityState.COMPRESSED), (0.81, VolatilityState.NORMAL), (1.25, VolatilityState.EXPANDING), (2.0, VolatilityState.EXTREME)])
def test_volatility_boundaries(ratio: float, state: VolatilityState) -> None:
    assert primed_engine()._volatility_state(ratio) == state


def test_displacement_votes_and_quality() -> None:
    assert momentum_vote(Direction.LONG, 100, 100.61, 1.0, 0.6, 0.01) == 1
    assert momentum_vote(Direction.SHORT, 100, 100.1, 1.0, 0.6, 0.01) == -1
    assert vote(None, 1.2, 0.8) == 0
    assert strong_quality(1, 1, -1) is False
    assert strong_quality(1, 1, 0) is True


def test_cost_geometry_long_short_symmetry() -> None:
    long = cost_geometry(Direction.LONG, 100, 98, 105, CONFIG.entry_cost_rate, CONFIG.exit_cost_rate)
    short = cost_geometry(Direction.SHORT, 100, 102, 95, CONFIG.entry_cost_rate, CONFIG.exit_cost_rate)
    assert long.gross_risk == short.gross_risk == 2
    assert long.gross_reward == short.gross_reward == 5
    assert long.net_rr == pytest.approx(short.net_rr, rel=1e-3)


def test_nearest_target_is_by_price_not_id() -> None:
    assert nearest_target(Direction.LONG, 100, {99: 110, 1: 105}, {}) == (105, 1)
    assert nearest_target(Direction.SHORT, 100, {}, {99: 90, 1: 95}) == (95, 1)


def test_pivot_right_flank_delay_and_values() -> None:
    rows = [candle(i, high=value, low=90 + i) for i, value in enumerate([100, 101, 105, 102, 101])]
    highs, _ = _raw_pivots(rows, 2, 0.01)
    assert highs[:4] == [None] * 4 and highs[4] == 105


def test_htf_publication_occurs_at_source_close() -> None:
    pubs = build_htf_publications([candle(i) for i in range(12)], 15, CONFIG, 0.01)
    assert BASE + timedelta(minutes=15) in pubs
    assert pubs[BASE + timedelta(minutes=15)].candle.timestamp_close == BASE + timedelta(minutes=15)


def test_engine_series_exposes_all_parity_layers() -> None:
    result = ScalperResearchEngine(CONFIG, symbol="BTCUSDT", tick_size=0.01).run([candle(i) for i in range(60)])
    row = result.series[-1]
    required = {"atr_fast", "atr_slow", "vr", "micro_upper", "micro_lower", "s15_de", "s15_publication_time", "s1h_publication_time", "active_15m_highs", "active_15m_lows", "latest_bull_bos_id", "latest_bear_bos_id", "directional_state", "regime_epoch", "volatility_state", "setup_a_state", "setup_b_state"}
    assert required <= row.keys()


def test_same_type_pivot_replacement_preserves_new_identity() -> None:
    engine = primed_engine()
    engine._process_15(htf(0, high=101, event_ms=1000), 3, candle(3))
    engine._process_15(htf(1, high=102, event_ms=2000), 6, candle(6))
    assert engine.s15.last_high_id == 4001 and 2001 not in engine.s15.active_highs
    assert engine.s15.accepted_high_count == 1


def test_alternating_anchor_counts() -> None:
    engine = primed_engine()
    engine._process_15(htf(0, high=101, event_ms=1000), 3, candle(3))
    engine._process_15(htf(1, low=99, event_ms=2000), 6, candle(6))
    assert (engine.s15.accepted_high_count, engine.s15.accepted_low_count) == (1, 1)


def test_bos_level_consumed_once() -> None:
    engine = primed_engine()
    engine.s15.active_highs[1] = 100
    engine._process_15(htf(0, close=101), 3, candle(3))
    engine._process_15(htf(1, close=102), 6, candle(6))
    assert sum(event.event_type == "BULL_BOS" for event in engine.result.events) == 1


def _ready_structure(engine: ScalperResearchEngine) -> None:
    engine.s15.accepted_high_count = engine.s15.accepted_low_count = 2
    engine.s15.last_high_class = 0
    engine.s15.last_low_class = 0


def test_directional_transition_to_up_requires_distinct_bos() -> None:
    engine = primed_engine()
    _ready_structure(engine)
    engine.s15.directional_state = DirectionalState.DOWN
    engine.s15.active_highs[10] = 100
    engine._process_15(htf(0, close=101), 3, candle(3))
    assert engine.s15.directional_state == DirectionalState.PENDING_UP
    engine.s15.active_highs[20] = 101
    engine._process_15(htf(1, close=102), 6, candle(6))
    assert engine.s15.directional_state == DirectionalState.UP


def test_directional_transition_to_down_requires_distinct_bos() -> None:
    engine = primed_engine()
    _ready_structure(engine)
    engine.s15.directional_state = DirectionalState.UP
    engine.s15.active_lows[10] = 100
    engine._process_15(htf(0, close=99), 3, candle(3))
    assert engine.s15.directional_state == DirectionalState.PENDING_DOWN
    engine.s15.active_lows[20] = 99
    engine._process_15(htf(1, close=98), 6, candle(6))
    assert engine.s15.directional_state == DirectionalState.DOWN


def test_range_persistence_and_regime_epoch() -> None:
    engine = primed_engine()
    _ready_structure(engine)
    engine.s15.active_highs[1] = 102
    engine.s15.active_lows[2] = 98
    for n in range(3):
        engine._process_15(htf(n, close=100, de=0.1), n * 3, candle(n * 3))
    assert engine.s15.directional_state == DirectionalState.RANGE
    assert engine.s15.regime_epoch == 1


def test_one_hour_context_bos() -> None:
    engine = primed_engine()
    engine.s1h.active_highs[1] = 100
    engine._process_1h(htf(0, close=101), 12, candle(12))
    assert engine.s1h.latest_bos_direction == Direction.LONG


def test_setup_a_creation_and_frozen_target() -> None:
    engine = primed_engine()
    engine.s15.directional_state = DirectionalState.UP
    engine.s15.active_highs[7] = 110
    step(engine, 6, candle(6, open_=100, high=102, low=99, close=101), upper=100, lower=99)
    assert engine.a.state == SetupState.WATCH and engine.a.target == 110 and engine.a.target_id == 7


def test_pine_ticker_identity_mapping_changes_id_not_ledger_symbol() -> None:
    engine = ScalperResearchEngine(CONFIG, symbol="BTCUSDT", identity_symbol="BINANCE:BTCUSDT.P", tick_size=0.01)
    engine._bars = [candle(i) for i in range(20)]
    engine.s15.directional_state = DirectionalState.UP
    engine.s15.active_highs[7] = 110
    step(engine, 6, candle(6, open_=100, high=102, low=99, close=101), upper=100, lower=99)
    assert "BINANCE:BTCUSDT.P" in engine.a.setup_id and engine.symbol == "BTCUSDT"


def test_setup_a_pullback_reclaim_anchor_and_trigger() -> None:
    engine = primed_engine()
    engine.s15.directional_state = DirectionalState.UP
    engine.s15.active_highs[7] = 110
    engine.a = SetupA(SetupState.WATCH, Direction.LONG, 0, candle(0).timestamp_close, None, None, 0, 100, 98, 1, 110, 7, None, None, None, 0, None, "A1")
    step(engine, 1, candle(1, open_=100, high=100.3, low=99.5, close=99.8))
    step(engine, 2, candle(2, open_=99.8, high=101, low=99.7, close=100.5))
    assert engine.a.state == SetupState.ARMED and engine.a.resumption_anchor == 101
    assert not step(engine, 2, engine._bars[2])
    assert not step(engine, 3, candle(3, open_=100.5, high=101.2, low=100.1, close=100.8))
    candidates = step(engine, 4, candle(4, open_=100.8, high=102, low=100.5, close=101.3))
    assert candidates and engine.a.resumption_anchor == 101.2


def test_setup_a_short_pullback_reclaim_anchor_and_trigger() -> None:
    engine = primed_engine()
    engine.s15.directional_state = DirectionalState.DOWN
    engine.s15.active_lows[8] = 90
    engine.a = SetupA(SetupState.WATCH, Direction.SHORT, 0, candle(0).timestamp_close, None, None, 0, 100, 102, 1, 90, 8, None, None, None, 0, None, "A-SHORT")
    step(engine, 1, candle(1, open_=100, high=100.5, low=99.3, close=99.5))
    assert engine.a.state == SetupState.ARMED and engine.a.resumption_anchor == 99.3
    assert not step(engine, 2, candle(2, open_=99.5, high=99.8, low=99.1, close=99.4))
    candidates = step(engine, 3, candle(3, open_=99.4, high=99.5, low=98.5, close=98.9))
    assert candidates and candidates[0].direction == Direction.SHORT


@pytest.mark.parametrize("reason,bar", [("ORIGIN_BREACHED", candle(1, high=100, low=97, close=99)), ("TARGET_CONSUMED", candle(1, high=111, low=99, close=101))])
def test_setup_a_terminal_guards(reason: str, bar: Candle) -> None:
    engine = primed_engine()
    engine.s15.directional_state = DirectionalState.UP
    engine.s15.active_highs[7] = 110
    engine.a = SetupA(SetupState.WATCH, Direction.LONG, 0, candle(0).timestamp_close, None, None, 0, 100, 98, 1, 110, 7, None, None, None, 0, None, "A1")
    step(engine, 1, bar)
    assert any(event.values.get("reason") == reason for event in engine.result.events)


def test_setup_a_ttl_and_rr_rejection() -> None:
    engine = primed_engine()
    engine.s15.directional_state = DirectionalState.UP
    engine.s15.active_highs[7] = 110
    engine.a = SetupA(SetupState.WATCH, Direction.LONG, 0, candle(0).timestamp_close, None, None, 0, 100, 98, 1, 110, 7, None, None, None, 0, None, "A1")
    step(engine, 7, candle(7, high=100.5, low=99, close=99.5))
    assert engine.a.state == SetupState.TERMINAL


def test_setup_b_range_freeze_then_later_breakout() -> None:
    engine = primed_engine()
    engine.s15.directional_state = DirectionalState.RANGE
    engine.s15.active_highs[9] = 110
    step(engine, 12, candle(12), volatility=VolatilityState.COMPRESSED)
    frozen = engine.b.range_high
    assert engine.b.state == SetupState.WATCH
    step(engine, 13, candle(13, open_=100, high=103, low=99, close=102), volatility=VolatilityState.NORMAL)
    assert engine.b.state == SetupState.ARMED and engine.b.range_high == frozen


def test_setup_b_retest_confirm_and_candidate() -> None:
    engine = primed_engine()
    engine.s15.directional_state = DirectionalState.RANGE
    engine.s15.active_highs[7] = 110
    engine.b = SetupB(SetupState.ARMED, Direction.LONG, 0, candle(0).timestamp_close, 1, candle(1).timestamp_close, 100, 98, 1, 1, 99.85, 100.15, 110, 7, False, None, 0, None, "R1", "B1")
    candidates = step(engine, 2, candle(2, open_=99.9, high=101, low=99.9, close=100.7))
    assert candidates and engine.b.retest_seen


def test_setup_b_short_retest_confirm_and_candidate() -> None:
    engine = primed_engine()
    engine.s15.directional_state = DirectionalState.RANGE
    engine.s15.active_lows[8] = 90
    engine.b = SetupB(SetupState.ARMED, Direction.SHORT, 0, candle(0).timestamp_close, 1, candle(1).timestamp_close, 102, 100, 1, 1, 99.85, 100.15, 90, 8, False, None, 0, None, "R-SHORT", "B-SHORT")
    candidates = step(engine, 2, candle(2, open_=100.1, high=100.1, low=99, close=99.3))
    assert candidates and candidates[0].direction == Direction.SHORT and engine.b.retest_seen


@pytest.mark.parametrize("direction", [Direction.LONG, Direction.SHORT])
def test_setup_b_range_failure_is_symmetric(direction: Direction) -> None:
    engine = primed_engine()
    engine.s15.directional_state = DirectionalState.RANGE
    engine.s15.active_highs[7] = 110
    engine.s15.active_lows[8] = 90
    engine.b = SetupB(SetupState.ARMED, direction, 0, candle(0).timestamp_close, 1, candle(1).timestamp_close, 100, 98, 1, 1, 97.85 if direction == Direction.SHORT else 99.85, 98.15 if direction == Direction.SHORT else 100.15, 90 if direction == Direction.SHORT else 110, 8 if direction == Direction.SHORT else 7, False, None, 0, None, "R1", "B1")
    failing = candle(2, open_=99, high=101, low=97, close=100 if direction == Direction.SHORT else 97)
    step(engine, 2, failing)
    assert engine.b.state == SetupState.TERMINAL


@pytest.mark.parametrize("mode", ["higher", "tie", "different"])
def test_concurrency_contract(mode: str) -> None:
    a = candidate("A", 2.0, target_id=7)
    b = candidate("B", 1.8 if mode == "higher" else 2.0, target_id=8 if mode == "different" else 7)
    selected, suppressed = resolve_concurrency([a, b])
    if mode == "higher":
        assert selected == [a] and suppressed == [b]
    elif mode == "tie":
        assert selected == [b] and suppressed == [a]
    else:
        assert selected == [a, b] and not suppressed


@pytest.mark.parametrize(
    ("direction", "high", "low", "expected"),
    [
        (Direction.LONG, 106, 99, OutcomeStatus.TARGET),
        (Direction.LONG, 101, 94, OutcomeStatus.STOP),
        (Direction.LONG, 106, 94, OutcomeStatus.AMBIGUOUS),
        (Direction.SHORT, 101, 94, OutcomeStatus.TARGET),
        (Direction.SHORT, 106, 99, OutcomeStatus.STOP),
        (Direction.SHORT, 106, 94, OutcomeStatus.AMBIGUOUS),
    ],
)
def test_outcome_touch_contract(direction: Direction, high: float, low: float, expected: OutcomeStatus) -> None:
    engine = primed_engine()
    item = plan(direction=direction, target=105 if direction == Direction.LONG else 95, stop=95 if direction == Direction.LONG else 105)
    engine._pending_plans = [item]
    engine._evaluate_outcomes(1, candle(1, high=high, low=low))
    assert engine.result.outcomes[0].status == expected


def test_plan_bar_exclusion_and_expiry() -> None:
    engine = primed_engine()
    item = plan(plan_bar=2)
    engine._pending_plans = [item]
    engine._evaluate_outcomes(2, candle(2, high=106, low=94))
    assert not engine.result.outcomes
    engine._evaluate_outcomes(50, candle(50, high=101, low=99))
    assert engine.result.outcomes[0].status == OutcomeStatus.EXPIRED


def test_multiple_pending_plans_resolve_independently() -> None:
    engine = primed_engine()
    engine._pending_plans = [plan(plan_id="P1", target=101), plan(plan_id="P2", target=110)]
    engine._evaluate_outcomes(1, candle(1, high=102, low=99))
    assert [outcome.plan_id for outcome in engine.result.outcomes] == ["P1"]
    assert [item.plan_id for item in engine._pending_plans] == ["P2"]


def test_engine_rejects_missing_execution_bar() -> None:
    engine = ScalperResearchEngine(CONFIG, symbol="BTCUSDT", tick_size=0.01)
    with pytest.raises(ValueError, match="missing or overlapping"):
        engine.run([candle(0), candle(2)])


def test_target_consumed_before_plan_emits_no_candidate() -> None:
    engine = primed_engine()
    engine.s15.directional_state = DirectionalState.UP
    engine.s15.active_highs[7] = 101
    engine.a = SetupA(SetupState.ARMED, Direction.LONG, 0, candle(0).timestamp_close, 1, candle(1).timestamp_close, 0, 100, 98, 1, 101, 7, 1, 99, 100.2, 0, None, "A-CONSUMED")
    assert not step(engine, 2, candle(2, open_=100, high=102, low=99, close=100.5))
    assert engine.a.state == SetupState.TERMINAL


def test_target_deactivation_before_plan_invalidates_setup() -> None:
    engine = primed_engine()
    engine.s15.directional_state = DirectionalState.UP
    engine.a = SetupA(SetupState.WATCH, Direction.LONG, 0, candle(0).timestamp_close, None, None, 0, 100, 98, 1, 110, 7, None, None, None, 0, None, "A-DEACTIVATED")
    step(engine, 1, candle(1))
    assert engine.a.state == SetupState.TERMINAL
    assert engine.result.events[-1].values["reason"] == "TARGET_DEACTIVATED"


@pytest.mark.parametrize("field", ["plan_id", "event_type", "bar_index", "directional_state", "regime_epoch"])
def test_parity_exact_field_mismatch(field: str) -> None:
    left = {"symbol": "BTC", "bar_index": "1", field: "A"}
    right = dict(left, **{field: "B"})
    report = compare_rows([left], [right], key_fields=("symbol", "bar_index"), tick_size=0.01)
    assert report.mismatches


def test_parity_tick_and_ratio_tolerances() -> None:
    pine = {"symbol": "BTC", "bar_index": "1", "entry": "100", "vr": "1"}
    python = {"symbol": "BTC", "bar_index": "1", "entry": "100.01", "vr": "1.0000000001"}
    assert not compare_rows([pine], [python], key_fields=("symbol", "bar_index"), tick_size=0.01).mismatches


def test_parity_duplicate_key_is_reported() -> None:
    row = {"symbol": "BTC", "bar_index": "1"}
    report = compare_rows([row, row], [row], key_fields=("symbol", "bar_index"), tick_size=0.01)
    assert any("duplicate Pine key" == mismatch.reason for mismatch in report.mismatches)


def test_summary_strict_and_pessimistic_semantics() -> None:
    engine = primed_engine()
    engine.result.plans = [plan(plan_id="T"), plan(plan_id="S"), plan(plan_id="A")]
    for ident, status in [("T", OutcomeStatus.TARGET), ("S", OutcomeStatus.STOP), ("A", OutcomeStatus.AMBIGUOUS)]:
        engine.result.outcomes.append(Outcome(ident, "BTCUSDT", status, 1, candle(1).timestamp_close, 1, 2.0))
    summary = research_summary([engine.result], 10)
    assert summary["strict_historical_outcome_rate"] == 0.5
    assert summary["pessimistic_historical_outcome_rate"] == pytest.approx(1 / 3)


def test_dataset_manifest_and_repeatable_export(tmp_path: Path) -> None:
    dataset = Dataset((candle(0),), ("fixture.csv",), {"fixture.csv": "abc"}, ())
    manifest1 = dataset_manifest(dataset, CONFIG, provider="FIXTURE", root=Path.cwd(), tick_sizes={"BTCUSDT": 0.01})
    manifest2 = dataset_manifest(dataset, CONFIG, provider="FIXTURE", root=Path.cwd(), tick_sizes={"BTCUSDT": 0.01})
    assert manifest1["dataset_fingerprint"] == manifest2["dataset_fingerprint"]
    assert manifest1["tick_sizes"] == {"BTCUSDT": 0.01}
    result = primed_engine().result
    export_run(tmp_path / "one", dataset, CONFIG, [result], provider="FIXTURE", root=Path.cwd())
    export_run(tmp_path / "two", dataset, CONFIG, [result], provider="FIXTURE", root=Path.cwd())
    for name in ["plans.csv", "outcomes.csv", "events.csv", "funnel.csv", "terminal_reasons.csv", "summary.json", "dataset_manifest.json", "parity_report.json"]:
        assert (tmp_path / "one" / name).read_bytes() == (tmp_path / "two" / name).read_bytes()


def test_pending_plan_is_exported_as_pending_outcome(tmp_path: Path) -> None:
    dataset = Dataset((candle(0),), ("fixture.csv",), {"fixture.csv": "abc"}, ())
    result = primed_engine().result
    result.plans.append(plan(plan_id="PENDING-1"))
    export_run(tmp_path, dataset, CONFIG, [result], provider="FIXTURE", root=Path.cwd())
    rows = (tmp_path / "outcomes.csv").read_text(encoding="utf-8").splitlines()
    assert len(rows) == 2 and "PENDING-1" in rows[1] and "PENDING" in rows[1]


def test_authoritative_pine_not_imported_as_python_logic() -> None:
    source = Path("src/research/scalper/engine.py").read_text(encoding="utf-8")
    assert "tools/tradingview" not in source and "request.security" not in source


def test_manifest_defaults_match_authoritative_pine_literals() -> None:
    pine = Path(CONFIG.pine_source).read_text(encoding="utf-8")
    required = [
        'input.int(14, "ATR length"',
        'int slowAtrLength = atrLength * 4',
        'input.int(12, "15m directional-efficiency length"',
        'input.float(0.20, "15m directional-efficiency boundary"',
        'input.int(2, "15m / 1H pivot flank"',
        'input.int(6, "Causal micro window"',
        'input.float(0.60, "Directional body / previous ATR"',
        'input.int(6, "Setup TTL (5m bars)"',
        'input.float(0.15, "Setup B retest tolerance (ATR)"',
        'input.float(1.50, "Minimum net R:R"',
        'input.float(1.20, "RVOL positive boundary"',
        'input.float(0.80, "RVOL negative boundary"',
        'input.float(0.80, "Compression ATR ratio"',
        'input.float(1.25, "Expansion ATR ratio"',
        'input.float(2.00, "Extreme ATR ratio"',
        'input.float(3.00, "Shock TR / previous ATR"',
        'input.float(0.06, "Entry fee (%)"',
        'input.float(0.06, "Exit fee (%)"',
        'input.float(0.03, "Entry slippage allowance (%)"',
        'input.float(0.03, "Exit slippage allowance (%)"',
        'input.float(0.02, "Round-trip spread allowance (%)"',
        'input.int(48, "Research outcome horizon (5m bars)"',
        'int rangeAge = microWindow * 2',
        'int rangePersistence = pivotFlank + 1',
    ]
    assert all(fragment in pine for fragment in required)


def test_no_optimization_or_randomness_in_harness() -> None:
    source = "\n".join(path.read_text(encoding="utf-8") for path in Path("src/research/scalper").glob("*.py"))
    for forbidden in ("GridSearch", "bayesian", "random.random", "optuna"):
        assert forbidden not in source
