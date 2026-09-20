"""Immutable alpha-quality research contracts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite


ALPHA_STAGE = "STRATEGY_ALPHA_QUALITY"


class AlphaReason:
    SWEEP_RECLAIM_BELOW_MINIMUM = "SWEEP_RECLAIM_BELOW_MINIMUM"
    MSS_BODY_FRACTION_BELOW_MINIMUM = "MSS_BODY_FRACTION_BELOW_MINIMUM"
    MSS_BREAK_EXTENSION_BELOW_MINIMUM = "MSS_BREAK_EXTENSION_BELOW_MINIMUM"


@dataclass(frozen=True, slots=True)
class AlphaQualityRejection:
    candidate_ref: str
    decision_time: datetime
    reason_code: str
    observed_value: float
    threshold: float
    policy_version: str
    stage: str = ALPHA_STAGE

    def __post_init__(self) -> None:
        if not self.candidate_ref or not self.policy_version:
            raise ValueError("alpha rejection identity must not be empty")
        if self.decision_time.tzinfo is None or self.decision_time.utcoffset() != timedelta(0):
            raise ValueError("decision_time must use UTC")
        if self.reason_code not in {
            AlphaReason.SWEEP_RECLAIM_BELOW_MINIMUM,
            AlphaReason.MSS_BODY_FRACTION_BELOW_MINIMUM,
            AlphaReason.MSS_BREAK_EXTENSION_BELOW_MINIMUM,
        }:
            raise ValueError("unsupported alpha rejection reason")
        if not isfinite(self.observed_value) or self.observed_value < 0:
            raise ValueError("observed_value must be finite and non-negative")
        if not isfinite(self.threshold) or self.threshold < 0:
            raise ValueError("threshold must be finite and non-negative")
        if self.stage != ALPHA_STAGE:
            raise ValueError("invalid alpha rejection stage")


@dataclass(frozen=True, slots=True)
class AlphaQualityPolicy:
    require_strong_sweep_reclaim: bool = False
    require_mss_displacement: bool = False
    min_sweep_reclaim_ratio: float = 0.5
    min_mss_body_fraction: float = 0.6
    min_mss_break_extension_fraction: float = 0.1
    policy_version: str = "alpha-quality-baseline-v1"

    def __post_init__(self) -> None:
        if not isinstance(self.require_strong_sweep_reclaim, bool):
            raise TypeError("require_strong_sweep_reclaim must be a bool")
        if not isinstance(self.require_mss_displacement, bool):
            raise TypeError("require_mss_displacement must be a bool")
        for name, value in (
            ("min_sweep_reclaim_ratio", self.min_sweep_reclaim_ratio),
            ("min_mss_body_fraction", self.min_mss_body_fraction),
            (
                "min_mss_break_extension_fraction",
                self.min_mss_break_extension_fraction,
            ),
        ):
            if not isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and non-negative")
        if not self.policy_version:
            raise ValueError("policy_version must not be empty")
