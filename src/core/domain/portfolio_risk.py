"""Immutable normalized-R portfolio authority contracts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite

from .signal import SignalSide


class PortfolioRiskVerdict(str, Enum):
    APPROVE = "APPROVE"
    VETO = "VETO"


class PortfolioRiskReason(str, Enum):
    WITHIN_LIMITS = "WITHIN_LIMITS"
    SYMBOL_RISK_LIMIT = "SYMBOL_RISK_LIMIT"
    DIRECTIONAL_RISK_LIMIT = "DIRECTIONAL_RISK_LIMIT"
    CLUSTER_RISK_LIMIT = "CLUSTER_RISK_LIMIT"
    TOTAL_OPEN_RISK_LIMIT = "TOTAL_OPEN_RISK_LIMIT"
    MISSING_CLUSTER = "MISSING_CLUSTER"


@dataclass(frozen=True, slots=True)
class PortfolioExposure:
    trade_id: str
    symbol: str
    side: SignalSide
    cluster: str
    risk_r: float

    def __post_init__(self) -> None:
        if not all((self.trade_id, self.symbol, self.cluster)):
            raise ValueError("portfolio exposure identity must not be empty")
        if not isfinite(self.risk_r) or self.risk_r <= 0:
            raise ValueError("portfolio exposure risk_r must be positive")


@dataclass(frozen=True, slots=True)
class PortfolioRiskDecision:
    trade_id: str
    symbol: str
    side: SignalSide
    cluster: str
    decision_at: datetime
    verdict: PortfolioRiskVerdict
    reason_code: PortfolioRiskReason
    proposed_risk_r: float
    total_risk_before_r: float
    directional_risk_before_r: float
    cluster_risk_before_r: float
    symbol_risk_before_r: float
    max_total_risk_r: float
    max_directional_risk_r: float
    max_cluster_risk_r: float
    max_symbol_risk_r: float
    policy_version: str

    def __post_init__(self) -> None:
        if not all((self.trade_id, self.symbol, self.cluster, self.policy_version)):
            raise ValueError("portfolio decision identity must not be empty")
        if self.decision_at.tzinfo is None or self.decision_at.utcoffset() != timedelta(0):
            raise ValueError("portfolio decision_at must use UTC")
        values = (
            self.proposed_risk_r, self.total_risk_before_r,
            self.directional_risk_before_r, self.cluster_risk_before_r,
            self.symbol_risk_before_r, self.max_total_risk_r,
            self.max_directional_risk_r, self.max_cluster_risk_r,
            self.max_symbol_risk_r,
        )
        if any(not isfinite(value) or value < 0 for value in values):
            raise ValueError("portfolio decision risk values must be non-negative")
        if self.proposed_risk_r <= 0 or min(
            self.max_total_risk_r, self.max_directional_risk_r,
            self.max_cluster_risk_r, self.max_symbol_risk_r,
        ) <= 0:
            raise ValueError("portfolio proposed risk and limits must be positive")
