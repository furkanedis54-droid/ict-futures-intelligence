"""Run EXP-0018 conservative post-fill MFE/MAE diagnostics."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean, median

from cli.main import load_candles
from core.domain import HTFReplayOutcome, trade_signal_id
from data.aggregation import TimeframeAggregator
from engine.backtest import HTFEntryPathAuditor, HTFOutcomeReplayer
from engine.strategy import HTFSwingStrategyEngine
from risk import CostAwareEntryThresholdPolicy
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


STOP_OUTCOMES = {
    HTFReplayOutcome.STOP_LOSS,
    HTFReplayOutcome.ENTRY_BAR_STOP_AMBIGUITY,
}


def summarize(items):
    if not items:
        return {
            "count": 0,
            "median_mfe_r": 0.0,
            "mean_mfe_r": 0.0,
            "median_mae_r": 0.0,
            "mean_mae_r": 0.0,
            "median_fill_hours": 0.0,
            "median_holding_hours": 0.0,
            "reached_0_5r": 0,
            "reached_1r": 0,
            "reached_1_5r": 0,
        }
    return {
        "count": len(items),
        "median_mfe_r": median(item.pre_exit_mfe_r for item in items),
        "mean_mfe_r": mean(item.pre_exit_mfe_r for item in items),
        "median_mae_r": median(item.pre_exit_mae_r for item in items),
        "mean_mae_r": mean(item.pre_exit_mae_r for item in items),
        "median_fill_hours": median(item.time_to_fill_hours for item in items),
        "median_holding_hours": median(item.holding_hours for item in items),
        "reached_0_5r": sum(item.reached_0_5r_before_exit for item in items),
        "reached_1r": sum(item.reached_1r_before_exit for item in items),
        "reached_1_5r": sum(item.reached_1_5r_before_exit for item in items),
    }


def loss_class(item, rapid_hours):
    if item.outcome is HTFReplayOutcome.ENTRY_BAR_STOP_AMBIGUITY:
        return "ENTRY_BAR_AMBIGUITY"
    if item.pre_exit_mfe_r >= 1.5:
        return "DEEP_PROFIT_GIVEBACK_GE_1_5R"
    if item.pre_exit_mfe_r >= 1.0:
        return "PROFIT_GIVEBACK_1_TO_1_5R"
    if item.pre_exit_mfe_r >= 0.5:
        return "PARTIAL_PROGRESS_0_5_TO_1R"
    if item.holding_hours <= rapid_hours:
        return "RAPID_FAILURE_LT_0_5R"
    return "DELAYED_FAILURE_LT_0_5R"


def markdown(payload):
    losses = payload["stopped_trades"]
    classes = "\n".join(
        f"- `{name}`: {count}" for name, count in payload["loss_classes"].items()
    )
    return f"""# EXP-0018 - HTF Entry Path MFE/MAE Audit

Status: **{payload['status']}**

## Filled path population

- Audited filled trades: {payload['filled_trades']['count']}
- Stopped trades: {losses['count']}
- Target trades: {payload['target_trades']['count']}
- Median stopped-trade MFE: {losses['median_mfe_r']:.3f}R
- Median stopped-trade pre-exit MAE: {losses['median_mae_r']:.3f}R
- Stopped trades reaching +0.5R: {losses['reached_0_5r']}
- Stopped trades reaching +1R: {losses['reached_1r']}
- Stopped trades reaching +1.5R: {losses['reached_1_5r']}

## Exclusive stopped-trade classes

{classes}

## Decision

{payload['decision']}

