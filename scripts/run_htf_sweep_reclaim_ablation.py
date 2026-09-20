"""Run EXP-0020 with only 4H sweep reclaim strength changed."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from cli.main import load_candles
from core.domain import HTFSwingRejectReason
from data.aggregation import TimeframeAggregator
from engine.backtest import HTFOutcomeReplayer
from engine.strategy import HTFSwingStrategyEngine
from risk import CostAwareEntryThresholdPolicy
from scripts.run_htf_causal_outcome_replay import metrics
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


def markdown(payload):
    rows = "\n".join(
        f"| {name} | {item['generated']} | {item['cost_approved']} | "
        f"{item['metrics']['closed_trades']} | {item['metrics']['net_expectancy_r']:.4f}R | "
        f"{item['metrics']['profit_factor']:.3f} | {item['metrics']['max_drawdown_r']:.2f}R | "
        f"{item['second_half']['net_expectancy_r']:.4f}R |"
        for name, item in payload["variants"].items()
    )
    return f"""# EXP-0020 - HTF Sweep Reclaim Quality Ablation

Status: **{payload['status']}**

| Variant | Generated | Cost approved | Closed | Expectancy | Profit factor | Max DD | Second-half expectancy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{rows}

- Strong-reclaim sweep rejections: {payload['strong_reclaim_rejections']}
- Closed-trade retention: {payload['closed_trade_retention']:.1%}

## Decision

{payload['decision']}

The 0.50 threshold was inherited from the registered EXP-0007 hypothesis; no
HTF threshold search was performed. This remains development evidence.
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
        policy_version="htf-exp0020-cost-v1",
    )
    replayer = HTFOutcomeReplayer(validity_window=timedelta(hours=24), commission_rate=0.0004)
    aggregator = TimeframeAggregator()
    results = {name: [] for name in manifest["variants"]}
    generated = Counter()
    approved = Counter()
    reclaim_rejections = Counter()
    all_attributed = True
    starts = []
    ends = []

    for symbol in data_manifest["universe_selection"]["symbols"]:
        dataset = data_manifest["datasets"][symbol]
        path = root / dataset["path"]
        if sha256(path) != dataset["sha256"]:
            raise ValueError(f"dataset hash differs from registration: {symbol}")
        hourly = load_candles(path, symbol=symbol, timeframe="1h")
        daily = aggregator.aggregate_candles(hourly, "1d")
        four_hour = aggregator.aggregate_candles(hourly, "4h")
        for name, config in manifest["variants"].items():
            engine = HTFSwingStrategyEngine(
                min_rr=1.5,
                min_displacement_body_fraction=0.6,
                min_break_extension_fraction=0.1,
                max_mss_delay=timedelta(hours=24),
                max_entry_delay=timedelta(hours=48),
                daily_context_is_hard_gate=False,
                min_sweep_reclaim_ratio=config["min_sweep_reclaim_ratio"],
                policy_version=f"htf-exp0020-{name.lower()}-v1",
            )
            signals = engine.generate_signals(daily, four_hour, hourly)
            sweeps = engine.last_funnel.get("four_hour_sweeps", 0)
            all_attributed = all_attributed and len(signals) + len(engine.last_rejections) == sweeps
            generated[name] += len(signals)
            selected = [signal for signal in signals if economics.evaluate(signal).approved]
            approved[name] += len(selected)
            results[name].extend(replayer.replay(signal, hourly) for signal in selected)
            reclaim_rejections[name] += sum(
                item.reason_code is HTFSwingRejectReason.SWEEP_RECLAIM_BELOW_MINIMUM
                for item in engine.last_rejections
            )
        starts.append(hourly[0].event_time)
        ends.append(hourly[-1].available_at)

    boundary = max(starts) + (min(ends) - max(starts)) / 2
    variants = {}
    for name, values in results.items():
        variants[name] = {
            "generated": generated[name],
            "cost_approved": approved[name],
            "metrics": metrics(values),
            "second_half": metrics([item for item in values if item.created_at >= boundary]),
            "outcomes": dict(sorted(Counter(item.outcome.value for item in values).items())),
        }
    baseline = variants["BASELINE_ANY_RECLAIM"]
    strong = variants["STRONG_RECLAIM_0_50"]
    retention = strong["metrics"]["closed_trades"] / baseline["metrics"]["closed_trades"]
    checks = {
        "expectancy_improved": strong["metrics"]["net_expectancy_r"] > baseline["metrics"]["net_expectancy_r"],
        "profit_factor_improved": strong["metrics"]["profit_factor"] > baseline["metrics"]["profit_factor"],
        "drawdown_improved": strong["metrics"]["max_drawdown_r"] < baseline["metrics"]["max_drawdown_r"],
        "second_half_not_worse": strong["second_half"]["net_expectancy_r"] >= baseline["second_half"]["net_expectancy_r"],
        "minimum_trade_retention": retention >= 0.5,
        "all_sweeps_attributed": all_attributed,
    }
    passed = all(checks.values())
    decision = (
        "STRONG_RECLAIM_0_50 is nominated for prospective portfolio replay only; it is not approved for production."
        if passed else
        "Reject STRONG_RECLAIM_0_50. Preserve the baseline and move to causal 1H retrace-confirmation research."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "NOMINATED_FOR_PROSPECTIVE_REPLAY" if passed else "REJECTED",
        "generated_at": datetime.now().astimezone().isoformat(),
        "half_boundary": boundary.isoformat(),
        "variants": variants,
        "strong_reclaim_rejections": reclaim_rejections["STRONG_RECLAIM_0_50"],
        "closed_trade_retention": retention,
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
    parser.add_argument("--manifest", default="experiments/EXP-0020-htf-sweep-reclaim-ablation/manifest.json")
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
