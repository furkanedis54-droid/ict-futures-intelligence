"""Deterministic EQH/EQL detection from confirmed swing points."""

from collections import defaultdict
from datetime import datetime, timedelta
from math import isfinite
from typing import List, Optional

from core.domain import LiquidityPool, LiquidityType, SwingPoint, SwingType


class LiquidityPoolDetector:
    """Cluster same-side swings whose full price span is within tolerance."""

    def __init__(self, tolerance_pct: float = 0.001) -> None:
        if (
            isinstance(tolerance_pct, bool)
            or not isinstance(tolerance_pct, (int, float))
            or not isfinite(tolerance_pct)
            or tolerance_pct < 0
        ):
            raise ValueError("tolerance_pct must be finite and non-negative")
        self._tolerance_pct = float(tolerance_pct)

    def detect_pools(
        self,
        swings: List[SwingPoint],
        as_of: Optional[datetime] = None,
    ) -> List[LiquidityPool]:
        if as_of is not None:
            self._require_utc(as_of, "as_of")
        if len(set(swings)) != len(swings):
            raise ValueError("swings must not contain duplicates")

        eligible = [
            swing
            for swing in swings
            if as_of is None or swing.confirmed_at <= as_of
        ]
        grouped: dict[
            tuple[str, str, SwingType], List[SwingPoint]
        ] = defaultdict(list)
        for swing in eligible:
            grouped[(swing.symbol, swing.timeframe, swing.swing_type)].append(
                swing
            )

        pools: List[LiquidityPool] = []
        for key in sorted(
            grouped,
            key=lambda item: (item[0], item[1], item[2].value),
        ):
            symbol, timeframe, swing_type = key
            price_ordered = sorted(
                grouped[key],
                key=lambda swing: (
                    swing.price,
                    swing.confirmed_at,
                    swing.event_time,
                    swing.bar_index,
                ),
            )
            cluster: List[SwingPoint] = []
            for swing in price_ordered:
                candidate = [*cluster, swing]
                if cluster and not self._within_tolerance(candidate):
                    self._append_pool(
                        pools, symbol, timeframe, swing_type, cluster
                    )
                    cluster = [swing]
                else:
                    cluster = candidate
            self._append_pool(pools, symbol, timeframe, swing_type, cluster)

        return sorted(
            pools,
            key=lambda pool: (
                pool.created_at,
                pool.symbol,
                pool.timeframe,
                pool.pool_type.value,
                pool.level_price,
            ),
        )

    def _within_tolerance(self, swings: List[SwingPoint]) -> bool:
        prices = [swing.price for swing in swings]
        level = sum(prices) / len(prices)
        return (max(prices) - min(prices)) / level <= self._tolerance_pct

    @staticmethod
    def _append_pool(
        pools: List[LiquidityPool],
        symbol: str,
        timeframe: str,
        swing_type: SwingType,
        swings: List[SwingPoint],
    ) -> None:
        if len(swings) < 2:
            return
        chronological = tuple(
            sorted(
                swings,
                key=lambda swing: (
                    swing.confirmed_at,
                    swing.event_time,
                    swing.bar_index,
                ),
            )
        )
        pools.append(
            LiquidityPool(
                symbol=symbol,
                timeframe=timeframe,
                pool_type=(
                    LiquidityType.EQH
                    if swing_type is SwingType.SWING_HIGH
                    else LiquidityType.EQL
                ),
                level_price=sum(
                    swing.price for swing in chronological
                ) / len(chronological),
                swing_points=chronological,
                created_at=max(
                    swing.confirmed_at for swing in chronological
                ),
            )
        )

    @staticmethod
    def _require_utc(value: datetime, field_name: str) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field_name} must be timezone-aware")
        if value.utcoffset() != timedelta(0):
            raise ValueError(f"{field_name} must use UTC")
