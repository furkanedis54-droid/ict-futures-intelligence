import json

from scripts.validate_exp0038_experiment_family import PATH, validate


def test_exp0038_experiment_family_is_frozen_before_outcomes() -> None:
    result = validate()
    contract = json.loads(PATH.read_text(encoding="utf-8"))

    assert result["status"] == "VALID"
    assert result["primary_trial_cells"] == 10
    assert contract["unit_of_analysis"]["key"] == [
        "symbol", "asia_local_date", "raid_side"
    ]
    assert contract["controlled_union"]["one_trade_per_opportunity"] is True
    assert contract["secondary_descriptive_only"]
    assert contract["clock_policy"]["dr_idr_usage"] == "DESCRIPTIVE_LABEL_ONLY"
