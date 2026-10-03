from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Sequence

from .config import ScalperResearchConfig
from .data import aggregate_complete
from .indicators import (
    cost_geometry,
    directional_efficiency,
    momentum_vote,
    nearest_target,
    pine_rma,
    pine_round_positive,
    prior_rvol,
    strong_quality,
    true_range,
    vote,
)
from .models import (
    Candle,
    Direction,
    DirectionalState,
    EngineResult,
    Outcome,
    OutcomeStatus,
    Plan,
    ResearchEvent,
    SetupState,
    VolatilityState,
)


@dataclass(frozen=True, slots=True)
class HtfPublication:
    candle: Candle
    de: float | None
    pivot_high: float | None
    pivot_low: float | None
    pivot_high_event_time: int | None
    pivot_low_event_time: int | None


def _raw_pivots(candles: Sequence[Candle], flank: int, tick: float) -> tuple[list[float | None], list[float | None]]:
    highs: list[float | None] = [None] * len(candles)
    lows: list[float | None] = [None] * len(candles)
    for decision_index in range(len(candles)):
        pivot_index = decision_index - flank
        if pivot_index - flank < 0 or pivot_index < 0:
            continue
        pivot_high = candles[pivot_index].high
        pivot_low = candles[pivot_index].low
        left_high = all(pivot_high > candles[pivot_index - offset].high + tick for offset in range(1, flank + 1))
        right_high = all(pivot_high >= candles[pivot_index + offset].high - tick for offset in range(1, flank + 1))
        left_low = all(pivot_low < candles[pivot_index - offset].low - tick for offset in range(1, flank + 1))
        right_low = all(pivot_low <= candles[pivot_index + offset].low + tick for offset in range(1, flank + 1))
        highs[decision_index] = pivot_high if left_high and right_high else None
        lows[decision_index] = pivot_low if left_low and right_low else None
    return highs, lows


def build_htf_publications(candles: Sequence[Candle], minutes: int, config: ScalperResearchConfig, tick: float) -> dict[datetime, HtfPublication]:
    htf = aggregate_complete(candles, minutes)
    closes = [candle.close for candle in htf]
    des = directional_efficiency(closes, config.directional_efficiency_length)
    pivot_highs, pivot_lows = _raw_pivots(htf, config.pivot_flank, tick)
    publications: dict[datetime, HtfPublication] = {}
    for index, candle in enumerate(htf):
        event_index = index - config.pivot_flank
        publications[candle.timestamp_close] = HtfPublication(
            candle=candle,
            de=des[index],
            pivot_high=pivot_highs[index],
            pivot_low=pivot_lows[index],
            pivot_high_event_time=htf[event_index].close_ms if event_index >= 0 and pivot_highs[index] is not None else None,
            pivot_low_event_time=htf[event_index].close_ms if event_index >= 0 and pivot_lows[index] is not None else None,
        )
    return publications


@dataclass(slots=True)
class Structure15:
    active_highs: dict[int, float] = field(default_factory=dict)
    active_lows: dict[int, float] = field(default_factory=dict)
    last_swing_type: int = 0
    last_high: float | None = None
    previous_high: float | None = None
    last_low: float | None = None
    previous_low: float | None = None
    last_high_id: int | None = None
    last_low_id: int | None = None
    last_high_class: int = 0
    last_low_class: int = 0
    accepted_high_count: int = 0
    accepted_low_count: int = 0
    directional_state: DirectionalState = DirectionalState.UNCERTAIN
    regime_epoch: int = 0
    pending_bos_id: int | None = None
    range_persistence_count: int = 0
    latest_bull_bos_id: int | None = None
    latest_bear_bos_id: int | None = None
    latest_de: float | None = None
    latest_close: float | None = None
    latest_publication_time: datetime | None = None


@dataclass(slots=True)
class Structure1h:
    active_highs: dict[int, float] = field(default_factory=dict)
    active_lows: dict[int, float] = field(default_factory=dict)
    last_swing_type: int = 0
    last_high: float | None = None
    last_low: float | None = None
    last_high_id: int | None = None
    last_low_id: int | None = None
    latest_bos_direction: Direction = Direction.NONE
    latest_publication_time: datetime | None = None


@dataclass(slots=True)
class SetupA:
    state: SetupState = SetupState.IDLE
    direction: Direction = Direction.NONE
    creation_bar: int | None = None
    creation_time: datetime | None = None
    armed_bar: int | None = None
    armed_time: datetime | None = None
    regime_epoch: int | None = None
    broken_level: float | None = None
    origin: float | None = None
    frozen_atr: float | None = None
    target: float | None = None
    target_id: int | None = None
    pullback_start_bar: int | None = None
    pullback_extreme: float | None = None
    resumption_anchor: float | None = None
    participation_vote: int = 0
    terminal_bar: int | None = None
    setup_id: str = ""


@dataclass(slots=True)
class SetupB:
    state: SetupState = SetupState.IDLE
    direction: Direction = Direction.NONE
    range_creation_bar: int | None = None
    range_creation_time: datetime | None = None
    breakout_bar: int | None = None
    breakout_time: datetime | None = None
    range_high: float | None = None
    range_low: float | None = None
    range_atr: float | None = None
    breakout_atr: float | None = None
    zone_low: float | None = None
    zone_high: float | None = None
    target: float | None = None
    target_id: int | None = None
    retest_seen: bool = False
    retest_extreme: float | None = None
    participation_vote: int = 0
    terminal_bar: int | None = None
    range_id: str = ""
    setup_id: str = ""


@dataclass(frozen=True, slots=True)
class Candidate:
    setup: str
    plan_id: str
    direction: Direction
    entry: float
    stop: float
    target: float
    target_id: int
    geometry: Any
    momentum: int
    participation: int
    context: int
    strong: bool
    creation_bar: int
    creation_time: datetime
    armed_bar: int | None
    armed_time: datetime | None


