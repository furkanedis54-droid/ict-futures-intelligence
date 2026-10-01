from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from data.microstructure_feasibility_contract import (
    FROZEN_SYMBOLS,
    validate_microstructure_pilot_contract,
)


ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs/operations/microstructure_feasibility_pilot_v1.json"


def _payload() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def test_frozen_real_contract_is_valid_and_observation_only() -> None:
    result = validate_microstructure_pilot_contract(_payload())
    assert result.symbols == FROZEN_SYMBOLS
    assert result.design_only is True
    assert result.observation_only is True
    assert result.phase_ids == (
        "CANARY_2_SYMBOL_60M",
        "FIXED_10_SYMBOL_48H",
        "DIFF_DEPTH_CAPACITY_STRESS_2_SYMBOL_60M",
    )


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (("candidate_triggered_capture",), True, "candidate-triggered"),
        (("authority_flags", "data_collection_authorized"), True, "forbidden"),
        (("authority_flags", "automatic_phase_promotion"), True, "forbidden"),
        (("authority_flags", "outcomes_read"), True, "forbidden"),
        (("authority_flags", "real_orders"), True, "forbidden"),
        (("claims", "iceberg_identity"), True, "forbidden"),
        (("continuous_capture",), False, "continuous"),
    ],
)
def test_contract_rejects_selection_authority_and_unsupported_claims(
    path: tuple[str, ...], value: object, message: str,
) -> None:
    payload = copy.deepcopy(_payload())
    target = payload
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ValueError, match=message):
        validate_microstructure_pilot_contract(payload)


def test_contract_rejects_universe_stream_phase_and_resource_drift() -> None:
    payload = _payload()
    payload["symbols"][-1] = "SUIUSDT"
    with pytest.raises(ValueError, match="symbols"):
        validate_microstructure_pilot_contract(payload)

    payload = _payload()
    payload["primary_streams"].pop()
    with pytest.raises(ValueError, match="primary_streams"):
        validate_microstructure_pilot_contract(payload)

    payload = _payload()
    payload["phases"][1]["minimum_duration_seconds"] = 86_400
    with pytest.raises(ValueError, match="duration"):
        validate_microstructure_pilot_contract(payload)

    payload = _payload()
    payload["resources"]["minimum_free_disk_bytes"] = 1
    with pytest.raises(ValueError, match="resource policy"):
        validate_microstructure_pilot_contract(payload)


def test_event_silence_is_not_mislabeled_as_a_gap() -> None:
    payload = _payload()
    payload["continuity"][
        "event_stream_silence_is_not_a_gap_without_sequence_evidence"
    ] = False
    with pytest.raises(ValueError, match="continuity policy"):
        validate_microstructure_pilot_contract(payload)
