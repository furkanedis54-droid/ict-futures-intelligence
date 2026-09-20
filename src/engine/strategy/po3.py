"""Closed-bar PO3 sweep, MSS, and POI confluence engine."""

from datetime import datetime, timedelta
from math import isfinite
from typing import List, Optional, Union

from core.domain import (
    AlphaQualityPolicy,
    AlphaQualityRejection,
    AlphaReason,
    Candlestick,
    EntryPolicy,
    FVGStatus,
    FVGType,
    FairValueGap,
    LiquiditySweep,
    MarketTrend,
    OBStatus,
    OBType,
    OrderBlock,
    SignalSide,
    StructureBreak,
    StructureBreakType,
    SweepType,
    TradeSignal,
)
from data.validation import DataValidator


PointOfInterest = Union[FairValueGap, OrderBlock]
MIN_RISK_REWARD = 1.5


class PO3StrategyEngine:
    """Generate pending PO3 proposals only from fully available confluence."""

    def __init__(
        self,
        *,
        min_rr: float = MIN_RISK_REWARD,
        po3_lookback: int = 20,
        entry_policy: EntryPolicy = EntryPolicy.PROXIMAL_EDGE,
        alpha_quality_policy: AlphaQualityPolicy | None = None,
    ) -> None:
        if not isfinite(min_rr) or min_rr < MIN_RISK_REWARD:
            raise ValueError(f"min_rr must be at least {MIN_RISK_REWARD}")
        if not isinstance(po3_lookback, int) or isinstance(po3_lookback, bool) or po3_lookback <= 0:
            raise ValueError("po3_lookback must be a positive integer")
        if not isinstance(entry_policy, EntryPolicy):
            raise TypeError("entry_policy must be an EntryPolicy")
        if alpha_quality_policy is not None and not isinstance(
            alpha_quality_policy, AlphaQualityPolicy
        ):
            raise TypeError("alpha_quality_policy must be an AlphaQualityPolicy")
        self._min_rr = min_rr
        self._po3_lookback = po3_lookback
        self._entry_policy = entry_policy
        self._alpha_quality_policy = alpha_quality_policy or AlphaQualityPolicy()
        self._last_raw_candidates = 0
        self._last_rr_rejected = 0
        self._last_duplicate_suppressed = 0
        self._last_raw_candidate_keys: tuple[tuple, ...] = ()
        self._last_rr_rejected_keys: tuple[tuple, ...] = ()
        self._last_alpha_rejections: tuple[AlphaQualityRejection, ...] = ()

    @property
    def last_raw_candidates(self) -> int:
        return self._last_raw_candidates

    @property
    def last_rr_rejected(self) -> int:
        return self._last_rr_rejected

    @property
    def last_raw_candidate_keys(self) -> tuple[tuple, ...]:
        return self._last_raw_candidate_keys

    @property
    def last_rr_rejected_keys(self) -> tuple[tuple, ...]:
        return self._last_rr_rejected_keys

    @property
    def last_duplicate_suppressed(self) -> int:
        return self._last_duplicate_suppressed

    @property
    def last_alpha_rejections(self) -> tuple[AlphaQualityRejection, ...]:
        return self._last_alpha_rejections

    def generate_signals(
        self,
        candles: List[Candlestick],
        sweeps: List[LiquiditySweep],
        breaks: List[StructureBreak],
        fvgs: List[FairValueGap],
        obs: List[OrderBlock],
        min_rr: Optional[float] = None,
        as_of: Optional[datetime] = None,
    ) -> List[TradeSignal]:
        self._last_raw_candidates = 0
        self._last_rr_rejected = 0
        self._last_duplicate_suppressed = 0
        self._last_raw_candidate_keys = ()
        self._last_rr_rejected_keys = ()
        self._last_alpha_rejections = ()
        alpha_rejections: dict[tuple[str, str], AlphaQualityRejection] = {}
        raw_keys: set[tuple] = set()
        rr_keys: set[tuple] = set()
        effective_min_rr = self._min_rr if min_rr is None else min_rr
        if not isfinite(effective_min_rr) or effective_min_rr < MIN_RISK_REWARD:
            raise ValueError(f"min_rr must be at least {MIN_RISK_REWARD}")
        if as_of is not None:
            self._require_utc(as_of, "as_of")

        eligible_candles = [
            candle for candle in candles
            if as_of is None or candle.available_at <= as_of
        ]
        if not eligible_candles:
            return []
        validation = DataValidator().validate_candlesticks(eligible_candles)
        if not validation.is_valid:
            raise ValueError(f"invalid candle stream: {validation.error_type}")
        if any(
            current.available_at < previous.available_at
            for previous, current in zip(eligible_candles, eligible_candles[1:])
        ):
            raise ValueError("candle availability times must be chronological")

        eligible_sweeps = [
            sweep for sweep in sweeps
            if as_of is None or sweep.confirmed_at <= as_of
        ]
        eligible_breaks = [
            item for item in breaks
            if item.break_type is StructureBreakType.MSS
            and (as_of is None or item.confirmed_at <= as_of)
        ]
        eligible_fvgs = [
            gap for gap in fvgs
            if (as_of is None or gap.created_at <= as_of)
            and self._fvg_is_active_at(gap, as_of)
        ]
        eligible_obs = [
            block for block in obs
            if (as_of is None or block.created_at <= as_of)
            and self._ob_is_active_at(block, as_of)
        ]
        self._validate_stream_identity(
            eligible_candles,
            eligible_sweeps,
            eligible_breaks,
            eligible_fvgs,
            eligible_obs,
        )

        candles_by_availability: dict[datetime, Candlestick] = {}
        for candle in eligible_candles:
            candles_by_availability[candle.available_at] = candle

        signals: List[TradeSignal] = []
        for sweep in sorted(
            eligible_sweeps,
            key=lambda event: (event.confirmed_at, event.event_time),
        ):
            sweep_rejection = self._evaluate_sweep_quality(sweep)
            if sweep_rejection is not None:
                alpha_rejections[
                    (sweep_rejection.candidate_ref, sweep_rejection.reason_code)
                ] = sweep_rejection
                continue
            side = (
                SignalSide.BUY
                if sweep.sweep_type is SweepType.SSL_SWEEP
                else SignalSide.SELL
            )
            direction = (
                MarketTrend.BULLISH
                if side is SignalSide.BUY
                else MarketTrend.BEARISH
            )
            matching_breaks = [
                item for item in eligible_breaks
                if item.direction is direction
                and item.event_time > sweep.event_time
                and item.confirmed_at > sweep.confirmed_at
                and self._within_lookback(sweep, item, candles)
            ]
            produced = False
            for structure_break in sorted(
                matching_breaks,
                key=lambda event: (event.confirmed_at, event.event_time),
            ):
                break_rejection = self._evaluate_mss_quality(structure_break)
                if break_rejection is not None:
                    alpha_rejections[
                        (break_rejection.candidate_ref, break_rejection.reason_code)
                    ] = break_rejection
                    continue
                candidates = self._compatible_pois(
                    side,
                    sweep,
                    structure_break,
                    eligible_fvgs,
                    eligible_obs,
                    candles,
                )
                proposals = []
                for poi in candidates:
                    proposal = self._build_proposal(
                        side,
                        sweep,
                        structure_break,
                        poi,
                        candles_by_availability,
                    )
                    if proposal is not None:
                        self._last_raw_candidates += 1
                        proposal_key = self._proposal_key(proposal)
                        raw_keys.add(proposal_key)
                    if proposal is not None and proposal.risk_reward_ratio >= effective_min_rr:
                        proposals.append(proposal)
                    elif proposal is not None:
                        self._last_rr_rejected += 1
                        rr_keys.add(proposal_key)
                if proposals:
                    signals.append(
                        max(
                            proposals,
                            key=lambda signal: (
                                signal.risk_reward_ratio,
                                -signal.created_at.timestamp(),
                            ),
                        )
                    )
                    produced = True
                    break
            if produced:
                continue
        self._last_raw_candidate_keys = tuple(sorted(raw_keys, key=repr))
        self._last_rr_rejected_keys = tuple(sorted(rr_keys, key=repr))
        self._last_raw_candidates = len(self._last_raw_candidate_keys)
        self._last_rr_rejected = len(self._last_rr_rejected_keys)
        self._last_alpha_rejections = tuple(
            sorted(
                alpha_rejections.values(),
                key=lambda item: (item.decision_time, item.candidate_ref, item.reason_code),
            )
        )
        deduplicated: dict[tuple, TradeSignal] = {}
        for signal in signals:
            key = self._setup_key(signal)
            current = deduplicated.get(key)
            if current is None or signal.risk_reward_ratio > current.risk_reward_ratio:
                deduplicated[key] = signal
        self._last_duplicate_suppressed = len(signals) - len(deduplicated)
        return sorted(deduplicated.values(), key=lambda item: item.created_at)

    def _evaluate_sweep_quality(
        self, sweep: LiquiditySweep
    ) -> AlphaQualityRejection | None:
        policy = self._alpha_quality_policy
        if not policy.require_strong_sweep_reclaim:
            return None
        candle = sweep.sweeping_candle
        if sweep.sweep_type is SweepType.SSL_SWEEP:
            penetration = sweep.swept_level_price - candle.low
            reclaim = candle.close - sweep.swept_level_price
        else:
            penetration = candle.high - sweep.swept_level_price
            reclaim = sweep.swept_level_price - candle.close
        ratio = max(0.0, reclaim) / penetration
        if ratio >= policy.min_sweep_reclaim_ratio:
            return None
        return AlphaQualityRejection(
            candidate_ref=(
                f"sweep:{sweep.symbol}:{sweep.timeframe}:"
                f"{sweep.confirmed_at.isoformat()}:{sweep.sweep_type.value}:"
                f"{sweep.swept_level_price!r}"
            ),
            decision_time=sweep.confirmed_at,
            reason_code=AlphaReason.SWEEP_RECLAIM_BELOW_MINIMUM,
            observed_value=ratio,
            threshold=policy.min_sweep_reclaim_ratio,
            policy_version=policy.policy_version,
        )

    def _evaluate_mss_quality(
        self, structure_break: StructureBreak
    ) -> AlphaQualityRejection | None:
        policy = self._alpha_quality_policy
        if not policy.require_mss_displacement:
            return None
        candle = structure_break.breaking_candle
        candle_range = candle.high - candle.low
        body_fraction = (
            abs(candle.close - candle.open) / candle_range
            if candle_range > 0 else 0.0
        )
        reference = (
            f"mss:{structure_break.symbol}:{structure_break.timeframe}:"
            f"{structure_break.confirmed_at.isoformat()}:"
            f"{structure_break.direction.value}:"
            f"{structure_break.broken_swing.price!r}"
        )
        if body_fraction < policy.min_mss_body_fraction:
            return AlphaQualityRejection(
                candidate_ref=reference,
                decision_time=structure_break.confirmed_at,
                reason_code=AlphaReason.MSS_BODY_FRACTION_BELOW_MINIMUM,
                observed_value=body_fraction,
                threshold=policy.min_mss_body_fraction,
                policy_version=policy.policy_version,
            )
        extension = (
            structure_break.breaking_candle.close
            - structure_break.broken_swing.price
            if structure_break.direction is MarketTrend.BULLISH
            else structure_break.broken_swing.price
            - structure_break.breaking_candle.close
        )
        extension_fraction = extension / candle_range if candle_range > 0 else 0.0
        if extension_fraction >= policy.min_mss_break_extension_fraction:
            return None
        return AlphaQualityRejection(
            candidate_ref=reference,
            decision_time=structure_break.confirmed_at,
            reason_code=AlphaReason.MSS_BREAK_EXTENSION_BELOW_MINIMUM,
            observed_value=extension_fraction,
            threshold=policy.min_mss_break_extension_fraction,
            policy_version=policy.policy_version,
        )

    @staticmethod
    def _setup_key(signal: TradeSignal) -> tuple:
        return (
            signal.symbol,
            signal.timeframe,
            signal.side.value,
            signal.created_at,
            signal.setup_type,
        )

    @staticmethod
    def _proposal_key(signal: TradeSignal) -> tuple:
        return (
            signal.symbol,
            signal.timeframe,
            signal.side.value,
            signal.entry_price,
            signal.stop_loss,
            signal.take_profit,
            signal.created_at,
            signal.setup_type,
        )

    def _within_lookback(
        self,
        sweep: LiquiditySweep,
        structure_break: StructureBreak,
        candles: List[Candlestick],
    ) -> bool:
        try:
            sweep_index = candles.index(sweep.sweeping_candle)
            break_index = candles.index(structure_break.breaking_candle)
        except ValueError:
            return False
        return 0 < break_index - sweep_index <= self._po3_lookback

    def _compatible_pois(
        self,
        side: SignalSide,
        sweep: LiquiditySweep,
        structure_break: StructureBreak,
        fvgs: List[FairValueGap],
        obs: List[OrderBlock],
        candles: List[Candlestick],
    ) -> List[PointOfInterest]:
        expected_fvg = (
            FVGType.BULLISH if side is SignalSide.BUY else FVGType.BEARISH
        )
        expected_ob = OBType.BULLISH if side is SignalSide.BUY else OBType.BEARISH
        candidates: List[PointOfInterest] = [
            gap for gap in fvgs
            if gap.fvg_type is expected_fvg
            and sweep.confirmed_at <= gap.created_at
        ]
        candidates.extend(
            block for block in obs
            if block.ob_type is expected_ob
            and sweep.confirmed_at <= block.created_at
            and block.triggering_break == structure_break
        )
        sweep_index = candles.index(sweep.sweeping_candle)
        candidates = [
            poi for poi in candidates
            if self._poi_within_lookback(poi, sweep_index, candles)
        ]
        return sorted(
            candidates,
            key=lambda poi: (
                poi.created_at,
                0 if isinstance(poi, FairValueGap) else 1,
            ),
        )

    def _poi_within_lookback(
        self,
        poi: PointOfInterest,
        sweep_index: int,
        candles: List[Candlestick],
    ) -> bool:
        poi_index = next(
            (index for index, candle in enumerate(candles)
             if candle.available_at == poi.created_at),
            None,
        )
        return poi_index is not None and 0 <= poi_index - sweep_index <= self._po3_lookback

    def _build_proposal(
        self,
        side: SignalSide,
        sweep: LiquiditySweep,
        structure_break: StructureBreak,
        poi: PointOfInterest,
        candles_by_availability: dict[datetime, Candlestick],
    ) -> TradeSignal | None:
        created_at = max(structure_break.confirmed_at, poi.created_at)
        trigger_candle = candles_by_availability.get(created_at)
        if trigger_candle is None:
            raise ValueError("latest confluence candle must exist in candle stream")

        if self._entry_policy is EntryPolicy.CONSEQUENT_ENCROACHMENT:
            entry = (
                (poi.bottom_price + poi.top_price) / 2
                if isinstance(poi, FairValueGap)
                else (poi.low_price + poi.high_price) / 2
            )
        elif isinstance(poi, FairValueGap):
            entry = poi.top_price if side is SignalSide.BUY else poi.bottom_price
        else:
            entry = poi.high_price if side is SignalSide.BUY else poi.low_price
        stop = (
            sweep.sweeping_candle.low
            if side is SignalSide.BUY
            else sweep.sweeping_candle.high
        )
        target = trigger_candle.close
        if side is SignalSide.BUY:
            if not stop < entry < target:
                return None
        elif not target < entry < stop:
            return None
        rr = (target - entry) / (entry - stop)
        return TradeSignal(
            symbol=sweep.symbol,
            timeframe=sweep.timeframe,
            side=side,
            entry_price=entry,
            stop_loss=stop,
            take_profit=target,
            risk_reward_ratio=rr,
            trigger_candle=trigger_candle,
            created_at=created_at,
            entry_policy=self._entry_policy,
        )

    @staticmethod
    def _fvg_is_active_at(
        gap: FairValueGap, as_of: Optional[datetime]
    ) -> bool:
        if gap.status is not FVGStatus.FULLY_MITIGATED:
            return True
        return as_of is not None and gap.mitigated_at is not None and gap.mitigated_at > as_of

    @staticmethod
    def _ob_is_active_at(
        block: OrderBlock, as_of: Optional[datetime]
    ) -> bool:
        if block.status is OBStatus.ACTIVE:
            return True
        return as_of is not None and block.resolved_at is not None and block.resolved_at > as_of

    @staticmethod
    def _validate_stream_identity(
        candles: List[Candlestick],
        sweeps: List[LiquiditySweep],
        breaks: List[StructureBreak],
        fvgs: List[FairValueGap],
        obs: List[OrderBlock],
    ) -> None:
        symbol = candles[0].symbol
        timeframe = candles[0].timeframe
        if any(
            item.symbol != symbol or item.timeframe != timeframe
            for item in [*sweeps, *breaks, *fvgs, *obs]
        ):
            raise ValueError("all confluence inputs must match the candle stream")
        candle_set = set(candles)
        if any(sweep.sweeping_candle not in candle_set for sweep in sweeps):
            raise ValueError("sweeping candle must exist in candle stream")
        if any(item.breaking_candle not in candle_set for item in breaks):
            raise ValueError("breaking candle must exist in candle stream")
        availability = {candle.available_at for candle in candles}
        if any(gap.created_at not in availability for gap in fvgs):
            raise ValueError("FVG confirmation candle must exist in candle stream")
        if any(
            block.candle not in candle_set
            or block.triggering_break.breaking_candle not in candle_set
            for block in obs
        ):
            raise ValueError("order block source events must exist in candle stream")

    @staticmethod
    def _require_utc(value: datetime, field_name: str) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field_name} must be timezone-aware")
        if value.utcoffset() != timedelta(0):
            raise ValueError(f"{field_name} must use UTC")
