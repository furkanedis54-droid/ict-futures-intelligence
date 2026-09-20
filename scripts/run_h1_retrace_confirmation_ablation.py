"""Run EXP-0021 passive-limit versus causal market-confirmation ablation."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean

from cli.main import load_candles
from core.domain import EntryConfirmationStatus
from data.aggregation import TimeframeAggregator
from engine.backtest import HTFOutcomeReplayer
from engine.strategy import HTFSwingStrategyEngine, RetraceRejectionConfirmer
from risk import CostAwareEntryThresholdPolicy
from scripts.run_htf_causal_outcome_replay import metrics
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


def markdown(payload: dict) -> str:
    rows = "\n".join(
        f"| {name} | {item['cost_approved']} | {item['metrics']['closed_trades']} | "
        f"{item['metrics']['net_expectancy_r']:.4f}R | {item['metrics']['profit_factor']:.3f} | "
        f"{item['metrics']['max_drawdown_r']:.2f}R | {item['second_half']['net_expectancy_r']:.4f}R |"
        for name, item in payload["variants"].items()
    )
    statuses = "\n".join(
        f"- `{name}`: {count}"
        for name, count in payload["confirmation_statuses"].items()
    )
    return f"""# EXP-0021 - Causal 1H Retrace-Rejection Confirmation

Status: **{payload['status']}**

| Variant | Cost approved | Closed | Expectancy | Profit factor | Max DD | Second-half expectancy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
{rows}

- Closed-trade retention: {payload['closed_trade_retention']:.1%}
- Confirmation cost vetoes: {payload['confirmation_cost_vetoes']}
- Median confirmation latency: {payload['confirmation_path']['median_latency_hours']:.1f} hours
- Mean entry degradation: {payload['confirmation_path']['mean_entry_degradation_r']:.3f}R

## Confirmation attribution

{statuses}

## Decision

{payload['decision']}

