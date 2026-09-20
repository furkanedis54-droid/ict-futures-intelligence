"""Run EXP-0013 without producing performance claims."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean, median

from cli.main import load_candles
from core.domain import OpportunityStage, trade_signal_id
from data.aggregation import TimeframeAggregator
from engine.strategy import HTFSwingStrategyEngine, OpportunityDeliveryPolicy
from risk import CostAwareEntryThresholdPolicy
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


def implementation_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for relative in (
        "src/core/domain/htf_swing.py",
        "src/engine/strategy/htf_swing.py",
        "src/core/domain/opportunity.py",
        "src/engine/strategy/opportunity_lifecycle.py",
        "scripts/run_htf_alpha_funnel.py",
    ):
        digest.update(relative.encode())
        digest.update((root / relative).read_bytes())
    return digest.hexdigest()


def markdown(payload):
    reasons = "\n".join(
        f"- `{name}`: {count}" for name, count in payload["rejections_by_reason"].items()
    ) or "- None"
    candidates = "\n".join(
        f"| {item['created_at']} | {item['side']} | {item['rr']:.2f} | "
        f"{item['stop_cost_r']:.4f} | {item['delivery_stage']} | {item['cost_approved']} |"
        for item in payload["candidates"]
    ) or "| — | — | — | — | — | — |"
    return f"""# EXP-0013 - HTF Alpha Funnel

Status: **{payload['status']}**

## Funnel

- 4H liquidity sweeps: {payload['funnel'].get('four_hour_sweeps', 0)}
- Daily-trend aligned: {payload['funnel'].get('daily_trend_aligned', 0)}
- Daily-location aligned: {payload['funnel'].get('daily_location_aligned', 0)}
- 4H displacement-confirmed: {payload['funnel'].get('four_hour_displacement', 0)}
- Final 1H trade-plan candidates: {payload['funnel'].get('signals', 0)}

## Candidates

| Created UTC | Side | Structural RR | Estimated stop cost R | Delivery state | Cost approved |
| --- | --- | ---: | ---: | --- | --- |
{candidates}

## Rejection attribution

{reasons}

## Interpretation

{payload['interpretation']}

This run intentionally contains no PnL, expectancy or profitability claim.
The existing history is development data; pristine evaluation must be prospective.
"""


def run(root: Path, manifest_path: Path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data = manifest["data"]
    path = root / data["canonical_1h_path"]
    if sha256(path) != data["canonical_1h_sha256"]:
        raise ValueError("canonical hourly dataset hash differs from registration")
    hourly = load_candles(path, symbol=data["symbol"], timeframe="1h")
    aggregator = TimeframeAggregator()
    daily = aggregator.aggregate_candles(hourly, "1d")
    four_hour = aggregator.aggregate_candles(hourly, "4h")
    config = manifest["strategy"]
    engine = HTFSwingStrategyEngine(
        min_rr=config["min_rr"],
        min_displacement_body_fraction=config["min_displacement_body_fraction"],
        min_break_extension_fraction=config["min_break_extension_fraction"],
        max_mss_delay=timedelta(hours=24),
        max_entry_delay=timedelta(hours=48),
        policy_version=config["policy_version"],
    )
    signals = engine.generate_signals(daily, four_hour, hourly)
    delivery_cfg = manifest["delivery"]
    delivery = OpportunityDeliveryPolicy(
        max_entry_distance_r=delivery_cfg["max_entry_distance_r"],
        validity_window=timedelta(hours=delivery_cfg["validity_hours"]),
        policy_version=delivery_cfg["policy_version"],
    )
    execution = manifest["execution"]
    economics = CostAwareEntryThresholdPolicy(
        commission_rate=execution["commission_rate"],
        slippage_rate=execution["slippage_rate"],
        max_stop_cost_r=execution["max_stop_cost_r"],
        min_net_reward_r=execution["min_net_reward_r"],
        min_gross_reward_r=execution["min_gross_reward_r"],
        policy_version="htf-entry-economics-v1",
    )
    candidates = []
    stop_costs = []
    delivery_counts = Counter()
    for signal in signals:
        assessment = delivery.assess(
            signal, [], current_price=signal.trigger_candle.close,
            evaluated_at=signal.created_at,
        )
        decision = economics.evaluate(signal)
        delivery_counts[assessment.stage.value] += 1
        stop_cost = float(decision.estimated_stop_cost_r)
        stop_costs.append(stop_cost)
        candidates.append({
            "signal_id": trade_signal_id(signal),
            "created_at": signal.created_at.isoformat(),
            "side": signal.side.value,
            "entry": signal.entry_price,
            "stop": signal.stop_loss,
            "target": signal.take_profit,
            "rr": signal.risk_reward_ratio,
            "stop_cost_r": stop_cost,
            "net_reward_r": float(decision.net_reward_r),
            "cost_approved": decision.approved,
            "cost_reason": decision.reason_code,
            "delivery_stage": assessment.stage.value,
            "delivery_reason": assessment.reason_code.value,
            "entry_distance_r": assessment.entry_distance_r,
        })
    reasons = Counter(item.reason_code.value for item in engine.last_rejections)
    all_attributed = len(engine.last_rejections) + len(signals) == engine.last_funnel.get("four_hour_sweeps", 0)
    interpretation = (
        f"The strict baseline produced {len(signals)} candidates from "
        f"{engine.last_funnel.get('four_hour_sweeps', 0)} 4H sweeps. "
        "This is too sparse for performance inference; it is an explainable starting "
        "point for prospective shadow lifecycle observation, not an edge result."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "DESCRIPTIVE_ONLY",
        "generated_at": datetime.now().astimezone().isoformat(),
        "data_window": {"start": hourly[0].event_time.isoformat(), "end": hourly[-1].available_at.isoformat()},
        "funnel": engine.last_funnel,
        "rejections_by_reason": dict(sorted(reasons.items())),
        "all_sweeps_attributed": all_attributed,
        "delivery_counts": dict(sorted(delivery_counts.items())),
        "candidates": candidates,
        "cost_diagnostics": {
            "mean_stop_cost_r": mean(stop_costs) if stop_costs else 0.0,
            "median_stop_cost_r": median(stop_costs) if stop_costs else 0.0,
            "max_stop_cost_r": max(stop_costs, default=0.0),
            "approved": sum(item["cost_approved"] for item in candidates),
        },
        "interpretation": interpretation,
        "prospective_start": hourly[-1].available_at.isoformat(),
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "implementation_sha256": implementation_hash(root),
            "hourly_sha256": sha256(path),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="experiments/EXP-0013-htf-alpha-funnel/manifest.json")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    (manifest_path.parent / "report.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (manifest_path.parent / "report.md").write_text(markdown(payload), encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
