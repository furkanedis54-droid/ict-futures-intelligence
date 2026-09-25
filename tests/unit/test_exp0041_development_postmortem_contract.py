from scripts.validate_exp0041_development_postmortem import validate


def test_exp0041_real_report_is_reproducible_and_bounded():
    result = validate()
    assert result["status"] == "VALID_DIAGNOSTIC_ONLY"
    assert result["terminal_decision"] == "CLOSE_EXP0040_SPECIFICATION_NO_RESCUE"
