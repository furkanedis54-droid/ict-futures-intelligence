"""Validate frozen derivative-crowding semantics and the no-outcome data audit."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SEMANTICS_PATH = ROOT / "docs/DERIVATIVE_CROWDING_SEMANTICS_V1.json"
AUDIT_PATH = ROOT / "docs/DERIVATIVE_DATA_AVAILABILITY_AUDIT_V1.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _pins_match(document: dict[str, Any], root: Path) -> bool:
    return all(
        (root / pin["path"]).is_file()
        and _sha256(root / pin["path"]) == pin["sha256"]
        for pin in document["source_pins"].values()
    )


def validate_semantics(
    semantics: dict[str, Any], root: Path = ROOT
) -> dict[str, bool]:
    funding = semantics["funding_episode"]
    oi = semantics["oi_buildup"]
    participation = semantics["participation"]
    raid = semantics["raid"]
    mss = semantics["mss"]
    entry_route = semantics["entry_route"]
    risk_reward = semantics["risk_reward"]
    claims = semantics["claim_boundaries"]
    return {
        "semantic_source_hashes_match": _pins_match(semantics, root),
        "single_reversal_branch": (
            semantics["branch"]["primary"]
            == "POST_SQUEEZE_EXHAUSTION_REVERSAL"
            and semantics["branch"]["continuation_deferred"] is True
            and semantics["branch"]["union_authorized"] is False
        ),
        "fixed_universe_no_replacement": (
            semantics["universe"]["membership_fixed"] is True
            and semantics["universe"]["missing_or_nontrading_symbol_policy"]
            == "DATA_INELIGIBLE_NO_REPLACEMENT"
        ),
        "past_only_funding_tail": (
            funding["baseline_settled_observations"] == 90
            and funding["required_raw_settlements"] == 91
            and funding["interval_source"]
            == "ADJACENT_SETTLEMENT_EVENT_DELTA"
            and funding["current_interval_source"]
            == "LATEST_SETTLEMENT_TO_NEXT_SCHEDULED_SETTLEMENT"
            and funding["percentile_method"] == "EMPIRICAL_NEAREST_RANK"
            and funding["lower_tail_percentile"] == 0.05
            and funding["upper_tail_percentile"] == 0.95
            and funding["comparison_is_past_only"] is True
            and funding["state_event_time"] == "PREMIUM_SNAPSHOT_EVENT_AT"
            and funding["state_available_time"] == "FUNDING_TAIL_DECISION_AT"
            and funding["start_transition"]
            == "FIRST_CONTIGUOUS_READY_CENTRAL_TO_TAIL"
            and funding["state_interval_minutes"] == 5
            and funding["missing_late_or_reordered_state_policy"]
            == "FAIL_CLOSED_NO_TRANSITION"
            and funding["persistent_tail_policy"] == "SUPPRESS_REPEAT_EPISODE"
            and funding["maximum_episode_hours"] == 24
            and funding["maximum_plans_per_episode"] == 1
            and funding["reset"]
            == "ONE_COMPLETE_SETTLED_FUNDING_OBSERVATION_INSIDE_CENTRAL_BAND"
            and funding["reset_effective_at"] == "SETTLEMENT_FACT_AVAILABLE_AT"
            and funding["post_terminal_rearm_requires_reset_strictly_after_terminal"]
            is True
            and funding["expiry_precedes_same_time_reset"] is True
            and funding["canonical_start_feeds_lifecycle_assembler"] is True
        ),
        "contract_oi_not_quote_oi_gate": (
            oi["source_units"] == "CONTRACTS"
            and oi["change"] == "LOG_CHANGE_OVER_12_CLOSED_5M_INTERVALS"
            and oi["must_be_positive"] is True
            and oi["minimum_past_only_percentile"] == 0.75
            and oi["percentile_method"] == "EMPIRICAL_NEAREST_RANK"
            and oi["comparison_endpoint_window"]
            == "[T_MINUS_30D,T_MINUS_5M]"
            and oi["comparison_change_count"] == 8640
            and oi["required_source_window"]
            == "[T_MINUS_30D_MINUS_1H,T]"
            and oi["required_raw_5m_observations"] == 8653
            and oi["requires_complete_continuity"] is True
            and oi["quote_value_is_eligibility_input"] is False
        ),
        "bounded_participation_gate": (
            participation["minimum_past_only_percentile"] == 0.90
            and participation["lookback_closed_5m_bars"] == 2016
            and participation["percentile_method"]
            == "EMPIRICAL_NEAREST_RANK"
            and participation["candidate_bar_excluded_from_baseline"] is True
            and participation["required_raw_5m_bars_per_candidate"] == 2017
            and participation["requires_complete_continuity"] is True
        ),
        "causal_first_raid_ownership": (
            raid["swing_confirmation"]
            == "TWO_LEFT_TWO_RIGHT_CLOSED_4H_BARS"
            and raid["target_must_be_confirmed_by_episode_start"] is True
            and raid["target_must_be_directionally_beyond_reference_price"]
            is True
            and raid["equal_distance_tie_break"]
            == "LATEST_CONFIRMATION_THEN_LATEST_EVENT_THEN_BAR_INDEX"
            and raid["first_trade_through_without_reclaim_is_terminal"] is True
            and raid["requires_complete_5m_continuity"] is True
            and raid["raid_available_at"] == "TRADE_THROUGH_5M_BAR_CLOSE"
            and raid["later_raid_replacement_authorized"] is False
        ),
        "causal_post_raid_mss": (
            mss["anchor_scope"]
            == "LATEST_MATCHING_INTERNAL_5M_SWING_AT_EACH_CANDIDATE_BAR_OPEN"
            and mss["bullish_squeeze_anchor"]
            == "SWING_LOW_FOR_BEARISH_REVERSAL"
            and mss["bearish_squeeze_anchor"]
            == "SWING_HIGH_FOR_BULLISH_REVERSAL"
            and mss["anchor_availability"]
            == "CONFIRMED_AT_OR_BEFORE_CANDIDATE_BAR_OPEN"
            and mss["predicate"] == "STRICT_CLOSE_THROUGH_ANCHOR_OPPOSITE_SQUEEZE"
            and mss["wick_or_equal_close_qualifies"] is False
            and mss["raid_bar_in_deadline_count"] is False
            and mss["maximum_closed_bars_after_raid"] == 6
            and mss["complete_5m_continuity_required"] is True
            and mss["terminal_without_anchor_at_deadline"]
            == "INTERNAL_SWING_UNAVAILABLE"
            and mss["terminal_without_break_at_deadline"] == "MSS_EXPIRED"
            and mss["indicator_confirmation_authorized"] is False
        ),
        "single_entry_route": (
            entry_route["fvg"]
            == "EARLIEST_DIRECTIONAL_5M_FVG_FROM_RAID_THROUGH_MSS"
            and entry_route["source_window"]
            == "INCLUSIVE_RAID_BAR_THROUGH_MSS_BAR"
            and entry_route["direction"]
            == "REVERSAL_DIRECTION_OPPOSITE_SQUEEZE"
            and entry_route["availability"] == "THIRD_SOURCE_BAR_CLOSE"
            and entry_route["complete_source_continuity_required"] is True
            and entry_route["maximum_owned_fvgs_per_episode"] == 1
            and entry_route["later_fvg_replacement_authorized"] is False
            and entry_route["pre_raid_or_post_mss_bars_authorized"] is False
            and entry_route["touch"]
            == "FIRST_PARTIAL_RETRACE_AFTER_AVAILABILITY"
            and entry_route["bearish_partial_touch"]
            == "HIGH_AT_OR_ABOVE_FVG_BOTTOM_AND_STRICTLY_BELOW_FVG_TOP"
            and entry_route["bullish_partial_touch"]
            == "LOW_AT_OR_BELOW_FVG_TOP_AND_STRICTLY_ABOVE_FVG_BOTTOM"
            and entry_route["full_mitigation_precedes_partial_touch"] is True
            and entry_route["bearish_rejection_close"]
            == "CLOSE_STRICTLY_BELOW_FVG_BOTTOM"
            and entry_route["bullish_rejection_close"]
            == "CLOSE_STRICTLY_ABOVE_FVG_TOP"
            and entry_route["raid_extreme_invalidation"]
            == "CLOSE_STRICTLY_BEYOND_OWNED_RAID_EXTREME"
            and entry_route["raid_extreme_invalidation_precedes_fvg_state"] is True
            and entry_route["first_touch_terminal_if_not_rejected"] is True
            and entry_route["maximum_touch_delay_closed_bars"] == 6
            and entry_route["reference_entry"]
            == "NEXT_EXACTLY_CONTIGUOUS_5M_OPEN"
            and entry_route["reference_entry_event_time"]
            == "CONFIRMED_REJECTION_BAR_AVAILABLE_AT"
            and entry_route["reference_entry_evidence_available_at"]
            == "EXACT_ENTRY_BAR_CLOSE"
            and entry_route["missing_or_late_exact_entry_bar"]
            == "ENTRY_DATA_UNAVAILABLE_WITHOUT_LATER_SUBSTITUTE"
            and entry_route["same_entry_bar_path_authorized"] is False
            and entry_route["reference_entry_is_live_fill_claim"] is False
            and entry_route["full_mitigation_terminal"] is True
        ),
        "structural_stop_and_causal_target": (
            risk_reward["stop"]
            == "ONE_ADVERSE_TICK_BEYOND_OWNED_RAID_EXTREME"
            and risk_reward["tick_source"]
            == "LATEST_INSTRUMENT_SNAPSHOT_AVAILABLE_BY_REFERENCE_ENTRY_EVENT_TIME_MUST_BE_ELIGIBLE_TRADING_AND_CHRONOLOGICALLY_VALID"
            and risk_reward["numeric_type"] == "DECIMAL"
            and risk_reward["bullish_stop_rounding"]
            == "FLOOR_RAID_LOW_TO_TICK_GRID_THEN_SUBTRACT_ONE_TICK"
            and risk_reward["bearish_stop_rounding"]
            == "CEIL_RAID_HIGH_TO_TICK_GRID_THEN_ADD_ONE_TICK"
            and risk_reward["missing_tick_metadata"]
            == "TICK_METADATA_UNAVAILABLE"
            and risk_reward["invalid_tick_metadata"] == "TICK_METADATA_INVALID"
            and risk_reward["positive_stop_price_and_entry_distance_required"] is True
            and risk_reward["future_tick_metadata_authorized"] is False
            and risk_reward["volatility_generated_stop_authorized"] is False
            and len(risk_reward["target_hierarchy"]) == 2
            and risk_reward["target_hierarchy_is_strict_priority_not_global_distance"] is True
            and risk_reward["bullish_target"]
            == "STRICTLY_ABOVE_ENTRY_CONFIRMED_SWING_HIGH"
            and risk_reward["bearish_target"]
            == "STRICTLY_BELOW_ENTRY_CONFIRMED_SWING_LOW"
            and risk_reward["target_availability_cutoff"]
            == "CONFIRMED_AT_OR_BEFORE_REFERENCE_ENTRY_EVENT_TIME"
            and risk_reward["target_tie_break"]
            == "LATEST_CONFIRMATION_THEN_EVENT_THEN_BAR_INDEX"
            and risk_reward["no_valid_target"] == "NO_CAUSAL_DESTINATION"
            and risk_reward["future_target_replacement_authorized"] is False
            and risk_reward["minimum_net_rr_1x"] == 1.5
            and risk_reward["one_x_round_trip_bps_before_funding"] == 12
            and risk_reward["one_x_round_trip_bps_meaning"]
            == "FLAT_PRICE_REFERENCE_TOTAL_OF_TWO_4_BPS_FEES_AND_TWO_2_BPS_ADVERSE_SLIPPAGE_LEGS"
            and risk_reward["friction_application"]
            == "APPLY_EACH_SLIPPAGE_AND_FEE_TO_ITS_OWN_ADVERSE_ENTRY_OR_TARGET_EXECUTION_PRICE"
            and risk_reward["gross_rr_formula"]
            == "ABS_TARGET_MINUS_ENTRY_DIVIDED_BY_ABS_ENTRY_MINUS_STOP"
            and risk_reward["net_rr_1x_formula"]
            == "TARGET_PATH_REWARD_AFTER_ADVERSE_SLIPPAGE_AND_FEES_DIVIDED_BY_RAW_STRUCTURAL_RISK"
            and risk_reward["minimum_net_rr_boundary"]
            == "GREATER_THAN_OR_EQUAL_TO_1_5"
            and risk_reward["funding_included_in_room_gate"] is False
            and risk_reward["holding_path_authorized_in_room_gate"] is False
            and risk_reward["cost_stress_multipliers"] == [1, 2, 3]
            and risk_reward["cost_stress_application"]
            == "MULTIPLY_BOTH_COMMISSION_AND_ADVERSE_SLIPPAGE_LEGS_ON_IDENTICAL_GEOMETRY"
            and risk_reward["cost_stress_must_reconcile_one_x"] is True
            and risk_reward["cost_stress_net_rr_erosion"]
            == "MONOTONIC_NON_INCREASING"
            and risk_reward["cost_stress_total_cost"]
            == "MONOTONIC_NON_DECREASING"
            and risk_reward["cost_stress_survival_threshold"] == 1.5
            and risk_reward["cost_stress_changes_one_x_eligibility"] is False
            and risk_reward["cost_stress_funding_included"] is False
            and risk_reward["cost_stress_holding_path_authorized"] is False
        ),
        "episode_lifecycle_assembly": (
            semantics["terminal_precedence"]
            == [
                "REQUIRED_DATA_UNAVAILABLE_OR_CORRUPT",
                "FUNDING_EPISODE_EXPIRED_OR_RESET",
                "FIRST_TRADE_THROUGH_NOT_RECLAIMED",
                "CLOSE_BEYOND_RAID_EXTREME",
                "MSS_EXPIRED",
                "PARTICIPATION_NOT_CONFIRMED",
                "NO_ELIGIBLE_FVG",
                "FVG_FULLY_MITIGATED",
                "FIRST_TOUCH_NO_REJECTION",
                "ENTRY_EXPIRED_OR_MISSING_CONTIGUOUS_BAR",
                "NO_CAUSAL_DESTINATION",
                "INSUFFICIENT_NET_ROOM",
                "ELIGIBLE_REFERENCE_PLAN",
            ]
            and semantics["lifecycle_assembly"]
            == {
                "episode_key": "SYMBOL_PLUS_EPISODE_START_PLUS_FUNDING_TAIL",
                "episode_start_source": "FUNDING_EPISODE_TRANSITION_MACHINE",
                "episode_start_requires_prior_state": "CENTRAL",
                "reset_at_requires_complete_central_settlement": True,
                "reset_terminal_time": "CENTRAL_SETTLEMENT_AVAILABLE_AT",
                "terminal_selection": "EARLIEST_CAUSAL_TERMINAL_EVENT_THEN_FROZEN_PRECEDENCE",
                "dedup_scope": "TERMINAL_EPISODE_RECORDS_ONLY",
                "exact_redelivery": "COLLAPSE",
                "conflicting_same_episode_key": "FAIL_CLOSED",
                "maximum_reference_plans_per_episode": 1,
                "future_component_evidence_authorized": False,
                "complete_payoff_requires_cost_stress": True,
                "funding_or_holding_path_outcome_read": False,
                "observation_only": True,
            }
        ),
        "two_controls_only": len(semantics["falsification_controls"]) == 2,
        "semantic_authority_closed": not any(claims.values()),
    }


def validate_audit(audit: dict[str, Any], root: Path = ROOT) -> dict[str, bool]:
    repo = audit["repository_inventory"]
    probes = audit["public_probes"]
    sidecar = audit["sidecar_contract_minimum"]
    claims = audit["claim_boundaries"]
    return {
        "audit_source_hashes_match": _pins_match(audit, root),
        "historical_replay_blocked": audit["status"]
        == "HISTORICAL_FULL_COHORT_REPLAY_BLOCKED_FORWARD_SIDECAR_REQUIRED",
        "repository_gap_explicit": (
            repo["exp0022c_symbols"] == 100
            and repo["exp0038_minute_symbols"] == 10
            and repo["historical_continuous_oi_present"] is False
            and repo["sufficient_for_candidate_replay"] is False
        ),
        "binance_retention_gap_observed": (
            probes["binance_usdm"]["oi_5m_29_days_old"]
            == "REQUESTED_WINDOW_RETURNED"
            and probes["binance_usdm"]["oi_5m_31_days_old"]
            == "ERROR_-1130_INVALID_START_TIME"
            and probes["binance_usdm"]["long_same_venue_full_cohort_replay_supported"]
            is False
        ),
        "venue_mismatch_visible": (
            probes["binance_usdm"]["cohort_current_trading_matches"] == 99
            and probes["bybit_linear"]["cohort_current_symbol_matches"] == 92
            and probes["bybit_linear"]["authorized_as_binance_data_substitute"]
            is False
        ),
        "vendor_lock_rejected": probes["visivero"][
            "authorized_as_canonical_source"
        ]
        is False,
        "forbidden_repairs_recorded": len(audit["forbidden_repairs"]) == 5,
        "sidecar_isolated_and_observation_only": (
            sidecar["authority"] == "OBSERVATION_ONLY"
            and sidecar["separate_from_active_htf_process"] is True
            and sidecar["weighted_request_scheduler_required"] is True
            and sidecar["strategy_decisions_changed"] is False
            and sidecar["orders_authorized"] is False
        ),
        "warmup_blocks_annotation": (
            audit["warmup"]["raw_funding_settlements_required"] == 91
            and audit["warmup"]["normalized_funding_baseline_required"] == 90
            and audit["warmup"]["oi_days_required"] == 30
            and audit["warmup"]["oi_comparison_changes_required"] == 8640
            and audit["warmup"]["raw_oi_5m_observations_required"] == 8653
            and audit["warmup"]["volume_baseline_bars_required"] == 2016
            and audit["warmup"]["raw_volume_5m_bars_per_candidate_required"]
            == 2017
            and audit["warmup"]["blind_annotation_before_warmup_complete"]
            is False
        ),
        "audit_authority_closed": not any(claims.values()),
    }


def main() -> int:
    semantics = json.loads(SEMANTICS_PATH.read_text(encoding="utf-8"))
    audit = json.loads(AUDIT_PATH.read_text(encoding="utf-8"))
    checks = {
        **validate_semantics(semantics),
        **validate_audit(audit),
    }
    if not all(checks.values()):
        raise ValueError(f"derivative semantics/data audit invalid: {checks}")
    print(
        json.dumps(
            {
                "semantics_status": semantics["status"],
                "audit_status": audit["status"],
                "next_gate": audit["next_gate"],
                "checks": checks,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
