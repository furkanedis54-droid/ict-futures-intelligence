"""Pure, closed-bar entry routes for the EXP-0024 offline ablation."""

from __future__ import annotations

from datetime import datetime, timedelta

from core.domain import (
    Candlestick,
    EntryPolicy,
    EntryRoute,
    EntryRouteResult,
    EntryRouteStatus,
    FVGType,
    FairValueGap,
    SignalSide,
    TradeSignal,
    trade_signal_id,
)


class EntryRouteConfirmer:
    """Evaluate registered routes without I/O or mutable cross-call state."""

    POLICY_VERSION = "exp0024-entry-routes-v1"
    UNION_TIE_ORDER = (
        EntryRoute.H1_REJECTION,
        EntryRoute.CSD,
        EntryRoute.IFVG,
    )

    def __init__(
        self,
        *,
        validity_window: timedelta = timedelta(hours=24),
        min_rr: float = 1.5,
        policy_version: str = POLICY_VERSION,
    ) -> None:
        if validity_window <= timedelta(0):
            raise ValueError("validity_window must be positive")
        if min_rr < 1.5:
            raise ValueError("min_rr must be at least 1.5")
        if not policy_version:
            raise ValueError("policy_version must not be empty")
        self.validity_window = validity_window
        self.min_rr = float(min_rr)
        self.policy_version = policy_version

    def confirm(
        self,
        signal: TradeSignal,
        candles: list[Candlestick],
        fvgs: list[FairValueGap],
        route: EntryRoute,
        *,
        evaluated_at: datetime | None = None,
    ) -> EntryRouteResult:
        if not isinstance(route, EntryRoute):
            raise TypeError("route must be an EntryRoute")
        expiry = signal.created_at + self.validity_window
        cutoff = evaluated_at or expiry
        self._validate_cutoff(signal, cutoff)
        observation_end = min(cutoff, expiry)
        eligible = self._eligible_candles(signal, candles, observation_end)
        if route is EntryRoute.H1_REJECTION:
            return self._confirm_rejection(signal, eligible, cutoff, expiry)
        if route is EntryRoute.CSD:
            return self._confirm_csd(signal, eligible, cutoff, expiry)
        if route is EntryRoute.IFVG:
            return self._confirm_ifvg(signal, eligible, fvgs, cutoff, expiry)
        return self._confirm_union(signal, candles, fvgs, cutoff, expiry)

    def _confirm_rejection(self, signal, candles, cutoff, expiry):
        touched = False
        for candle in candles:
            if self._stop_touched(signal, candle):
                return self._result(signal, EntryRoute.H1_REJECTION, EntryRouteStatus.STRUCTURALLY_INVALIDATED, candle.available_at)
            if not self._entry_touched(signal, candle):
                continue
            touched = True
            if self._directional_rejection(signal, candle):
                return self._confirmation(signal, EntryRoute.H1_REJECTION, candle)
        return self._unfinished(
            signal,
            EntryRoute.H1_REJECTION,
            cutoff,
            expiry,
            EntryRouteStatus.TOUCHED_WITHOUT_CONFIRMATION if touched else EntryRouteStatus.EXPIRED_UNTOUCHED,
        )

    def _confirm_csd(self, signal, candles, cutoff, expiry):
        touched = False
        reference_open = None
        reference_time = None
        for candle in candles:
            if self._stop_touched(signal, candle):
                return self._result(signal, EntryRoute.CSD, EntryRouteStatus.STRUCTURALLY_INVALIDATED, candle.available_at)
            if not touched:
                if not self._entry_touched(signal, candle):
                    continue
                touched = True
            if (
                reference_open is not None
                and candle.available_at > reference_time
                and self._closed_through_reference(signal, candle, reference_open)
            ):
                return self._confirmation(signal, EntryRoute.CSD, candle)
            if self._is_counter_delivery(signal, candle):
                reference_open = candle.open
                reference_time = candle.available_at
        return self._unfinished(
            signal,
            EntryRoute.CSD,
            cutoff,
            expiry,
            EntryRouteStatus.TOUCHED_WITHOUT_CONFIRMATION if touched else EntryRouteStatus.EXPIRED_UNTOUCHED,
        )

    def _confirm_ifvg(self, signal, candles, fvgs, cutoff, expiry):
        opposite = FVGType.BEARISH if signal.side is SignalSide.BUY else FVGType.BULLISH
        candidates = sorted(
            (
                gap for gap in fvgs
                if gap.symbol == signal.symbol
                and gap.timeframe == signal.timeframe
                and gap.fvg_type is opposite
                and gap.created_at > signal.created_at
                and gap.created_at <= min(cutoff, expiry)
            ),
            key=lambda gap: (gap.created_at, gap.bottom_price, gap.top_price),
        )
        inverted: tuple[FairValueGap, datetime] | None = None
        for candle in candles:
            if self._stop_touched(signal, candle):
                return self._result(signal, EntryRoute.IFVG, EntryRouteStatus.STRUCTURALLY_INVALIDATED, candle.available_at)
            if inverted is not None:
                gap, inverted_at = inverted
                if candle.available_at > inverted_at and self._ifvg_retest(signal, candle, gap):
                    return self._confirmation(signal, EntryRoute.IFVG, candle)
                continue
            for gap in candidates:
                if candle.available_at <= gap.created_at:
                    continue
                if self._inverts_in_setup_direction(signal, candle, gap):
                    inverted = (gap, candle.available_at)
                    break
        terminal = (
            EntryRouteStatus.INVERTED_WITHOUT_RETEST
            if inverted is not None
            else EntryRouteStatus.EXPIRED_WITHOUT_INVERSION
        )
        return self._unfinished(signal, EntryRoute.IFVG, cutoff, expiry, terminal)

    def _confirm_union(self, signal, candles, fvgs, cutoff, expiry):
        results = [
            self.confirm(signal, candles, fvgs, route, evaluated_at=cutoff)
            for route in self.UNION_TIE_ORDER
        ]
        confirmed = [item for item in results if item.status is EntryRouteStatus.CONFIRMED]
        if confirmed:
            first_time = min(item.decision_time for item in confirmed)
            satisfied = tuple(
                route for route in self.UNION_TIE_ORDER
                if any(
                    item.route is route and item.decision_time == first_time
                    for item in confirmed
                )
            )
            winner = next(item for item in confirmed if item.route is satisfied[0])
            signal_value = winner.confirmed_signal
            if signal_value is None:
                raise RuntimeError("confirmed route is missing its signal")
            union_signal = self._market_signal(signal, signal_value.trigger_candle, "CONTROLLED_UNION")
            return EntryRouteResult(
                trade_signal_id(signal), EntryRoute.CONTROLLED_UNION,
                EntryRouteStatus.CONFIRMED, first_time, union_signal,
                satisfied, self.policy_version,
            )
        invalidations = [
            item for item in results
            if item.status is EntryRouteStatus.STRUCTURALLY_INVALIDATED
        ]
        if invalidations:
            return self._result(
                signal, EntryRoute.CONTROLLED_UNION,
                EntryRouteStatus.STRUCTURALLY_INVALIDATED,
                min(item.decision_time for item in invalidations),
            )
        status = (
            EntryRouteStatus.PENDING
            if cutoff < expiry
            else EntryRouteStatus.NO_ROUTE_CONFIRMED
        )
        return self._result(signal, EntryRoute.CONTROLLED_UNION, status, cutoff if cutoff < expiry else expiry)

    def _confirmation(self, signal, route, candle):
        entry = candle.close
        valid = (
            signal.stop_loss < entry < signal.take_profit
            if signal.side is SignalSide.BUY
            else signal.take_profit < entry < signal.stop_loss
        )
        if not valid:
            return self._result(signal, route, EntryRouteStatus.CONFIRMATION_GEOMETRY_INVALID, candle.available_at)
        rr = abs(signal.take_profit - entry) / abs(entry - signal.stop_loss)
        if rr < self.min_rr:
            return self._result(signal, route, EntryRouteStatus.CONFIRMATION_RR_BELOW_MINIMUM, candle.available_at)
        confirmed = self._market_signal(signal, candle, route.value)
        return EntryRouteResult(
            trade_signal_id(signal), route, EntryRouteStatus.CONFIRMED,
            candle.available_at, confirmed, (route,), self.policy_version,
        )

    def _market_signal(self, base, candle, suffix):
        entry = candle.close
        rr = abs(base.take_profit - entry) / abs(entry - base.stop_loss)
        return TradeSignal(
            symbol=base.symbol,
            timeframe=base.timeframe,
            side=base.side,
            entry_price=entry,
            stop_loss=base.stop_loss,
            take_profit=base.take_profit,
            risk_reward_ratio=rr,
            trigger_candle=candle,
            created_at=candle.available_at,
            setup_type=f"{base.setup_type}_{suffix}",
            entry_policy=EntryPolicy.MARKET_CONFIRMATION,
            htf_trend_aligned=base.htf_trend_aligned,
            htf_key_zone_aligned=base.htf_key_zone_aligned,
        )

    def _unfinished(self, signal, route, cutoff, expiry, terminal):
        status = EntryRouteStatus.PENDING if cutoff < expiry else terminal
        return self._result(signal, route, status, cutoff if cutoff < expiry else expiry)

    def _result(self, signal, route, status, decision_time):
        return EntryRouteResult(
            trade_signal_id(signal), route, status, decision_time,
            None, (), self.policy_version,
        )

    @staticmethod
    def _eligible_candles(signal, candles, observation_end):
        return sorted(
            (
                candle for candle in candles
                if candle.symbol == signal.symbol
                and candle.timeframe == signal.timeframe
                and candle.available_at > signal.created_at
                and candle.available_at <= observation_end
            ),
            key=lambda candle: (candle.available_at, candle.event_time),
        )

    @staticmethod
    def _validate_cutoff(signal, cutoff):
        if cutoff.tzinfo is None or cutoff.utcoffset() != timedelta(0):
            raise ValueError("evaluated_at must use UTC")
        if cutoff < signal.created_at:
            raise ValueError("evaluated_at cannot precede signal creation")

    @staticmethod
    def _stop_touched(signal, candle):
        return candle.low <= signal.stop_loss if signal.side is SignalSide.BUY else candle.high >= signal.stop_loss

    @staticmethod
    def _entry_touched(signal, candle):
        return candle.low <= signal.entry_price <= candle.high

    @staticmethod
    def _directional_rejection(signal, candle):
        return (
            candle.close > signal.entry_price and candle.close > candle.open
            if signal.side is SignalSide.BUY
            else candle.close < signal.entry_price and candle.close < candle.open
        )

    @staticmethod
    def _is_counter_delivery(signal, candle):
        return candle.close < candle.open if signal.side is SignalSide.BUY else candle.close > candle.open

    @staticmethod
    def _closed_through_reference(signal, candle, reference):
        return candle.close > reference if signal.side is SignalSide.BUY else candle.close < reference

    @staticmethod
    def _inverts_in_setup_direction(signal, candle, gap):
        return candle.close > gap.top_price if signal.side is SignalSide.BUY else candle.close < gap.bottom_price

    @staticmethod
    def _ifvg_retest(signal, candle, gap):
        overlaps = candle.low <= gap.top_price and candle.high >= gap.bottom_price
        closes_beyond = candle.close > gap.top_price if signal.side is SignalSide.BUY else candle.close < gap.bottom_price
        directional = candle.close > candle.open if signal.side is SignalSide.BUY else candle.close < candle.open
        return overlaps and closes_beyond and directional
