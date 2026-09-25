from copy import deepcopy
import json

from scripts.validate_exp0042_oos_protocol import PROTOCOL_PATH, validate


def _protocol():
    return json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))


def test_protocol_is_frozen_cost_stressed_and_fail_closed() -> None:
    protocol = _protocol()
    assert all(validate(protocol).values())
    assert protocol["outcome_replay_authorized_after_validation"] is False
    assert protocol["cost_model"]["stress_multipliers"] == [1, 2, 3]
    assert protocol["sequential_access"]["single_real_replay"] is True


def test_protocol_rejects_heldout_access_without_full_development_pass() -> None:
    changed = deepcopy(_protocol())
    changed["sequential_access"]["held_out_price_and_funding_files_loaded_only_if_development_passes_every_gate"] = False
    assert validate(changed)["held_out_lock_is_fail_closed"] is False


def test_controls_cannot_be_promoted_or_change_eligibility() -> None:
    changed = deepcopy(_protocol())
    changed["negative_controls"]["stale_second_touch"]["selection_by_control_outcome"] = True
    assert validate(changed)["controls_are_falsification_only"] is False


def test_real_replay_remains_blocked_until_implementation_seal() -> None:
    changed = deepcopy(_protocol())
    changed["outcome_replay_authorized_after_validation"] = True
    assert validate(changed)["implementation_still_required"] is False
