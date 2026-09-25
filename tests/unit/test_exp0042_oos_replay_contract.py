from scripts.run_exp0042_oos_replay import REPORT_PATH, validate_preoutcome_seal
from scripts.validate_exp0042_oos_replay import validate_implementation
from scripts.validate_exp0042_oos_replay_result import validate_result


def test_replay_implementation_and_result_lifecycle_are_sealed() -> None:
    if REPORT_PATH.exists():
        result = validate_implementation(require_report_absent=False)
        assert result["status"] == "VALID_SEALED_IMPLEMENTATION"
        assert validate_result()["status"] == "VALID_IMMUTABLE_RESULT"
    else:
        validate_preoutcome_seal()
        result = validate_implementation()
        assert result["status"] == "VALID_PREOUTCOME_IMPLEMENTATION_SEAL"
    assert all(result["checks"].values())
