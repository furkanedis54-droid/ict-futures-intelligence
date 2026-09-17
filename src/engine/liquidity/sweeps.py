"""Close-confirmed liquidity sweep detection over active causal targets."""

from typing import List

from core.domain import (
    Candlestick,
    LiquidityPool,
    LiquiditySweep,
    LiquidityType,
    PoolStatus,
    SweepType,
    SwingPoint,
    SwingType,
)
from data.validation import DataValidator


class LiquiditySweepDetector:
    """Distinguish wick raids from body breaks without future targets."""

    def detect_sweeps(
        self,
        candles: List[Candlestick],
        pools: List[LiquidityPool],
        swings: List[SwingPoint],
    ) -> List[LiquiditySweep]:
        if not candles or (not pools and not swings):
            return []
        validation = DataValidator().validate_candlesticks(candles)
        if not validation.is_valid:
            raise ValueError(f"invalid candle stream: {validation.error_type}")
        if any(
            current.available_at < previous.available_at
            for previous, current in zip(candles, candles[1:])
        ):
            raise ValueError("candle availability times must be chronological")

        symbol = candles[0].symbol
        timeframe = candles[0].timeframe
        if any(
            pool.symbol != symbol or pool.timeframe != timeframe
            for pool in pools
        ) or any(
            swing.symbol != symbol or swing.timeframe != timeframe
            for swing in swings
        ):
            raise ValueError("liquidity targets must match the candle stream")
        if len(set(pools)) != len(pools) or len(set(swings)) != len(swings):
            raise ValueError("liquidity targets must not contain duplicates")

        ordered_pools = sorted(
            pools,
            key=lambda pool: (
                pool.created_at,
                pool.pool_type.value,
                pool.level_price,
            ),
        )
        ordered_swings = sorted(
            swings,
            key=lambda swing: (
                swing.confirmed_at,
                swing.bar_index,
                swing.swing_type.value,
            ),
        )
        consumed_pools: set[LiquidityPool] = set()
        consumed_swings: set[SwingPoint] = set()
        sweeps: List[LiquiditySweep] = []

        for candle in candles:
            formed_pools = [
                pool
                for pool in ordered_pools
                if pool.created_at <= candle.available_at
                and max(
                    swing.event_time for swing in pool.swing_points
                ) < candle.event_time
            ]
            pooled_swings = {
                swing for pool in formed_pools for swing in pool.swing_points
            }

            for pool in formed_pools:
                if (
                    pool.status is not PoolStatus.ACTIVE
                    or pool in consumed_pools
                    or any(
                        swing in consumed_swings for swing in pool.swing_points
                    )
                    or not self._pool_is_swept(candle, pool)
                ):
                    continue
                sweep = self._from_pool(candle, pool)
                sweeps.append(sweep)
                consumed_pools.add(pool)
                consumed_swings.update(pool.swing_points)

            active_swings = [
                swing
                for swing in ordered_swings
                if swing.confirmed_at <= candle.available_at
                and swing.event_time < candle.event_time
                and swing not in consumed_swings
                and swing not in pooled_swings
            ]
            for swing in active_swings:
                if not self._swing_is_swept(candle, swing):
                    continue
                sweeps.append(self._from_swing(candle, swing))
                consumed_swings.add(swing)

        return sweeps

    @staticmethod
    def _pool_is_swept(candle: Candlestick, pool: LiquidityPool) -> bool:
        if pool.pool_type is LiquidityType.EQH:
            return candle.high > pool.level_price and candle.close <= pool.level_price
        return candle.low < pool.level_price and candle.close >= pool.level_price

    @staticmethod
    def _swing_is_swept(candle: Candlestick, swing: SwingPoint) -> bool:
        if swing.swing_type is SwingType.SWING_HIGH:
            return candle.high > swing.price and candle.close <= swing.price
        return candle.low < swing.price and candle.close >= swing.price

    @staticmethod
    def _from_pool(
        candle: Candlestick, pool: LiquidityPool
    ) -> LiquiditySweep:
        return LiquiditySweep(
            symbol=candle.symbol,
            timeframe=candle.timeframe,
            sweep_type=(
                SweepType.BSL_SWEEP
                if pool.pool_type is LiquidityType.EQH
                else SweepType.SSL_SWEEP
            ),
            swept_level_price=pool.level_price,
            sweeping_candle=candle,
            associated_pool=pool,
            event_time=candle.event_time,
            confirmed_at=candle.available_at,
        )

    @staticmethod
    def _from_swing(
        candle: Candlestick, swing: SwingPoint
    ) -> LiquiditySweep:
        return LiquiditySweep(
            symbol=candle.symbol,
            timeframe=candle.timeframe,
            sweep_type=(
                SweepType.BSL_SWEEP
                if swing.swing_type is SwingType.SWING_HIGH
                else SweepType.SSL_SWEEP
            ),
            swept_level_price=swing.price,
            sweeping_candle=candle,
            associated_swing=swing,
            event_time=candle.event_time,
            confirmed_at=candle.available_at,
        )
