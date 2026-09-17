"""Point-in-time internal/external swing hierarchy classification."""

from datetime import datetime, timedelta
from typing import List, Optional, Tuple

from core.domain import DealingRange, StructureBreak, SwingPoint, SwingType


class StructureHierarchyEngine:
    """Classify swings using only evidence available at the requested time."""

    def classify_structure(
        self,
        swings: List[SwingPoint],
        breaks: List[StructureBreak],
        as_of: datetime | None = None,
    ) -> Tuple[List[SwingPoint], List[SwingPoint]]:
        """Return ``(external_swings, internal_swings)`` in confirmation order."""
        if as_of is not None:
            self._require_utc(as_of, "as_of")
        if len(set(swings)) != len(swings):
            raise ValueError("swings must not contain duplicates")
        swing_set = set(swings)
        if any(item.broken_swing not in swing_set for item in breaks):
            raise ValueError("every broken swing must be present in swings")

        eligible_swings = [
            swing
            for swing in swings
            if as_of is None or swing.confirmed_at <= as_of
        ]
        if not eligible_swings:
            return [], []
        self._require_single_stream(eligible_swings)

        eligible_breaks = [
            item
            for item in breaks
            if as_of is None or item.confirmed_at <= as_of
        ]
        broken_swings = {item.broken_swing for item in eligible_breaks}
        ordered = sorted(
            eligible_swings,
            key=lambda swing: (
                swing.confirmed_at,
                swing.event_time,
                swing.bar_index,
                swing.swing_type.value,
            ),
        )

        external: List[SwingPoint] = []
        internal: List[SwingPoint] = []
        highest_external_high: float | None = None
        lowest_external_low: float | None = None

        for swing in ordered:
            if swing.swing_type is SwingType.SWING_HIGH:
                extends_external = (
                    highest_external_high is None
                    or swing.price > highest_external_high
                )
            else:
                extends_external = (
                    lowest_external_low is None
                    or swing.price < lowest_external_low
                )

            if extends_external or swing in broken_swings:
                external.append(swing)
                if swing.swing_type is SwingType.SWING_HIGH:
                    highest_external_high = (
                        swing.price
                        if highest_external_high is None
                        else max(highest_external_high, swing.price)
                    )
                else:
                    lowest_external_low = (
                        swing.price
                        if lowest_external_low is None
                        else min(lowest_external_low, swing.price)
                    )
            else:
                internal.append(swing)

        return external, internal

    def get_current_dealing_range(
        self,
        external_swings: List[SwingPoint],
        as_of: datetime | None = None,
    ) -> Optional[DealingRange]:
        if as_of is not None:
            self._require_utc(as_of, "as_of")
        eligible = [
            swing
            for swing in external_swings
            if as_of is None or swing.confirmed_at <= as_of
        ]
        if not eligible:
            return None
        self._require_single_stream(eligible)

        highs = [
            swing
            for swing in eligible
            if swing.swing_type is SwingType.SWING_HIGH
        ]
        lows = [
            swing
            for swing in eligible
            if swing.swing_type is SwingType.SWING_LOW
        ]
        if not highs or not lows:
            return None

        high = max(highs, key=self._recency_key)
        low = max(lows, key=self._recency_key)
        return DealingRange(
            symbol=high.symbol,
            timeframe=high.timeframe,
            high_swing=high,
            low_swing=low,
            equilibrium_price=(high.price + low.price) / 2,
            event_time=max(high.event_time, low.event_time),
            confirmed_at=max(high.confirmed_at, low.confirmed_at),
        )

    @staticmethod
    def _recency_key(swing: SwingPoint) -> tuple[datetime, datetime, int]:
        return swing.confirmed_at, swing.event_time, swing.bar_index

    @staticmethod
    def _require_single_stream(swings: List[SwingPoint]) -> None:
        identity = {(swing.symbol, swing.timeframe) for swing in swings}
        if len(identity) != 1:
            raise ValueError("swings must belong to one symbol and timeframe")

    @staticmethod
    def _require_utc(value: datetime, field_name: str) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field_name} must be timezone-aware")
        if value.utcoffset() != timedelta(0):
            raise ValueError(f"{field_name} must use UTC")
