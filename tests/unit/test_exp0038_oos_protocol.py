import json

from scripts.validate_exp0038_oos_protocol import PATH, validate


def test_exp0038_oos_protocol_freezes_execution_and_decision_rules() -> None:
    result = validate()
    protocol = json.loads(PATH.read_text(encoding="utf-8"))

    assert result["status"] == "VALID"
    assert result["cells"] == 10
    assert protocol["execution_model"]["suspect_path"].startswith("QUARANTINE")
    assert protocol["development_oos_gates"]["minimum_distinct_opportunities"] == 30
    assert protocol["held_out_confirmation_gates"]["minimum_distinct_opportunities"] == 20
    assert protocol["decision_states"]["ACCEPT_FOR_SEPARATE_FORWARD_SHADOW"]
