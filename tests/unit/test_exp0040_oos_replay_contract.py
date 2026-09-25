from scripts.validate_exp0040_oos_replay import validate_implementation
from scripts.run_exp0040_oos_replay import validate_preoutcome_seal


def test_exp0040_replay_implementation_is_sealed_before_outcome_access():
    validate_preoutcome_seal()
    assert validate_implementation()["status"] == "VALID_PREOUTCOME_SEAL"