MFE/MAE excludes entry and exit bars, so ambiguous favorable movement is never
used to justify a management rule. This remains a diagnostic experiment.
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
        policy_version="htf-exp0018-cost-v1",
    )
    replayer = HTFOutcomeReplayer(validity_window=timedelta(hours=24), commission_rate=0.0004)
    auditor = HTFEntryPathAuditor()
    aggregator = TimeframeAggregator()
    audits = []
    metadata = {}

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
            policy_version="htf-exp0018-quality-context-v1",
        )
        signals = engine.generate_signals(
            aggregator.aggregate_candles(hourly, "1d"),
            aggregator.aggregate_candles(hourly, "4h"),
            hourly,
        )
        for signal in signals:
            if not economics.evaluate(signal).approved:
                continue
            result = replayer.replay(signal, hourly)
            if result.opened_at is None:
                continue
            audit = auditor.audit(signal, result, hourly)
            audits.append(audit)
            metadata[audit.signal_id] = {
                "side": signal.side.value,
                "daily_trend_aligned": signal.htf_trend_aligned,
                "daily_location_aligned": signal.htf_key_zone_aligned,
            }

    stopped = [item for item in audits if item.outcome in STOP_OUTCOMES]
    targets = [item for item in audits if item.outcome is HTFReplayOutcome.TAKE_PROFIT]
    rapid_hours = manifest["classification"]["rapid_failure_hours"]
    classes = Counter(loss_class(item, rapid_hours) for item in stopped)
    management_fraction = sum(item.reached_1r_before_exit for item in stopped) / len(stopped)
    entry_failure_fraction = sum(not item.reached_0_5r_before_exit for item in stopped) / len(stopped)
    nominate_management = management_fraction >= 0.25
    nominate_entry = entry_failure_fraction >= 0.50
    nominations = []
    if nominate_entry:
        nominations.append("4H_RECLAIM_AND_1H_ENTRY_QUALITY")
    if nominate_management:
        nominations.append("ACTIVE_MANAGEMENT_AFTER_1R")
    if nominations:
        decision = (
            "Nominate " + " and ".join(nominations) +
            " as separate one-factor experiments. Entry-quality work precedes management when both qualify."
        )
    else:
        decision = "No dominant path class was found; expand the sample before changing entry or management."

    def group_summary(key):
        groups = {}
        for item in audits:
            groups.setdefault(key(item), []).append(item)
        return {name: summarize(values) for name, values in sorted(groups.items())}

    return {
        "experiment_id": manifest["experiment_id"],
        "status": "DIAGNOSTIC_COMPLETE",
        "generated_at": datetime.now().astimezone().isoformat(),
        "filled_trades": summarize(audits),
        "stopped_trades": summarize(stopped),
        "target_trades": summarize(targets),
        "loss_classes": dict(sorted(classes.items())),
        "fractions": {
            "stopped_reaching_1r": management_fraction,
            "stopped_below_0_5r": entry_failure_fraction,
        },
        "segments": {
            "side": group_summary(lambda item: metadata[item.signal_id]["side"]),
            "daily_trend_aligned": group_summary(lambda item: str(metadata[item.signal_id]["daily_trend_aligned"])),
            "daily_location_aligned": group_summary(lambda item: str(metadata[item.signal_id]["daily_location_aligned"])),
        },
        "nominations": nominations,
        "decision": decision,
        "audit_rows": [
            {
                "signal_id": item.signal_id,
                "symbol": item.symbol,
                "outcome": item.outcome.value,
                "opened_at": item.opened_at.isoformat(),
                "closed_at": item.closed_at.isoformat(),
                "time_to_fill_hours": item.time_to_fill_hours,
                "holding_hours": item.holding_hours,
                "pre_exit_mfe_r": item.pre_exit_mfe_r,
                "pre_exit_mae_r": item.pre_exit_mae_r,
                "reached_0_5r_before_exit": item.reached_0_5r_before_exit,
                "reached_1r_before_exit": item.reached_1r_before_exit,
                "reached_1_5r_before_exit": item.reached_1_5r_before_exit,
                "loss_class": loss_class(item, rapid_hours) if item in stopped else None,
                **metadata[item.signal_id],
            }
            for item in sorted(audits, key=lambda value: (value.opened_at, value.signal_id))
        ],
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "manifest_sha256": sha256(manifest_path),
            "data_manifest_sha256": sha256(data_manifest_path),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="experiments/EXP-0018-htf-entry-path-audit/manifest.json")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    (manifest_path.parent / "report.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (manifest_path.parent / "report.md").write_text(markdown(payload), encoding="utf-8")
    print(json.dumps({key: value for key, value in payload.items() if key != "audit_rows"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
