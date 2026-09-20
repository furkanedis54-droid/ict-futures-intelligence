"""Run the frozen EXP-0013 HTF funnel over the EXP-0014 universe."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean, median

from cli.main import load_candles
from core.domain import trade_signal_id
from data.aggregation import TimeframeAggregator
from engine.strategy import HTFSwingStrategyEngine
from risk import CostAwareEntryThresholdPolicy
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


def markdown(payload: dict) -> str:
    rows = "\n".join(
        f"| {item['symbol']} | {item['sweeps']} | {item['signals']} | "
        f"{item['cost_approved']} | {item['candidates_per_year']:.2f} |"
        for item in payload["symbols"]
    )
    reasons = "\n".join(
        f"- `{name}`: {count}"
        for name, count in payload["aggregate_rejections"].items()
    )
    summary = payload["summary"]
    return f"""# EXP-0014 - Frozen HTF Multi-Asset Candidate Density

Status: **{payload['status']}**

| Symbol | 4H sweeps | Candidates | Cost approved | Candidates/year |
| --- | ---: | ---: | ---: | ---: |
{rows}

## Aggregate

- Symbols: {summary['symbol_count']}
- 4H sweeps: {summary['sweeps']}
- Candidates: {summary['signals']}
- Cost-approved candidates: {summary['cost_approved']}
- Portfolio candidates/year: {summary['portfolio_candidates_per_year']:.2f}
- Median estimated stop cost: {summary['median_stop_cost_r']:.4f}R
- Maximum estimated stop cost: {summary['max_stop_cost_r']:.4f}R

## Rejection attribution

{reasons}

## Decision

{payload['decision']}

This is a candidate-density and cost-feasibility audit, not a PnL, expectancy,
or edge result. The fixed current-major universe also carries survivorship bias
and cannot support a portfolio profitability claim.
"""


def run(root: Path, manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    config = manifest["strategy"]
    execution = manifest["execution"]
    economics = CostAwareEntryThresholdPolicy(
        commission_rate=execution["commission_rate"],
        slippage_rate=execution["slippage_rate"],
        max_stop_cost_r=execution["max_stop_cost_r"],
        min_net_reward_r=execution["min_net_reward_r"],
        min_gross_reward_r=execution["min_gross_reward_r"],
        policy_version="htf-multi-asset-economics-v1",
    )
    aggregator = TimeframeAggregator()
    symbol_rows = []
    aggregate_rejections: Counter[str] = Counter()
    all_costs: list[float] = []
    total_sweeps = 0
    total_signals = 0
    total_approved = 0
    starts = []
    ends = []

    for symbol in manifest["universe_selection"]["symbols"]:
        dataset = manifest["datasets"][symbol]
        path = root / dataset["path"]
        if sha256(path) != dataset["sha256"]:
            raise ValueError(f"dataset hash differs from registration: {symbol}")
        hourly = load_candles(path, symbol=symbol, timeframe="1h")
        daily = aggregator.aggregate_candles(hourly, "1d")
        four_hour = aggregator.aggregate_candles(hourly, "4h")
        engine = HTFSwingStrategyEngine(
            min_rr=config["min_rr"],
            min_displacement_body_fraction=config["min_displacement_body_fraction"],
            min_break_extension_fraction=config["min_break_extension_fraction"],
            max_mss_delay=timedelta(hours=config["max_mss_delay_hours"]),
            max_entry_delay=timedelta(hours=config["max_entry_delay_hours"]),
            policy_version=config["policy_version"],
        )
        signals = engine.generate_signals(daily, four_hour, hourly)
        if len({trade_signal_id(signal) for signal in signals}) != len(signals):
            raise RuntimeError(f"duplicate signal identity in {symbol}")
        decisions = [economics.evaluate(signal) for signal in signals]
        costs = [float(item.estimated_stop_cost_r) for item in decisions]
        approved = sum(item.approved for item in decisions)
        sweeps = engine.last_funnel.get("four_hour_sweeps", 0)
        span_years = (hourly[-1].available_at - hourly[0].event_time).total_seconds() / (365.25 * 86400)
        if len(engine.last_rejections) + len(signals) != sweeps:
            raise RuntimeError(f"unattributed candidate in {symbol}")
        aggregate_rejections.update(item.reason_code.value for item in engine.last_rejections)
        total_sweeps += sweeps
        total_signals += len(signals)
        total_approved += approved
        all_costs.extend(costs)
        starts.append(hourly[0].event_time)
        ends.append(hourly[-1].available_at)
        symbol_rows.append({
            "symbol": symbol,
            "sweeps": sweeps,
            "signals": len(signals),
            "cost_approved": approved,
            "candidates_per_year": len(signals) / span_years,
            "mean_stop_cost_r": mean(costs) if costs else 0.0,
            "rejections": dict(sorted(Counter(
                item.reason_code.value for item in engine.last_rejections
            ).items())),
        })

    common_start = max(starts)
    common_end = min(ends)
    portfolio_years = (common_end - common_start).total_seconds() / (365.25 * 86400)
    density = total_signals / portfolio_years
    usable = total_signals >= 20 and density >= 10
    decision = (
        "Candidate density is sufficient to proceed to causal portfolio replay; "
        "the frozen identity rules remain unchanged."
        if usable else
        "Candidate density remains operationally insufficient. Do not promote or "
        "threshold-mine; run a registered one-factor identity ablation next."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "DENSITY_SUFFICIENT_FOR_REPLAY" if usable else "DENSITY_INSUFFICIENT",
        "generated_at": datetime.now().astimezone().isoformat(),
        "common_window": {"start": common_start.isoformat(), "end": common_end.isoformat()},
        "symbols": symbol_rows,
        "aggregate_rejections": dict(sorted(aggregate_rejections.items())),
        "summary": {
            "symbol_count": len(symbol_rows),
            "sweeps": total_sweeps,
            "signals": total_signals,
            "cost_approved": total_approved,
            "portfolio_candidates_per_year": density,
            "mean_stop_cost_r": mean(all_costs) if all_costs else 0.0,
            "median_stop_cost_r": median(all_costs) if all_costs else 0.0,
            "max_stop_cost_r": max(all_costs, default=0.0),
        },
        "decision": decision,
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "dataset_hashes": {
                symbol: manifest["datasets"][symbol]["sha256"]
                for symbol in manifest["universe_selection"]["symbols"]
            },
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0014-htf-multi-asset-density/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    report_json = manifest_path.parent / "report.json"
    report_md = manifest_path.parent / "report.md"
    report_json.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    report_md.write_text(markdown(payload), encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
