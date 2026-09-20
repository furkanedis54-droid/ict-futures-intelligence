"""Run EXP-0015 with one controlled change: the role of Daily context."""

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


def evaluate_variant(root: Path, data_manifest: dict, name: str, hard_gate: bool) -> dict:
    aggregator = TimeframeAggregator()
    economics = CostAwareEntryThresholdPolicy(
        commission_rate="0.0004",
        slippage_rate="0",
        max_stop_cost_r="0.50",
        min_net_reward_r="1.0",
        min_gross_reward_r="1.5",
        policy_version="htf-daily-role-economics-v1",
    )
    symbols = []
    costs = []
    total_signals = 0
    approved = 0
    trend_aligned = 0
    location_aligned = 0
    rejection_counts: Counter[str] = Counter()
    starts = []
    ends = []
    for symbol in data_manifest["universe_selection"]["symbols"]:
        dataset = data_manifest["datasets"][symbol]
        path = root / dataset["path"]
        if sha256(path) != dataset["sha256"]:
            raise ValueError(f"dataset hash differs from registration: {symbol}")
        hourly = load_candles(path, symbol=symbol, timeframe="1h")
        engine = HTFSwingStrategyEngine(
            min_rr=1.5,
            min_displacement_body_fraction=0.6,
            min_break_extension_fraction=0.1,
            max_mss_delay=timedelta(hours=24),
            max_entry_delay=timedelta(hours=48),
            daily_context_is_hard_gate=hard_gate,
            policy_version=f"htf-daily-role-{name.lower()}-v1",
        )
        signals = engine.generate_signals(
            aggregator.aggregate_candles(hourly, "1d"),
            aggregator.aggregate_candles(hourly, "4h"),
            hourly,
        )
        if len({trade_signal_id(signal) for signal in signals}) != len(signals):
            raise RuntimeError(f"duplicate signal identity for {name}/{symbol}")
        decisions = [economics.evaluate(signal) for signal in signals]
        symbol_costs = [float(item.estimated_stop_cost_r) for item in decisions]
        symbol_approved = sum(item.approved for item in decisions)
        sweeps = engine.last_funnel.get("four_hour_sweeps", 0)
        if len(signals) + len(engine.last_rejections) != sweeps:
            raise RuntimeError(f"unattributed sweep for {name}/{symbol}")
        span_years = (hourly[-1].available_at - hourly[0].event_time).total_seconds() / (365.25 * 86400)
        trend_count = sum(item.htf_trend_aligned for item in signals)
        location_count = sum(item.htf_key_zone_aligned for item in signals)
        symbols.append({
            "symbol": symbol,
            "signals": len(signals),
            "signals_per_year": len(signals) / span_years,
            "cost_approved": symbol_approved,
            "daily_trend_aligned_signals": trend_count,
            "daily_location_aligned_signals": location_count,
        })
        total_signals += len(signals)
        approved += symbol_approved
        trend_aligned += trend_count
        location_aligned += location_count
        costs.extend(symbol_costs)
        rejection_counts.update(item.reason_code.value for item in engine.last_rejections)
        starts.append(hourly[0].event_time)
        ends.append(hourly[-1].available_at)
    span_years = (min(ends) - max(starts)).total_seconds() / (365.25 * 86400)
    return {
        "variant": name,
        "daily_context_is_hard_gate": hard_gate,
        "signals": total_signals,
        "portfolio_signals_per_year": total_signals / span_years,
        "cost_approved": approved,
        "daily_trend_aligned_signals": trend_aligned,
        "daily_location_aligned_signals": location_aligned,
        "mean_stop_cost_r": mean(costs) if costs else 0.0,
        "median_stop_cost_r": median(costs) if costs else 0.0,
        "max_stop_cost_r": max(costs, default=0.0),
        "symbols": symbols,
        "rejections": dict(sorted(rejection_counts.items())),
    }


def markdown(payload: dict) -> str:
    rows = "\n".join(
        f"| {item['variant']} | {item['signals']} | "
        f"{item['portfolio_signals_per_year']:.2f} | {item['cost_approved']} | "
        f"{item['median_stop_cost_r']:.4f}R | {item['daily_trend_aligned_signals']} | "
        f"{item['daily_location_aligned_signals']} |"
        for item in payload["variants"]
    )
    return f"""# EXP-0015 - Daily Context Role Ablation

Status: **{payload['status']}**

| Variant | Candidates | Candidates/year | Cost approved | Median cost | Daily trend aligned | Daily location aligned |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
{rows}

## Decision

{payload['decision']}

Only the role of Daily alignment changed. The 4H setup identity, 1H entry,
structural stop, Daily target, minimum RR, fees and dataset are identical.
This experiment measures density and cost feasibility only; it makes no PnL or
edge claim. Outcome replay is required before any production decision.
"""


def run(root: Path, manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data_manifest_path = root / manifest["datasets_manifest"]
    data_manifest = json.loads(data_manifest_path.read_text(encoding="utf-8"))
    results = [
        evaluate_variant(root, data_manifest, name, config["daily_context_is_hard_gate"])
        for name, config in manifest["variants"].items()
    ]
    quality = next(item for item in results if item["variant"] == "DAILY_CONTEXT_QUALITY_ONLY")
    nominated = (
        quality["signals"] >= 20
        and quality["portfolio_signals_per_year"] >= 10
        and quality["cost_approved"] / quality["signals"] >= 0.90
    )
    decision = (
        "DAILY_CONTEXT_QUALITY_ONLY is nominated for causal outcome replay, not production. "
        "Daily alignment remains visible as quality metadata and cannot add confidence twice."
        if nominated else
        "Neither role provides usable density. Keep production unchanged and redesign the 4H identity before outcome testing."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "NOMINATED_FOR_OUTCOME_REPLAY" if nominated else "REJECTED_FOR_DENSITY",
        "generated_at": datetime.now().astimezone().isoformat(),
        "variants": results,
        "decision": decision,
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "data_manifest_sha256": sha256(data_manifest_path),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0015-daily-context-role-ablation/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    (manifest_path.parent / "report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (manifest_path.parent / "report.md").write_text(markdown(payload), encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
