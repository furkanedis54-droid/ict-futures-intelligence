"""Pure champion/challenger registry validation with no promotion authority."""

from __future__ import annotations

from collections import Counter
from typing import Any, Mapping


ALLOWED_ROLES = frozenset({"CHAMPION", "CHALLENGER", "SPECIALIST", "RETIRED"})
ALLOWED_EDGE_STATES = frozenset({
    "UNTESTED", "UNPROVEN", "INCONCLUSIVE", "REJECTED", "PROVEN",
})
ALLOWED_LIFECYCLES = frozenset({
    "FORWARD_COLLECTING",
    "DATA_WARMUP",
    "BLIND_FEASIBILITY_BLOCKED",
    "OOS_CLOSED",
    "RESEARCH_CLOSED",
    "PAPER_REVIEW",
    "LIMITED_LIVE_REVIEW",
})


def validate_strategy_portfolio_registry(
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate governance invariants without reading files or market data."""
    if payload.get("schema_version") != 1:
        raise ValueError("unsupported strategy portfolio registry schema")
    if payload.get("status") != "ACTIVE_OBSERVATION_ONLY":
        raise ValueError("strategy portfolio registry must be observation-only")

    authority = payload.get("authority")
    if not isinstance(authority, Mapping):
        raise ValueError("strategy portfolio authority must be an object")
    for field in (
        "changes_strategy_decisions",
        "changes_baseline",
        "changes_risk",
        "changes_portfolio",
        "paper_orders",
        "real_order_submission",
        "automatic_promotion",
    ):
        if authority.get(field) is not False:
            raise ValueError(f"strategy portfolio authority is unsafe: {field}")

    governance = payload.get("governance")
    if not isinstance(governance, Mapping):
        raise ValueError("strategy portfolio governance must be an object")
    if int(governance.get("maximum_active_challengers_per_family", 0)) != 1:
        raise ValueError("active challenger budget must equal one per family")
    if int(governance.get("maximum_material_revisions_after_review", 0)) != 1:
        raise ValueError("material revision budget must equal one")
    if int(governance.get("maximum_falsification_controls", 0)) != 2:
        raise ValueError("falsification control budget must equal two")
    for field in (
        "edge_transfer_between_strategies",
        "automatic_role_transition",
        "win_rate_only_promotion",
        "negative_edge_rescue_by_risk",
    ):
        if governance.get(field) is not False:
            raise ValueError(f"unsafe strategy governance flag: {field}")

    strategies = payload.get("strategies")
    if not isinstance(strategies, list) or not strategies:
        raise ValueError("strategy portfolio must contain strategies")
    identifiers: set[str] = set()
    role_counts: Counter[str] = Counter()
    active_challengers: Counter[str] = Counter()
    champion_ids: list[str] = []
    for row in strategies:
        if not isinstance(row, Mapping):
            raise ValueError("strategy registry row must be an object")
        strategy_id = row.get("strategy_id")
        family = row.get("playbook_family")
        role = row.get("role")
        lifecycle = row.get("lifecycle")
        edge_state = row.get("edge_state")
        if not isinstance(strategy_id, str) or not strategy_id:
            raise ValueError("strategy_id must be a non-empty string")
        if strategy_id in identifiers:
            raise ValueError("strategy_id values must be unique")
        identifiers.add(strategy_id)
        if not isinstance(family, str) or not family:
            raise ValueError("playbook_family must be a non-empty string")
        if role not in ALLOWED_ROLES:
            raise ValueError("unsupported strategy role")
        if lifecycle not in ALLOWED_LIFECYCLES:
            raise ValueError("unsupported strategy lifecycle")
        if edge_state not in ALLOWED_EDGE_STATES:
            raise ValueError("unsupported strategy edge state")
        for field in (
            "changes_strategy_decisions",
            "paper_orders",
            "real_order_submission",
            "promotion_eligible",
        ):
            if row.get(field) is not False:
                raise ValueError(f"strategy row gained forbidden authority: {field}")
        active_research = row.get("active_research")
        active_outcome = row.get("active_outcome_evaluation")
        if not isinstance(active_research, bool) or not isinstance(active_outcome, bool):
            raise ValueError("strategy activity flags must be boolean")
        if active_outcome and not active_research:
            raise ValueError("outcome evaluation requires active research")
        if role == "RETIRED" and (active_research or active_outcome):
            raise ValueError("retired strategy cannot remain active")
        if role == "CHAMPION":
            champion_ids.append(strategy_id)
        if role == "CHALLENGER" and active_research:
            active_challengers[family] += 1
        role_counts[role] += 1

    if len(champion_ids) != 1:
        raise ValueError("exactly one champion baseline is required")
    configured_champion = governance.get("current_champion_strategy_id")
    if configured_champion != champion_ids[0]:
        raise ValueError("configured champion does not match registry role")
    if any(count > 1 for count in active_challengers.values()):
        raise ValueError("more than one active challenger exists in a family")

    return {
        "status": "VALID_OBSERVATION_ONLY",
        "strategy_count": len(strategies),
        "champion_strategy_id": champion_ids[0],
        "role_counts": dict(sorted(role_counts.items())),
        "active_challenger_families": dict(sorted(active_challengers.items())),
        "edge_claim_authorized": False,
        "automatic_promotion": False,
        "real_order_submission": False,
    }
