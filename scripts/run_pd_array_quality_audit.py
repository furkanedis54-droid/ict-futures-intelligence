"""Run the preregistered EXP-0025 PD-array quality audit."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta
import json
from pathlib import Path
from statistics import mean, median

from cli.main import load_candles
from core.domain import EntryRoute, EntryRouteStatus
from data.aggregation import TimeframeAggregator
from engine.backtest import HTFOutcomeReplayer
from engine.imbalance import BreakerBlockDetector, FVGDetector, OrderBlockDetector
from engine.strategy import EntryRouteConfirmer, HTFSwingStrategyEngine
from engine.structure import StructureBreakDetector, SwingDetector
from features import PDArrayQualityAnnotator
from risk import CostAwareEntryThresholdPolicy
from scripts.run_htf_causal_outcome_replay import metrics
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


FEATURES = (
    "DAILY_VALUE_LOCATION",
    "FVG_WIDTH_ATR20",
    "FVG_MIDDLE_BODY_FRACTION",
    "ALIGNED_ACTIVE_OB_OVERLAP",
    "ALIGNED_ACTIVE_BREAKER_OVERLAP",
)


def _label(observation, feature):
    if feature == "DAILY_VALUE_LOCATION":
        return observation.daily_value_location.value
    if feature == "FVG_WIDTH_ATR20":
        return observation.fvg_width_band.value
    if feature == "FVG_MIDDLE_BODY_FRACTION":
        return observation.fvg_body_band.value
    if feature == "ALIGNED_ACTIVE_OB_OVERLAP":
        return "YES" if observation.aligned_active_ob_overlap else "NO"
    if feature == "ALIGNED_ACTIVE_BREAKER_OVERLAP":
        return "YES" if observation.aligned_active_breaker_overlap else "NO"
    raise ValueError(f"unsupported feature: {feature}")


def _continuous_summary(records):
    output = {}
    for name, getter in (
        ("daily_range_position", lambda item: item["observation"].daily_range_position),
        ("fvg_width_atr20", lambda item: item["observation"].fvg_width_atr20),
        ("fvg_middle_body_fraction", lambda item: item["observation"].fvg_middle_body_fraction),
    ):
        values = [getter(item) for item in records if getter(item) is not None]
        output[name] = {
            "count": len(values),
            "mean": mean(values) if values else None,
            "median": median(values) if values else None,
        }
    return output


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
    confirmer = EntryRouteConfirmer(validity_window=timedelta(hours=24), min_rr=1.5)
    replayer = HTFOutcomeReplayer(
        validity_window=timedelta(hours=24), commission_rate=0.0004,
        entry_mode="MARKET_AT_SIGNAL",
    )
    annotator = PDArrayQualityAnnotator()
    aggregator = TimeframeAggregator()
    records = []
    confirmation_statuses = Counter()
    base_generated = base_approved = 0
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
        daily_swings = SwingDetector().detect_swings(daily)
        hourly_swings = SwingDetector().detect_swings(hourly)
        hourly_breaks = StructureBreakDetector().detect_breaks(
            hourly, hourly_swings, resolve_overlaps=True
        )
        fvgs = FVGDetector().detect_fvgs(hourly)
        order_blocks = OrderBlockDetector().detect_order_blocks(hourly, hourly_breaks)
        breakers = BreakerBlockDetector().detect_breaker_blocks(
            order_blocks, hourly_breaks, hourly
        )
        strategy = HTFSwingStrategyEngine(
            min_rr=1.5,
            min_displacement_body_fraction=0.6,
            min_break_extension_fraction=0.1,
            max_mss_delay=timedelta(hours=24),
            max_entry_delay=timedelta(hours=48),
            daily_context_is_hard_gate=False,
            min_sweep_reclaim_ratio=0.5,
            policy_version="htf-exp0025-strong-reclaim-v1",
        )
        signals = strategy.generate_signals(daily, four_hour, hourly)
        base_generated += len(signals)
        approved = [item for item in signals if economics.evaluate(item).approved]
        base_approved += len(approved)
        for base_signal in approved:
            decision = confirmer.confirm(
                base_signal, hourly, fvgs, EntryRoute.H1_REJECTION
            )
            confirmation_statuses[decision.status.value] += 1
            if decision.status is not EntryRouteStatus.CONFIRMED:
                continue
            confirmed = decision.confirmed_signal
            if confirmed is None:
                raise RuntimeError("confirmed baseline is missing its signal")
            if not economics.evaluate(confirmed).approved:
                continue
            result = replayer.replay(confirmed, hourly)
            observation = annotator.observe(
                base_signal, confirmed, hourly, daily_swings, fvgs,
                order_blocks, breakers,
            )
            records.append({"result": result, "observation": observation})
        starts.append(hourly[0].event_time)
        ends.append(hourly[-1].available_at)

    boundary = max(starts) + (min(ends) - max(starts)) / 2
    all_results = [item["result"] for item in records]
    baseline_metrics = metrics(all_results)
    baseline_second = metrics(
        [item["result"] for item in records if item["result"].created_at >= boundary]
    )
    reference_baseline = reference["variants"]["H1_REJECTION"]
    parity = {
        "confirmed_count": len(records) == reference_baseline["confirmed"],
        "closed_trades": baseline_metrics["closed_trades"] == reference_baseline["metrics"]["closed_trades"],
        "net_expectancy_r": abs(baseline_metrics["net_expectancy_r"] - reference_baseline["metrics"]["net_expectancy_r"]) < 1e-12,
        "profit_factor": abs(baseline_metrics["profit_factor"] - reference_baseline["metrics"]["profit_factor"]) < 1e-12,
        "max_drawdown_r": abs(baseline_metrics["max_drawdown_r"] - reference_baseline["metrics"]["max_drawdown_r"]) < 1e-12,
    }
    if not all(parity.values()):
        raise RuntimeError(f"EXP-0024 baseline parity failed: {parity}")

    rules = manifest["analysis_rules"]
    cohorts = {}
    nominations = []
    for feature in FEATURES:
        available = [
            item for item in records
            if _label(item["observation"], feature) != "UNAVAILABLE"
        ]
        labels = sorted({_label(item["observation"], feature) for item in available})
        feature_rows = {}
        for value in labels:
            branch = [item for item in available if _label(item["observation"], feature) == value]
            complement = [item for item in available if _label(item["observation"], feature) != value]
            branch_second = [item for item in branch if item["result"].created_at >= boundary]
            complement_second = [item for item in complement if item["result"].created_at >= boundary]
            branch_metrics = metrics([item["result"] for item in branch])
            complement_metrics = metrics([item["result"] for item in complement])
            branch_second_metrics = metrics([item["result"] for item in branch_second])
            complement_second_metrics = metrics([item["result"] for item in complement_second])
            enough = (
                len(branch) >= rules["minimum_closed_trades_per_compared_branch"]
                and len(complement) >= rules["minimum_closed_trades_per_compared_branch"]
                and len(branch_second) >= rules["minimum_second_half_trades_per_compared_branch"]
                and len(complement_second) >= rules["minimum_second_half_trades_per_compared_branch"]
            )
            checks = {
                "expectancy_higher": enough and branch_metrics["net_expectancy_r"] > complement_metrics["net_expectancy_r"],
                "profit_factor_higher": enough and branch_metrics["profit_factor"] > complement_metrics["profit_factor"],
                "drawdown_no_worse": enough and branch_metrics["max_drawdown_r"] <= complement_metrics["max_drawdown_r"],
                "second_half_not_worse": enough and branch_second_metrics["net_expectancy_r"] >= complement_second_metrics["net_expectancy_r"],
            }
            nominated = enough and all(checks.values())
            if nominated:
                nominations.append(f"{feature}={value}")
            feature_rows[value] = {
                "count": len(branch),
                "complement_count": len(complement),
                "second_half_count": len(branch_second),
                "complement_second_half_count": len(complement_second),
                "metrics": branch_metrics,
                "complement_metrics": complement_metrics,
                "second_half": branch_second_metrics,
                "complement_second_half": complement_second_metrics,
                "enough_sample": enough,
                "checks": checks,
                "nominated_for_shadow_metadata": nominated,
            }
        missing = len(records) - len(available)
        cohorts[feature] = {"available": len(available), "unavailable": missing, "values": feature_rows}

    decision = (
        "Nominate the listed labels only for a separately registered forward metadata study; do not use them as gates or scores: "
        + ", ".join(nominations)
        if nominations else
        "No PD-array label met the registered population and stability requirements. Promote nothing; keep EXP-0022B unchanged."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "SHADOW_METADATA_LABEL_NOMINATED" if nominations else "NO_LABEL_NOMINATED",
        "generated_at": datetime.now().astimezone().isoformat(),
        "base_population": {"generated": base_generated, "cost_approved": base_approved, "confirmed": len(records)},
        "confirmation_statuses": dict(sorted(confirmation_statuses.items())),
        "half_boundary": boundary.isoformat(),
        "baseline_parity": parity,
        "baseline_metrics": baseline_metrics,
        "baseline_second_half": baseline_second,
        "continuous_summary": _continuous_summary(records),
        "cohorts": cohorts,
        "nominations": nominations,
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


def markdown(payload):
    lines = []
    for feature, item in payload["cohorts"].items():
        for value, row in item["values"].items():
            status = "NOMINATE" if row["nominated_for_shadow_metadata"] else ("REJECT" if row["enough_sample"] else "INCONCLUSIVE")
            lines.append(
                f"| {feature} | {value} | {row['count']} | {row['complement_count']} | "
                f"{row['metrics']['net_expectancy_r']:.4f}R | {row['complement_metrics']['net_expectancy_r']:.4f}R | {status} |"
            )
    return f"""# EXP-0025 — PD Array Quality Audit

Status: **{payload['status']}**

Baseline parity: **{all(payload['baseline_parity'].values())}**

| Feature | Label | N | Complement N | Expectancy | Complement expectancy | Decision |
| --- | --- | ---: | ---: | ---: | ---: | --- |
{chr(10).join(lines)}

## Decision

{payload['decision']}

No composite score or production gate was created. Results are offline,
development-only evidence on an already observed sample.
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest", default="experiments/EXP-0025-pd-array-quality/manifest.json"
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
