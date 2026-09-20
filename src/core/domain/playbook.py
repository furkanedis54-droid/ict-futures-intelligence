"""Immutable contracts for causal playbook identity classification."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .signal import SignalSide
from .structure import MarketTrend, StructureBreakType


class PlaybookFamily(str, Enum):
    TREND_CONTINUATION = "TREND_CONTINUATION"
    HTF_LIQUIDITY_REVERSAL = "HTF_LIQUIDITY_REVERSAL"
    UNCLASSIFIED = "UNCLASSIFIED"


class PlaybookClassificationReason(str, Enum):
    DAILY_STRUCTURE_ALIGNED = "DAILY_STRUCTURE_ALIGNED"
    DAILY_STRUCTURE_OPPOSED = "DAILY_STRUCTURE_OPPOSED"
    DAILY_STRUCTURE_UNAVAILABLE = "DAILY_STRUCTURE_UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class PlaybookClassification:
    signal_id: str
    candidate_ref: str
    family: PlaybookFamily
    reason: PlaybookClassificationReason
    signal_side: SignalSide
    daily_direction_at_sweep: MarketTrend | None
    daily_break_type_at_sweep: StructureBreakType | None
    policy_version: str

    def __post_init__(self) -> None:
        if not self.signal_id or not self.candidate_ref or not self.policy_version:
            raise ValueError("playbook classification identity fields must not be empty")
        if not isinstance(self.family, PlaybookFamily):
            raise TypeError("family must be a PlaybookFamily")
        if not isinstance(self.reason, PlaybookClassificationReason):
            raise TypeError("reason must be a PlaybookClassificationReason")
        if not isinstance(self.signal_side, SignalSide):
            raise TypeError("signal_side must be a SignalSide")
        context = (self.daily_direction_at_sweep, self.daily_break_type_at_sweep)
        if (context[0] is None) != (context[1] is None):
            raise ValueError("Daily direction and break type must be present together")
        if self.family is PlaybookFamily.UNCLASSIFIED:
            if any(value is not None for value in context):
                raise ValueError("UNCLASSIFIED requires unavailable Daily structure")
            if self.reason is not PlaybookClassificationReason.DAILY_STRUCTURE_UNAVAILABLE:
                raise ValueError("UNCLASSIFIED requires unavailable reason")
        elif any(value is None for value in context):
            raise ValueError("classified playbooks require Daily structure context")
        elif self.daily_direction_at_sweep is MarketTrend.NEUTRAL:
            raise ValueError("classified playbooks require directional Daily structure")
        elif (
            self.family is PlaybookFamily.TREND_CONTINUATION
            and self.reason is not PlaybookClassificationReason.DAILY_STRUCTURE_ALIGNED
        ):
            raise ValueError("TREND_CONTINUATION requires aligned reason")
        elif (
            self.family is PlaybookFamily.HTF_LIQUIDITY_REVERSAL
            and self.reason is not PlaybookClassificationReason.DAILY_STRUCTURE_OPPOSED
        ):
            raise ValueError("HTF_LIQUIDITY_REVERSAL requires opposed reason")
