"""Immutable execution-cost stress contracts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite


class CostStressStatus(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIAL_VISIBLE_FILL = "PARTIAL_VISIBLE_FILL"


@dataclass(frozen=True, slots=True)
class CostStressContext:
    reference_notional: float
    spread_bps: float
    entry_slippage_bps: float
    exit_slippage_bps: float
    visible_fill_fraction: float
    funding_rate: float
    next_funding_at: datetime

    def __post_init__(self) -> None:
        values = (
            self.reference_notional, self.spread_bps,
            self.entry_slippage_bps, self.exit_slippage_bps,
            self.visible_fill_fraction, self.funding_rate,
        )
        if any(not isfinite(value) for value in values):
            raise ValueError("cost-stress context values must be finite")
        if self.reference_notional <= 0:
            raise ValueError("reference notional must be positive")
        if min(self.spread_bps, self.entry_slippage_bps, self.exit_slippage_bps) < 0:
            raise ValueError("spread and slippage must be non-negative")
        if not 0 < self.visible_fill_fraction <= 1:
            raise ValueError("visible fill fraction must be in (0, 1]")
        if self.next_funding_at.tzinfo is None or self.next_funding_at.utcoffset() != timedelta(0):
            raise ValueError("next_funding_at must use UTC")


@dataclass(frozen=True, slots=True)
class CostStressResult:
    trade_id: str
    observed_at: datetime
    reference_notional: float
    multiplier: int
    status: CostStressStatus
    visible_fill_fraction: float
    funding_events: int
    gross_r: float
    commission_r: float
    spread_r: float
    slippage_r: float | None
    funding_r: float
    net_r: float | None
    policy_version: str

    def __post_init__(self) -> None:
        if not self.trade_id or not self.policy_version:
            raise ValueError("cost-stress identity must not be empty")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() != timedelta(0):
            raise ValueError("observed_at must use UTC")
        if self.multiplier not in {1, 2, 3}:
            raise ValueError("cost-stress multiplier must be 1, 2, or 3")
        if self.funding_events < 0:
            raise ValueError("funding_events must be non-negative")
        required = (
            self.reference_notional, self.visible_fill_fraction, self.gross_r,
            self.commission_r, self.spread_r, self.funding_r,
        )
        if any(not isfinite(value) for value in required):
            raise ValueError("cost-stress result values must be finite")
        if self.reference_notional <= 0 or not 0 < self.visible_fill_fraction <= 1:
            raise ValueError("cost-stress size/fill values are invalid")
        if min(self.commission_r, self.spread_r, self.funding_r) < 0:
            raise ValueError("cost-stress costs must be non-negative")
        complete = self.status is CostStressStatus.COMPLETE
        if complete != (self.slippage_r is not None and self.net_r is not None):
            raise ValueError("only complete stress rows may report slippage/net R")
        if complete and (
            not isfinite(self.slippage_r) or self.slippage_r < 0
            or not isfinite(self.net_r)
        ):
            raise ValueError("complete cost-stress values are invalid")
