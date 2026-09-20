"""Point-in-time multi-timeframe confluence scoring."""

from dataclasses import replace
from datetime import datetime, timedelta
from typing import List, Optional

from core.domain import (
    Candlestick,
    FVGStatus,
    FVGType,
    FairValueGap,
    MarketTrend,
    OBStatus,
    OBType,
    OrderBlock,
    SignalSide,
    SwingPoint,
    SwingType,
    TradeSignal,
)
from data.validation import DataValidator


class MultiTimeframeConfluenceEngine:
    """Score each LTF signal using only its closed HTF information prefix."""

    def __init__(self, htf_interval: Optional[str] = None) -> None:
        if htf_interval is not None and htf_interval not in {"1h", "4h", "1d"}:
            raise ValueError("unsupported htf_interval")
        self.htf_interval = htf_interval

    TREND_WEIGHT = 0.4
    KEY_ZONE_WEIGHT = 0.3
    RISK_REWARD_WEIGHT = 0.3
    FULL_RR_CREDIT = 3.0

    def filter_and_score_signals(
        self,
        ltf_signals: List[TradeSignal],
        htf_candles: List[Candlestick],
        htf_swings: List[SwingPoint],
        htf_fvgs: List[FairValueGap],
        htf_obs: List[OrderBlock],
        require_htf_alignment: bool = True,
        require_htf_key_zone_alignment: bool = False,
        as_of: Optional[datetime] = None,
    ) -> List[TradeSignal]:
        if not isinstance(require_htf_alignment, bool):
            raise TypeError("require_htf_alignment must be a bool")
        if not isinstance(require_htf_key_zone_alignment, bool):
            raise TypeError("require_htf_key_zone_alignment must be a bool")
        if as_of is not None:
            self._require_utc(as_of, "as_of")

        eligible_signals = [
            signal for signal in ltf_signals
            if as_of is None or signal.created_at <= as_of
        ]
        scored: List[TradeSignal] = []
        for signal in eligible_signals:
            closed_candles = [
                candle for candle in htf_candles
                if candle.symbol == signal.symbol
                and candle.available_at <= signal.created_at
            ]
            if not closed_candles:
                if require_htf_alignment or require_htf_key_zone_alignment:
                    continue
                scored.append(self._score(signal, False, False))
                continue
            timeframes = {candle.timeframe for candle in closed_candles}
            if len(timeframes) != 1:
                raise ValueError("HTF candles must contain exactly one timeframe")
            htf_timeframe = next(iter(timeframes))
            validation = DataValidator().validate_candlesticks(closed_candles)
            if not validation.is_valid:
                raise ValueError(f"invalid HTF candle stream: {validation.error_type}")
            if any(
                current.available_at < previous.available_at
                for previous, current in zip(closed_candles, closed_candles[1:])
            ):
                raise ValueError("HTF candle availability times must be chronological")

            availability = {candle.available_at for candle in closed_candles}
            swings = [
                item for item in htf_swings
                if item.symbol == signal.symbol
                and item.timeframe == htf_timeframe
                and item.confirmed_at <= signal.created_at
                and item.confirmed_at in availability
            ]
            trend = self._classify_trend(swings)
            trend_aligned = self._trend_matches_signal(trend, signal.side)
            if require_htf_alignment and not trend_aligned:
                continue

            fvgs = [
                gap for gap in htf_fvgs
                if gap.symbol == signal.symbol
                and gap.timeframe == htf_timeframe
                and gap.created_at <= signal.created_at
                and gap.created_at in availability
                and self._fvg_active_at(gap, signal.created_at)
            ]
            obs = [
                block for block in htf_obs
                if block.symbol == signal.symbol
                and block.timeframe == htf_timeframe
                and block.created_at <= signal.created_at
                and block.created_at in availability
                and self._ob_active_at(block, signal.created_at)
            ]
            key_zone_aligned = self._entry_in_aligned_zone(signal, fvgs, obs)
            if require_htf_key_zone_alignment and not key_zone_aligned:
                continue
            scored.append(self._score(signal, trend_aligned, key_zone_aligned))
        return scored

    @classmethod
    def _score(
        cls,
        signal: TradeSignal,
        trend_aligned: bool,
        key_zone_aligned: bool,
    ) -> TradeSignal:
        rr_credit = min(signal.risk_reward_ratio / cls.FULL_RR_CREDIT, 1.0)
        score = (
            cls.TREND_WEIGHT * float(trend_aligned)
            + cls.KEY_ZONE_WEIGHT * float(key_zone_aligned)
            + cls.RISK_REWARD_WEIGHT * rr_credit
        )
        return replace(
            signal,
            confluence_score=round(score, 12),
            htf_trend_aligned=trend_aligned,
            htf_key_zone_aligned=key_zone_aligned,
        )

    @staticmethod
    def _classify_trend(swings: List[SwingPoint]) -> MarketTrend:
        highs = sorted(
            (item for item in swings if item.swing_type is SwingType.SWING_HIGH),
            key=lambda item: (item.confirmed_at, item.event_time, item.bar_index),
        )
        lows = sorted(
            (item for item in swings if item.swing_type is SwingType.SWING_LOW),
            key=lambda item: (item.confirmed_at, item.event_time, item.bar_index),
        )
        trend = MarketTrend.NEUTRAL
        if len(highs) >= 2 and len(lows) >= 2:
            highs_rising = highs[-1].price > highs[-2].price
            lows_rising = lows[-1].price > lows[-2].price
            if highs_rising and lows_rising:
                trend = MarketTrend.BULLISH
            else:
                highs_falling = highs[-1].price < highs[-2].price
                lows_falling = lows[-1].price < lows[-2].price
                if highs_falling and lows_falling:
                    trend = MarketTrend.BEARISH
        # With an incomplete HTF history, use the latest *confirmed* swing as
        # a conservative directional proxy. The caller has already applied
        # the point-in-time confirmation cutoff.
        if trend is MarketTrend.NEUTRAL and swings:
            latest = max(
                swings,
                key=lambda item: (item.confirmed_at, item.event_time, item.bar_index),
            )
            if latest.swing_type is SwingType.SWING_HIGH:
                return MarketTrend.BULLISH
            if latest.swing_type is SwingType.SWING_LOW:
                return MarketTrend.BEARISH
        return trend

    @staticmethod
    def _trend_matches_signal(trend: MarketTrend, side: SignalSide) -> bool:
        return (
            trend is MarketTrend.BULLISH and side is SignalSide.BUY
        ) or (
            trend is MarketTrend.BEARISH and side is SignalSide.SELL
        )

    @staticmethod
    def _entry_in_aligned_zone(
        signal: TradeSignal,
        fvgs: List[FairValueGap],
        obs: List[OrderBlock],
    ) -> bool:
        expected_fvg = (
            FVGType.BULLISH
            if signal.side is SignalSide.BUY
            else FVGType.BEARISH
        )
        expected_ob = (
            OBType.BULLISH if signal.side is SignalSide.BUY else OBType.BEARISH
        )
        in_fvg = any(
            gap.fvg_type is expected_fvg
            and gap.bottom_price <= signal.entry_price <= gap.top_price
            for gap in fvgs
        )
        in_ob = any(
            block.ob_type is expected_ob
            and block.low_price <= signal.entry_price <= block.high_price
            for block in obs
        )
        return in_fvg or in_ob

    @staticmethod
    def _fvg_active_at(gap: FairValueGap, timestamp: datetime) -> bool:
        if gap.status is not FVGStatus.FULLY_MITIGATED:
            return True
        return gap.mitigated_at is not None and gap.mitigated_at > timestamp

    @staticmethod
    def _ob_active_at(block: OrderBlock, timestamp: datetime) -> bool:
        if block.status is OBStatus.ACTIVE:
            return True
        return block.resolved_at is not None and block.resolved_at > timestamp

    @staticmethod
    def _require_utc(value: datetime, field_name: str) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field_name} must be timezone-aware")
        if value.utcoffset() != timedelta(0):
            raise ValueError(f"{field_name} must use UTC")
