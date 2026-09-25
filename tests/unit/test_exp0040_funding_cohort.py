import json

from scripts.register_exp0040_funding_cohort import CONTRACT_PATH, _population
from scripts.validate_exp0040_funding_cohort import validate


def test_exp0040_funding_population_and_materialized_manifest_are_valid() -> None:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    development, held_out = _population(contract)
    result = validate()

    assert len(development) == 80
    assert len(held_out) == 20
    assert set(development).isdisjoint(held_out)
    assert result["status"] == "VALID"
    assert result["symbols"] == 100
    assert result["rows"] == 116928
    assert result["outcomes_computed"] is False
    assert result["outcome_replay_authorized"] is False
