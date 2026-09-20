"""Run EXP-0019 baseline versus causally activated 1R breakeven."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from cli.main import load_candles
from core.domain import HTFReplayOutcome, trade_signal_id
from data.aggregation import TimeframeAggregator
from engine.backtest import HTFOutcomeReplayer
from engine.strategy import HTFSwingStrategyEngine
from risk import CostAwareEntryThresholdPolicy
from scripts.run_htf_causal_outcome_replay import metrics
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


def markdown(payload):
    rows = "\n".join(
        f"| {name} | {item['metrics']['closed_trades']} | "
        f"{item['metrics']['net_expectancy_r']:.4f}R | {item['metrics']['profit_factor']:.3f} | "
        f"{item['metrics']['max_drawdown_r']:.2f}R | {item['second_half']['net_expectancy_r']:.4f}R |"
        for name, item in payload["variants"].items()
    )
    return f"""# EXP-0019 - HTF Breakeven After 1R Ablation

Status: **{payload['status']}**

| Variant | Closed | Net expectancy | Profit factor | Max DD | Second-half expectancy |
| --- | ---: | ---: | ---: | ---: | ---: |
{rows}

## Transition diagnostics

- Baseline losses converted to breakeven: {payload['transitions']['loss_to_breakeven']}
- Baseline target wins converted to breakeven: {payload['transitions']['target_to_breakeven']}
- Baseline target wins converted to loss: {payload['transitions']['target_to_loss']}

## Decision

{payload['decision']}

The management stop activates only after a closed 1H threshold candle and is
effective from the next candle. This is development evidence, not production
or pristine OOS approval.
"""


def run(root: Path, manifest_path: Path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data_manifest_path = root / manifest["datasets_manifest"]
    data_manifest = json.loads(data_manifest_path.read_text(encoding="utf-8"))
    economics = CostAwareEntryThresholdPolicy(
        commission_rate="0.0004",
        slippage_rate="0",
        max_stop_cost_r="0.50",
        min_net_reward_r="1.0",
        min_gross_reward_r="1.5",
        policy_version="htf-exp0019-cost-v1",
    )
    replayers = {
        name: HTFOutcomeReplayer(
            validity_window=timedelta(hours=24),
            commission_rate=0.0004,
            breakeven_activation_r=config["breakeven_activation_r"],
        )
        for name, config in manifest["variants"].items()
    }
    aggregator = TimeframeAggregator()
    results = {name: {} for name in replayers}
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
            daily_context_is_hard_gate=False,
            policy_version="htf-exp0019-quality-context-v1",
        )
        signals = engine.generate_signals(
            aggregator.aggregate_candles(hourly, "1d"),
            aggregator.aggregate_candles(hourly, "4h"),
            hourly,
        )
        approved = [signal for signal in signals if economics.evaluate(signal).approved]
        for signal in approved:
            signal_id = trade_signal_id(signal)
            for name, replayer in replayers.items():
                results[name][signal_id] = replayer.replay(signal, hourly)
        starts.append(hourly[0].event_time)
        ends.append(hourly[-1].available_at)

    boundary = max(starts) + (min(ends) - max(starts)) / 2
    variant_reports = {}
    for name, by_id in results.items():
        values = list(by_id.values())
        variant_reports[name] = {
            "metrics": metrics(values),
            "second_half": metrics([item for item in values if item.created_at >= boundary]),
            "outcomes": dict(sorted(Counter(item.outcome.value for item in values).items())),
        }
    baseline = results["BASELINE"]
    managed = results["BREAKEVEN_AFTER_1R"]
    if set(baseline) != set(managed):
        raise RuntimeError("variant candidate populations differ")
    loss_outcomes = {HTFReplayOutcome.STOP_LOSS, HTFReplayOutcome.ENTRY_BAR_STOP_AMBIGUITY}
    transitions = {
        "loss_to_breakeven": sum(
            baseline[key].outcome in loss_outcomes
            and managed[key].outcome is HTFReplayOutcome.BREAKEVEN_STOP
            for key in baseline
        ),
        "target_to_breakeven": sum(
            baseline[key].outcome is HTFReplayOutcome.TAKE_PROFIT
            and managed[key].outcome is HTFReplayOutcome.BREAKEVEN_STOP
            for key in baseline
        ),
        "target_to_loss": sum(
            baseline[key].outcome is HTFReplayOutcome.TAKE_PROFIT
            and managed[key].outcome in loss_outcomes
            for key in baseline
        ),
    }
    base = variant_reports["BASELINE"]
    be = variant_reports["BREAKEVEN_AFTER_1R"]
    checks = {
        "same_closed_population": be["metrics"]["closed_trades"] == base["metrics"]["closed_trades"],
        "expectancy_improved": be["metrics"]["net_expectancy_r"] > base["metrics"]["net_expectancy_r"],
        "profit_factor_improved": be["metrics"]["profit_factor"] > base["metrics"]["profit_factor"],
        "drawdown_improved": be["metrics"]["max_drawdown_r"] < base["metrics"]["max_drawdown_r"],
        "second_half_not_worse": be["second_half"]["net_expectancy_r"] >= base["second_half"]["net_expectancy_r"],
    }
    passed = all(checks.values())
    decision = (
        "BREAKEVEN_AFTER_1R is nominated for prospective portfolio replay only. It is not approved for production."
        if passed else
        "Reject BREAKEVEN_AFTER_1R. Keep baseline management and return to 4H reclaim/1H entry-quality research."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "NOMINATED_FOR_PROSPECTIVE_REPLAY" if passed else "REJECTED",
        "generated_at": datetime.now().astimezone().isoformat(),
        "half_boundary": boundary.isoformat(),
        "variants": variant_reports,
        "transitions": transitions,
        "acceptance_checks": checks,
        "decision": decision,
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "manifest_sha256": sha256(manifest_path),
            "data_manifest_sha256": sha256(data_manifest_path),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="experiments/EXP-0019-htf-breakeven-ablation/manifest.json")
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
