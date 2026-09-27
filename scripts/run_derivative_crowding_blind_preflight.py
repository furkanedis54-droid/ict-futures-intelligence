"""Outcome-blind derivative-crowding preflight evaluator.

The evaluator accepts already-assembled terminal episode facts.  It deliberately
does not read the sidecar database or market outcomes.  The future real adapter
must satisfy the separately frozen readiness lock before calling this module.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from statistics import median
from typing import Any, Sequence


def _time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("timestamps must be timezone-aware")
    return parsed


def _distribution(values: Sequence[float]) -> dict[str, float | int | None]:
    ordered = sorted(values)
    if not ordered:
        return {"count": 0, "minimum": None, "median": None, "maximum": None}
    return {
        "count": len(ordered),
        "minimum": ordered[0],
        "median": median(ordered),
        "maximum": ordered[-1],
    }


def _partition_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    plans = [row for row in rows if row["reference_plan_count"] == 1]
    symbols = Counter(row["symbol"] for row in plans)
    return {
        "eligible_plans": len(plans),
        "symbol_count": len(symbols),
        "maximum_single_symbol_share": (
            max(symbols.values()) / len(plans) if plans else None
        ),
        "by_symbol": dict(sorted(symbols.items())),
    }


def assert_real_run_readiness(
    attestation: dict[str, Any], contract: dict[str, Any]
) -> None:
    """Fail before annotation input is read unless every frozen lock is open."""
    lock = contract["readiness_lock"]
    required_identity = (attestation.get("input_cutoff"), attestation.get("database_sha256"))
    ready = (
        attestation.get("minimum_contiguous_oi_panels", -1)
        >= lock["all_eligible_symbols_require_contiguous_oi_panels"]
        and attestation.get("minimum_raw_funding_settlements", -1)
        >= lock["all_eligible_symbols_require_raw_funding_settlements"]
        and attestation.get("minimum_candidate_volume_bars", -1)
        >= lock["all_eligible_symbols_require_volume_bars_per_candidate"]
        and attestation.get("contiguous_live_hours", -1)
        >= lock["minimum_contiguous_live_hours"]
        and attestation.get("unresolved_gaps") == lock["unresolved_gaps_must_equal"]
        and attestation.get("sqlite_quick_check") == lock["sqlite_quick_check_must_equal"]
        and attestation.get("worker_status") == "FRESH"
        and attestation.get("supervisor_status") == "FRESH"
        and attestation.get("authority") == "OBSERVATION_ONLY"
        and all(isinstance(value, str) and value for value in required_identity)
    )
    if not ready:
        raise PermissionError("real blind annotation remains readiness-locked")


def evaluate(
    records: Sequence[dict[str, Any]],
    contract: dict[str, Any],
    registration_order: Sequence[str],
    prefix_checks: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Validate and summarize terminal records without accessing outcomes."""
    stages = contract["funnel"]["stages"]
    terminal_statuses = set(contract["funnel"]["terminal_statuses"])
    required = set(contract["record_contract"]["required_fields"])
    if len(registration_order) != contract["population"]["registered_symbols"]:
        raise ValueError("registration order does not match frozen cohort size")
    if len(set(registration_order)) != len(registration_order):
        raise ValueError("registration order contains duplicate symbols")
    partitions = {
        symbol: ("HELD_OUT" if rank % 5 == 0 else "DEVELOPMENT")
        for rank, symbol in enumerate(registration_order, 1)
    }

    unique: dict[str, dict[str, Any]] = {}
    for source in records:
        row = dict(source)
        missing = required - row.keys()
        if missing:
            raise ValueError(f"terminal record missing fields: {sorted(missing)}")
        if row["symbol"] not in partitions:
            raise ValueError("terminal record symbol is outside frozen cohort")
        if row["status"] not in terminal_statuses:
            raise ValueError("record status is not a frozen terminal status")
        if row["observation_only"] is not True or row["outcomes_accessed"] is not False:
            raise ValueError("preflight records must remain outcome-blind observations")
        started = _time(row["episode_started_at"])
        terminal = _time(row["terminal_at"])
        if terminal < started:
            raise ValueError("terminal time precedes episode start")
        reached = row["reached_stages"]
        if not reached or reached != stages[: len(reached)]:
            raise ValueError("reached_stages must be an exact non-empty funnel prefix")
        plan_count = row["reference_plan_count"]
        eligible = row["status"] == "ELIGIBLE_REFERENCE_PLAN"
        if plan_count not in (0, 1) or plan_count != int(eligible):
            raise ValueError("status and one-plan-per-episode contract conflict")
        geometry = (row["net_rr_1x"], row["net_rr_2x"], row["net_rr_3x"])
        if eligible:
            if any(value is None for value in geometry):
                raise ValueError("eligible plan requires complete cost-stress geometry")
            if not (geometry[0] >= geometry[1] >= geometry[2]):
                raise ValueError("cost-stress net RR must be non-increasing")
            if geometry[0] < contract["payoff_gates"]["one_x_minimum_net_rr"]:
                raise ValueError("eligible plan is below the frozen 1x net-RR gate")
            if reached != stages:
                raise ValueError("eligible plan must reach the complete funnel")
        elif any(value is not None for value in geometry):
            raise ValueError("non-plan terminal must not carry payoff geometry")
        existing = unique.get(row["episode_key"])
        if existing is not None and existing != row:
            raise ValueError("conflicting terminal records share an episode key")
        unique[row["episode_key"]] = row

    rows = sorted(
        unique.values(),
        key=lambda row: (_time(row["episode_started_at"]), row["symbol"], row["episode_key"]),
    )
    funnel = {
        stage: sum(stage in row["reached_stages"] for row in rows) for stage in stages
    }
    funnel_values = list(funnel.values())
    reasons = Counter(row["reason_code"] for row in rows)
    statuses = Counter(row["status"] for row in rows)
    dev = [row for row in rows if partitions[row["symbol"]] == "DEVELOPMENT"]
    held = [row for row in rows if partitions[row["symbol"]] == "HELD_OUT"]
    dev_summary = _partition_summary(dev)
    held_summary = _partition_summary(held)
    gates = contract["sample_gates_for_later_outcome_protocol"]
    plan_times = sorted({_time(row["terminal_at"]) for row in rows if row["reference_plan_count"]})
    intervals = [
        (current - previous).total_seconds() / 3600
        for previous, current in zip(plan_times, plan_times[1:])
    ]
    checks = {
        "terminal_reconciliation": len(rows) == sum(statuses.values()) == sum(reasons.values()),
        "unique_episode_keys": len(rows) == len(unique),
        "funnel_monotone": all(right <= left for left, right in zip(funnel_values, funnel_values[1:])),
        "one_plan_per_episode": sum(row["reference_plan_count"] for row in rows) <= len(rows),
        "development_supply": dev_summary["eligible_plans"] >= gates["development_eligible_plans_gte"],
        "development_breadth": dev_summary["symbol_count"] >= gates["development_symbol_count_gte"],
        "development_concentration": dev_summary["maximum_single_symbol_share"] is not None and dev_summary["maximum_single_symbol_share"] <= gates["development_max_single_symbol_share_lte"],
        "held_out_supply": held_summary["eligible_plans"] >= gates["held_out_eligible_plans_gte"],
        "held_out_breadth": held_summary["symbol_count"] >= gates["held_out_symbol_count_gte"],
        "held_out_concentration": held_summary["maximum_single_symbol_share"] is not None and held_summary["maximum_single_symbol_share"] <= gates["held_out_max_single_symbol_share_lte"],
        "prefix_invariance": len(prefix_checks) == 6 and all(item.get("exact_match") is True for item in prefix_checks),
        "prefix_comparable_records_present": len(prefix_checks) == 6 and all(item.get("comparable_terminal_records", 0) >= contract["prefix_audit"]["minimum_comparable_terminal_records"] for item in prefix_checks),
    }
    plans = [row for row in rows if row["reference_plan_count"]]
    return {
        "status": "BLIND_PREFLIGHT_PASSED" if all(checks.values()) else "BLIND_PREFLIGHT_BLOCKED",
        "candidate_id": contract["candidate_id"],
        "experiment_id_assigned": False,
        "outcomes_accessed": False,
        "terminal_episode_count": len(rows),
        "funnel": funnel,
        "terminal_statuses": dict(sorted(statuses.items())),
        "reason_codes": dict(sorted(reasons.items())),
        "partitions": {"development": dev_summary, "held_out": held_summary},
        "payoff_geometry": {
            "net_rr_1x": _distribution([row["net_rr_1x"] for row in plans]),
            "net_rr_2x": _distribution([row["net_rr_2x"] for row in plans]),
            "net_rr_3x": _distribution([row["net_rr_3x"] for row in plans]),
        },
        "distinct_plan_timestamps": len(plan_times),
        "median_interarrival_hours": median(intervals) if intervals else None,
        "maximum_drought_hours": max(intervals, default=None),
        "checks": checks,
        "prefix_audit": list(prefix_checks),
    }
