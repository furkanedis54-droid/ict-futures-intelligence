"""Run the preregistered EXP-0024 causal entry-route ablation."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta
import json
from pathlib import Path
from statistics import mean

from cli.main import load_candles
from core.domain import EntryRoute, EntryRouteStatus
from data.aggregation import TimeframeAggregator
from engine.backtest import HTFOutcomeReplayer
from engine.imbalance import FVGDetector
from engine.strategy import EntryRouteConfirmer, HTFSwingStrategyEngine
from risk import CostAwareEntryThresholdPolicy
from scripts.run_htf_causal_outcome_replay import metrics
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


ROUTES = (
    EntryRoute.H1_REJECTION,
    EntryRoute.CSD,
    EntryRoute.IFVG,
    EntryRoute.CONTROLLED_UNION,
)


def run(root: Path, manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data_manifest_path = root / manifest["datasets_manifest"]
    data_manifest = json.loads(data_manifest_path.read_text(encoding="utf-8"))
    reference_path = root / manifest["baseline_reference_report"]
    reference = json.loads(reference_path.read_text(encoding="utf-8"))
    execution = manifest["frozen_execution"]
    economics = CostAwareEntryThresholdPolicy(
        commission_rate=execution["commission_rate"],
        slippage_rate=execution["slippage_rate"],
        max_stop_cost_r="0.50",
        min_net_reward_r="1.0",
        min_gross_reward_r="1.5",
        policy_version=execution["cost_policy"],
    )
    validity = timedelta(hours=manifest["base_population"]["validity_hours"])
    confirmer = EntryRouteConfirmer(
        validity_window=validity,
        min_rr=execution["minimum_rr_after_confirmation"],
    )
    replayer = HTFOutcomeReplayer(
        validity_window=validity,
        commission_rate=float(execution["commission_rate"]),
        entry_mode="MARKET_AT_SIGNAL",
    )
    aggregator = TimeframeAggregator()
    route_results = {route: [] for route in ROUTES}
    statuses = {route: Counter() for route in ROUTES}
    cost_vetoes = Counter()
    latency = {route: [] for route in ROUTES}
    union_winners = Counter()
    overlap = Counter()
    base_generated = base_approved = 0
    starts = []
    ends = []

    for symbol in data_manifest["universe_selection"]["symbols"]:
        dataset = data_manifest["datasets"][symbol]
        path = root / dataset["path"]
        if sha256(path) != dataset["sha256"]:
            raise ValueError(f"dataset hash differs from registration: {symbol}")
        hourly = load_candles(path, symbol=symbol, timeframe="1h")
        fvgs = FVGDetector().detect_fvgs(hourly)
        strategy = HTFSwingStrategyEngine(
            min_rr=1.5,
            min_displacement_body_fraction=0.6,
            min_break_extension_fraction=0.1,
            max_mss_delay=timedelta(hours=24),
            max_entry_delay=timedelta(hours=48),
            daily_context_is_hard_gate=False,
            min_sweep_reclaim_ratio=0.5,
            policy_version="htf-exp0024-strong-reclaim-v1",
        )
        signals = strategy.generate_signals(
            aggregator.aggregate_candles(hourly, "1d"),
            aggregator.aggregate_candles(hourly, "4h"),
            hourly,
        )
        base_generated += len(signals)
        approved = [item for item in signals if economics.evaluate(item).approved]
        base_approved += len(approved)
        for signal in approved:
            decisions = {
                route: confirmer.confirm(signal, hourly, fvgs, route)
                for route in ROUTES
            }
            individual_confirmed = tuple(
                route.value for route in ROUTES[:-1]
                if decisions[route].status is EntryRouteStatus.CONFIRMED
            )
            overlap["+".join(individual_confirmed) if individual_confirmed else "NONE"] += 1
            for route, decision in decisions.items():
                statuses[route][decision.status.value] += 1
                if decision.status is not EntryRouteStatus.CONFIRMED:
                    continue
                confirmed = decision.confirmed_signal
                if confirmed is None:
                    raise RuntimeError("confirmed route decision is missing its signal")
                if not economics.evaluate(confirmed).approved:
                    cost_vetoes[route.value] += 1
                    continue
                route_results[route].append(replayer.replay(confirmed, hourly))
                latency[route].append(
                    (confirmed.created_at - signal.created_at).total_seconds() / 3600
                )
                if route is EntryRoute.CONTROLLED_UNION:
                    union_winners[decision.satisfied_routes[0].value] += 1
        starts.append(hourly[0].event_time)
        ends.append(hourly[-1].available_at)

    boundary = max(starts) + (min(ends) - max(starts)) / 2
    variants = {}
    for route in ROUTES:
        results = route_results[route]
        values = latency[route]
        variants[route.value] = {
            "confirmed": statuses[route][EntryRouteStatus.CONFIRMED.value],
            "cost_approved": len(results),
            "cost_vetoes": cost_vetoes[route.value],
            "metrics": metrics(results),
            "second_half": metrics([item for item in results if item.created_at >= boundary]),
            "outcomes": dict(sorted(Counter(item.outcome.value for item in results).items())),
            "statuses": dict(sorted(statuses[route].items())),
            "mean_latency_hours": mean(values) if values else None,
            "median_latency_hours": sorted(values)[len(values) // 2] if values else None,
        }

    baseline = variants[EntryRoute.H1_REJECTION.value]
    reference_variant = reference["variants"]["MARKET_AFTER_CLOSED_REJECTION"]
    parity = {
        "confirmed_count": baseline["confirmed"] == reference_variant["generated"],
        "closed_trades": baseline["metrics"]["closed_trades"] == reference_variant["metrics"]["closed_trades"],
        "net_expectancy_r": abs(baseline["metrics"]["net_expectancy_r"] - reference_variant["metrics"]["net_expectancy_r"]) < 1e-12,
        "profit_factor": abs(baseline["metrics"]["profit_factor"] - reference_variant["metrics"]["profit_factor"]) < 1e-12,
        "max_drawdown_r": abs(baseline["metrics"]["max_drawdown_r"] - reference_variant["metrics"]["max_drawdown_r"]) < 1e-12,
    }
    if not all(parity.values()):
        raise RuntimeError(f"EXP-0021 baseline parity failed: {parity}")

    acceptance = manifest["acceptance"]
    baseline_closed = baseline["metrics"]["closed_trades"]
    checks = {}
    passing = []
    for route in ROUTES[1:]:
        item = variants[route.value]
        retention = item["metrics"]["closed_trades"] / baseline_closed if baseline_closed else 0.0
        route_checks = {
            "positive_net_expectancy": item["metrics"]["net_expectancy_r"] > acceptance["minimum_net_expectancy_r"],
            "minimum_profit_factor": item["metrics"]["profit_factor"] >= acceptance["minimum_profit_factor"],
            "expectancy_improved": item["metrics"]["net_expectancy_r"] > baseline["metrics"]["net_expectancy_r"],
            "profit_factor_improved": item["metrics"]["profit_factor"] > baseline["metrics"]["profit_factor"],
            "drawdown_improved": item["metrics"]["max_drawdown_r"] < baseline["metrics"]["max_drawdown_r"],
            "second_half_not_worse": item["second_half"]["net_expectancy_r"] >= baseline["second_half"]["net_expectancy_r"],
            "minimum_trade_retention": retention >= acceptance["minimum_closed_trade_retention_vs_rejection"],
            "all_base_signals_attributed": sum(item["statuses"].values()) == base_approved,
        }
        checks[route.value] = {"retention": retention, **route_checks, "passed": all(route_checks.values())}
        if all(route_checks.values()):
            passing.append(route)
    passing.sort(
        key=lambda route: (
            -variants[route.value]["metrics"]["net_expectancy_r"],
            -variants[route.value]["metrics"]["profit_factor"],
            variants[route.value]["metrics"]["max_drawdown_r"],
            route.value,
        )
    )
    nomination = passing[0].value if passing else None
    decision = (
        f"Nominate {nomination} only as an offline challenger for a separately registered forward comparison; keep EXP-0022B unchanged."
        if nomination else
        "Reject all challenger routes under the registered acceptance rule; retain H1_REJECTION as the research baseline and keep EXP-0022B unchanged."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "CHALLENGER_NOMINATED_OFFLINE" if nomination else "NO_CHALLENGER_NOMINATED",
        "generated_at": datetime.now().astimezone().isoformat(),
        "base_population": {"generated": base_generated, "cost_approved": base_approved},
        "half_boundary": boundary.isoformat(),
        "baseline_parity": parity,
        "variants": variants,
        "route_overlap": dict(sorted(overlap.items())),
        "controlled_union_winners": dict(sorted(union_winners.items())),
        "acceptance_checks": checks,
        "nomination": nomination,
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
    rows = "\n".join(
        f"| {name} | {item['confirmed']} | {item['metrics']['closed_trades']} | "
        f"{item['metrics']['net_expectancy_r']:.4f}R | {item['metrics']['profit_factor']:.3f} | "
        f"{item['metrics']['max_drawdown_r']:.2f}R | {item['second_half']['net_expectancy_r']:.4f}R |"
        for name, item in payload["variants"].items()
    )
    checks = "\n".join(
        f"- `{name}`: **{'PASS' if item['passed'] else 'REJECT'}**, "
        f"retention={item['retention']:.1%}; failed="
        + ", ".join(
            key for key, value in item.items()
            if key not in {"retention", "passed"} and not value
        )
        for name, item in payload["acceptance_checks"].items()
    )
    overlaps = "\n".join(
        f"- `{name}`: {count}" for name, count in payload["route_overlap"].items()
    )
    winners = ", ".join(
        f"{name}={count}"
        for name, count in payload["controlled_union_winners"].items()
    ) or "none"
    return f"""# EXP-0024 — Causal Entry Route Ablation

Status: **{payload['status']}**

| Route | Confirmed | Closed | Expectancy | Profit factor | Max DD | Second-half expectancy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
{rows}

Baseline parity with EXP-0021: **{all(payload['baseline_parity'].values())}**

## Registered acceptance checks

{checks}

## Route overlap

{overlaps}

Controlled-union winners: {winners}.

## Decision

{payload['decision']}

This is offline development evidence on an already observed seven-symbol
dataset. It does not alter the running EXP-0022B collector or establish edge.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0024-entry-route-ablation/manifest.json",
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
