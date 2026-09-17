"""Point-in-time lifecycle projection for immutable liquidity pools."""

from dataclasses import replace
from datetime import datetime, timedelta
from typing import List, Optional

from core.domain import Candlestick, LiquidityPool, LiquidityType, PoolStatus
from data.validation import DataValidator


class LiquidityLifecycleManager:
    """Resolve pools from candle closes without mutating historical state."""

    def update_pool_states(
        self,
        pools: List[LiquidityPool],
        candles: List[Candlestick],
        as_of: Optional[datetime] = None,
    ) -> List[LiquidityPool]:
        if as_of is not None:
            self._require_utc(as_of, "as_of")
        if len(set(pools)) != len(pools):
            raise ValueError("pools must not contain duplicates")

        eligible_candles = [
            candle
            for candle in candles
            if as_of is None or candle.available_at <= as_of
        ]
        if eligible_candles:
            validation = DataValidator().validate_candlesticks(eligible_candles)
            if not validation.is_valid:
                raise ValueError(f"invalid candle stream: {validation.error_type}")
            if any(
                current.available_at < previous.available_at
                for previous, current in zip(
                    eligible_candles, eligible_candles[1:]
                )
            ):
                raise ValueError(
                    "candle availability times must be chronological"
                )
            symbol = eligible_candles[0].symbol
            timeframe = eligible_candles[0].timeframe
            if any(
                pool.symbol != symbol or pool.timeframe != timeframe
                for pool in pools
            ):
                raise ValueError("pools must match the candle stream")

        updated: List[LiquidityPool] = []
        for pool in pools:
            if as_of is not None and pool.created_at > as_of:
                continue

            projected = pool
            if (
                pool.status is not PoolStatus.ACTIVE
                and as_of is not None
                and pool.resolved_at is not None
                and pool.resolved_at > as_of
            ):
                projected = replace(
                    pool,
                    status=PoolStatus.ACTIVE,
                    resolved_at=None,
                )
            elif pool.status is not PoolStatus.ACTIVE:
                updated.append(pool)
                continue

            latest_pool_event = max(
                swing.event_time for swing in projected.swing_points
            )
            resolved = projected
            for candle in eligible_candles:
                if candle.available_at < projected.created_at:
                    continue
                if candle.event_time <= latest_pool_event:
                    continue
                status = self._resolution_status(candle, projected)
                if status is None:
                    continue
                resolved = replace(
                    projected,
                    status=status,
                    resolved_at=candle.available_at,
                )
                break
            updated.append(resolved)

        return updated

    @staticmethod
    def _resolution_status(
        candle: Candlestick, pool: LiquidityPool
    ) -> PoolStatus | None:
        if pool.pool_type is LiquidityType.EQH:
            if candle.close > pool.level_price:
                return PoolStatus.INVALIDATED
            if candle.high > pool.level_price:
                return PoolStatus.SWEPT
            return None
        if candle.close < pool.level_price:
            return PoolStatus.INVALIDATED
        if candle.low < pool.level_price:
            return PoolStatus.SWEPT
        return None

    @staticmethod
    def _require_utc(value: datetime, field_name: str) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field_name} must be timezone-aware")
        if value.utcoffset() != timedelta(0):
            raise ValueError(f"{field_name} must use UTC")
