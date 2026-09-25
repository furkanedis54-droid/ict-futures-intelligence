"""Validate EXP-0040 blind feasibility, including real-data prefix invariance."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from cli.main import load_candles
from scripts.run_exp0040_blind_feasibility import annotate_symbol
from scripts.run_pending_order_lifecycle_ablation import sha256


EXPERIMENT = Path("experiments/EXP-0040-mi01-mechanism-identity-charter")
TERMINAL = {
    "ACCEPTANCE_LOST",
    "CONFIRMED",
    "CONFIRMATION_GEOMETRY_INVALID",
    "CONFIRMATION_RR_BELOW_MINIMUM",
    "EXPIRED_UNTOUCHED",
    "STRUCTURALLY_INVALIDATED",
    "TOUCHED_WITHOUT_REJECTION",
}
FORBIDDEN_METRIC_KEYS = {
    "pnl",
    "return",
    "returns",
    "win_rate",
    "profit_factor",
    "expectancy",
    "realized_r",
}


def _walk_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key.lower()
            yield from _walk_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_keys(child)


def _terminal_map(plans):
    return {
        (item["symbol"], item["side"], item["created_at"]): (
            item["lifecycle"], item["decided_at"]
        )
        for item in plans
        if item["lifecycle"] in TERMINAL
    }


def validate(root: Path) -> dict:
    directory = root / EXPERIMENT
    semantics_path = directory / "causal_semantics_v1.json"
    report_path = directory / "blind_feasibility_report.json"
    semantics = json.loads(semantics_path.read_text(encoding="utf-8"))
    report = json.loads(report_path.read_text(encoding="utf-8"))
    source_path = root / semantics["data"]["source_manifest"]
    source = json.loads(source_path.read_text(encoding="utf-8"))

    assert report["status"] == "OUTCOME_BLIND_FEASIBILITY_COMPLETE"
    assert report["policy_version"] == semantics["policy_version"]
    assert report["causality"]["strict_closed_bar_only"] is True
    assert report["causality"]["future_price_results_read"] is False
    assert report["decision_boundary"]["outcome_replay_authorized"] is False
    assert report["decision_boundary"]["runtime_change_authorized"] is False
    assert report["decision_boundary"]["live_orders_authorized"] is False
    assert not (set(_walk_keys(report)) & FORBIDDEN_METRIC_KEYS)
    assert sha256(source_path) == semantics["data"]["source_manifest_sha256"]
    assert sha256(semantics_path) == report["reproducibility"]["semantics_sha256"]
    assert report["aggregate"]["funnel"]["PLANS"] == sum(
        item["funnel"].get("PLANS", 0) for item in report["symbols"]
    )
    assert report["aggregate"]["funnel"]["CONFIRMED"] == sum(
        item["lifecycles"].get("CONFIRMED", 0) for item in report["symbols"]
    )
    assert report["aggregate"]["funnel"]["PLANS"] == sum(
        report["aggregate"]["lifecycles"].values()
    )
    assert Counter(item["partition"] for item in report["symbols"]) == {
        "DEVELOPMENT": 5,
        "HELD_OUT": 2,
    }

    btc_path = root / source["datasets"]["BTCUSDT"]["path"]
    hourly = load_candles(btc_path, symbol="BTCUSDT", timeframe="1h")
    full = annotate_symbol(hourly, semantics)
    full_terminal = _terminal_map(full["plans"])
    comparisons = 0
    cutoffs = []
    for fraction in (0.40, 0.65, 0.85):
        count = int(len(hourly) * fraction)
        prefix = hourly[:count]
        cutoff = prefix[-1].available_at
        prefix_terminal = _terminal_map(annotate_symbol(prefix, semantics)["plans"])
        expected = {
            key: value for key, value in full_terminal.items()
            if value[1] <= cutoff
        }
        assert prefix_terminal == expected
        comparisons += len(expected)
        cutoffs.append({
            "cutoff": cutoff.isoformat(),
            "terminal_facts_compared": len(expected),
        })
    return {
        "status": "VALID",
        "real_prefix_cutoffs": cutoffs,
        "terminal_facts_compared": comparisons,
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    result = validate(root)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
