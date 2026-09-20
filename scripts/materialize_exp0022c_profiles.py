"""Create checked-in runtime profiles from the immutable EXP-0022C manifest."""

from __future__ import annotations

import json
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    manifest_rel = "experiments/EXP-0022C-capacity-gated-forward-100/manifest.json"
    manifest = json.loads((root / manifest_rel).read_text(encoding="utf-8"))
    symbols = manifest["selection"]["symbols_in_registration_rank_order"]
    if len(symbols) != 100 or len(set(symbols)) != 100:
        raise RuntimeError("EXP-0022C manifest must contain 100 unique symbols")

    base_execution = json.loads(
        (root / "configs/execution/exp0022b_delivery_shadow_60_v1.json").read_text(
            encoding="utf-8"
        )
    )
    base_execution["cohort_id"] = manifest["cohort_id"]
    base_execution["portfolio_risk_config"] = (
        "configs/risk/portfolio_inventory_shadow_100_v1.json"
    )
    base_execution["htf_history_manifest"] = manifest_rel
    base_execution["htf_model"]["universe_symbols"] = symbols
    core = manifest["selection"]["nested_core_symbols"]
    base_execution["portfolio_dependence_observation"]["cohort_memberships"] = [
        {
            "cohort_id": "EXP-0022B-FORWARD-60-V1",
            "symbols": core,
        },
        {
            "cohort_id": manifest["cohort_id"],
            "symbols": symbols,
        },
    ]
    base_execution["capacity_policy"] = {
        "policy_version": "htf-shadow-capacity-v1",
        "new_fvg_prefilter": True,
        "indexed_structure_breaks": True,
        "indexed_swing_sweeps": True,
        "maximum_projected_serial_full_scan_seconds": 40.0,
        "maximum_confirmation_quote_age_seconds": 60.0,
        "changes_strategy_decisions": False,
    }
    execution_path = root / "configs/execution/exp0022c_delivery_shadow_100_v1.json"
    execution_path.write_text(
        json.dumps(base_execution, indent=2) + "\n", encoding="utf-8"
    )

    base_risk = json.loads(
        (root / "configs/risk/portfolio_inventory_shadow_60_v1.json").read_text(
            encoding="utf-8"
        )
    )
    base_risk["cohort_id"] = manifest["cohort_id"]
    base_risk["symbol_clusters"] = {
        symbol: "CRYPTO_USDM_SHARED_BETA" for symbol in symbols
    }
    base_risk["notes"] = (
        "All 100 contracts remain in one conservative shared-beta cluster. "
        "The nested extension cannot manufacture diversification or loosen R caps."
    )
    risk_path = root / "configs/risk/portfolio_inventory_shadow_100_v1.json"
    risk_path.write_text(
        json.dumps(base_risk, indent=2) + "\n", encoding="utf-8"
    )
    print(execution_path.relative_to(root).as_posix())
    print(risk_path.relative_to(root).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
