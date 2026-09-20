import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def read_json(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_exp0022c_is_an_exact_nested_capacity_gated_cohort() -> None:
    base = read_json(
        "experiments/EXP-0022B-expanded-forward-cohort/manifest.json"
    )
    expanded = read_json(
        "experiments/EXP-0022C-capacity-gated-forward-100/manifest.json"
    )
    execution = read_json(
        "configs/execution/exp0022c_delivery_shadow_100_v1.json"
    )
    portfolio = read_json(
        "configs/risk/portfolio_inventory_shadow_100_v1.json"
    )
    core = base["selection"]["symbols_in_registration_rank_order"]
    symbols = expanded["selection"]["symbols_in_registration_rank_order"]
    extension = expanded["selection"]["extension_symbols"]

    assert len(core) == 60
    assert len(extension) == 40
    assert len(symbols) == len(set(symbols)) == 100
    assert symbols[:60] == core
    assert not set(core).intersection(extension)
    assert set(expanded["datasets"]) == set(symbols)
    assert execution["cohort_id"] == expanded["cohort_id"]
    assert execution["htf_model"]["universe_symbols"] == symbols
    memberships = execution["portfolio_dependence_observation"][
        "cohort_memberships"
    ]
    assert memberships == [
        {"cohort_id": base["cohort_id"], "symbols": core},
        {"cohort_id": expanded["cohort_id"], "symbols": symbols},
    ]
    assert set(portfolio["symbol_clusters"]) == set(symbols)
    assert set(portfolio["symbol_clusters"].values()) == {
        "CRYPTO_USDM_SHARED_BETA"
    }
    gate = execution["capacity_policy"]
    assert gate["maximum_projected_serial_full_scan_seconds"] == 40.0
    assert gate["maximum_confirmation_quote_age_seconds"] == 60.0
    assert gate["changes_strategy_decisions"] is False


def test_exp0022c_does_not_loosen_portfolio_caps() -> None:
    base = read_json("configs/risk/portfolio_inventory_shadow_60_v1.json")
    expanded = read_json("configs/risk/portfolio_inventory_shadow_100_v1.json")
    cap_fields = (
        "proposed_risk_r",
        "max_total_open_risk_r",
        "max_same_direction_open_risk_r",
        "max_cluster_open_risk_r",
        "max_symbol_open_risk_r",
    )
    assert {name: expanded[name] for name in cap_fields} == {
        name: base[name] for name in cap_fields
    }
    assert expanded["production_authority"] is False
