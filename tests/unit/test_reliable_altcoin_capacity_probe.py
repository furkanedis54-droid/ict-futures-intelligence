import pytest

from scripts.probe_reliable_altcoin_shards import validate_plan


def _plan() -> dict:
    return {
        "mode": "PROVISIONAL_SHARD_PLAN_NOT_DEPLOYED",
        "maximum_symbols_per_shard": 2,
        "provisional_symbol_count": 3,
        "shards": [
            {"shard_id": "S1", "symbols": ["AAAUSDT", "BBBUSDT"]},
            {"shard_id": "S2", "symbols": ["CCCUSDT"]},
        ],
        "authority": {
            "deploy_collector": False,
            "change_core_membership": False,
            "change_strategy": False,
            "real_order_submission": False,
        },
    }


def test_capacity_probe_plan_is_disjoint_and_exact() -> None:
    assert validate_plan(_plan()) == (
        ("S1", ("AAAUSDT", "BBBUSDT")),
        ("S2", ("CCCUSDT",)),
    )


def test_capacity_probe_rejects_deployment_authority() -> None:
    plan = _plan()
    plan["authority"]["deploy_collector"] = True
    with pytest.raises(ValueError, match="unsafe authority"):
        validate_plan(plan)


def test_capacity_probe_rejects_duplicate_symbols() -> None:
    plan = _plan()
    plan["shards"][1]["symbols"] = ["AAAUSDT"]
    with pytest.raises(ValueError, match="disjoint"):
        validate_plan(plan)
