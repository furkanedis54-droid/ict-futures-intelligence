"""Validate EXP-0040's sealed-but-sample-blocked OOS protocol."""

from __future__ import annotations

from datetime import datetime, timedelta
from hashlib import sha256 as digest
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0040-mi01-mechanism-identity-charter"
PROTOCOL_PATH = DIRECTORY / "oos_protocol_v1.json"
PREFLIGHT_PATH = DIRECTORY / "sample_preflight_v1.json"


def sha256(path: Path) -> str:
    value = digest()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def _time(value: str) -> datetime:
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    assert result.utcoffset() is not None
    return result


def validate() -> dict:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    preflight = json.loads(PREFLIGHT_PATH.read_text(encoding="utf-8"))
    assert protocol["status"] == "FROZEN_OUTCOMES_CLOSED_SAMPLE_PREFLIGHT_INSUFFICIENT"
    assert protocol["authority"] == "OFFLINE_PROTOCOL_ONLY"
    for pin in protocol["source_pins"].values():
        assert sha256(ROOT / pin["path"]) == pin["sha256"]

    analysis = protocol["analysis_unit"]
    assert analysis["maximum_observations_per_opportunity"] == 1
    assert analysis["non_confirmed_lifecycles_are_returns"] is False
    partitions = protocol["partitions"]
    assert set(partitions["development_symbols"]).isdisjoint(partitions["held_out_symbols"])
    assert _time(partitions["development_design_end_utc_exclusive"]) == _time(partitions["embargo_start_utc"])
    assert _time(partitions["embargo_end_utc_exclusive"]) == _time(partitions["development_oos_start_utc"])
    assert (_time(partitions["embargo_end_utc_exclusive"]) - _time(partitions["embargo_start_utc"])).days == 7
    assert _time(partitions["development_oos_start_utc"]) < _time(partitions["development_oos_entry_end_utc_exclusive"])
    assert _time(partitions["development_oos_entry_end_utc_exclusive"]) + timedelta(hours=partitions["maximum_holding_hours"]) == _time(partitions["outcome_observation_end_utc_exclusive"])

    execution = protocol["execution_model"]
    assert execution["reference_entry"].endswith("IS_NOT_A_FILL")
    assert execution["simulated_entry"].startswith("NEXT_CONTIGUOUS_1H_OPEN")
    assert execution["same_bar_stop_and_target"] == "STOP_FIRST"
    assert execution["mark_price_stop_emulated"] is False
    assert execution["liquidation_or_leverage_modeled"] is False
    assert protocol["cost_model"]["stress_multipliers"] == [1, 2, 3]
    assert protocol["cost_model"]["funding"]["required"] is True
    assert protocol["metrics"]["primary"] == "MEAN_NET_R_AT_2X_COST"
    assert protocol["metrics"]["bootstrap_seed"] == 40004

    summary = preflight["summary"]
    frozen = protocol["sample_preflight"]
    assert preflight["counts_only"] is True
    assert preflight["price_results_accessed"] is False
    assert preflight["input_hashes"]["oos_protocol"] == sha256(PROTOCOL_PATH)
    assert summary["development_oos_confirmations_available"] == frozen["development_oos_confirmations_available"] == 3
    assert summary["held_out_confirmations_available"] == frozen["held_out_confirmations_available"] == 5
    assert summary["development_oos_confirmations_available"] < summary["development_minimum_required"]
    assert summary["held_out_confirmations_available"] < summary["held_out_minimum_required"]
    assert protocol["outcome_replay_authorized_after_validation"] is False
    assert protocol["next_gate"] == "OUTCOME_BLIND_COHORT_EXPANSION_AND_PROTOCOL_V2"
    assert set(protocol["decision_states"]) == {
        "ACCEPT_FOR_ISOLATED_FORWARD_SHADOW",
        "REJECT",
        "INCONCLUSIVE",
        "PREFLIGHT_BLOCKED",
    }
    return {
        "status": "VALID_PREFLIGHT_BLOCKED",
        "protocol_sha256": sha256(PROTOCOL_PATH),
        "development_oos_confirmations": summary["development_oos_confirmations_available"],
        "held_out_confirmations": summary["held_out_confirmations_available"],
        "price_results_accessed": False,
        "next_gate": protocol["next_gate"],
    }


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2))
