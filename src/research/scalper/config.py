from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class ScalperResearchConfig:
    contract_id: str
    execution_timeframe_minutes: int
    structure_timeframe_minutes: int
    context_timeframe_minutes: int
    atr_fast_length: int
    atr_slow_length: int
    directional_efficiency_length: int
    directional_efficiency_threshold: float
    pivot_flank: int
    micro_window: int
    displacement_minimum: float
    range_age: int
    range_persistence: int
    retest_tolerance_atr: float
    relative_volume_lookback: int
    relative_volume_positive: float
    relative_volume_negative: float
    volatility_compressed_max: float
    volatility_normal_max_exclusive: float
    volatility_expanding_max_exclusive: float
    shock_ratio: float
    minimum_net_rr: float
    entry_fee_pct: float
    exit_fee_pct: float
    entry_slippage_pct: float
    exit_slippage_pct: float
    round_trip_spread_pct: float
    setup_ttl_bars: int
    outcome_horizon_bars: int
    initial_cohort: tuple[str, ...]
    tick_size_policy: str
    pine_source: str

    @classmethod
    def from_mapping(cls, raw: dict[str, Any]) -> "ScalperResearchConfig":
        values = dict(raw)
        values["initial_cohort"] = tuple(values["initial_cohort"])
        config = cls(**values)
        config.validate()
        return config

    def validate(self) -> None:
        if (self.execution_timeframe_minutes, self.structure_timeframe_minutes, self.context_timeframe_minutes) != (5, 15, 60):
            raise ValueError("Phase 5C timeframes are frozen at 5m/15m/1H")
        if self.atr_slow_length != self.atr_fast_length * 4:
            raise ValueError("slow ATR must equal four times fast ATR")
        if self.range_age != self.micro_window * 2:
            raise ValueError("range age must equal two micro windows")
        if self.range_persistence != self.pivot_flank + 1:
            raise ValueError("range persistence must equal pivot flank plus one")
        if self.setup_ttl_bars != 6 or self.outcome_horizon_bars != 48:
            raise ValueError("TTL/horizon differ from authoritative Pine")

    def canonical_mapping(self) -> dict[str, Any]:
        values = asdict(self)
        values["initial_cohort"] = list(self.initial_cohort)
        return values

    @property
    def fingerprint(self) -> str:
        payload = json.dumps(self.canonical_mapping(), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        return sha256(payload.encode("utf-8")).hexdigest()

    @property
    def entry_cost_rate(self) -> float:
        return (self.entry_fee_pct + self.entry_slippage_pct + self.round_trip_spread_pct / 2.0) / 100.0

    @property
    def exit_cost_rate(self) -> float:
        return (self.exit_fee_pct + self.exit_slippage_pct + self.round_trip_spread_pct / 2.0) / 100.0


def load_frozen_config(path: Path | None = None) -> ScalperResearchConfig:
    if path is None:
        path = Path(__file__).resolve().parents[3] / "configs" / "pro_scalper_phase5c_v1.json"
    return ScalperResearchConfig.from_mapping(json.loads(path.read_text(encoding="utf-8")))
