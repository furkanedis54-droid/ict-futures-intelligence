"""Point-in-time PD-array quality observations for offline research."""

from __future__ import annotations

from core.domain import (
    BreakerStatus,
    BreakerType,
    DailyValueLocation,
    FVGBodyBand,
    FVGType,
    FVGWidthBand,
    OBStatus,
    OBType,
    PDArrayQualityObservation,
    SignalSide,
    SwingType,
    trade_signal_id,
)


class PDArrayQualityAnnotator:
    POLICY_VERSION = "exp0025-pd-array-quality-v1"

    def observe(
        self,
        base_signal,
        confirmed_signal,
        hourly,
        daily_swings,
        fvgs,
        order_blocks,
        breakers,
    ) -> PDArrayQualityObservation:
        observed_at = confirmed_signal.created_at
        if confirmed_signal.symbol != base_signal.symbol:
            raise ValueError("base and confirmed signal symbols must match")
        if confirmed_signal.created_at < base_signal.created_at:
            raise ValueError("confirmed signal cannot precede its base")

        value_location, range_position = self._daily_location(
            confirmed_signal, daily_swings, observed_at
        )
        source_gap = self._source_gap(base_signal, fvgs)
        width_ratio = self._fvg_width_atr20(source_gap, hourly)
        body_fraction = self._fvg_middle_body_fraction(source_gap, hourly)
        expected_ob = OBType.BULLISH if confirmed_signal.side is SignalSide.BUY else OBType.BEARISH
        expected_breaker = BreakerType.BULLISH if confirmed_signal.side is SignalSide.BUY else BreakerType.BEARISH
        ob_overlap = any(
            block.symbol == confirmed_signal.symbol
            and block.timeframe == confirmed_signal.timeframe
            and block.ob_type is expected_ob
            and self._active_at(block.created_at, block.resolved_at, observed_at)
            and block.low_price <= confirmed_signal.entry_price <= block.high_price
            for block in order_blocks
        )
        breaker_overlap = any(
            block.symbol == confirmed_signal.symbol
            and block.timeframe == confirmed_signal.timeframe
            and block.breaker_type is expected_breaker
            and self._active_at(block.created_at, block.resolved_at, observed_at)
            and block.low_price <= confirmed_signal.entry_price <= block.high_price
            for block in breakers
        )
        return PDArrayQualityObservation(
            base_signal_id=trade_signal_id(base_signal),
            confirmed_signal_id=trade_signal_id(confirmed_signal),
            observed_at=observed_at,
            daily_value_location=value_location,
            daily_range_position=range_position,
            fvg_width_atr20=width_ratio,
            fvg_width_band=self._width_band(width_ratio),
            fvg_middle_body_fraction=body_fraction,
            fvg_body_band=self._body_band(body_fraction),
            aligned_active_ob_overlap=ob_overlap,
            aligned_active_breaker_overlap=breaker_overlap,
            policy_version=self.POLICY_VERSION,
        )

    @staticmethod
    def _daily_location(signal, swings, observed_at):
        eligible = [item for item in swings if item.confirmed_at <= observed_at]
        highs = [item for item in eligible if item.swing_type is SwingType.SWING_HIGH]
        lows = [item for item in eligible if item.swing_type is SwingType.SWING_LOW]
        if not highs or not lows:
            return DailyValueLocation.UNAVAILABLE, None
        high = max(highs, key=lambda item: (item.confirmed_at, item.bar_index)).price
        low = max(lows, key=lambda item: (item.confirmed_at, item.bar_index)).price
        if high <= low:
            return DailyValueLocation.UNAVAILABLE, None
        position = (signal.entry_price - low) / (high - low)
        aligned = position <= 0.5 if signal.side is SignalSide.BUY else position >= 0.5
        return (
            DailyValueLocation.ALIGNED if aligned else DailyValueLocation.MISALIGNED,
            position,
        )

    @staticmethod
    def _source_gap(signal, fvgs):
        expected = FVGType.BULLISH if signal.side is SignalSide.BUY else FVGType.BEARISH
        matches = [
            gap for gap in fvgs
            if gap.symbol == signal.symbol
            and gap.timeframe == signal.timeframe
            and gap.fvg_type is expected
            and gap.created_at == signal.created_at
            and (
                gap.top_price == signal.entry_price
                if signal.side is SignalSide.BUY
                else gap.bottom_price == signal.entry_price
            )
        ]
        return min(matches, key=lambda gap: (gap.bottom_price, gap.top_price), default=None)

    @staticmethod
    def _fvg_width_atr20(gap, hourly):
        if gap is None:
            return None
        preceding = sorted(
            (item for item in hourly if item.available_at < gap.created_at),
            key=lambda item: (item.available_at, item.event_time),
        )
        if len(preceding) < 21:
            return None
        window = preceding[-21:]
        true_ranges = []
        for previous, candle in zip(window, window[1:]):
            true_ranges.append(max(
                candle.high - candle.low,
                abs(candle.high - previous.close),
                abs(candle.low - previous.close),
            ))
        atr20 = sum(true_ranges) / 20
        return (gap.top_price - gap.bottom_price) / atr20 if atr20 > 0 else None

    @staticmethod
    def _fvg_middle_body_fraction(gap, hourly):
        if gap is None:
            return None
        ordered = sorted(hourly, key=lambda item: (item.available_at, item.event_time))
        for index, candle in enumerate(ordered):
            if candle.available_at != gap.created_at:
                continue
            if index < 1:
                return None
            middle = ordered[index - 1]
            candle_range = middle.high - middle.low
            return abs(middle.close - middle.open) / candle_range if candle_range > 0 else None
        return None

    @staticmethod
    def _active_at(created_at, resolved_at, observed_at):
        return created_at <= observed_at and (resolved_at is None or resolved_at > observed_at)

    @staticmethod
    def _width_band(value):
        if value is None:
            return FVGWidthBand.UNAVAILABLE
        if value < 0.25:
            return FVGWidthBand.NARROW
        if value <= 0.75:
            return FVGWidthBand.BALANCED
        return FVGWidthBand.WIDE

    @staticmethod
    def _body_band(value):
        if value is None:
            return FVGBodyBand.UNAVAILABLE
        if value < 0.5:
            return FVGBodyBand.LOW
        if value <= 0.75:
            return FVGBodyBand.MODERATE
        return FVGBodyBand.HIGH
