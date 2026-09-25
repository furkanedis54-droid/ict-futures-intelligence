from scripts.validate_exp0038_oos_replay import validate_implementation


def test_exp0038_replay_implementation_is_preoutcome_and_nonproduction() -> None:
    result = validate_implementation()

    assert result["status"] == "VALID"
    assert len(result["contract_sha256"]) == 64
