"""Pure normalized-R aggregate portfolio veto policy."""

from __future__ import annotations

from datetime import datetime

from core.domain import (
    HTFShadowTradePlan,
    PortfolioExposure,
    PortfolioRiskDecision,
    PortfolioRiskReason,
    PortfolioRiskVerdict,
)


class PortfolioRiskPolicy:
    def __init__(
        self,
        *,
        symbol_clusters: dict[str, str],
        proposed_risk_r: float,
        max_total_risk_r: float,
        max_directional_risk_r: float,
        max_cluster_risk_r: float,
        max_symbol_risk_r: float,
        policy_version: str,
    ) -> None:
        self.symbol_clusters = {
            str(symbol).upper(): str(cluster)
            for symbol, cluster in symbol_clusters.items()
        }
        self.proposed_risk_r = float(proposed_risk_r)
        self.max_total_risk_r = float(max_total_risk_r)
        self.max_directional_risk_r = float(max_directional_risk_r)
        self.max_cluster_risk_r = float(max_cluster_risk_r)
        self.max_symbol_risk_r = float(max_symbol_risk_r)
        self.policy_version = policy_version
        if not policy_version or not self.symbol_clusters:
            raise ValueError("portfolio risk policy identity/config must not be empty")
        if min(
            self.proposed_risk_r, self.max_total_risk_r,
            self.max_directional_risk_r, self.max_cluster_risk_r,
            self.max_symbol_risk_r,
        ) <= 0:
            raise ValueError("portfolio risk policy values must be positive")

    def evaluate(
        self,
        plan: HTFShadowTradePlan,
        open_exposures: tuple[PortfolioExposure, ...],
        *,
        decision_at: datetime,
    ) -> PortfolioRiskDecision:
        cluster = self.symbol_clusters.get(plan.symbol)
        total = sum(item.risk_r for item in open_exposures)
        directional = sum(
            item.risk_r for item in open_exposures if item.side is plan.side
        )
        clustered = sum(
            item.risk_r for item in open_exposures
            if cluster is not None and item.cluster == cluster
        )
        symbol = sum(
            item.risk_r for item in open_exposures if item.symbol == plan.symbol
        )
        proposed = self.proposed_risk_r
        if cluster is None:
            verdict, reason, cluster = (
                PortfolioRiskVerdict.VETO,
                PortfolioRiskReason.MISSING_CLUSTER,
                "UNMAPPED",
            )
        elif symbol + proposed > self.max_symbol_risk_r:
            verdict, reason = PortfolioRiskVerdict.VETO, PortfolioRiskReason.SYMBOL_RISK_LIMIT
        elif directional + proposed > self.max_directional_risk_r:
            verdict, reason = PortfolioRiskVerdict.VETO, PortfolioRiskReason.DIRECTIONAL_RISK_LIMIT
        elif clustered + proposed > self.max_cluster_risk_r:
            verdict, reason = PortfolioRiskVerdict.VETO, PortfolioRiskReason.CLUSTER_RISK_LIMIT
        elif total + proposed > self.max_total_risk_r:
            verdict, reason = PortfolioRiskVerdict.VETO, PortfolioRiskReason.TOTAL_OPEN_RISK_LIMIT
        else:
            verdict, reason = PortfolioRiskVerdict.APPROVE, PortfolioRiskReason.WITHIN_LIMITS
        return PortfolioRiskDecision(
            trade_id=plan.trade_id, symbol=plan.symbol, side=plan.side,
            cluster=cluster, decision_at=decision_at, verdict=verdict,
            reason_code=reason, proposed_risk_r=proposed,
            total_risk_before_r=total, directional_risk_before_r=directional,
            cluster_risk_before_r=clustered, symbol_risk_before_r=symbol,
            max_total_risk_r=self.max_total_risk_r,
            max_directional_risk_r=self.max_directional_risk_r,
            max_cluster_risk_r=self.max_cluster_risk_r,
            max_symbol_risk_r=self.max_symbol_risk_r,
            policy_version=self.policy_version,
        )
