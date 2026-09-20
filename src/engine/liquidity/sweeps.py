"""Close-confirmed liquidity sweep detection over active causal targets."""

from bisect import bisect_left, bisect_right, insort
from collections import defaultdict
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
        if not pools:
            return self._detect_swing_sweeps(candles, ordered_swings)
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

    def _detect_swing_sweeps(
        self,
        candles: List[Candlestick],
        ordered_swings: List[SwingPoint],
    ) -> List[LiquiditySweep]:
        """Linearithmic swing-only path equivalent to the causal reference loop."""
        activation: dict[int, list[tuple[int, SwingPoint]]] = defaultdict(list)
        available_times = [item.available_at for item in candles]
        event_times = [item.event_time for item in candles]
        for order, swing in enumerate(ordered_swings):
            first = max(
                bisect_left(available_times, swing.confirmed_at),
                bisect_right(event_times, swing.event_time),
            )
            if first < len(candles):
                activation[first].append((order, swing))

        by_order = {order: swing for order, swing in enumerate(ordered_swings)}
        highs: list[tuple[float, int]] = []
        lows: list[tuple[float, int]] = []
        sweeps: List[LiquiditySweep] = []
        upper_order = len(ordered_swings)
        for candle_index, candle in enumerate(candles):
            for order, swing in activation.get(candle_index, ()):
                entry = (swing.price, order)
                insort(
                    highs if swing.swing_type is SwingType.SWING_HIGH else lows,
                    entry,
                )

            high_start = bisect_left(highs, (candle.close, -1))
            high_end = bisect_left(highs, (candle.high, -1))
            high_swept = highs[high_start:high_end]
            low_start = bisect_right(lows, (candle.low, upper_order))
            low_end = bisect_right(lows, (candle.close, upper_order))
            low_swept = lows[low_start:low_end]
            if not high_swept and not low_swept:
                continue
            del highs[high_start:high_end]
            del lows[low_start:low_end]
            for _price, order in sorted(high_swept + low_swept, key=lambda item: item[1]):
                sweeps.append(self._from_swing(candle, by_order[order]))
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
