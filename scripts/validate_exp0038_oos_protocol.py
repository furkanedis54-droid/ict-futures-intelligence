"""Validate the frozen EXP-0038 executable OOS protocol before outcomes."""

from __future__ import annotations

from datetime import datetime
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/oos_protocol_v1.json"


def _time(value: str) -> datetime:
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    assert result.utcoffset() is not None
    return result


def validate() -> dict:
    value = json.loads(PATH.read_text(encoding="utf-8"))
    assert value["risk_package"] == "RA-04"
    assert value["status"] == "FROZEN_BEFORE_OUTCOME_ACCESS"
    assert value["authority"] == "OFFLINE_OOS_REPLAY_ONLY"
    assert (ROOT / value["family_contract"]).is_file()
    window = value["data_window"]
    assert _time(window["start_utc"]) < _time(window["chronological_design_end_utc_exclusive"])
    assert _time(window["chronological_design_end_utc_exclusive"]) == _time(window["embargo_start_utc"])
    assert _time(window["embargo_end_utc_exclusive"]) == _time(window["chronological_oos_start_utc"])
    assert _time(window["chronological_oos_start_utc"]) < _time(window["end_utc_exclusive"])
    assert (_time(window["embargo_end_utc_exclusive"]) - _time(window["embargo_start_utc"])).days == 7
    family = value["confirmatory_family"]
    assert family["cells"] == len(family["routes"]) * len(family["targets_r"]) == 10
    assert family["held_out_reranking"] is False
    assert value["execution_model"]["same_bar_stop_and_target"] == "STOP_FIRST"
    assert value["execution_model"]["entry_is_fill_claim"] is False
    assert value["execution_model"]["mark_price_stop_emulated"] is False
    assert value["cost_model"]["stress_multipliers"] == [1, 2, 3]
    assert value["cost_model"]["historical_funding"]["required"] is True
    assert value["metrics"]["primary"] == "mean_net_R_at_2x_cost"
    assert value["metrics"]["bootstrap_seed"] == 38004
    assert set(value["decision_states"]) == {"ACCEPT_FOR_SEPARATE_FORWARD_SHADOW", "REJECT", "INCONCLUSIVE"}
    assert value["outcome_replay_authorized_after_validation"] is True
    assert value["next_gate"] == "PREREGISTERED_EXP0038_OOS_REPLAY"
    return {
        "status": "VALID",
        "sha256": hashlib.sha256(PATH.read_bytes()).hexdigest(),
        "cells": family["cells"],
        "next_gate": value["next_gate"],
    }


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2))
