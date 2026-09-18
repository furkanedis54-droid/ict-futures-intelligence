"""Deterministic structural-stop sanity checks."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any


@dataclass(frozen=True, slots=True)
class StopGuardDecision:
    approved: bool
    reason_code: str
    stop_ticks: Decimal | None
    required_ticks: Decimal


class StructuralStopGuard:
    """Veto stops that span too few venue price increments.

    The guard never moves or manufactures a stop.  It only validates the
    strategy's structural invalidation against explicit venue precision.
    """

    def __init__(self, min_ticks: Decimal | int | str = Decimal("3")) -> None:
        self.min_ticks = Decimal(str(min_ticks))
        if not self.min_ticks.is_finite() or self.min_ticks <= 0:
            raise ValueError("min_ticks must be finite and positive")

    def evaluate(self, signal: Any, price_step: Decimal | str | float | None) -> StopGuardDecision:
        try:
            step = Decimal(str(price_step))
        except (InvalidOperation, TypeError, ValueError):
            return StopGuardDecision(False, "MISSING_PRICE_STEP", None, self.min_ticks)
        if not step.is_finite() or step <= 0:
            return StopGuardDecision(False, "INVALID_PRICE_STEP", None, self.min_ticks)
        distance = abs(Decimal(str(signal.entry_price)) - Decimal(str(signal.stop_loss)))
        stop_ticks = distance / step
        if stop_ticks < self.min_ticks:
            return StopGuardDecision(False, "STOP_BELOW_MIN_TICKS", stop_ticks, self.min_ticks)
        return StopGuardDecision(True, "APPROVED", stop_ticks, self.min_ticks)
