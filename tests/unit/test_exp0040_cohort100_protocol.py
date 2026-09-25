from scripts.validate_exp0040_cohort100_protocol import validate


def test_exp0040_cohort100_is_blind_sufficient_and_replay_stays_closed() -> None:
    result = validate()

    assert result["status"] == "VALID_PREOUTCOME_SEAL_OUTCOMES_CLOSED"
    assert result["development_oos_confirmations"] == 68
    assert result["held_out_confirmations"] == 144
    assert result["price_results_accessed"] is False
    assert result["next_gate"] == "EXP0040_SINGLE_WRITE_ONCE_REPLAY"
