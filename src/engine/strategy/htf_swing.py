"""Causal Daily-context, 4H-sweep, 1H-retracement swing alpha."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta

from core.domain import (
    Candlestick,
    EntryPolicy,
    FVGType,
    HTFSwingRejection,
    HTFSwingRejectReason,
    HTFSignalProvenance,
    MarketTrend,
    SignalSide,
    StructureBreak,
    StructureBreakType,
    SweepType,
    SwingType,
    TradeSignal,
    trade_signal_id,
)
from engine.imbalance import FVGDetector
from engine.liquidity import LiquiditySweepDetector
from engine.structure import StructureBreakDetector, SwingDetector


class HTFSwingStrategyEngine:
    POLICY_VERSION = "htf-swing-alpha-v1"
    supports_latest_entry_fast_path = True

    def __init__(
        self,
        *,
        min_rr: float = 1.5,
        min_displacement_body_fraction: float = 0.6,
        min_break_extension_fraction: float = 0.1,
        max_mss_delay: timedelta = timedelta(hours=24),
        max_entry_delay: timedelta = timedelta(hours=48),
        daily_context_is_hard_gate: bool = True,
        min_sweep_reclaim_ratio: float | None = None,
        policy_version: str = POLICY_VERSION,
    ) -> None:
        if min_rr < 1.5:
            raise ValueError("min_rr must be at least 1.5")
        if not 0 < min_displacement_body_fraction <= 1:
            raise ValueError("min displacement body fraction must be in (0, 1]")
        if not 0 <= min_break_extension_fraction <= 1:
            raise ValueError("min break extension fraction must be in [0, 1]")
        if max_mss_delay <= timedelta(0) or max_entry_delay <= timedelta(0):
            raise ValueError("HTF delays must be positive")
        if not isinstance(daily_context_is_hard_gate, bool):
            raise TypeError("daily_context_is_hard_gate must be a bool")
        if min_sweep_reclaim_ratio is not None and min_sweep_reclaim_ratio < 0:
            raise ValueError("min_sweep_reclaim_ratio must be non-negative when enabled")
        if not policy_version:
            raise ValueError("policy_version must not be empty")
        self.min_rr = float(min_rr)
        self.min_body = float(min_displacement_body_fraction)
        self.min_extension = float(min_break_extension_fraction)
        self.max_mss_delay = max_mss_delay
        self.max_entry_delay = max_entry_delay
        self.daily_context_is_hard_gate = daily_context_is_hard_gate
        self.min_sweep_reclaim_ratio = min_sweep_reclaim_ratio
        self.policy_version = policy_version
        self.last_rejections: tuple[HTFSwingRejection, ...] = ()
        self.last_funnel: dict[str, int] = {}
        self.last_signal_provenance: tuple[HTFSignalProvenance, ...] = ()

    def generate_signals(
        self,
        daily: list[Candlestick],
        four_hour: list[Candlestick],
        hourly: list[Candlestick],
        *,
        new_entry_at: datetime | None = None,
    ) -> tuple[TradeSignal, ...]:
        self._validate_stream(daily, "1d")
        self._validate_stream(four_hour, "4h")
        self._validate_stream(hourly, "1h")
        daily_swings = SwingDetector().detect_swings(daily)
        daily_breaks = self._detect_htf_breaks(daily, daily_swings)
        h4_swings = SwingDetector().detect_swings(four_hour)
        h4_breaks = self._detect_htf_breaks(four_hour, h4_swings)
        h4_sweeps = LiquiditySweepDetector().detect_sweeps(four_hour, [], h4_swings)
        if new_entry_at is None:
            h1_gaps = FVGDetector().detect_fvgs(hourly)
        else:
            if new_entry_at.tzinfo is None or new_entry_at.utcoffset() != timedelta(0):
                raise ValueError("new_entry_at must use UTC")
            if not hourly or hourly[-1].available_at != new_entry_at:
                raise ValueError("new_entry_at must match the latest hourly availability")
            h1_gaps = [
                gap
                for gap in FVGDetector().detect_fvgs(hourly[-3:], as_of=new_entry_at)
                if gap.created_at == new_entry_at
            ]
        hourly_by_available = {item.available_at: item for item in hourly}

        accepted_by_entry = {}
        accepted_refs = {}
        provenance_by_entry = {}
        rejections = []
        funnel = Counter({"four_hour_sweeps": len(h4_sweeps)})
        for sweep in h4_sweeps:
            side = SignalSide.BUY if sweep.sweep_type is SweepType.SSL_SWEEP else SignalSide.SELL
            direction = MarketTrend.BULLISH if side is SignalSide.BUY else MarketTrend.BEARISH
            ref = f"{sweep.symbol}:{sweep.confirmed_at.isoformat()}:{sweep.sweep_type.value}:{sweep.swept_level_price}"

            eligible_daily_breaks = [item for item in daily_breaks if item.confirmed_at <= sweep.confirmed_at]
            daily_trend_aligned = False
            if not eligible_daily_breaks and self.daily_context_is_hard_gate:
                rejections.append(self._reject(ref, sweep.confirmed_at, HTFSwingRejectReason.NO_DAILY_TREND))
                continue
            if eligible_daily_breaks:
                daily_trend = max(eligible_daily_breaks, key=lambda item: item.confirmed_at).direction
                daily_trend_aligned = daily_trend is direction
            if not daily_trend_aligned and eligible_daily_breaks and self.daily_context_is_hard_gate:
                rejections.append(self._reject(ref, sweep.confirmed_at, HTFSwingRejectReason.DAILY_TREND_MISMATCH))
                continue
            if daily_trend_aligned:
                funnel["daily_trend_aligned"] += 1

            available_daily_swings = [item for item in daily_swings if item.confirmed_at <= sweep.confirmed_at]
            highs = [item for item in available_daily_swings if item.swing_type is SwingType.SWING_HIGH]
            lows = [item for item in available_daily_swings if item.swing_type is SwingType.SWING_LOW]
            daily_location_aligned = False
            equilibrium = None
            if highs and lows:
                equilibrium = (
                    max(highs, key=lambda item: item.confirmed_at).price
                    + max(lows, key=lambda item: item.confirmed_at).price
                ) / 2
                daily_location_aligned = (
                    sweep.sweeping_candle.close <= equilibrium
                    if side is SignalSide.BUY
                    else sweep.sweeping_candle.close >= equilibrium
                )
            elif self.daily_context_is_hard_gate:
                rejections.append(self._reject(
                    ref, sweep.confirmed_at, HTFSwingRejectReason.NO_DAILY_VALUE_RANGE
                ))
                continue
            if not daily_location_aligned and equilibrium is not None and self.daily_context_is_hard_gate:
                rejections.append(self._reject(ref, sweep.confirmed_at, HTFSwingRejectReason.OUTSIDE_DAILY_VALUE_ZONE, sweep.sweeping_candle.close, equilibrium))
                continue
            if daily_location_aligned:
                funnel["daily_location_aligned"] += 1

            reclaim_ratio = self._sweep_reclaim_ratio(sweep)
            if (
                self.min_sweep_reclaim_ratio is not None
                and reclaim_ratio < self.min_sweep_reclaim_ratio
            ):
                rejections.append(self._reject(
                    ref,
                    sweep.confirmed_at,
                    HTFSwingRejectReason.SWEEP_RECLAIM_BELOW_MINIMUM,
                    reclaim_ratio,
                    self.min_sweep_reclaim_ratio,
                ))
                continue
            if self.min_sweep_reclaim_ratio is not None:
                funnel["strong_sweep_reclaim"] += 1

            matching_breaks = [
                item for item in h4_breaks
                if item.break_type is StructureBreakType.MSS
                and item.direction is direction
                and item.confirmed_at > sweep.confirmed_at
                and item.confirmed_at - sweep.confirmed_at <= self.max_mss_delay
            ]
            if not matching_breaks:
                rejections.append(self._reject(ref, sweep.confirmed_at, HTFSwingRejectReason.NO_4H_MSS))
                continue
            mss = min(matching_breaks, key=lambda item: item.confirmed_at)
            candle_range = mss.breaking_candle.high - mss.breaking_candle.low
            body_fraction = abs(mss.breaking_candle.close - mss.breaking_candle.open) / candle_range if candle_range else 0.0
            extension = (
                (mss.breaking_candle.close - mss.broken_swing.price) / candle_range
                if direction is MarketTrend.BULLISH else
                (mss.broken_swing.price - mss.breaking_candle.close) / candle_range
            ) if candle_range else 0.0
            if body_fraction < self.min_body:
                rejections.append(self._reject(
                    ref,
                    mss.confirmed_at,
                    HTFSwingRejectReason.MSS_BODY_FRACTION_BELOW_MINIMUM,
                    body_fraction,
                    self.min_body,
                ))
                continue
            if extension < self.min_extension:
                rejections.append(self._reject(
                    ref,
                    mss.confirmed_at,
                    HTFSwingRejectReason.MSS_BREAK_EXTENSION_BELOW_MINIMUM,
                    extension,
                    self.min_extension,
                ))
                continue
            funnel["four_hour_displacement"] += 1

            expected_gap = FVGType.BULLISH if side is SignalSide.BUY else FVGType.BEARISH
            gaps = [
                gap for gap in h1_gaps
                if gap.fvg_type is expected_gap
                and gap.created_at > mss.confirmed_at
                and gap.created_at - mss.confirmed_at <= self.max_entry_delay
            ]
            if not gaps:
                rejections.append(self._reject(ref, mss.confirmed_at, HTFSwingRejectReason.NO_1H_FVG))
                continue
            gap = min(gaps, key=lambda item: item.created_at)
            entry = gap.top_price if side is SignalSide.BUY else gap.bottom_price
            stop = sweep.sweeping_candle.low if side is SignalSide.BUY else sweep.sweeping_candle.high
            expected_target_type = (
                SwingType.SWING_HIGH if side is SignalSide.BUY else SwingType.SWING_LOW
            )
            target_swings = [
                item for item in daily_swings
                if item.confirmed_at <= gap.created_at
                and item.swing_type is expected_target_type
                and (item.price > entry if side is SignalSide.BUY else item.price < entry)
            ]
            if not target_swings:
                rejections.append(self._reject(ref, gap.created_at, HTFSwingRejectReason.NO_EXTERNAL_TARGET))
                continue
            target = min(target_swings, key=lambda item: abs(item.price - entry)).price
            valid = stop < entry < target if side is SignalSide.BUY else target < entry < stop
            if not valid:
                rejections.append(self._reject(ref, gap.created_at, HTFSwingRejectReason.INVALID_PRICE_GEOMETRY))
                continue
            rr = abs(target - entry) / abs(entry - stop)
            if rr < self.min_rr:
                rejections.append(self._reject(ref, gap.created_at, HTFSwingRejectReason.RR_BELOW_MINIMUM, rr, self.min_rr))
                continue
            trigger = hourly_by_available.get(gap.created_at)
            if trigger is None:
                raise RuntimeError("FVG creation candle is missing from the hourly stream")
            signal = TradeSignal(
                symbol=sweep.symbol,
                timeframe="1h",
                side=side,
                entry_price=entry,
                stop_loss=stop,
                take_profit=target,
                risk_reward_ratio=rr,
                trigger_candle=trigger,
                created_at=gap.created_at,
                setup_type="HTF_D1_4H_SWEEP_MSS_1H_FVG",
                entry_policy=EntryPolicy.PROXIMAL_EDGE,
                htf_trend_aligned=daily_trend_aligned,
                htf_key_zone_aligned=daily_location_aligned,
            )
            eligible_entry_breaks = [
                item for item in daily_breaks if item.confirmed_at <= signal.created_at
            ]
            entry_break = (
                max(eligible_entry_breaks, key=lambda item: item.confirmed_at)
                if eligible_entry_breaks else None
            )
            sweep_break = (
                max(eligible_daily_breaks, key=lambda item: item.confirmed_at)
                if eligible_daily_breaks else None
            )
            provenance = HTFSignalProvenance(
                signal_id=trade_signal_id(signal),
                candidate_ref=ref,
                sweep_confirmed_at=sweep.confirmed_at,
                mss_confirmed_at=mss.confirmed_at,
                entry_created_at=signal.created_at,
                daily_direction_at_sweep=(sweep_break.direction if sweep_break else None),
                daily_break_type_at_sweep=(sweep_break.break_type if sweep_break else None),
                daily_break_confirmed_at_sweep=(sweep_break.confirmed_at if sweep_break else None),
                daily_direction_at_entry=(entry_break.direction if entry_break else None),
                daily_break_type_at_entry=(entry_break.break_type if entry_break else None),
                daily_break_confirmed_at_entry=(entry_break.confirmed_at if entry_break else None),
                daily_trend_aligned_at_sweep=daily_trend_aligned,
                daily_trend_aligned_at_entry=(
                    entry_break is not None and entry_break.direction is direction
                ),
                daily_location_aligned_at_sweep=daily_location_aligned,
                sweep_reclaim_ratio=reclaim_ratio,
                policy_version=self.policy_version,
            )
            opportunity_key = (signal.symbol, signal.side, signal.created_at, signal.entry_price)
            previous = accepted_by_entry.get(opportunity_key)
            if previous is not None:
                previous_ref = accepted_refs[opportunity_key]
                rejections.append(self._reject(
                    previous_ref,
                    signal.created_at,
                    HTFSwingRejectReason.DUPLICATE_ENTRY_SUPERSEDED,
                ))
            accepted_by_entry[opportunity_key] = signal
            accepted_refs[opportunity_key] = ref
            provenance_by_entry[opportunity_key] = provenance
        signals = tuple(sorted(accepted_by_entry.values(), key=lambda item: item.created_at))
        funnel["signals"] = len(signals)
        self.last_rejections = tuple(sorted(rejections, key=lambda item: (item.decision_time, item.candidate_ref)))
        self.last_funnel = dict(sorted(funnel.items()))
        self.last_signal_provenance = tuple(
            sorted(provenance_by_entry.values(), key=lambda item: item.entry_created_at)
        )
        return signals

    def _reject(self, ref, time, reason, observed=None, threshold=None):
        return HTFSwingRejection(ref, time, reason, observed, threshold, self.policy_version)

    @staticmethod
    def _sweep_reclaim_ratio(sweep):
        candle = sweep.sweeping_candle
        if sweep.sweep_type is SweepType.SSL_SWEEP:
            penetration = sweep.swept_level_price - candle.low
            reclaim = candle.close - sweep.swept_level_price
        else:
            penetration = candle.high - sweep.swept_level_price
            reclaim = sweep.swept_level_price - candle.close
        if penetration <= 0:
            raise ValueError("sweep penetration must be positive")
        return max(0.0, reclaim) / penetration

    @staticmethod
    def _detect_htf_breaks(candles, swings):
        """Resolve overlapping active HTF levels without changing legacy logic."""
        return StructureBreakDetector().detect_breaks(
            candles, swings, resolve_overlaps=True
        )

    @staticmethod
    def _validate_stream(candles, timeframe):
        if not candles:
            raise ValueError(f"{timeframe} stream must not be empty")
        if any(item.timeframe != timeframe for item in candles):
            raise ValueError(f"expected {timeframe} candle stream")
        if len({item.symbol for item in candles}) != 1:
            raise ValueError("each timeframe must contain one symbol")
