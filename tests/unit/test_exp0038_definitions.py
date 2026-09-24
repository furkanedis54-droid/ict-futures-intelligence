from copy import deepcopy
from datetime import date, timedelta

from scripts.validate_exp0038_definitions import evaluate, session_bounds_utc


CONTRACT = {
    "experiment_id": "EXP-0038",
    "authority": "OFFLINE_DEFINITION_PROTOTYPE_ONLY",
    "selection_policy": {
        "outcome_blind": True,
        "selection_may_use_pnl": False,
        "active_strategy_variant": None,
    },
    "session_interpretations": [
        {
            "interpretation_id": "LONDON_OPEN_HOUR_V1",
            "timezone": "Europe/London",
            "local_start": "08:00:00",
            "local_end": "09:00:00",
        }
    ],
    "observation_contracts": [
        {
            "name": "Observation",
            "required_fields": [
                "event_time",
                "available_at",
                "provenance",
                "quality_status",
            ],
        }
    ],
    "reason_codes": ["NO_TRADE"],
    "unresolved_fields": ["Asia session"],
    "gates": {
        "definitions_prototype_authorized": True,
        "outcome_replay_authorized": False,
        "entry_ablation_authorized": False,
        "risk_ablation_authorized": False,
        "forward_shadow_authorized": False,
        "production_authorized": False,
    },
}


def test_valid_contract_registers_definitions_but_keeps_strategy_gates_closed() -> None:
    report = evaluate(deepcopy(CONTRACT))

    assert report["status"] == "CAUSAL_DEFINITIONS_V1_REGISTERED_VISUAL_FIELDS_BLOCKED"
    assert all(report["checks"].values())
    assert report["outcome_replay_authorized"] is False
    assert report["production_authorized"] is False


def test_missing_knowledge_timestamp_fails_contract() -> None:
    contract = deepcopy(CONTRACT)
    contract["observation_contracts"][0]["required_fields"].remove("available_at")

    report = evaluate(contract)

    assert report["status"] == "DEFINITIONS_CONTRACT_INVALID"
    assert report["checks"]["timestamps_explicit"] is False


def test_opening_hour_uses_london_dst_instead_of_a_fixed_utc_hour() -> None:
    session = CONTRACT["session_interpretations"][0]
    winter_start, winter_end = session_bounds_utc(date(2026, 1, 15), session)
    summer_start, summer_end = session_bounds_utc(date(2026, 7, 15), session)

    assert winter_start.hour == 8
    assert summer_start.hour == 7
    assert winter_end - winter_start == timedelta(hours=1)
    assert summer_end - summer_start == timedelta(hours=1)


def test_enabling_replay_before_resolving_definitions_fails_closed() -> None:
    contract = deepcopy(CONTRACT)
    contract["gates"]["outcome_replay_authorized"] = True

    report = evaluate(contract)

    assert report["status"] == "DEFINITIONS_CONTRACT_INVALID"
    assert report["checks"]["implementation_gates_fail_closed"] is False
