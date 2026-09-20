"""Causal liquidity-aware exit-plan selection for shadow research."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from core.domain import (
    ExitPlan,
    ExitPolicy,
    FVGStatus,
    FVGType,
    FairValueGap,
    LiquidityPool,
    LiquidityType,
    PoolStatus,
    SignalSide,
    SwingPoint,
    SwingType,
    TargetLevel,
    TargetType,
    TradeSignal,
)


@dataclass(frozen=True, slots=True)
class _Candidate:
    price: float
    target_type: TargetType
    timeframe: str
    source_reference: str
    source_available_at: datetime


class LiquidityTargetSelector:
    """Build immutable targets exclusively from evidence available at `as_of`."""

    POLICY_VERSION = "liquidity-targets-v1"

    def __init__(
        self,
        *,
        min_internal_r: float = 1.0,
        min_external_r: float = 1.5,
        min_runner_r: float = 3.0,
        policy_version: str = POLICY_VERSION,
    ) -> None:
        if not 0 < min_internal_r <= min_external_r <= min_runner_r:
            raise ValueError("target R floors must be positive and ordered")
        if not policy_version:
            raise ValueError("policy_version must not be empty")
        if (
            (min_internal_r, min_external_r, min_runner_r) != (1.0, 1.5, 3.0)
            and policy_version == self.POLICY_VERSION
        ):
            raise ValueError("custom target floors require a distinct policy_version")
        self.min_internal_r = float(min_internal_r)
        self.min_external_r = float(min_external_r)
        self.min_runner_r = float(min_runner_r)
        self.policy_version = policy_version

    def select(
        self,
        signal: TradeSignal,
        *,
        swings: list[SwingPoint],
        pools: list[LiquidityPool],
        fvgs: list[FairValueGap],
        htf_swings: list[SwingPoint] | None = None,
        policy: ExitPolicy = ExitPolicy.VARIANT_B,
        shadow: bool = True,
        as_of: datetime | None = None,
    ) -> ExitPlan:
        decision_time = as_of or signal.created_at
        if decision_time != signal.created_at:
            raise ValueError("exit plan must be frozen at signal creation time")
        if policy is ExitPolicy.BASELINE:
            return self._baseline(signal, shadow=shadow)
        if policy in (
            ExitPolicy.DYNAMIC_RR_EXTERNAL,
            ExitPolicy.DYNAMIC_RR_HTF,
        ):
            return self._dynamic_rr(
                signal,
                pools=pools,
                htf_swings=htf_swings or [],
                policy=policy,
                shadow=shadow,
                as_of=decision_time,
            )

        external = self._nearest(
            signal,
            self._external_candidates(signal, pools, decision_time),
            minimum_r=self.min_external_r,
        )
        tp2 = external or self._legacy_candidate(signal)
        internal = self._nearest(
            signal,
            self._internal_candidates(signal, swings, fvgs, decision_time),
            minimum_r=self.min_internal_r,
            before=tp2.price,
        )
        if internal is None:
            fallback_price = self._price_at_r(signal, 1.5)
            if self._strictly_before(signal, fallback_price, tp2.price):
                internal = _Candidate(
                    fallback_price,
                    TargetType.FIXED_R_FALLBACK,
                    signal.timeframe,
                    "fixed:1.5R",
                    signal.created_at,
                )

        candidates = [item for item in (internal, tp2) if item is not None]
        runner = None
        if policy is ExitPolicy.VARIANT_B:
            runner = self._nearest(
                signal,
                self._htf_candidates(signal, htf_swings or [], decision_time),
                minimum_r=self.min_runner_r,
                after=tp2.price,
            )
            if runner is not None:
                candidates.append(runner)

        candidates = self._deduplicate_in_price_order(signal, candidates)
        fractions = self._fractions(len(candidates), runner is not None)
        targets = tuple(
            self._target(signal, candidate, fraction)
            for candidate, fraction in zip(candidates, fractions)
        )
        return ExitPlan(
            symbol=signal.symbol,
            timeframe=signal.timeframe,
            side=signal.side,
            entry_price=signal.entry_price,
            stop_loss=signal.stop_loss,
            created_at=signal.created_at,
            targets=targets,
            policy=policy,
            policy_version=self.policy_version,
            shadow=shadow,
        )

    def _dynamic_rr(
        self,
        signal: TradeSignal,
        *,
        pools: list[LiquidityPool],
        htf_swings: list[SwingPoint],
        policy: ExitPolicy,
        shadow: bool,
        as_of: datetime,
    ) -> ExitPlan:
        """Extend, but never shorten, the frozen structural reward path."""
        structural = self._legacy_candidate(signal)
        external = self._nearest(
            signal,
            self._external_candidates(signal, pools, as_of),
            minimum_r=self.min_external_r,
            after=structural.price,
        )
        expanded = external or structural
        fixed = _Candidate(
            self._price_at_r(signal, 1.5),
            TargetType.FIXED_R_FALLBACK,
            signal.timeframe,
            "fixed:1.5R",
            signal.created_at,
        )
        candidates = [fixed, expanded]
        runner = None
        if policy is ExitPolicy.DYNAMIC_RR_HTF:
            runner = self._nearest(
                signal,
                self._htf_candidates(signal, htf_swings, as_of),
                minimum_r=self.min_runner_r,
                after=expanded.price,
            )
            if runner is not None:
                candidates.append(runner)
        candidates = self._deduplicate_in_price_order(signal, candidates)
        fractions = self._fractions(len(candidates), runner is not None)
        return ExitPlan(
            symbol=signal.symbol,
            timeframe=signal.timeframe,
            side=signal.side,
            entry_price=signal.entry_price,
            stop_loss=signal.stop_loss,
            created_at=signal.created_at,
            targets=tuple(
                self._target(signal, candidate, fraction)
                for candidate, fraction in zip(candidates, fractions)
            ),
            policy=policy,
            policy_version=self.policy_version,
            shadow=shadow,
        )

    def _baseline(self, signal: TradeSignal, *, shadow: bool) -> ExitPlan:
        candidates = self._deduplicate_in_price_order(
            signal,
            [
                _Candidate(
                    self._price_at_r(signal, 1.5),
                    TargetType.FIXED_R_FALLBACK,
                    signal.timeframe,
                    "fixed:1.5R",
                    signal.created_at,
                ),
                self._legacy_candidate(signal),
            ],
        )
        fractions = self._fractions(len(candidates), has_runner=False)
        return ExitPlan(
            symbol=signal.symbol,
            timeframe=signal.timeframe,
            side=signal.side,
            entry_price=signal.entry_price,
            stop_loss=signal.stop_loss,
            created_at=signal.created_at,
            targets=tuple(
                self._target(signal, candidate, fraction)
                for candidate, fraction in zip(candidates, fractions)
            ),
            policy=ExitPolicy.BASELINE,
            policy_version=self.policy_version,
            shadow=shadow,
        )

    def _internal_candidates(self, signal, swings, fvgs, as_of) -> list[_Candidate]:
        expected_swing = SwingType.SWING_HIGH if signal.side is SignalSide.BUY else SwingType.SWING_LOW
        expected_fvg = FVGType.BEARISH if signal.side is SignalSide.BUY else FVGType.BULLISH
        candidates = [
            _Candidate(
                item.price,
                TargetType.INTERNAL_SWING,
                item.timeframe,
                f"swing:{item.event_time.isoformat()}:{item.bar_index}",
                item.confirmed_at,
            )
            for item in swings
            if item.symbol == signal.symbol
            and item.swing_type is expected_swing
            and item.confirmed_at <= as_of
            and self._ahead(signal, item.price)
        ]
        for gap in fvgs:
            if (
                gap.symbol == signal.symbol
                and gap.fvg_type is expected_fvg
                and gap.created_at <= as_of
                and self._fvg_active_at(gap, as_of)
            ):
                price = gap.bottom_price if signal.side is SignalSide.BUY else gap.top_price
                if self._ahead(signal, price):
                    candidates.append(
                        _Candidate(
                            price,
                            TargetType.COUNTER_FVG,
                            gap.timeframe,
                            f"fvg:{gap.created_at.isoformat()}:{gap.bottom_price}:{gap.top_price}",
                            gap.created_at,
                        )
                    )
        return candidates

    def _external_candidates(self, signal, pools, as_of) -> list[_Candidate]:
        expected = LiquidityType.EQH if signal.side is SignalSide.BUY else LiquidityType.EQL
        return [
            _Candidate(
                pool.level_price,
                TargetType.EXTERNAL_LIQUIDITY,
                pool.timeframe,
                f"pool:{pool.pool_type.value}:{pool.created_at.isoformat()}:{pool.level_price}",
                pool.created_at,
            )
            for pool in pools
            if pool.symbol == signal.symbol
            and pool.pool_type is expected
            and pool.created_at <= as_of
            and self._pool_active_at(pool, as_of)
            and self._ahead(signal, pool.level_price)
        ]

    def _htf_candidates(self, signal, swings, as_of) -> list[_Candidate]:
        expected = SwingType.SWING_HIGH if signal.side is SignalSide.BUY else SwingType.SWING_LOW
        return [
            _Candidate(
                item.price,
                TargetType.HTF_LIQUIDITY,
                item.timeframe,
                f"htf-swing:{item.event_time.isoformat()}:{item.bar_index}",
                item.confirmed_at,
            )
            for item in swings
            if item.symbol == signal.symbol
            and item.swing_type is expected
            and item.confirmed_at <= as_of
            and self._ahead(signal, item.price)
        ]

    def _nearest(self, signal, candidates, *, minimum_r, before=None, after=None):
        eligible = []
        for item in candidates:
            if self._r(signal, item.price) < minimum_r:
                continue
            if before is not None and not self._strictly_before(signal, item.price, before):
                continue
            if after is not None and not self._strictly_before(signal, after, item.price):
                continue
            eligible.append(item)
        return min(eligible, key=lambda item: abs(item.price - signal.entry_price), default=None)

    @staticmethod
    def _fractions(count: int, has_runner: bool) -> tuple[float, ...]:
        if count == 1:
            return (1.0,)
        if count == 2:
            return (0.8, 0.2) if has_runner else (0.5, 0.5)
        return (0.4, 0.4, 0.2)

    def _target(self, signal, candidate, fraction) -> TargetLevel:
        return TargetLevel(
            price=candidate.price,
            target_type=candidate.target_type,
            timeframe=candidate.timeframe,
            allocation_fraction=fraction,
            expected_r=self._r(signal, candidate.price),
            source_reference=candidate.source_reference,
            source_available_at=candidate.source_available_at,
        )

    @staticmethod
    def _legacy_candidate(signal) -> _Candidate:
        return _Candidate(
            signal.take_profit,
            TargetType.LEGACY_TARGET_FALLBACK,
            signal.timeframe,
            "trade-signal:take_profit",
            signal.created_at,
        )

    @staticmethod
    def _price_at_r(signal, multiple):
        distance = abs(signal.entry_price - signal.stop_loss) * multiple
        return signal.entry_price + distance if signal.side is SignalSide.BUY else signal.entry_price - distance

    @staticmethod
    def _r(signal, price):
        return abs(price - signal.entry_price) / abs(signal.entry_price - signal.stop_loss)

    @staticmethod
    def _ahead(signal, price):
        return price > signal.entry_price if signal.side is SignalSide.BUY else price < signal.entry_price

    @staticmethod
    def _strictly_before(signal, first, second):
        return first < second if signal.side is SignalSide.BUY else first > second

    @staticmethod
    def _fvg_active_at(gap, as_of):
        return gap.status is not FVGStatus.FULLY_MITIGATED or (
            gap.mitigated_at is not None and gap.mitigated_at > as_of
        )

    @staticmethod
    def _pool_active_at(pool, as_of):
        return pool.status is PoolStatus.ACTIVE or (
            pool.resolved_at is not None and pool.resolved_at > as_of
        )

    @staticmethod
    def _deduplicate_in_price_order(signal, candidates):
        by_price = {}
        for candidate in candidates:
            by_price.setdefault(candidate.price, candidate)
        return sorted(
            by_price.values(),
            key=lambda item: item.price,
            reverse=signal.side is SignalSide.SELL,
        )
