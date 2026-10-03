from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import IntEnum, StrEnum
from typing import Any


UTC = timezone.utc


class Direction(IntEnum):
    SHORT = -1
    NONE = 0
    LONG = 1


class DirectionalState(IntEnum):
    PENDING_DOWN = -3
    DOWN = -1
    UNCERTAIN = 0
    UP = 1
    RANGE = 2
    PENDING_UP = 3


class VolatilityState(IntEnum):
    UNAVAILABLE = 0
    COMPRESSED = 1
    NORMAL = 2
    EXPANDING = 3
    EXTREME = 4


class SetupState(IntEnum):
    IDLE = 0
    WATCH = 1
    ARMED = 2
    PLAN = 3
    TERMINAL = 4


class OutcomeStatus(StrEnum):
    PENDING = "PENDING"
    TARGET = "TARGET"
    STOP = "STOP"
    AMBIGUOUS = "AMBIGUOUS"
    EXPIRED = "EXPIRED"


class ParityStatus(StrEnum):
    UNIT_PARITY_PASS = "UNIT_PARITY_PASS"
    SYNTHETIC_PARITY_PASS = "SYNTHETIC_PARITY_PASS"
    REAL_PINE_PARITY_PENDING = "REAL_PINE_PARITY_PENDING"
    REAL_PINE_PARITY_INCOMPLETE = "REAL_PINE_PARITY_INCOMPLETE"
    REAL_PINE_PARITY_PASS = "REAL_PINE_PARITY_PASS"
    REAL_PINE_PARITY_FAIL = "REAL_PINE_PARITY_FAIL"


@dataclass(frozen=True, slots=True)
class Candle:
    timestamp_open: datetime
    timestamp_close: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float | None
    symbol: str
    timeframe: str = "5m"

    def __post_init__(self) -> None:
        if self.timestamp_open.tzinfo is None or self.timestamp_close.tzinfo is None:
            raise ValueError("candle timestamps must be timezone-aware UTC")
        if self.timestamp_open.utcoffset() != timezone.utc.utcoffset(self.timestamp_open):
            raise ValueError("timestamp_open must be UTC")
        if self.timestamp_close.utcoffset() != timezone.utc.utcoffset(self.timestamp_close):
            raise ValueError("timestamp_close must be UTC")

    @property
    def open_ms(self) -> int:
        return int(self.timestamp_open.timestamp() * 1000)

    @property
    def close_ms(self) -> int:
        return int(self.timestamp_close.timestamp() * 1000)


@dataclass(frozen=True, slots=True)
class CostGeometry:
    gross_risk: float
    gross_reward: float
    target_cost: float
    stop_cost: float
    net_reward: float
    net_risk: float
    net_rr: float | None


@dataclass(frozen=True, slots=True)
class ResearchEvent:
    symbol: str
    bar_index: int
    event_time: datetime
    available_time: datetime
    decision_time: datetime
    event_type: str
    entity_id: str
    config_fingerprint: str
    values: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Plan:
    sequence: int
    plan_id: str
    symbol: str
    setup: str
    direction: Direction
    quality: str
    creation_bar: int
    creation_time: datetime
    armed_bar: int | None
    armed_time: datetime | None
    plan_bar: int
    plan_time: datetime
    entry: float
    stop: float
    target: float
    target_id: int
    gross_reward: float
    gross_risk: float
    net_reward: float
    net_risk: float
    net_rr: float
    momentum_vote: int
    participation_vote: int
    context_vote: int
    directional_state: DirectionalState
    volatility_state: VolatilityState
    regime_epoch: int
    config_fingerprint: str


@dataclass(frozen=True, slots=True)
class Outcome:
    plan_id: str
    symbol: str
    status: OutcomeStatus
    outcome_bar: int
    outcome_time: datetime
    bars_to_outcome: int
    planned_net_rr: float


@dataclass(frozen=True, slots=True)
class DatasetIssue:
    code: str
    symbol: str
    timestamp: datetime | None
    detail: str


@dataclass(frozen=True, slots=True)
class Dataset:
    candles: tuple[Candle, ...]
    source_files: tuple[str, ...]
    source_hashes: dict[str, str]
    issues: tuple[DatasetIssue, ...]


@dataclass(slots=True)
class EngineResult:
    symbol: str = ""
    events: list[ResearchEvent] = field(default_factory=list)
    plans: list[Plan] = field(default_factory=list)
    outcomes: list[Outcome] = field(default_factory=list)
    funnel: dict[tuple[str, str], int] = field(default_factory=dict)
    terminal_reasons: dict[tuple[str, str, str, int, str, str], int] = field(default_factory=dict)
    series: list[dict[str, Any]] = field(default_factory=list)
    duplicate_plan_ids: int = 0
