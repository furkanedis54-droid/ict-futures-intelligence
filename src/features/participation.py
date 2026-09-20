"""Causal relative-volume measurements with no decision authority."""

from __future__ import annotations

from statistics import median

from core.domain import (
    ParticipationObservation,
    RelativeVolumeBand,
    trade_signal_id,
)


class ParticipationAnnotator:
    POLICY_VERSION = "exp0026-relative-volume-v1"

    def observe(self, base_signal, confirmed_signal, four_hour, hourly, provenance):
        if provenance.signal_id != trade_signal_id(base_signal):
            raise ValueError("provenance must match the base signal")
        mss = next(
            (
                candle for candle in four_hour
                if candle.symbol == base_signal.symbol
                and candle.available_at == provenance.mss_confirmed_at
            ),
            None,
        )
        confirmation = confirmed_signal.trigger_candle
        mss_ratio = self._relative_volume(mss, four_hour)
        confirmation_ratio = self._relative_volume(confirmation, hourly)
        return ParticipationObservation(
            base_signal_id=trade_signal_id(base_signal),
            confirmed_signal_id=trade_signal_id(confirmed_signal),
            observed_at=confirmed_signal.created_at,
            mss_4h_relative_volume=mss_ratio,
            mss_4h_band=self._band(mss_ratio),
            confirmation_1h_relative_volume=confirmation_ratio,
            confirmation_1h_band=self._band(confirmation_ratio),
            policy_version=self.POLICY_VERSION,
        )

    @staticmethod
    def _relative_volume(candle, stream):
        if candle is None:
            return None
        preceding = sorted(
            (
                item for item in stream
                if item.symbol == candle.symbol
                and item.timeframe == candle.timeframe
                and item.available_at < candle.available_at
            ),
            key=lambda item: (item.available_at, item.event_time),
        )
        if len(preceding) < 20:
            return None
        context = median(item.volume for item in preceding[-20:])
        return candle.volume / context if context > 0 else None

    @staticmethod
    def _band(value):
        if value is None:
            return RelativeVolumeBand.UNAVAILABLE
        if value < 0.75:
            return RelativeVolumeBand.BELOW_CONTEXT
        if value <= 1.5:
            return RelativeVolumeBand.TYPICAL
        return RelativeVolumeBand.ELEVATED
