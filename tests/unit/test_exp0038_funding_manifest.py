from scripts.validate_exp0038_funding_cohort import validate


def test_exp0038_funding_manifest_is_hash_pinned_and_outcome_blind() -> None:
    result = validate()

    assert result["status"] == "VALID"
    assert result["symbols"] == 10
    assert result["rows"] == 10950
