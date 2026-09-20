"""Run EXP-0016 causal fills and realized outcomes for the nominated HTF model."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean

from cli.main import load_candles
from core.domain import HTFReplayOutcome, trade_signal_id
from data.aggregation import TimeframeAggregator
from engine.backtest import HTFOutcomeReplayer
from engine.strategy import HTFSwingStrategyEngine
from risk import CostAwareEntryThresholdPolicy
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


def metrics(results) -> dict:
    closed = [item for item in results if item.net_r is not None]
    ordered = sorted(closed, key=lambda item: (item.closed_at, item.signal_id))
    values = [item.net_r for item in ordered]
    gross = [item.gross_r for item in ordered]
    gains = sum(value for value in values if value > 0)
    losses = -sum(value for value in values if value < 0)
    equity = peak = max_drawdown = 0.0
    for value in values:
        equity += value
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, peak - equity)
    return {
        "closed_trades": len(closed),
        "wins": sum(value > 0 for value in values),
        "losses": sum(value < 0 for value in values),
        "win_rate": sum(value > 0 for value in values) / len(values) if values else 0.0,
        "gross_expectancy_r": mean(gross) if gross else 0.0,
        "net_expectancy_r": mean(values) if values else 0.0,
        "net_r": sum(values),
        "fee_drag_r": sum(item.fees_r for item in closed),
        "profit_factor": gains / losses if losses else (1_000_000_000.0 if gains else 0.0),
        "max_drawdown_r": max_drawdown,
    }


def max_concurrency(results) -> int:
    events = []
    for item in results:
        if item.opened_at is None:
            continue
        events.append((item.opened_at, 1))
        events.append((item.closed_at, -1))
    active = maximum = 0
    for _, delta in sorted(events, key=lambda item: (item[0], item[1])):
        active += delta
        maximum = max(maximum, active)
    return maximum


def grouped(results, key):
    groups = {}
    for item in results:
        groups.setdefault(key(item), []).append(item)
    return {name: metrics(items) for name, items in sorted(groups.items())}


def markdown(payload: dict) -> str:
    overall = payload["overall"]
    outcomes = "\n".join(
        f"- `{name}`: {count}" for name, count in payload["outcomes"].items()
    )
    symbols = "\n".join(
        f"| {name} | {item['closed_trades']} | {item['net_expectancy_r']:.4f}R | "
        f"{item['profit_factor']:.3f} | {item['max_drawdown_r']:.2f}R |"
        for name, item in payload["segments"]["symbol"].items()
    )
    return f"""# EXP-0016 - HTF Causal Outcome Replay

Status: **{payload['status']}**

## Overall realized outcomes

- Cost-approved candidates: {payload['candidate_counts']['cost_approved']}
- Filled orders: {payload['candidate_counts']['filled']}
- Closed trades: {overall['closed_trades']}
- Net expectancy: {overall['net_expectancy_r']:.4f}R
- Profit factor: {overall['profit_factor']:.3f}
- Net R: {overall['net_r']:.2f}R
- Fee drag: {overall['fee_drag_r']:.2f}R
- Max signal-level drawdown: {overall['max_drawdown_r']:.2f}R
- Maximum concurrent filled trades: {payload['max_concurrent_filled_trades']}

## Outcome attribution

{outcomes}

## Per symbol

| Symbol | Closed | Expectancy | Profit factor | Max DD |
| --- | ---: | ---: | ---: | ---: |
{symbols}

## Decision

{payload['decision']}

