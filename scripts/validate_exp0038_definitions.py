"""Validate EXP-0038's observation-only causal definitions contract."""

from __future__ import annotations

import json
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


DEFAULT_PATH = Path(
    "experiments/EXP-0038-trader-intraday-playbook-specification/definitions_v1.json"
)


def session_bounds_utc(local_date: date, session: dict[str, Any]) -> tuple[datetime, datetime]:
    zone = ZoneInfo(session["timezone"])
    start = datetime.combine(local_date, time.fromisoformat(session["local_start"]), zone)
    end = datetime.combine(local_date, time.fromisoformat(session["local_end"]), zone)
    if end <= start:
        raise ValueError("session end must follow start on the declared local date")
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def evaluate(contract: dict[str, Any]) -> dict[str, Any]:
    sessions = contract.get("session_interpretations", [])
    observations = contract.get("observation_contracts", [])
    reason_codes = contract.get("reason_codes", [])
    unresolved = contract.get("unresolved_fields", [])
    gates = contract.get("gates", {})
    selection = contract.get("selection_policy", {})

    session_ids = [item.get("interpretation_id") for item in sessions]
    observation_names = [item.get("name") for item in observations]
    timestamp_fields_present = all(
        {"event_time", "available_at"}.issubset(set(item.get("required_fields", [])))
        for item in observations
    )
    provenance_fields_present = all(
        {"provenance", "quality_status"}.issubset(set(item.get("required_fields", [])))
        for item in observations
    )
    session_windows_valid = True
    try:
        for session in sessions:
            session_bounds_utc(date(2026, 1, 15), session)
            session_bounds_utc(date(2026, 7, 15), session)
    except (KeyError, TypeError, ValueError, ZoneInfoNotFoundError):
        session_windows_valid = False

    checks = {
        "identity_matches_exp0038": contract.get("experiment_id") == "EXP-0038",
        "authority_is_offline_only": contract.get("authority") == "OFFLINE_DEFINITION_PROTOTYPE_ONLY",
        "outcome_blind_selection": selection.get("outcome_blind") is True and selection.get("selection_may_use_pnl") is False,
        "no_active_strategy_variant": selection.get("active_strategy_variant") is None,
        "unique_session_interpretations": bool(session_ids) and len(session_ids) == len(set(session_ids)),
        "session_windows_valid": session_windows_valid,
        "unique_observation_contracts": bool(observation_names) and len(observation_names) == len(set(observation_names)),
        "timestamps_explicit": timestamp_fields_present,
        "provenance_and_quality_explicit": provenance_fields_present,
        "reason_codes_unique": bool(reason_codes) and len(reason_codes) == len(set(reason_codes)),
        "unresolved_fields_visible": bool(unresolved),
        "implementation_gates_fail_closed": gates.get("definitions_prototype_authorized") is True
        and all(gates.get(name) is False for name in (
            "outcome_replay_authorized",
            "entry_ablation_authorized",
            "risk_ablation_authorized",
            "forward_shadow_authorized",
            "production_authorized",
        )),
    }
    passed = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": "CAUSAL_DEFINITIONS_V1_REGISTERED_VISUAL_FIELDS_BLOCKED" if passed else "DEFINITIONS_CONTRACT_INVALID",
        "checks": checks,
        "unresolved_field_count": len(unresolved),
        "session_interpretation_count": len(sessions),
        "observation_contract_count": len(observations),
        "outcome_replay_authorized": False,
        "production_authorized": False,
    }


def main() -> None:
    contract = json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))
    print(json.dumps(evaluate(contract), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
