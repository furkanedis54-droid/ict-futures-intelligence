"""Run the preregistered EXP-0027 causal playbook-separation audit."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta
import json
from pathlib import Path

from cli.main import load_candles
from core.domain import (
    EntryRoute,
    EntryRouteStatus,
    PlaybookFamily,
    trade_signal_id,
)
from data.aggregation import TimeframeAggregator
from engine.backtest import HTFOutcomeReplayer
from engine.imbalance import FVGDetector
from engine.strategy import (
    EntryRouteConfirmer,
    HTFPlaybookClassifier,
    HTFSwingStrategyEngine,
)
from risk import CostAwareEntryThresholdPolicy
from scripts.run_htf_causal_outcome_replay import metrics
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


NAMED_FAMILIES = (
    PlaybookFamily.TREND_CONTINUATION,
    PlaybookFamily.HTF_LIQUIDITY_REVERSAL,
)


def run(root: Path, manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data_manifest_path = root / manifest["datasets_manifest"]
    data_manifest = json.loads(data_manifest_path.read_text(encoding="utf-8"))
    reference_path = root / manifest["baseline_reference_report"]
    reference = json.loads(reference_path.read_text(encoding="utf-8"))
    economics = CostAwareEntryThresholdPolicy(
        commission_rate="0.0004", slippage_rate="0",
        max_stop_cost_r="0.50", min_net_reward_r="1.0",
        min_gross_reward_r="1.5", policy_version="exp0022-entry-economics-v1",
    )
    confirmer = EntryRouteConfirmer(
        validity_window=timedelta(hours=24), min_rr=1.5
    )
    replayer = HTFOutcomeReplayer(
        validity_window=timedelta(hours=24), commission_rate=0.0004,
        entry_mode="MARKET_AT_SIGNAL",
    )
    classifier = HTFPlaybookClassifier()
    aggregator = TimeframeAggregator()
    records = []
    statuses = Counter()
    base_generated = base_approved = confirmation_cost_vetoes = 0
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
        fvgs = FVGDetector().detect_fvgs(hourly)
        strategy = HTFSwingStrategyEngine(
            min_rr=1.5, min_displacement_body_fraction=0.6,
            min_break_extension_fraction=0.1,
            max_mss_delay=timedelta(hours=24),
            max_entry_delay=timedelta(hours=48),
            daily_context_is_hard_gate=False,
            min_sweep_reclaim_ratio=0.5,
            policy_version="htf-exp0027-strong-reclaim-v1",
        )
        signals = strategy.generate_signals(daily, four_hour, hourly)
        provenance = {
            item.signal_id: item for item in strategy.last_signal_provenance
        }
        base_generated += len(signals)
        approved = [item for item in signals if economics.evaluate(item).approved]
        base_approved += len(approved)
        for base_signal in approved:
            decision = confirmer.confirm(
                base_signal, hourly, fvgs, EntryRoute.H1_REJECTION
            )
            statuses[decision.status.value] += 1
            if decision.status is not EntryRouteStatus.CONFIRMED:
                continue
            confirmed = decision.confirmed_signal
            if confirmed is None:
                raise RuntimeError("confirmed baseline is missing its signal")
            if not economics.evaluate(confirmed).approved:
                confirmation_cost_vetoes += 1
                continue
            source = provenance.get(trade_signal_id(base_signal))
            if source is None:
                raise RuntimeError("accepted base signal is missing provenance")
            records.append({
                "result": replayer.replay(confirmed, hourly),
                "classification": classifier.classify(base_signal, source),
            })
        starts.append(hourly[0].event_time)
        ends.append(hourly[-1].available_at)

    boundary = max(starts) + (min(ends) - max(starts)) / 2
    baseline_metrics = metrics([item["result"] for item in records])
    reference_baseline = reference["baseline_metrics"]
    parity = {
        "confirmed_count": len(records) == reference["base_population"]["confirmed"],
        "closed_trades": baseline_metrics["closed_trades"] == reference_baseline["closed_trades"],
        "net_expectancy_r": abs(baseline_metrics["net_expectancy_r"] - reference_baseline["net_expectancy_r"]) < 1e-12,
        "profit_factor": abs(baseline_metrics["profit_factor"] - reference_baseline["profit_factor"]) < 1e-12,
        "max_drawdown_r": abs(baseline_metrics["max_drawdown_r"] - reference_baseline["max_drawdown_r"]) < 1e-12,
    }
    if not all(parity.values()):
        raise RuntimeError(f"EXP-0026 baseline parity failed: {parity}")

    families = {}
    assigned_ids = []
    for family in PlaybookFamily:
        branch = [
            item for item in records
            if item["classification"].family is family
        ]
        second = [
            item for item in branch
            if item["result"].created_at >= boundary
        ]
        assigned_ids.extend(item["result"].signal_id for item in branch)
        break_types = Counter(
            item["classification"].daily_break_type_at_sweep.value
            if item["classification"].daily_break_type_at_sweep is not None
            else "UNAVAILABLE"
            for item in branch
        )
        families[family.value] = {
            "count": len(branch),
            "second_half_count": len(second),
            "metrics": metrics([item["result"] for item in branch]),
            "second_half": metrics([item["result"] for item in second]),
            "daily_break_types": dict(sorted(break_types.items())),
            "symbols": dict(sorted(Counter(
                item["result"].symbol for item in branch
            ).items())),
        }

    rules = manifest["analysis_rules"]
    named_sample_checks = {
        family.value: {
            "minimum_closed_trades": (
                families[family.value]["metrics"]["closed_trades"]
                >= rules["minimum_closed_trades_per_named_playbook"]
            ),
            "minimum_second_half_trades": (
                families[family.value]["second_half"]["closed_trades"]
                >= rules["minimum_second_half_trades_per_named_playbook"]
            ),
        }
        for family in NAMED_FAMILIES
    }
    attribution = {
        "records": len(records),
        "assignments": len(assigned_ids),
        "unique_assignments": len(set(assigned_ids)),
        "complete": len(assigned_ids) == len(records),
        "mutually_exclusive": len(set(assigned_ids)) == len(assigned_ids),
    }
    checks = {
        "baseline_parity": all(parity.values()),
        "complete_attribution": attribution["complete"],
        "mutually_exclusive": attribution["mutually_exclusive"],
        "trend_continuation_sample": all(
            named_sample_checks[PlaybookFamily.TREND_CONTINUATION.value].values()
        ),
        "htf_liquidity_reversal_sample": all(
            named_sample_checks[PlaybookFamily.HTF_LIQUIDITY_REVERSAL.value].values()
        ),
    }
    separated = all(checks.values())
    decision = (
        "The two causal identities are sufficiently populated for independent research reporting. Keep separate playbook statistics and lifecycles; do not pool them into a score or change production."
        if separated else
        "The causal identities remain explicit, but at least one named branch lacks the preregistered sample. Preserve the labels and collect more evidence; do not pool, gate, promote, or change production."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": (
            "SEPARATED_FOR_INDEPENDENT_RESEARCH"
            if separated else "INSUFFICIENT_SAMPLE_FOR_SEPARATION"
        ),
        "generated_at": datetime.now().astimezone().isoformat(),
        "base_population": {
            "generated": base_generated,
            "cost_approved": base_approved,
            "confirmed": len(records),
            "confirmation_cost_vetoes": confirmation_cost_vetoes,
        },
        "confirmation_statuses": dict(sorted(statuses.items())),
        "half_boundary": boundary.isoformat(),
        "baseline_parity": parity,
        "baseline_metrics": baseline_metrics,
        "attribution": attribution,
        "families": families,
        "sample_checks": named_sample_checks,
        "acceptance_checks": checks,
        "lifecycle_contracts": manifest["lifecycles"],
        "decision": decision,
        "limitations": manifest["limitations"],
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "manifest_sha256": sha256(manifest_path),
            "data_manifest_sha256": sha256(data_manifest_path),
            "baseline_report_sha256": sha256(reference_path),
        },
    }


def markdown(payload: dict) -> str:
    rows = []
    for name, item in payload["families"].items():
        rows.append(
            f"| {name} | {item['metrics']['closed_trades']} | "
            f"{item['second_half']['closed_trades']} | "
            f"{item['metrics']['net_expectancy_r']:.4f}R | "
            f"{item['metrics']['profit_factor']:.3f} | "
            f"{item['metrics']['max_drawdown_r']:.2f}R |"
        )
    lifecycle = "\n\n".join(
        f"### {name}\n\n" + "\n".join(f"- {item}" for item in items)
        for name, items in payload["lifecycle_contracts"].items()
    )
    return f"""# EXP-0027 — Playbook Separation

Status: **{payload['status']}**

Baseline parity: **{all(payload['baseline_parity'].values())}**
Complete, mutually exclusive attribution: **{payload['attribution']['complete'] and payload['attribution']['mutually_exclusive']}**

| Playbook | Closed | Second half | Expectancy | Profit factor | Max DD |
| --- | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(rows)}

## Lifecycle contracts

{lifecycle}

## Decision

{payload['decision']}

These are outcome-independent identity labels. No combined score, hard gate,
forward-baseline change, production promotion, or live-trading authority was
created.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0027-playbook-separation/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    (manifest_path.parent / "report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (manifest_path.parent / "report.md").write_text(
        markdown(payload), encoding="utf-8"
    )
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
