import json

from scripts.validate_exp0040_oos_protocol import PROTOCOL_PATH, validate


def test_exp0040_oos_protocol_fails_closed_on_blind_sample_preflight() -> None:
    result = validate()
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))

    assert result["status"] == "VALID_PREFLIGHT_BLOCKED"
    assert result["development_oos_confirmations"] == 3
    assert result["held_out_confirmations"] == 5
    assert result["price_results_accessed"] is False
    assert protocol["development_gates"]["minimum_distinct_executed_opportunities"] == 30
    assert protocol["held_out_gates"]["minimum_distinct_executed_opportunities"] == 20
    assert protocol["execution_model"]["same_bar_stop_and_target"] == "STOP_FIRST"
    assert protocol["outcome_replay_authorized_after_validation"] is False
