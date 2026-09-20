"""Deterministic structural-stop sanity checks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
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


@dataclass(frozen=True, slots=True)
class ExecutionCostDecision:
    approved: bool
    reason_code: str
    structural_risk: Decimal
    estimated_stop_cost: Decimal
    estimated_stop_cost_r: Decimal
    estimated_target_cost_r: Decimal
    gross_reward_r: Decimal
    net_reward_r: Decimal
    max_stop_cost_r: Decimal
    min_net_reward_r: Decimal
    policy_version: str


@dataclass(frozen=True, slots=True)
class ExecutionCostRejection:
    signal_id: str
    symbol: str
    timeframe: str
    decision_time: datetime
    reason_code: str
    estimated_stop_cost_r: Decimal
    net_reward_r: Decimal
    policy_version: str
    stage: str = "EXECUTION_COST_FEASIBILITY"

    def __post_init__(self) -> None:
        if not all(
            (self.signal_id, self.symbol, self.timeframe, self.reason_code,
             self.policy_version, self.stage)
        ):
            raise ValueError("cost rejection identity fields must not be empty")
        if (
            self.decision_time.tzinfo is None
            or self.decision_time.utcoffset() != timedelta(0)
        ):
            raise ValueError("decision_time must use UTC")


class ExecutionCostFeasibilityGuard:
    """Veto structurally valid plans whose explicit costs make them infeasible.

    The guard never widens a stop or changes a target. Costs are estimated per
    unit because both transaction costs and structural risk scale linearly with
    quantity; their R ratio is therefore independent of account size.
    """

    POLICY_VERSION = "execution-cost-feasibility-v1"

    def __init__(
        self,
        *,
        commission_rate: Decimal | float | str = Decimal("0.0004"),
        slippage_rate: Decimal | float | str = Decimal("0"),
        max_stop_cost_r: Decimal | float | str = Decimal("1.0"),
        min_net_reward_r: Decimal | float | str = Decimal("1.0"),
        policy_version: str = POLICY_VERSION,
    ) -> None:
        self.commission_rate = self._non_negative(
            commission_rate, "commission_rate"
        )
        self.slippage_rate = self._non_negative(slippage_rate, "slippage_rate")
        self.max_stop_cost_r = self._positive(
            max_stop_cost_r, "max_stop_cost_r"
        )
        self.min_net_reward_r = self._positive(
            min_net_reward_r, "min_net_reward_r"
        )
        if not policy_version:
            raise ValueError("policy_version must not be empty")
        self.policy_version = policy_version

    def evaluate(self, signal: Any) -> ExecutionCostDecision:
        entry = Decimal(str(signal.entry_price))
        stop = Decimal(str(signal.stop_loss))
        target = Decimal(str(signal.take_profit))
        structural_risk = abs(entry - stop)
        gross_reward = abs(target - entry)
        if (
            not all(value.is_finite() and value > 0 for value in (entry, stop, target))
            or structural_risk <= 0
            or gross_reward <= 0
        ):
            raise ValueError("signal prices must define positive finite risk and reward")

        stop_cost = self._round_trip_cost(entry, stop)
        target_cost = self._round_trip_cost(entry, target)
        stop_cost_r = stop_cost / structural_risk
        target_cost_r = target_cost / structural_risk
        gross_reward_r = gross_reward / structural_risk
        net_reward_r = gross_reward_r - target_cost_r
        if stop_cost_r >= self.max_stop_cost_r:
            approved = False
            reason_code = "EXECUTION_COST_R_EXCEEDS_LIMIT"
        elif net_reward_r < self.min_net_reward_r:
            approved = False
            reason_code = "NET_REWARD_R_BELOW_MINIMUM"
        else:
            approved = True
            reason_code = "APPROVED"
        return ExecutionCostDecision(
            approved=approved,
            reason_code=reason_code,
            structural_risk=structural_risk,
            estimated_stop_cost=stop_cost,
            estimated_stop_cost_r=stop_cost_r,
            estimated_target_cost_r=target_cost_r,
            gross_reward_r=gross_reward_r,
            net_reward_r=net_reward_r,
            max_stop_cost_r=self.max_stop_cost_r,
            min_net_reward_r=self.min_net_reward_r,
            policy_version=self.policy_version,
        )

    def _round_trip_cost(self, entry: Decimal, exit_price: Decimal) -> Decimal:
        rate = self.commission_rate + self.slippage_rate
        return entry * rate + exit_price * rate

    @staticmethod
    def _non_negative(value: Any, name: str) -> Decimal:
        try:
            parsed = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"{name} must be a decimal-compatible value") from exc
        if not parsed.is_finite() or parsed < 0:
            raise ValueError(f"{name} must be finite and non-negative")
        return parsed

    @classmethod
    def _positive(cls, value: Any, name: str) -> Decimal:
        parsed = cls._non_negative(value, name)
        if parsed <= 0:
            raise ValueError(f"{name} must be positive")
        return parsed


@dataclass(frozen=True, slots=True)
class EntryEconomicsDecision:
    approved: bool
    reason_code: str
    gross_reward_r: Decimal
    estimated_stop_cost_r: Decimal
    net_reward_r: Decimal
    min_gross_reward_r: Decimal
    max_stop_cost_r: Decimal
    min_net_reward_r: Decimal
    policy_version: str
    stage: str = "RISK_ENTRY_ECONOMICS"


class CostAwareEntryThresholdPolicy:
    """Compose gross-RR identity and execution-cost feasibility vetoes."""

    def __init__(
        self,
        *,
        commission_rate: Decimal | float | str = Decimal("0.0004"),
        slippage_rate: Decimal | float | str = Decimal("0"),
        max_stop_cost_r: Decimal | float | str = Decimal("1.0"),
        min_net_reward_r: Decimal | float | str = Decimal("1.0"),
        min_gross_reward_r: Decimal | float | str = Decimal("1.5"),
        policy_version: str = "entry-economics-v1",
    ) -> None:
        self.min_gross_reward_r = ExecutionCostFeasibilityGuard._positive(
            min_gross_reward_r, "min_gross_reward_r"
        )
        if not policy_version:
            raise ValueError("policy_version must not be empty")
        self.policy_version = policy_version
        self._cost_guard = ExecutionCostFeasibilityGuard(
            commission_rate=commission_rate,
            slippage_rate=slippage_rate,
            max_stop_cost_r=max_stop_cost_r,
            min_net_reward_r=min_net_reward_r,
            policy_version=policy_version,
        )

    def evaluate(self, signal: Any) -> EntryEconomicsDecision:
        cost = self._cost_guard.evaluate(signal)
        if cost.gross_reward_r < self.min_gross_reward_r:
            approved = False
            reason_code = "GROSS_REWARD_R_BELOW_MINIMUM"
        elif not cost.approved:
            approved = False
            reason_code = cost.reason_code
        else:
            approved = True
            reason_code = "APPROVED"
        return EntryEconomicsDecision(
            approved=approved,
            reason_code=reason_code,
            gross_reward_r=cost.gross_reward_r,
            estimated_stop_cost_r=cost.estimated_stop_cost_r,
            net_reward_r=cost.net_reward_r,
            min_gross_reward_r=self.min_gross_reward_r,
            max_stop_cost_r=cost.max_stop_cost_r,
            min_net_reward_r=cost.min_net_reward_r,
            policy_version=self.policy_version,
        )
