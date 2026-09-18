"""Pure risk veto policies shared by backtest and live orchestration."""

from .guards import StopGuardDecision, StructuralStopGuard

__all__ = ["StopGuardDecision", "StructuralStopGuard"]
