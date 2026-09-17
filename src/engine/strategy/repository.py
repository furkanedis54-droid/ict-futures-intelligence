"""Append-only, point-in-time repository for immutable signal snapshots."""

from dataclasses import replace
from datetime import datetime, timedelta
from typing import List, Optional

from core.domain import Candlestick, SignalSide, SignalStatus, TradeSignal
from data.validation import DataValidator


SignalHistory = List[tuple[datetime, TradeSignal]]


class SignalRepository:
    """Retain every signal transition so historical queries never repaint."""

    def __init__(self, ttl_bars: int = 12) -> None:
        if (
            not isinstance(ttl_bars, int)
            or isinstance(ttl_bars, bool)
            or ttl_bars <= 0
        ):
            raise ValueError("ttl_bars must be a positive integer")
        self._ttl_bars = ttl_bars
        self._histories: List[SignalHistory] = []

    def add_signals(self, signals: List[TradeSignal]) -> None:
        existing = {
            self._identity(history[0][1]) for history in self._histories
        }
        additions: List[SignalHistory] = []
        for signal in signals:
            if signal.status is not SignalStatus.PENDING:
                raise ValueError("new signals must have PENDING status")
            identity = self._identity(signal)
            if identity in existing:
                raise ValueError("duplicate signal")
            existing.add(identity)
            additions.append([(signal.created_at, signal)])
        self._histories.extend(additions)
        self._histories.sort(
            key=lambda history: (
                history[0][1].created_at,
                history[0][1].symbol,
                history[0][1].timeframe,
                history[0][1].side.value,
                history[0][1].entry_price,
            )
        )

    def update_signal_statuses(
        self,
        candles: List[Candlestick],
        as_of: Optional[datetime] = None,
    ) -> None:
        if as_of is not None:
            self._require_utc(as_of, "as_of")
        eligible = [
            candle for candle in candles
            if as_of is None or candle.available_at <= as_of
        ]
        streams: dict[tuple[str, str], List[Candlestick]] = {}
        for candle in eligible:
            streams.setdefault((candle.symbol, candle.timeframe), []).append(candle)
        for stream in streams.values():
            validation = DataValidator().validate_candlesticks(stream)
            if not validation.is_valid:
                raise ValueError(f"invalid candle stream: {validation.error_type}")
            if any(
                current.available_at < previous.available_at
                for previous, current in zip(stream, stream[1:])
            ):
                raise ValueError("candle availability times must be chronological")

        for history in self._histories:
            current = history[-1][1]
            if current.status is not SignalStatus.PENDING:
                continue
            later_candles = [
                candle
                for candle in streams.get((current.symbol, current.timeframe), [])
                if candle.available_at > current.created_at
            ]
            for bar_count, candle in enumerate(later_candles, start=1):
                if candle.low <= current.entry_price <= candle.high:
                    self._append_transition(
                        history, current, SignalStatus.TRIGGERED, candle.available_at
                    )
                    break
                invalidated = (
                    current.side is SignalSide.BUY
                    and candle.close <= current.stop_loss
                ) or (
                    current.side is SignalSide.SELL
                    and candle.close >= current.stop_loss
                )
                if invalidated:
                    self._append_transition(
                        history, current, SignalStatus.CANCELLED, candle.available_at
                    )
                    break
                if bar_count >= self._ttl_bars:
                    self._append_transition(
                        history, current, SignalStatus.EXPIRED, candle.available_at
                    )
                    break

    def get_signals_as_of(
        self,
        as_of: datetime,
        status: Optional[SignalStatus] = None,
    ) -> List[TradeSignal]:
        self._require_utc(as_of, "as_of")
        if status is not None and not isinstance(status, SignalStatus):
            raise TypeError("status must be a SignalStatus or None")
        snapshots: List[TradeSignal] = []
        for history in self._histories:
            if history[0][0] > as_of:
                continue
            known = [snapshot for timestamp, snapshot in history if timestamp <= as_of]
            if not known:
                continue
            snapshot = known[-1]
            if status is None or snapshot.status is status:
                snapshots.append(snapshot)
        return snapshots

    @staticmethod
    def _append_transition(
        history: SignalHistory,
        signal: TradeSignal,
        status: SignalStatus,
        resolved_at: datetime,
    ) -> None:
        history.append(
            (
                resolved_at,
                replace(signal, status=status, resolved_at=resolved_at),
            )
        )

    @staticmethod
    def _identity(signal: TradeSignal) -> tuple[object, ...]:
        return (
            signal.symbol,
            signal.timeframe,
            signal.side,
            signal.entry_price,
            signal.stop_loss,
            signal.take_profit,
            signal.setup_type,
            signal.created_at,
        )

    @staticmethod
    def _require_utc(value: datetime, field_name: str) -> None:
        if not isinstance(value, datetime):
            raise TypeError(f"{field_name} must be a datetime")
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field_name} must be timezone-aware")
        if value.utcoffset() != timedelta(0):
            raise ValueError(f"{field_name} must use UTC")
