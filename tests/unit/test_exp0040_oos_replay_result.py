from scripts.validate_exp0040_oos_replay_result import validate_result


def test_exp0040_immutable_result_and_held_out_lock_validate():
    result = validate_result()
    assert result["decision"] == "INCONCLUSIVE"
    assert result["development_passed"] is False
    assert result["held_out_accessed"] is False
