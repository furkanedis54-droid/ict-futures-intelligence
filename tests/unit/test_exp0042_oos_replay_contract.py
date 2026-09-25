from scripts.run_exp0042_oos_replay import REPORT_PATH, validate_preoutcome_seal
from scripts.validate_exp0042_oos_replay import validate_implementation


def test_replay_implementation_is_sealed_while_real_report_is_absent() -> None:
    assert not REPORT_PATH.exists()
    validate_preoutcome_seal()
    result = validate_implementation()
    assert result["status"] == "VALID_PREOUTCOME_IMPLEMENTATION_SEAL"
    assert all(result["checks"].values())