def resolve_concurrency(candidates: Sequence[Candidate]) -> tuple[list[Candidate], list[Candidate]]:
    """Pine rule: only same-direction/same-target A/B collide; exact tie keeps B."""
    if len(candidates) != 2:
        return list(candidates), []
    first, second = candidates
    if first.direction != second.direction or first.target_id != second.target_id:
        return list(candidates), []
    a_candidate = next(candidate for candidate in candidates if candidate.setup == "A")
    b_candidate = next(candidate for candidate in candidates if candidate.setup == "B")
    selected = a_candidate if a_candidate.geometry.net_rr > b_candidate.geometry.net_rr else b_candidate
    suppressed = b_candidate if selected is a_candidate else a_candidate
    return [selected], [suppressed]


class ScalperResearchEngine:
    """Sequential, closed-bar port of the authoritative Pine contract."""

    def __init__(self, config: ScalperResearchConfig, *, symbol: str, tick_size: float, identity_symbol: str | None = None) -> None:
        if tick_size <= 0:
            raise ValueError("positive per-symbol tick_size is required")
        self.config = config
        self.symbol = symbol
        self.identity_symbol = identity_symbol or symbol
        self.tick = tick_size
        self.result = EngineResult(symbol=symbol)
        self.s15 = Structure15()
        self.s1h = Structure1h()
        self.a = SetupA()
        self.b = SetupB()
        self._funnel_seen: set[tuple[str, str, str]] = set()
        self._plan_ids: set[str] = set()
        self._pending_plans: list[Plan] = []
        self._plan_sequence = 0

    def _event(self, index: int, bar: Candle, event_type: str, entity_id: str, *, event_time: datetime | None = None, available_time: datetime | None = None, **values: Any) -> None:
        self.result.events.append(
            ResearchEvent(
                symbol=self.symbol,
                bar_index=index,
                event_time=event_time or bar.timestamp_close,
                available_time=available_time or bar.timestamp_close,
                decision_time=bar.timestamp_close,
                event_type=event_type,
                entity_id=entity_id,
                config_fingerprint=self.config.fingerprint,
                values=values,
            )
        )

    def _stage(self, setup: str, setup_id: str, stage: str, index: int, bar: Candle) -> None:
        if not setup_id:
            return
        key = (setup, setup_id, stage)
        if key in self._funnel_seen:
            return
        self._funnel_seen.add(key)
        counter = (setup, stage)
        self.result.funnel[counter] = self.result.funnel.get(counter, 0) + 1
        event_type = f"{setup}_{stage}"
        self._event(index, bar, event_type, setup_id)

    def _terminal(self, setup: str, setup_id: str, direction: Direction, reason: str, index: int, bar: Candle) -> None:
        state = self.s15.directional_state.name
        key = (self.symbol, setup, reason, int(direction), state, f"{bar.timestamp_close.year}-Q{(bar.timestamp_close.month - 1) // 3 + 1}")
        self.result.terminal_reasons[key] = self.result.terminal_reasons.get(key, 0) + 1
        self._event(index, bar, f"{setup}_TERMINAL", setup_id or "NONE", reason=reason, direction=int(direction), regime=state)

    def _process_15(self, publication: HtfPublication, index: int, bar: Candle) -> None:
        s = self.s15
        s.latest_de = publication.de
        s.latest_close = publication.candle.close
        s.latest_publication_time = publication.candle.timestamp_close
        self._event(index, bar, "15M_PUBLISH", str(publication.candle.close_ms), event_time=publication.candle.timestamp_close, available_time=publication.candle.timestamp_close, close=publication.candle.close, de=publication.de)
        consumed_highs = [(level_id, price) for level_id, price in s.active_highs.items() if publication.candle.close > price + self.tick]
        consumed_lows = [(level_id, price) for level_id, price in s.active_lows.items() if publication.candle.close < price - self.tick]
        bull_bos = bool(consumed_highs)
        bear_bos = bool(consumed_lows)
        bull_id = max((item[0] for item in consumed_highs), default=None)
        bear_id = max((item[0] for item in consumed_lows), default=None)
        for level_id, _ in consumed_highs:
            del s.active_highs[level_id]
        for level_id, _ in consumed_lows:
            del s.active_lows[level_id]
        if bull_bos:
            s.latest_bull_bos_id = bull_id
            self._event(index, bar, "BULL_BOS", str(bull_id), event_time=publication.candle.timestamp_close, level=dict(consumed_highs)[bull_id])
        if bear_bos:
            s.latest_bear_bos_id = bear_id
            self._event(index, bar, "BEAR_BOS", str(bear_id), event_time=publication.candle.timestamp_close, level=dict(consumed_lows)[bear_id])

        if publication.pivot_high is not None and publication.pivot_low is not None:
            pass
        elif publication.pivot_high is not None and publication.pivot_high_event_time is not None:
            new_id = publication.pivot_high_event_time * 2 + 1
            if s.last_swing_type == 1:
                if s.last_high is not None and publication.pivot_high > s.last_high + self.tick:
                    if s.last_high_id is not None:
                        s.active_highs.pop(s.last_high_id, None)
                    s.last_high = publication.pivot_high
                    s.last_high_id = new_id
                    s.last_high_class = 0 if s.previous_high is None else 1 if publication.pivot_high > s.previous_high + self.tick else -1 if publication.pivot_high < s.previous_high - self.tick else 0
                    s.active_highs[new_id] = publication.pivot_high
                    self._event(index, bar, "PIVOT_HIGH_ACCEPTED", str(new_id), event_time=datetime.fromtimestamp(publication.pivot_high_event_time / 1000, tz=bar.timestamp_close.tzinfo), available_time=publication.candle.timestamp_close, price=publication.pivot_high, replacement=True)
            else:
                s.previous_high = s.last_high
                s.last_high = publication.pivot_high
                s.last_high_id = new_id
                s.last_high_class = 0 if s.previous_high is None else 1 if publication.pivot_high > s.previous_high + self.tick else -1 if publication.pivot_high < s.previous_high - self.tick else 0
                s.last_swing_type = 1
                s.accepted_high_count += 1
                s.active_highs[new_id] = publication.pivot_high
                self._event(index, bar, "PIVOT_HIGH_ACCEPTED", str(new_id), event_time=datetime.fromtimestamp(publication.pivot_high_event_time / 1000, tz=bar.timestamp_close.tzinfo), available_time=publication.candle.timestamp_close, price=publication.pivot_high, replacement=False)
        elif publication.pivot_low is not None and publication.pivot_low_event_time is not None:
            new_id = publication.pivot_low_event_time * 2
            if s.last_swing_type == -1:
                if s.last_low is not None and publication.pivot_low < s.last_low - self.tick:
                    if s.last_low_id is not None:
                        s.active_lows.pop(s.last_low_id, None)
                    s.last_low = publication.pivot_low
                    s.last_low_id = new_id
                    s.last_low_class = 0 if s.previous_low is None else 1 if publication.pivot_low > s.previous_low + self.tick else -1 if publication.pivot_low < s.previous_low - self.tick else 0
                    s.active_lows[new_id] = publication.pivot_low
                    self._event(index, bar, "PIVOT_LOW_ACCEPTED", str(new_id), event_time=datetime.fromtimestamp(publication.pivot_low_event_time / 1000, tz=bar.timestamp_close.tzinfo), available_time=publication.candle.timestamp_close, price=publication.pivot_low, replacement=True)
            else:
                s.previous_low = s.last_low
                s.last_low = publication.pivot_low
                s.last_low_id = new_id
                s.last_low_class = 0 if s.previous_low is None else 1 if publication.pivot_low > s.previous_low + self.tick else -1 if publication.pivot_low < s.previous_low - self.tick else 0
                s.last_swing_type = -1
                s.accepted_low_count += 1
                s.active_lows[new_id] = publication.pivot_low
                self._event(index, bar, "PIVOT_LOW_ACCEPTED", str(new_id), event_time=datetime.fromtimestamp(publication.pivot_low_event_time / 1000, tz=bar.timestamp_close.tzinfo), available_time=publication.candle.timestamp_close, price=publication.pivot_low, replacement=False)

        ready = s.accepted_high_count >= 2 and s.accepted_low_count >= 2 and publication.de is not None
        qualified_bull = bool(ready and bull_bos and s.last_low_class in (0, 1) and publication.de >= self.config.directional_efficiency_threshold)
        qualified_bear = bool(ready and bear_bos and s.last_high_class in (-1, 0) and publication.de >= self.config.directional_efficiency_threshold)
        bracketed = any(price > publication.candle.close for price in s.active_highs.values()) and any(price < publication.candle.close for price in s.active_lows.values())
        range_candidate = bool(ready and publication.de < self.config.directional_efficiency_threshold and bracketed)
        s.range_persistence_count = s.range_persistence_count + 1 if range_candidate else 0
        persistent_range = s.range_persistence_count >= self.config.range_persistence
        old = s.directional_state
        if not ready:
            s.directional_state = DirectionalState.UNCERTAIN
        elif old == DirectionalState.UNCERTAIN:
            s.directional_state = DirectionalState.UP if qualified_bull else DirectionalState.DOWN if qualified_bear else DirectionalState.RANGE if persistent_range else DirectionalState.UNCERTAIN
        elif old == DirectionalState.RANGE:
            s.directional_state = DirectionalState.UP if qualified_bull else DirectionalState.DOWN if qualified_bear else DirectionalState.RANGE
        elif old == DirectionalState.UP and bear_bos:
            s.directional_state = DirectionalState.PENDING_DOWN
            s.pending_bos_id = bear_id
        elif old == DirectionalState.DOWN and bull_bos:
            s.directional_state = DirectionalState.PENDING_UP
            s.pending_bos_id = bull_id
        elif old == DirectionalState.PENDING_DOWN:
            if qualified_bull:
                s.directional_state = DirectionalState.UP
                s.pending_bos_id = None
            elif bear_bos and s.pending_bos_id is not None and bear_id is not None and bear_id > s.pending_bos_id and s.last_high_class in (-1, 0) and publication.de >= self.config.directional_efficiency_threshold:
                s.directional_state = DirectionalState.DOWN
                s.pending_bos_id = None
            elif persistent_range:
                s.directional_state = DirectionalState.RANGE
                s.pending_bos_id = None
        elif old == DirectionalState.PENDING_UP:
            if qualified_bear:
                s.directional_state = DirectionalState.DOWN
                s.pending_bos_id = None
            elif bull_bos and s.pending_bos_id is not None and bull_id is not None and bull_id > s.pending_bos_id and s.last_low_class in (0, 1) and publication.de >= self.config.directional_efficiency_threshold:
                s.directional_state = DirectionalState.UP
                s.pending_bos_id = None
            elif persistent_range:
                s.directional_state = DirectionalState.RANGE
                s.pending_bos_id = None
        if s.directional_state != old:
            s.regime_epoch += 1
            self._event(index, bar, "STATE_CHANGE", str(s.regime_epoch), event_time=publication.candle.timestamp_close, old=old.name, new=s.directional_state.name, bull_bos_id=bull_id, bear_bos_id=bear_id, pending_bos_id=s.pending_bos_id, de=publication.de)
            s.range_persistence_count = 0

    def _process_1h(self, publication: HtfPublication, index: int, bar: Candle) -> None:
        s = self.s1h
        s.latest_publication_time = publication.candle.timestamp_close
        self._event(index, bar, "1H_PUBLISH", str(publication.candle.close_ms), event_time=publication.candle.timestamp_close, available_time=publication.candle.timestamp_close, close=publication.candle.close)
        bull = any(publication.candle.close > price + self.tick for price in s.active_highs.values())
        bear = any(publication.candle.close < price - self.tick for price in s.active_lows.values())
        s.active_highs = {level_id: price for level_id, price in s.active_highs.items() if not publication.candle.close > price + self.tick}
        s.active_lows = {level_id: price for level_id, price in s.active_lows.items() if not publication.candle.close < price - self.tick}
        if not (publication.pivot_high is not None and publication.pivot_low is not None):
            if publication.pivot_high is not None and publication.pivot_high_event_time is not None:
                new_id = publication.pivot_high_event_time * 2 + 1
                if s.last_swing_type == 1:
                    if s.last_high is not None and publication.pivot_high > s.last_high + self.tick:
                        if s.last_high_id is not None:
                            s.active_highs.pop(s.last_high_id, None)
                        s.last_high, s.last_high_id = publication.pivot_high, new_id
                        s.active_highs[new_id] = publication.pivot_high
                else:
                    s.last_high, s.last_high_id, s.last_swing_type = publication.pivot_high, new_id, 1
                    s.active_highs[new_id] = publication.pivot_high
            if publication.pivot_low is not None and publication.pivot_low_event_time is not None:
                new_id = publication.pivot_low_event_time * 2
                if s.last_swing_type == -1:
                    if s.last_low is not None and publication.pivot_low < s.last_low - self.tick:
                        if s.last_low_id is not None:
                            s.active_lows.pop(s.last_low_id, None)
                        s.last_low, s.last_low_id = publication.pivot_low, new_id
                        s.active_lows[new_id] = publication.pivot_low
                else:
                    s.last_low, s.last_low_id, s.last_swing_type = publication.pivot_low, new_id, -1
                    s.active_lows[new_id] = publication.pivot_low
        if bull and not bear:
            s.latest_bos_direction = Direction.LONG
        elif bear and not bull:
            s.latest_bos_direction = Direction.SHORT

    def _volatility_state(self, ratio: float | None) -> VolatilityState:
        if ratio is None:
            return VolatilityState.UNAVAILABLE
        if ratio <= self.config.volatility_compressed_max:
            return VolatilityState.COMPRESSED
        if ratio < self.config.volatility_normal_max_exclusive:
            return VolatilityState.NORMAL
        if ratio < self.config.volatility_expanding_max_exclusive:
            return VolatilityState.EXPANDING
        return VolatilityState.EXTREME

    def _context_vote(self, direction: Direction) -> int:
        return 0 if self.s1h.latest_bos_direction == Direction.NONE else 1 if self.s1h.latest_bos_direction == direction else -1

    def _candidate(self, setup: str, direction: Direction, entry: float, stop: float, target: float, target_id: int, participation: int, previous_atr: float, bar: Candle, creation_bar: int, creation_time: datetime, armed_bar: int | None, armed_time: datetime | None, plan_id: str) -> Candidate:
        geometry = cost_geometry(direction, entry, stop, target, self.config.entry_cost_rate, self.config.exit_cost_rate)
        momentum = momentum_vote(direction, bar.open, bar.close, previous_atr, self.config.displacement_minimum, self.tick)
        context = self._context_vote(direction)
        return Candidate(setup, plan_id, direction, entry, stop, target, target_id, geometry, momentum, participation, context, strong_quality(momentum, participation, context), creation_bar, creation_time, armed_bar, armed_time)

    def _evaluate_outcomes(self, index: int, bar: Candle) -> None:
        remaining: list[Plan] = []
        for plan in self._pending_plans:
            if index <= plan.plan_bar:
                remaining.append(plan)
                continue
            target = bar.high >= plan.target if plan.direction == Direction.LONG else bar.low <= plan.target
            stop = bar.low <= plan.stop if plan.direction == Direction.LONG else bar.high >= plan.stop
            status = OutcomeStatus.AMBIGUOUS if target and stop else OutcomeStatus.TARGET if target else OutcomeStatus.STOP if stop else OutcomeStatus.EXPIRED if index >= plan.plan_bar + self.config.outcome_horizon_bars else OutcomeStatus.PENDING
            if status == OutcomeStatus.PENDING:
                remaining.append(plan)
                continue
            outcome = Outcome(plan.plan_id, self.symbol, status, index, bar.timestamp_close, index - plan.plan_bar, plan.net_rr)
            self.result.outcomes.append(outcome)
            self._event(index, bar, f"OUTCOME_{status.value}", plan.plan_id, bars_to_outcome=outcome.bars_to_outcome)
        self._pending_plans = remaining

    def _register(self, candidate: Candidate, index: int, bar: Candle, volatility: VolatilityState) -> None:
        if candidate.plan_id in self._plan_ids:
            self.result.duplicate_plan_ids += 1
            return
        self._plan_ids.add(candidate.plan_id)
        self._plan_sequence += 1
        plan = Plan(
            sequence=self._plan_sequence,
            plan_id=candidate.plan_id,
            symbol=self.symbol,
            setup=candidate.setup,
            direction=candidate.direction,
            quality="STRONG" if candidate.strong else "VALID",
            creation_bar=candidate.creation_bar,
            creation_time=candidate.creation_time,
            armed_bar=candidate.armed_bar,
            armed_time=candidate.armed_time,
            plan_bar=index,
            plan_time=bar.timestamp_close,
            entry=candidate.entry,
            stop=candidate.stop,
            target=candidate.target,
            target_id=candidate.target_id,
            gross_reward=candidate.geometry.gross_reward,
            gross_risk=candidate.geometry.gross_risk,
            net_reward=candidate.geometry.net_reward,
            net_risk=candidate.geometry.net_risk,
            net_rr=candidate.geometry.net_rr,
            momentum_vote=candidate.momentum,
            participation_vote=candidate.participation,
            context_vote=candidate.context,
            directional_state=self.s15.directional_state,
            volatility_state=volatility,
            regime_epoch=self.s15.regime_epoch,
            config_fingerprint=self.config.fingerprint,
        )
        self.result.plans.append(plan)
        self._pending_plans.append(plan)
        funnel_identity = candidate.plan_id if candidate.setup == "A" else self.b.range_id
        self._stage(candidate.setup, funnel_identity, "PLAN", index, bar)
        self._stage(candidate.setup, funnel_identity, "REGISTERED", index, bar)
        self._event(index, bar, "PLAN_SELECTED", candidate.plan_id, setup=candidate.setup, net_rr=plan.net_rr)
        self._event(index, bar, "PLAN_REGISTERED", candidate.plan_id, setup=candidate.setup, net_rr=plan.net_rr)

    def _step_setups(self, index: int, bar: Candle, previous_atr: float | None, volatility: VolatilityState, shock: bool, micro_upper: float | None, micro_lower: float | None, rvol: float | None) -> list[Candidate]:
        candidates: list[Candidate] = []
        ready = previous_atr is not None and previous_atr > self.tick
        long_db = (bar.close - bar.open) / previous_atr if ready else None
        short_db = (bar.open - bar.close) / previous_atr if ready else None
        bull_micro = ready and micro_upper is not None and bar.close > micro_upper + self.tick
        bear_micro = ready and micro_lower is not None and bar.close < micro_lower - self.tick
        a = self.a
        b = self.b
        if a.state in (SetupState.PLAN, SetupState.TERMINAL) and a.terminal_bar is not None and index > a.terminal_bar:
            a.state = SetupState.IDLE
        if b.state in (SetupState.PLAN, SetupState.TERMINAL) and b.terminal_bar is not None and index > b.terminal_bar:
            b.state = SetupState.IDLE

        if a.state in (SetupState.WATCH, SetupState.ARMED):
            assert None not in (a.origin, a.target, a.target_id, a.creation_bar)
            target_active = a.target_id in (self.s15.active_highs if a.direction == Direction.LONG else self.s15.active_lows)
            origin_breached = bar.low <= a.origin if a.direction == Direction.LONG else bar.high >= a.origin
            target_touched = bar.high >= a.target if a.direction == Direction.LONG else bar.low <= a.target
            state_lost = self.s15.directional_state != (DirectionalState.UP if a.direction == Direction.LONG else DirectionalState.DOWN)
            safety_invalid = shock or volatility == VolatilityState.EXTREME or not ready
            ttl = index - a.creation_bar > self.config.setup_ttl_bars
            reason: str | None = None
            if origin_breached or state_lost or safety_invalid or not target_active:
                reason = "ORIGIN_BREACHED" if origin_breached else "REGIME_LOST" if state_lost else "SHOCK" if shock else "EXTREME_VOL" if volatility == VolatilityState.EXTREME else "DATA_NOT_READY" if not ready else "TARGET_DEACTIVATED"
            elif target_touched:
                reason = "TARGET_CONSUMED"
            elif ttl:
                reason = "RESUMPTION_NOT_FOUND" if a.armed_bar is not None else "PULLBACK_NOT_FOUND" if a.pullback_start_bar is None else "RECLAIM_NOT_FOUND"
            if reason:
                a.state, a.terminal_bar = SetupState.TERMINAL, index
                self._terminal("A", a.setup_id, a.direction, reason, index, bar)
            elif a.state == SetupState.WATCH:
                level_touched = bar.low <= a.broken_level if a.direction == Direction.LONG else bar.high >= a.broken_level
                if a.pullback_start_bar is None and level_touched:
                    a.pullback_start_bar = index
                    a.pullback_extreme = bar.low if a.direction == Direction.LONG else bar.high
                    a.resumption_anchor = bar.high if a.direction == Direction.LONG else bar.low
                    self._stage("A", a.setup_id, "PULLBACK", index, bar)
                elif a.pullback_start_bar is not None:
                    a.pullback_extreme = min(a.pullback_extreme, bar.low) if a.direction == Direction.LONG else max(a.pullback_extreme, bar.high)
                    a.resumption_anchor = max(a.resumption_anchor, bar.high) if a.direction == Direction.LONG else min(a.resumption_anchor, bar.low)
                if a.pullback_start_bar is not None:
                    reclaimed = bar.close > a.broken_level if a.direction == Direction.LONG else bar.close < a.broken_level
                    if reclaimed:
                        a.state, a.armed_bar, a.armed_time = SetupState.ARMED, index, bar.timestamp_close
                        self._stage("A", a.setup_id, "RECLAIM", index, bar)
                        self._stage("A", a.setup_id, "ARMED", index, bar)
            else:
                a.pullback_extreme = min(a.pullback_extreme, bar.low) if a.direction == Direction.LONG else max(a.pullback_extreme, bar.high)
                resumption = index > a.armed_bar and a.resumption_anchor is not None and (bar.close > a.resumption_anchor + self.tick if a.direction == Direction.LONG else bar.close < a.resumption_anchor - self.tick)
                if resumption:
                    self._stage("A", a.setup_id, "TRIGGER", index, bar)
                    stop = a.pullback_extreme - self.tick if a.direction == Direction.LONG else a.pullback_extreme + self.tick
                    consumed = bar.high >= a.target if a.direction == Direction.LONG else bar.low <= a.target
                    stop_valid = stop < bar.close if a.direction == Direction.LONG else bar.close < stop
                    target_valid = bar.close < a.target if a.direction == Direction.LONG else a.target < bar.close
                    geometry_valid = stop_valid and target_valid
                    geometry = cost_geometry(a.direction, bar.close, stop, a.target, self.config.entry_cost_rate, self.config.exit_cost_rate)
                    if stop_valid:
                        self._stage("A", a.setup_id, "STOP_VALID", index, bar)
                    if target_valid:
                        self._stage("A", a.setup_id, "TARGET_VALID", index, bar)
                    if geometry_valid:
                        self._stage("A", a.setup_id, "GEOMETRY_VALID", index, bar)
                    if geometry.net_rr is not None:
                        self._stage("A", a.setup_id, "RR_EVALUATED", index, bar)
                    self._event(index, bar, "A_RR_EVALUATED", a.setup_id, net_rr=geometry.net_rr, gross_reward=geometry.gross_reward, gross_risk=geometry.gross_risk)
                    rr_pass = geometry.net_rr is not None and geometry.net_reward > 0 and geometry.net_risk > 0 and geometry.net_rr >= self.config.minimum_net_rr
                    if rr_pass:
                        self._stage("A", a.setup_id, "RR_PASS", index, bar)
                    if not consumed and geometry_valid and rr_pass:
                        candidate = self._candidate("A", a.direction, bar.close, stop, a.target, a.target_id, a.participation_vote, previous_atr, bar, a.creation_bar, a.creation_time, a.armed_bar, a.armed_time, a.setup_id)
                        candidates.append(candidate)
                        self._stage("A", a.setup_id, "PLAN_CANDIDATE", index, bar)
                    else:
                        a.state, a.terminal_bar = SetupState.TERMINAL, index
                        reason = "TARGET_CONSUMED" if consumed else "GEOMETRY_INVALID" if not geometry_valid or geometry.net_rr is None or geometry.net_reward <= 0 or geometry.net_risk <= 0 else "RR_TOO_LOW"
                        self._terminal("A", a.setup_id, a.direction, reason, index, bar)
                else:
                    a.resumption_anchor = max(a.resumption_anchor, bar.high) if a.direction == Direction.LONG else min(a.resumption_anchor, bar.low)

        if a.state == SetupState.IDLE and ready and not shock and volatility in (VolatilityState.NORMAL, VolatilityState.EXPANDING):
            long_creation = self.s15.directional_state == DirectionalState.UP and bull_micro and long_db >= self.config.displacement_minimum
            short_creation = self.s15.directional_state == DirectionalState.DOWN and bear_micro and short_db >= self.config.displacement_minimum
            if long_creation or short_creation:
                direction = Direction.LONG if long_creation else Direction.SHORT
                target, target_id = nearest_target(direction, bar.close, self.s15.active_highs, self.s15.active_lows)
                if target is not None and target_id is not None:
                    consumed = bar.high >= target if direction == Direction.LONG else bar.low <= target
                    if consumed:
                        a.state, a.terminal_bar = SetupState.TERMINAL, index
                        self._terminal("A", "", direction, "TARGET_CONSUMED", index, bar)
                    else:
                        broken = micro_upper if direction == Direction.LONG else micro_lower
                        origin = min(micro_lower, bar.low) if direction == Direction.LONG else max(micro_upper, bar.high)
                        anchor_time = int(self._bars[index - 1].timestamp_close.timestamp() * 1000)
                        setup_id = f"A|{self.identity_symbol}|5|{int(direction)}|{bar.close_ms}|{self.s15.regime_epoch}|M|{anchor_time}|{pine_round_positive(broken / self.tick)}|T|{target_id}"
                        self.a = a = SetupA(
                            state=SetupState.WATCH,
                            direction=direction,
                            creation_bar=index,
                            creation_time=bar.timestamp_close,
                            regime_epoch=self.s15.regime_epoch,
                            broken_level=broken,
                            origin=origin,
                            frozen_atr=previous_atr,
                            target=target,
                            target_id=target_id,
                            participation_vote=vote(rvol, self.config.relative_volume_positive, self.config.relative_volume_negative),
                            setup_id=setup_id,
                        )
                        self._stage("A", setup_id, "CREATED", index, bar)

        if b.state == SetupState.WATCH:
            ttl = index - b.range_creation_bar > self.config.setup_ttl_bars
            long_permission = self.s15.directional_state in (DirectionalState.UP, DirectionalState.RANGE)
            short_permission = self.s15.directional_state in (DirectionalState.DOWN, DirectionalState.RANGE)
            long_breakout = long_permission and bar.close > b.range_high + self.tick and long_db >= self.config.displacement_minimum and volatility in (VolatilityState.NORMAL, VolatilityState.EXPANDING) and not shock
            short_breakout = short_permission and bar.close < b.range_low - self.tick and short_db >= self.config.displacement_minimum and volatility in (VolatilityState.NORMAL, VolatilityState.EXPANDING) and not shock
            if ttl:
                b.state, b.terminal_bar = SetupState.TERMINAL, index
                self._terminal("B", b.range_id, Direction.NONE, "BREAKOUT_NOT_FOUND", index, bar)
            elif long_breakout or short_breakout:
                direction = Direction.LONG if long_breakout else Direction.SHORT
                self._stage("B", b.range_id, "BREAKOUT_QUALIFIED", index, bar)
                target, target_id = nearest_target(direction, bar.close, self.s15.active_highs, self.s15.active_lows)
                if target is None or target_id is None:
                    b.state, b.terminal_bar = SetupState.TERMINAL, index
                    self._terminal("B", b.range_id, direction, "NO_CAUSAL_TARGET", index, bar)
                elif (bar.high >= target if direction == Direction.LONG else bar.low <= target):
                    b.state, b.terminal_bar = SetupState.TERMINAL, index
                    self._terminal("B", b.range_id, direction, "TARGET_CONSUMED", index, bar)
                else:
                    boundary = b.range_high if direction == Direction.LONG else b.range_low
                    b.state, b.direction, b.breakout_bar, b.breakout_time = SetupState.ARMED, direction, index, bar.timestamp_close
                    b.breakout_atr = previous_atr
                    b.zone_low, b.zone_high = boundary - self.config.retest_tolerance_atr * previous_atr, boundary + self.config.retest_tolerance_atr * previous_atr
                    b.target, b.target_id, b.retest_seen, b.retest_extreme = target, target_id, False, None
                    b.participation_vote = vote(rvol, self.config.relative_volume_positive, self.config.relative_volume_negative)
                    b.setup_id = f"B|{self.identity_symbol}|5|{int(direction)}|{bar.close_ms}|{self.s15.regime_epoch}|{b.range_id}|{target_id}"
                    self._stage("B", b.range_id, "ARMED", index, bar)
        elif b.state == SetupState.ARMED:
            target_active = b.target_id in (self.s15.active_highs if b.direction == Direction.LONG else self.s15.active_lows)
            failed = bar.close <= b.range_low if b.direction == Direction.LONG else bar.close >= b.range_high
            target_touched = bar.high >= b.target if b.direction == Direction.LONG else bar.low <= b.target
            invalid_state = self.s15.directional_state in (DirectionalState.UNCERTAIN, DirectionalState.PENDING_UP, DirectionalState.PENDING_DOWN)
            permission_lost = self.s15.directional_state not in ((DirectionalState.UP, DirectionalState.RANGE) if b.direction == Direction.LONG else (DirectionalState.DOWN, DirectionalState.RANGE))
            safety = shock or volatility == VolatilityState.EXTREME or not ready or invalid_state or permission_lost
            ttl = index - b.breakout_bar > self.config.setup_ttl_bars
            reason = "RANGE_FAILED" if failed else "TARGET_CONSUMED" if target_touched else "SHOCK" if shock else "EXTREME_VOL" if volatility == VolatilityState.EXTREME else "DATA_NOT_READY" if not ready else "REGIME_LOST" if invalid_state or permission_lost else "TARGET_DEACTIVATED" if not target_active else "RETEST_NOT_CONFIRMED" if ttl and b.retest_seen else "RETEST_NOT_FOUND" if ttl else None
            if reason:
                b.state, b.terminal_bar = SetupState.TERMINAL, index
                self._terminal("B", b.setup_id, b.direction, reason, index, bar)
            else:
                intersection = bar.high >= b.zone_low and bar.low <= b.zone_high
                if intersection:
                    if not b.retest_seen:
                        self._stage("B", b.range_id, "RETEST", index, bar)
                    b.retest_seen = True
                    b.retest_extreme = (bar.low if b.direction == Direction.LONG else bar.high) if b.retest_extreme is None else min(b.retest_extreme, bar.low) if b.direction == Direction.LONG else max(b.retest_extreme, bar.high)
                elif b.retest_seen:
                    b.retest_extreme = min(b.retest_extreme, bar.low) if b.direction == Direction.LONG else max(b.retest_extreme, bar.high)
                confirmed = b.retest_seen and (bar.close > b.range_high and bar.close > bar.open if b.direction == Direction.LONG else bar.close < b.range_low and bar.close < bar.open)
                if confirmed:
                    self._stage("B", b.range_id, "CONFIRM", index, bar)
                    stop = b.retest_extreme - self.tick if b.direction == Direction.LONG else b.retest_extreme + self.tick
                    consumed = bar.high >= b.target if b.direction == Direction.LONG else bar.low <= b.target
                    stop_valid = stop < bar.close if b.direction == Direction.LONG else bar.close < stop
                    target_valid = bar.close < b.target if b.direction == Direction.LONG else b.target < bar.close
                    geometry_valid = stop_valid and target_valid
                    geometry = cost_geometry(b.direction, bar.close, stop, b.target, self.config.entry_cost_rate, self.config.exit_cost_rate)
                    if stop_valid:
                        self._stage("B", b.range_id, "STOP_VALID", index, bar)
                    if target_valid:
                        self._stage("B", b.range_id, "TARGET_VALID", index, bar)
                    if geometry_valid:
                        self._stage("B", b.range_id, "GEOMETRY_VALID", index, bar)
                    if geometry.net_rr is not None:
                        self._stage("B", b.range_id, "RR_EVALUATED", index, bar)
                    self._event(index, bar, "B_RR_EVALUATED", b.setup_id, net_rr=geometry.net_rr, gross_reward=geometry.gross_reward, gross_risk=geometry.gross_risk)
                    rr_pass = geometry.net_rr is not None and geometry.net_reward > 0 and geometry.net_risk > 0 and geometry.net_rr >= self.config.minimum_net_rr
                    if rr_pass:
                        self._stage("B", b.range_id, "RR_PASS", index, bar)
                    if not consumed and geometry_valid and rr_pass:
                        candidate = self._candidate("B", b.direction, bar.close, stop, b.target, b.target_id, b.participation_vote, previous_atr, bar, b.range_creation_bar, b.range_creation_time, b.breakout_bar, b.breakout_time, b.setup_id)
                        candidates.append(candidate)
                        self._stage("B", b.range_id, "PLAN_CANDIDATE", index, bar)
                    else:
                        b.state, b.terminal_bar = SetupState.TERMINAL, index
                        reason = "TARGET_CONSUMED" if consumed else "GEOMETRY_INVALID" if not geometry_valid or geometry.net_rr is None or geometry.net_reward <= 0 or geometry.net_risk <= 0 else "RR_TOO_LOW"
                        self._terminal("B", b.setup_id, b.direction, reason, index, bar)

        if b.state == SetupState.IDLE and ready and volatility == VolatilityState.COMPRESSED and index >= self.config.range_age:
            window = self._bars[index - self.config.range_age + 1 : index + 1]
            high, low = max(item.high for item in window), min(item.low for item in window)
            if high > low:
                range_id = f"R|{self.identity_symbol}|5|{bar.close_ms}|{pine_round_positive(high / self.tick)}|{pine_round_positive(low / self.tick)}"
                self.b = SetupB(
                    state=SetupState.WATCH,
                    range_creation_bar=index,
                    range_creation_time=bar.timestamp_close,
                    range_high=high,
                    range_low=low,
                    range_atr=previous_atr,
                    range_id=range_id,
                )
                self._stage("B", range_id, "RANGE_FROZEN", index, bar)
        return candidates

    def run(self, candles: Sequence[Candle]) -> EngineResult:
        self._bars = list(candles)
        if not candles:
            return self.result
        if any(candle.symbol != self.symbol or candle.timeframe != "5m" for candle in candles):
            raise ValueError("engine input must contain one symbol of canonical 5m bars")
        if any(candle.timestamp_open.second != 0 or candle.timestamp_open.microsecond != 0 or candle.timestamp_open.minute % self.config.execution_timeframe_minutes != 0 for candle in candles):
            raise ValueError("engine input must be UTC-aligned to 5m boundaries")
        if any(candles[index].timestamp_open <= candles[index - 1].timestamp_open for index in range(1, len(candles))):
            raise ValueError("candles must be strictly increasing")
        if any(candles[index].timestamp_open != candles[index - 1].timestamp_close for index in range(1, len(candles))):
            raise ValueError("engine input contains missing or overlapping 5m bars")
        tr_values = [true_range(candle, candles[index - 1].close if index else None) for index, candle in enumerate(candles)]
        atr_fast = pine_rma(tr_values, self.config.atr_fast_length)
        atr_slow = pine_rma(tr_values, self.config.atr_slow_length)
        rvol = prior_rvol([candle.volume for candle in candles], self.config.relative_volume_lookback)
        publications15 = build_htf_publications(candles, 15, self.config, self.tick)
        publications1h = build_htf_publications(candles, 60, self.config, self.tick)
        for index, bar in enumerate(candles):
            self._evaluate_outcomes(index, bar)
            if bar.timestamp_open in publications15:
                self._process_15(publications15[bar.timestamp_open], index, bar)
            if bar.timestamp_open in publications1h:
                self._process_1h(publications1h[bar.timestamp_open], index, bar)
            previous_atr = atr_fast[index - 1] if index else None
            ratio = atr_fast[index] / atr_slow[index] if atr_fast[index] is not None and atr_slow[index] is not None and atr_slow[index] > 0 else None
            volatility = self._volatility_state(ratio)
            shock = previous_atr is not None and previous_atr > self.tick and tr_values[index] is not None and tr_values[index] / previous_atr >= self.config.shock_ratio
            micro_upper = max(item.high for item in candles[index - self.config.micro_window : index]) if index >= self.config.micro_window else None
            micro_lower = min(item.low for item in candles[index - self.config.micro_window : index]) if index >= self.config.micro_window else None
            candidates = self._step_setups(index, bar, previous_atr, volatility, shock, micro_upper, micro_lower, rvol[index])
            selected, suppressed_candidates = resolve_concurrency(candidates)
            for suppressed in suppressed_candidates:
                state = self.a if suppressed.setup == "A" else self.b
                state.state, state.terminal_bar = SetupState.TERMINAL, index
                self._terminal(suppressed.setup, suppressed.plan_id, suppressed.direction, "CONCURRENT_DUPLICATE", index, bar)
            for candidate in selected:
                self._stage(candidate.setup, candidate.plan_id if candidate.setup == "A" else self.b.range_id, "SELECTED", index, bar)
                state = self.a if candidate.setup == "A" else self.b
                state.state, state.terminal_bar = SetupState.PLAN, index
                self._register(candidate, index, bar, volatility)
            nearest_active_high, nearest_active_high_id = nearest_target(Direction.LONG, bar.close, self.s15.active_highs, self.s15.active_lows)
            nearest_active_low, nearest_active_low_id = nearest_target(Direction.SHORT, bar.close, self.s15.active_highs, self.s15.active_lows)
            self.result.series.append(
                {
                    "symbol": self.symbol,
                    "bar_index": index,
                    "time_close": bar.timestamp_close.isoformat().replace("+00:00", "Z"),
                    "atr_fast": atr_fast[index],
                    "atr_slow": atr_slow[index],
                    "vr": ratio,
                    "shock": shock,
                    "micro_upper": micro_upper,
                    "micro_lower": micro_lower,
                    "long_db": (bar.close - bar.open) / previous_atr if previous_atr else None,
                    "short_db": (bar.open - bar.close) / previous_atr if previous_atr else None,
                    "rvol": rvol[index],
                    "s15_de": self.s15.latest_de,
                    "s15_publication_time": self.s15.latest_publication_time.isoformat().replace("+00:00", "Z") if self.s15.latest_publication_time else None,
                    "s1h_publication_time": self.s1h.latest_publication_time.isoformat().replace("+00:00", "Z") if self.s1h.latest_publication_time else None,
                    "last_15m_high": self.s15.last_high,
                    "last_15m_high_id": self.s15.last_high_id,
                    "last_15m_high_class": self.s15.last_high_class,
                    "last_15m_low": self.s15.last_low,
                    "last_15m_low_id": self.s15.last_low_id,
                    "last_15m_low_class": self.s15.last_low_class,
                    "active_15m_highs": ";".join(f"{level_id}:{price:.12g}" for level_id, price in sorted(self.s15.active_highs.items())),
                    "active_15m_lows": ";".join(f"{level_id}:{price:.12g}" for level_id, price in sorted(self.s15.active_lows.items())),
                    "s15_close": self.s15.latest_close,
                    "nearest_active_high": nearest_active_high,
                    "nearest_active_high_id": nearest_active_high_id,
                    "nearest_active_low": nearest_active_low,
                    "nearest_active_low_id": nearest_active_low_id,
                    "active_high_count": len(self.s15.active_highs),
                    "active_low_count": len(self.s15.active_lows),
                    "latest_bull_bos_id": self.s15.latest_bull_bos_id,
                    "latest_bear_bos_id": self.s15.latest_bear_bos_id,
                    "pending_bos_id": self.s15.pending_bos_id,
                    "accepted_high_count": self.s15.accepted_high_count,
                    "accepted_low_count": self.s15.accepted_low_count,
                    "range_persistence_count": self.s15.range_persistence_count,
                    "directional_state": self.s15.directional_state.name,
                    "regime_epoch": self.s15.regime_epoch,
                    "volatility_state": volatility.name,
                    "context": self.s1h.latest_bos_direction.name,
                    "setup_a_state": self.a.state.name,
                    "setup_a_id": self.a.setup_id,
                    "setup_a_direction": int(self.a.direction),
                    "setup_a_target_id": self.a.target_id,
                    "setup_a_creation_bar": self.a.creation_bar,
                    "setup_a_armed_bar": self.a.armed_bar,
                    "setup_b_state": self.b.state.name,
                    "setup_b_id": self.b.setup_id or self.b.range_id,
                    "setup_b_direction": int(self.b.direction),
                    "setup_b_target_id": self.b.target_id,
                    "setup_b_range_creation_bar": self.b.range_creation_bar,
                    "previous_atr": previous_atr,
                    "data_ready": previous_atr is not None and atr_slow[index] is not None,
                }
            )
        return self.result