The market variant is not a chase order. It may enter only at the close of a
later, causal 1H retrace-and-rejection candle and must pass RR and cost checks
again. This remains development evidence and does not alter live Telegram
behavior.
"""


def run(root: Path, manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data_manifest_path = root / manifest["datasets_manifest"]
    data_manifest = json.loads(data_manifest_path.read_text(encoding="utf-8"))
    execution = manifest["execution"]
    veto = execution["cost_veto"]
    economics = CostAwareEntryThresholdPolicy(
        commission_rate=execution["commission_rate"],
        slippage_rate=execution["slippage_rate"],
        max_stop_cost_r=veto["max_stop_cost_r"],
        min_net_reward_r=veto["min_net_reward_r"],
        min_gross_reward_r=veto["min_gross_reward_r"],
        policy_version="htf-exp0021-cost-v1",
    )
    validity = timedelta(hours=manifest["confirmation"]["validity_hours"])
    limit_replayer = HTFOutcomeReplayer(
        validity_window=validity,
        commission_rate=float(execution["commission_rate"]),
        entry_mode="LIMIT",
    )
    market_replayer = HTFOutcomeReplayer(
        validity_window=validity,
        commission_rate=float(execution["commission_rate"]),
        entry_mode="MARKET_AT_SIGNAL",
    )
    confirmer = RetraceRejectionConfirmer(
        validity_window=validity,
        min_rr=manifest["confirmation"]["minimum_rr_after_confirmation"],
        policy_version="htf-exp0021-retrace-rejection-v1",
    )
    aggregator = TimeframeAggregator()
    baseline_results = []
    confirmation_results = []
    statuses = Counter()
    base_generated = base_approved = confirmation_cost_vetoes = 0
    latency_hours = []
    entry_degradation_r = []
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
            min_sweep_reclaim_ratio=0.5,
            policy_version="htf-exp0021-strong-reclaim-v1",
        )
        signals = engine.generate_signals(
            aggregator.aggregate_candles(hourly, "1d"),
            aggregator.aggregate_candles(hourly, "4h"),
            hourly,
        )
        base_generated += len(signals)
        approved = [signal for signal in signals if economics.evaluate(signal).approved]
        base_approved += len(approved)
        for signal in approved:
            baseline_results.append(limit_replayer.replay(signal, hourly))
            result = confirmer.confirm(signal, hourly)
            statuses[result.status.value] += 1
            if result.status is not EntryConfirmationStatus.CONFIRMED:
                continue
            confirmed = result.confirmed_signal
            if confirmed is None:
                raise RuntimeError("CONFIRMED result is missing its signal")
            if not economics.evaluate(confirmed).approved:
                confirmation_cost_vetoes += 1
                continue
            confirmation_results.append(market_replayer.replay(confirmed, hourly))
            latency_hours.append(
                (confirmed.created_at - signal.created_at).total_seconds() / 3600
            )
            risk = abs(signal.entry_price - signal.stop_loss)
            degradation = (
                confirmed.entry_price - signal.entry_price
                if signal.side.value == "BUY"
                else signal.entry_price - confirmed.entry_price
            ) / risk
            entry_degradation_r.append(degradation)
        starts.append(hourly[0].event_time)
        ends.append(hourly[-1].available_at)

    boundary = max(starts) + (min(ends) - max(starts)) / 2
    variants = {
        "PASSIVE_LIMIT_BASELINE": {
            "generated": base_generated,
            "cost_approved": base_approved,
            "metrics": metrics(baseline_results),
            "second_half": metrics(
                [item for item in baseline_results if item.created_at >= boundary]
            ),
            "outcomes": dict(sorted(Counter(item.outcome.value for item in baseline_results).items())),
        },
        "MARKET_AFTER_CLOSED_REJECTION": {
            "generated": statuses[EntryConfirmationStatus.CONFIRMED.value],
            "cost_approved": len(confirmation_results),
            "metrics": metrics(confirmation_results),
            "second_half": metrics(
                [item for item in confirmation_results if item.created_at >= boundary]
            ),
            "outcomes": dict(sorted(Counter(item.outcome.value for item in confirmation_results).items())),
        },
    }
    baseline = variants["PASSIVE_LIMIT_BASELINE"]
    confirmed = variants["MARKET_AFTER_CLOSED_REJECTION"]
    baseline_closed = baseline["metrics"]["closed_trades"]
    retention = (
        confirmed["metrics"]["closed_trades"] / baseline_closed
        if baseline_closed else 0.0
    )
    acceptance = manifest["acceptance"]
    checks = {
        "positive_net_expectancy": confirmed["metrics"]["net_expectancy_r"] > acceptance["minimum_net_expectancy_r"],
        "minimum_profit_factor": confirmed["metrics"]["profit_factor"] >= acceptance["minimum_profit_factor"],
        "expectancy_improved": confirmed["metrics"]["net_expectancy_r"] > baseline["metrics"]["net_expectancy_r"],
        "profit_factor_improved": confirmed["metrics"]["profit_factor"] > baseline["metrics"]["profit_factor"],
        "drawdown_improved": confirmed["metrics"]["max_drawdown_r"] < baseline["metrics"]["max_drawdown_r"],
        "second_half_not_worse": confirmed["second_half"]["net_expectancy_r"] >= baseline["second_half"]["net_expectancy_r"],
        "minimum_trade_retention": retention >= acceptance["minimum_closed_trade_retention"],
        "all_base_signals_attributed": sum(statuses.values()) == base_approved,
    }
    passed = all(checks.values())
    decision = (
        "Nominate MARKET_AFTER_CLOSED_REJECTION for a separately registered prospective replay; do not change production yet."
        if passed else
        "Reject market-after-confirmation as the default entry. Keep the strong-reclaim passive-limit research baseline and use delivery lifecycle states to suppress stale notifications rather than chasing price."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "NOMINATED_FOR_PROSPECTIVE_REPLAY" if passed else "REJECTED",
        "generated_at": datetime.now().astimezone().isoformat(),
        "half_boundary": boundary.isoformat(),
        "variants": variants,
        "confirmation_statuses": dict(sorted(statuses.items())),
        "confirmation_cost_vetoes": confirmation_cost_vetoes,
        "closed_trade_retention": retention,
        "confirmation_path": {
            "median_latency_hours": sorted(latency_hours)[len(latency_hours) // 2] if latency_hours else 0.0,
            "mean_entry_degradation_r": mean(entry_degradation_r) if entry_degradation_r else 0.0,
        },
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
        default="experiments/EXP-0021-h1-retrace-confirmation/manifest.json",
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
