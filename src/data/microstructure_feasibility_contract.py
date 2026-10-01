"""Fail-closed validation for the bounded microstructure pilot design."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


FROZEN_SYMBOLS = (
    "BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT",
    "ADAUSDT", "DOGEUSDT", "LINKUSDT", "AVAXUSDT", "LTCUSDT",
)
FROZEN_VENUES = ("BINANCE_SPOT", "BINANCE_USDM_PERPETUAL")
FROZEN_PRIMARY_STREAMS = (
    "SPOT_AGG_TRADE",
    "PERP_AGG_TRADE",
    "SPOT_BOOK_TICKER",
    "PERP_BOOK_TICKER",
    "SPOT_DEPTH20_1000MS",
    "PERP_DEPTH20_1000MS",
    "PERP_MARK_PRICE_1000MS",
)
FROZEN_CAPACITY_STRESS_STREAMS = (
    "SPOT_DIFF_DEPTH_100MS",
    "PERP_DIFF_DEPTH_100MS",
)
FROZEN_PHASES = {
    "CANARY_2_SYMBOL_60M": (FROZEN_SYMBOLS[:2], 3_600, False),
    "FIXED_10_SYMBOL_48H": (FROZEN_SYMBOLS, 172_800, True),
    "DIFF_DEPTH_CAPACITY_STRESS_2_SYMBOL_60M": (
        FROZEN_SYMBOLS[:2], 3_600, False,
    ),
}
REQUIRED_TRUE_PROVENANCE = (
    "exchange_event_time_required_when_published",
    "trade_time_required_when_published",
    "local_receive_time_required",
    "available_at_required",
    "connection_id_required",
    "stream_name_required",
    "update_id_required_when_published",
    "raw_payload_sha256_required",
    "clock_quality_required",
    "listing_and_rule_snapshot_required",
)
REQUIRED_TRUE_STORAGE = (
    "append_only",
    "raw_payloads_preserved",
    "content_addressed",
    "compression_required",
    "atomic_checkpoint_required",
    "separate_from_strategy_journal",
)
FORBIDDEN_AUTHORITIES = (
    "collector_implementation_authorized",
    "data_collection_authorized",
    "automatic_phase_promotion",
    "candidate_access",
    "outcomes_read",
    "strategy_decisions",
    "portfolio_decisions",
    "execution_decisions",
    "alerts",
    "paper_orders",
    "real_orders",
)
FORBIDDEN_CLAIMS = (
    "iceberg_identity",
    "queue_position",
    "fill_probability",
    "market_maker_intent",
    "cross_venue_clock_identity",
)


@dataclass(frozen=True, slots=True)
class MicrostructurePilotContract:
    policy_version: str
    symbols: tuple[str, ...]
    venues: tuple[str, ...]
    primary_streams: tuple[str, ...]
    phase_ids: tuple[str, ...]
    design_only: bool
    observation_only: bool


def validate_microstructure_pilot_contract(
    payload: Mapping[str, Any],
) -> MicrostructurePilotContract:
    """Validate that a pilot plan cannot silently become a trading system."""
    if payload.get("schema_version") != 1:
        raise ValueError("schema_version must equal 1")
    if payload.get("policy_version") != "microstructure-feasibility-pilot-v1":
        raise ValueError("unexpected policy_version")
    if payload.get("status") != "DESIGN_ONLY":
        raise ValueError("pilot must remain DESIGN_ONLY")
    if payload.get("authority") != "READ_ONLY_DATA_FEASIBILITY":
        raise ValueError("pilot authority must be read-only feasibility")
    if payload.get("continuous_capture") is not True:
        raise ValueError("capture must be continuous")
    if payload.get("candidate_triggered_capture") is not False:
        raise ValueError("candidate-triggered capture is forbidden")

    symbols = _exact_sequence(payload, "symbols", FROZEN_SYMBOLS)
    venues = _exact_sequence(payload, "venues", FROZEN_VENUES)
    streams = _exact_sequence(
        payload, "primary_streams", FROZEN_PRIMARY_STREAMS,
    )
    _exact_sequence(
        payload, "capacity_stress_streams", FROZEN_CAPACITY_STRESS_STREAMS,
    )
    phases = payload.get("phases")
    if not _sequence(phases) or len(phases) != len(FROZEN_PHASES):
        raise ValueError("all three frozen phases are required")
    seen: list[str] = []
    for phase in phases:
        if not isinstance(phase, Mapping):
            raise ValueError("phase must be an object")
        phase_id = phase.get("phase_id")
        if phase_id not in FROZEN_PHASES or phase_id in seen:
            raise ValueError("phase identity is missing, duplicate, or unknown")
        expected_symbols, duration, research_evidence = FROZEN_PHASES[phase_id]
        _exact_sequence(phase, "symbols", expected_symbols)
        if phase.get("minimum_duration_seconds") != duration:
            raise ValueError(f"{phase_id} duration changed")
        if phase.get("research_evidence") is not research_evidence:
            raise ValueError(f"{phase_id} evidence authority changed")
        seen.append(phase_id)
    if tuple(seen) != tuple(FROZEN_PHASES):
        raise ValueError("phase order changed")

    _all_true(payload, "provenance", REQUIRED_TRUE_PROVENANCE)
    _all_true(payload, "storage", REQUIRED_TRUE_STORAGE)
    _all_false(payload, "authority_flags", FORBIDDEN_AUTHORITIES)
    _all_false(payload, "claims", FORBIDDEN_CLAIMS)
    _validate_continuity(payload.get("continuity"))
    _validate_resources(payload.get("resources"))
    return MicrostructurePilotContract(
        payload["policy_version"], symbols, venues, streams, tuple(seen),
        design_only=True, observation_only=True,
    )


def _validate_continuity(value: Any) -> None:
    if not isinstance(value, Mapping):
        raise ValueError("continuity must be an object")
    exact = {
        "scheduled_reconnect_before_seconds": 84_600,
        "one_second_stream_bucket_coverage_minimum": 0.995,
        "timestamp_field_completeness_minimum": 1.0,
        "unresolved_reconstruction_gap_maximum": 0,
        "negative_receive_delay_count_maximum": 0,
        "receive_delay_p99_milliseconds_maximum": 2_000,
        "reconnect_gap_must_be_attributed": True,
        "event_stream_silence_is_not_a_gap_without_sequence_evidence": True,
    }
    for key, expected in exact.items():
        if value.get(key) != expected:
            raise ValueError(f"continuity policy changed: {key}")


def _validate_resources(value: Any) -> None:
    if not isinstance(value, Mapping):
        raise ValueError("resources must be an object")
    exact = {
        "pilot_storage_bytes_maximum": 21_474_836_480,
        "projected_daily_storage_bytes_maximum": 8_589_934_592,
        "minimum_free_disk_bytes": 107_374_182_400,
        "process_rss_bytes_maximum": 2_147_483_648,
        "write_queue_age_seconds_maximum": 30,
        "reconnects_per_ten_minutes_maximum": 6,
        "consecutive_resource_breaches_before_stop": 3,
    }
    for key, expected in exact.items():
        if value.get(key) != expected:
            raise ValueError(f"resource policy changed: {key}")


def _exact_sequence(
    payload: Mapping[str, Any], key: str, expected: tuple[str, ...],
) -> tuple[str, ...]:
    value = payload.get(key)
    if not _sequence(value) or tuple(value) != expected:
        raise ValueError(f"{key} must equal the frozen ordered values")
    return tuple(value)


def _all_true(payload: Mapping[str, Any], key: str, fields: tuple[str, ...]) -> None:
    value = payload.get(key)
    if not isinstance(value, Mapping) or any(value.get(field) is not True for field in fields):
        raise ValueError(f"all required {key} controls must be true")


def _all_false(payload: Mapping[str, Any], key: str, fields: tuple[str, ...]) -> None:
    value = payload.get(key)
    if not isinstance(value, Mapping) or any(value.get(field) is not False for field in fields):
        raise ValueError(f"all forbidden {key} values must be false")


def _sequence(value: Any) -> bool:
    return isinstance(value, Sequence) and not isinstance(value, (str, bytes))