This is development evidence, not pristine OOS or production approval. See the
manifest for intrabar, portfolio, universe, and selection-bias limitations.
"""


def run(root: Path, manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data_manifest_path = root / manifest["datasets_manifest"]
    data_manifest = json.loads(data_manifest_path.read_text(encoding="utf-8"))
    strategy_cfg = manifest["strategy"]
    execution_cfg = manifest["execution"]
    veto_cfg = execution_cfg["cost_veto"]
    economics = CostAwareEntryThresholdPolicy(
        commission_rate=execution_cfg["commission_rate"],
        slippage_rate=execution_cfg["slippage_rate"],
        max_stop_cost_r=veto_cfg["max_stop_cost_r"],
        min_net_reward_r=veto_cfg["min_net_reward_r"],
        min_gross_reward_r=veto_cfg["min_gross_reward_r"],
        policy_version="htf-exp0016-cost-v1",
    )
    replayer = HTFOutcomeReplayer(
        validity_window=timedelta(hours=execution_cfg["validity_hours"]),
        commission_rate=execution_cfg["commission_rate"],
    )
    aggregator = TimeframeAggregator()
    all_results = []
    raw_count = approved_count = 0
    starts = []
    ends = []
    for symbol in data_manifest["universe_selection"]["symbols"]:
        dataset = data_manifest["datasets"][symbol]
        path = root / dataset["path"]
        if sha256(path) != dataset["sha256"]:
            raise ValueError(f"dataset hash differs from registration: {symbol}")
        hourly = load_candles(path, symbol=symbol, timeframe="1h")
        engine = HTFSwingStrategyEngine(
            min_rr=strategy_cfg["min_rr"],
            min_displacement_body_fraction=strategy_cfg["min_displacement_body_fraction"],
            min_break_extension_fraction=strategy_cfg["min_break_extension_fraction"],
            max_mss_delay=timedelta(hours=strategy_cfg["max_mss_delay_hours"]),
            max_entry_delay=timedelta(hours=strategy_cfg["max_entry_delay_hours"]),
            daily_context_is_hard_gate=strategy_cfg["daily_context_is_hard_gate"],
            policy_version="htf-exp0016-quality-context-v1",
        )
        signals = engine.generate_signals(
            aggregator.aggregate_candles(hourly, "1d"),
            aggregator.aggregate_candles(hourly, "4h"),
            hourly,
        )
        if len({trade_signal_id(signal) for signal in signals}) != len(signals):
            raise RuntimeError(f"duplicate signal identity for {symbol}")
        approved = [signal for signal in signals if economics.evaluate(signal).approved]
        raw_count += len(signals)
        approved_count += len(approved)
        for signal in approved:
            all_results.append(replayer.replay(signal, hourly))
        starts.append(hourly[0].event_time)
        ends.append(hourly[-1].available_at)

    overall = metrics(all_results)
    boundary = max(starts) + (min(ends) - max(starts)) / 2
    first_half = [item for item in all_results if item.created_at < boundary]
    second_half = [item for item in all_results if item.created_at >= boundary]
    acceptance = manifest["acceptance"]
    checks = {
        "minimum_closed_trades": overall["closed_trades"] >= acceptance["minimum_closed_trades"],
        "positive_net_expectancy": overall["net_expectancy_r"] > acceptance["minimum_net_expectancy_r"],
        "minimum_profit_factor": overall["profit_factor"] >= acceptance["minimum_profit_factor"],
        "maximum_drawdown": overall["max_drawdown_r"] <= acceptance["maximum_signal_level_drawdown_r"],
        "positive_second_half": metrics(second_half)["net_expectancy_r"] > 0,
    }
    passed = all(checks.values())
    decision = (
        "Research acceptance gate passed, but the model remains non-production: portfolio-aware replay and pristine prospective evidence are still required."
        if passed else
        "Research acceptance gate failed. Keep production unchanged and use the attributed segments to register one-factor improvements; do not tune multiple thresholds on this history."
    )
    outcomes = Counter(item.outcome.value for item in all_results)
    filled = sum(item.opened_at is not None for item in all_results)
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "RESEARCH_GATE_PASSED" if passed else "RESEARCH_GATE_FAILED",
        "generated_at": datetime.now().astimezone().isoformat(),
        "window": {"start": max(starts).isoformat(), "end": min(ends).isoformat(), "half_boundary": boundary.isoformat()},
        "candidate_counts": {
            "raw": raw_count,
            "cost_approved": approved_count,
            "filled": filled,
            "unfilled": approved_count - filled,
        },
        "outcomes": dict(sorted(outcomes.items())),
        "overall": overall,
        "max_concurrent_filled_trades": max_concurrency(all_results),
        "segments": {
            "chronology": {"first_half": metrics(first_half), "second_half": metrics(second_half)},
            "symbol": grouped(all_results, lambda item: item.symbol),
            "side": grouped(all_results, lambda item: item.side.value),
            "daily_trend_aligned": grouped(all_results, lambda item: str(item.htf_trend_aligned)),
            "daily_location_aligned": grouped(all_results, lambda item: str(item.htf_key_zone_aligned)),
            "daily_context_combination": grouped(
                all_results,
                lambda item: (
                    f"trend={item.htf_trend_aligned},location={item.htf_key_zone_aligned}"
                ),
            ),
        },
        "trade_ledger": [
            {
                "signal_id": item.signal_id,
                "symbol": item.symbol,
                "side": item.side.value,
                "created_at": item.created_at.isoformat(),
                "opened_at": item.opened_at.isoformat() if item.opened_at else None,
                "closed_at": item.closed_at.isoformat(),
                "outcome": item.outcome.value,
                "structural_rr": item.structural_rr,
                "gross_r": item.gross_r,
                "fees_r": item.fees_r,
                "net_r": item.net_r,
                "daily_trend_aligned": item.htf_trend_aligned,
                "daily_location_aligned": item.htf_key_zone_aligned,
            }
            for item in sorted(all_results, key=lambda result: (result.created_at, result.signal_id))
        ],
        "acceptance_checks": checks,
        "decision": decision,
        "limitations": manifest["limitations"],
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "manifest_sha256": sha256(manifest_path),
            "data_manifest_sha256": sha256(data_manifest_path),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0016-htf-causal-outcome-replay/manifest.json",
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
