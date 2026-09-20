"""Run preregistered EXP-0009 dynamic-RR liquidity-target ablations."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean

from cli.main import load_candles
from core.domain import ExitPolicy, TargetType, TradeManagementPolicy
from data.aggregation import TimeframeAggregator
from engine.backtest import ActiveTradeManager, PartialExitBacktester
from scripts.run_liquidity_sweep_alpha_ablation import build_engine
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


def implementation_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for relative in (
        "src/core/domain/exit_plan.py",
        "src/engine/strategy/targets.py",
        "src/engine/backtest/engine.py",
        "src/engine/backtest/active_management.py",
        "scripts/run_dynamic_rr_liquidity_expansion.py",
    ):
        digest.update(relative.encode())
        digest.update((root / relative).read_bytes())
    return digest.hexdigest()


def bootstrap_expectancy(values, *, seed):
    if not values:
        return [0.0, 0.0]
    rng = random.Random(seed)
    estimates = sorted(mean(rng.choices(values, k=len(values))) for _ in range(10_000))
    return [estimates[249], estimates[9749]]


def metrics(report, *, seed):
    values = [trade.realized_r for trade in report.trades]
    exits = Counter(trade.exit_reason for trade in report.trades)
    return {
        "trade_count": len(report.trades),
        "net_expectancy_r": report.expectancy_r,
        "expectancy_r_bootstrap_95pct": bootstrap_expectancy(values, seed=seed),
        "gross_expectancy_r": report.gross_expectancy_r,
        "profit_factor": report.profit_factor,
        "max_drawdown_r": report.max_drawdown_r,
        "net_r": report.net_r,
        "fee_drag_r": report.fee_drag_r,
        "win_rate": report.win_rate,
        "action_counts": dict(report.action_counts),
        "exit_reasons": dict(sorted(exits.items())),
    }


def target_diagnostics(plans):
    values = tuple(plans.values())
    external = sum(
        any(target.target_type is TargetType.EXTERNAL_LIQUIDITY for target in plan.targets)
        for plan in values
    )
    runners = sum(
        any(target.target_type is TargetType.HTF_LIQUIDITY for target in plan.targets)
        for plan in values
    )
    final_rs = [plan.targets[-1].expected_r for plan in values]
    return {
        "plans": len(values),
        "external_expansions": external,
        "htf_runners": runners,
        "mean_final_target_r": mean(final_rs) if final_rs else 0.0,
        "max_final_target_r": max(final_rs, default=0.0),
    }


def markdown(payload):
    rows = []
    for item in payload["policies"]:
        m, d = item["oos"], item["target_diagnostics"]
        ci = m["expectancy_r_bootstrap_95pct"]
        rows.append(
            f"| {item['label']} | {m['trade_count']} | {m['net_expectancy_r']:.4f} | "
            f"[{ci[0]:.4f}, {ci[1]:.4f}] | {m['profit_factor']:.4f} | "
            f"{m['max_drawdown_r']:.4f} | {d['external_expansions']} | {d['htf_runners']} |"
        )
    return f"""# EXP-0009 - Dynamic RR & Liquidity Target Expansion

Status: **{payload['status']}**

| Policy | Trades | Expectancy R | Bootstrap 95% CI | Profit factor | Max DD R | External expansions | HTF runners |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(rows)}

## Decision

{payload['interpretation']}

## Causality and scope

- `STRONG_RECLAIM` entries, structural invalidation and next-bar `BREAKEVEN_AFTER_1R` management are frozen.
- A target can only expand beyond the signal's structural target; nearer pools cannot shorten it.
- External pools must be active and HTF swings confirmed at signal creation time.
- Same-1m stop/target collisions remain stop-first. The sealed-forward suffix was not read into the experiment window.
- This is a fixed-entry counterfactual and does not model capital released by earlier exits.

## Data integrity

- Parent 15m exact reconstruction: {payload['data_integrity']['parent_15m_exact_matches']}/{payload['data_integrity']['parent_15m_rows']}
- Development 1m rows: {payload['data_integrity']['development_1m_rows']}
- Reserved sealed-forward 1m rows: {payload['sealed_forward_oos']['reserved_1m_rows']} from {payload['sealed_forward_oos']['start']}
- EXP-0008 breakeven benchmark reproduced: {payload['data_integrity']['reference_reproduced']}

No result authorizes production use.
"""


def run(root: Path, manifest_path: Path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data = manifest["dataset"]
    paths = {
        "parent": root / data["parent_15m_path"],
        "htf": root / data["htf_1h_path"],
        "intrabar": root / data["intrabar_1m_path"],
    }
    expected = {
        "parent": data["parent_15m_sha256"],
        "htf": data["htf_1h_sha256"],
        "intrabar": data["intrabar_1m_sha256"],
    }
    for name, path in paths.items():
        if sha256(path) != expected[name]:
            raise ValueError(f"{name} dataset hash differs from registration")

    parent = load_candles(paths["parent"], symbol=data["symbol"], timeframe="15m")
    htf = load_candles(paths["htf"], symbol=data["symbol"], timeframe="1h")
    all_intrabar = load_candles(paths["intrabar"], symbol=data["symbol"], timeframe="1m")
    cutoff = datetime.fromisoformat(data["development_cutoff_available_at"].replace("Z", "+00:00"))
    sealed_start = datetime.fromisoformat(data["sealed_forward_oos_15m_start"].replace("Z", "+00:00"))
    oos_start = datetime.fromisoformat(data["reference_oos_start_available_at"].replace("Z", "+00:00"))
    intrabar = [item for item in all_intrabar if item.available_at <= cutoff]
    reserved = [item for item in all_intrabar if item.available_at > cutoff]
    if any(item.available_at >= sealed_start for item in intrabar):
        raise RuntimeError("sealed forward-OOS data entered EXP-0009")

    reconstructed = TimeframeAggregator().aggregate_candles(intrabar, "15m")
    by_time = {item.event_time: item for item in reconstructed}
    exact = 0
    for item in parent:
        derived = by_time.get(item.event_time)
        if derived is None or any(
            abs(left - right) > 1e-8
            for left, right in zip(
                (item.open, item.high, item.low, item.close, item.volume),
                (derived.open, derived.high, derived.low, derived.close, derived.volume),
            )
        ):
            raise RuntimeError("1m data does not reconstruct the 15m parent stream")
        exact += 1

    quality = manifest["alpha_quality"]
    variant = {
        "require_strong_sweep_reclaim": quality["require_strong_sweep_reclaim"],
        "require_mss_displacement": quality["require_mss_displacement"],
        "policy_version": quality["policy_version"],
    }
    thresholds = {
        "min_sweep_reclaim_ratio": quality["min_sweep_reclaim_ratio"],
        "min_mss_body_fraction": quality["min_mss_body_fraction"],
        "min_mss_break_extension_fraction": quality["min_mss_break_extension_fraction"],
    }
    registered_policies = tuple(
        ExitPolicy(item["name"]) for item in manifest["target_policies"]
    )
    engine = build_engine(
        manifest["shared_strategy_config"], manifest["execution_config"], thresholds, variant,
        exit_policies=registered_policies,
    )
    result = engine.run_backtest(parent, htf)
    coarse = engine.last_exit_policy_reports.get("BASELINE")
    filled_ids = {trade.signal_id for trade in coarse.trades} if coarse else set()
    signals = [
        signal for signal in result.generated_signals
        if PartialExitBacktester.signal_id(signal) in filled_ids
    ]
    manager = ActiveTradeManager(
        commission_rate=float(manifest["execution_config"]["commission_rate"])
    )
    output = []
    for registered in manifest["target_policies"]:
        plans = engine.last_exit_plans[registered["name"]]
        full_report = manager.evaluate(
            signals,
            plans,
            intrabar,
            TradeManagementPolicy.BREAKEVEN_AFTER_1R,
        )
        oos_trades = tuple(trade for trade in full_report.trades if trade.opened_at >= oos_start)
        oos_ids = {trade.signal_id for trade in oos_trades}
        oos_keys = {
            PartialExitBacktester.signal_key(signal)
            for signal in signals
            if PartialExitBacktester.signal_id(signal) in oos_ids
        }
        report = ActiveTradeManager.summarize(
            TradeManagementPolicy.BREAKEVEN_AFTER_1R, oos_trades
        )
        output.append({
            "name": registered["name"],
            "label": registered["label"],
            "rule": registered["rule"],
            "oos": metrics(report, seed=manifest["seed"]),
            "target_diagnostics": target_diagnostics({
                key: plan for key, plan in plans.items() if key in oos_keys
            }),
        })

    baseline = output[0]["oos"]
    reference = manifest["reference_metrics"]
    reference_reproduced = (
        baseline["trade_count"] == reference["trade_count"]
        and abs(baseline["net_expectancy_r"] - reference["net_expectancy_r"]) < 1e-12
        and abs(baseline["profit_factor"] - reference["profit_factor"]) < 1e-12
        and abs(baseline["max_drawdown_r"] - reference["max_drawdown_r"]) < 1e-12
    )
    if not reference_reproduced:
        raise RuntimeError("STATIC_TARGETS_BE failed to reproduce EXP-0008")

    passing = []
    for item in output:
        m = item["oos"]
        gate = (
            m["trade_count"] == baseline["trade_count"]
            and m["net_expectancy_r"] > 0.0
            and m["profit_factor"] > 1.0
            and m["max_drawdown_r"] <= baseline["max_drawdown_r"]
        )
        item["versus_static"] = {
            "expectancy_r_delta": m["net_expectancy_r"] - baseline["net_expectancy_r"],
            "profit_factor_delta": m["profit_factor"] - baseline["profit_factor"],
            "max_drawdown_r_delta": m["max_drawdown_r"] - baseline["max_drawdown_r"],
            "positive_expectancy_gate": "PASS" if gate else "FAIL",
        }
        if item is not output[0] and gate:
            passing.append(item["label"])
    interpretation = (
        "Positive-expectancy sealed-forward nominees: "
        f"{', '.join(passing) if passing else 'none'}. "
        "The development OOS sample remains only 11 trades and cannot establish edge."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "DIAGNOSTIC_ONLY",
        "generated_at": datetime.now().astimezone().isoformat(),
        "oos_window": {"start": oos_start.isoformat(), "end": cutoff.isoformat()},
        "policies": output,
        "sealed_forward_nominees": passing,
        "interpretation": interpretation,
        "data_integrity": {
            "parent_15m_rows": len(parent),
            "parent_15m_exact_matches": exact,
            "development_1m_rows": len(intrabar),
            "reference_reproduced": reference_reproduced,
        },
        "sealed_forward_oos": {"start": sealed_start.isoformat(), "reserved_1m_rows": len(reserved)},
        "limitations": [
            "Only 11 development-OOS trades; bootstrap intervals are descriptive and wide.",
            "Fixed-entry counterfactual; capital release and overlapping-position changes are not simulated.",
            "Single-symbol, short-window result; no regime or cross-market replication.",
        ],
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "implementation_sha256": implementation_hash(root),
            "parent_15m_sha256": sha256(paths["parent"]),
            "htf_1h_sha256": sha256(paths["htf"]),
            "intrabar_1m_sha256": sha256(paths["intrabar"]),
            "seed": manifest["seed"],
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="experiments/EXP-0009-dynamic-rr-liquidity-expansion/manifest.json")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    (manifest_path.parent / "report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (manifest_path.parent / "report.md").write_text(markdown(payload), encoding="utf-8")
    print(json.dumps({item["label"]: item["oos"] for item in payload["policies"]}, indent=2))
    print(json.dumps({"nominees": payload["sealed_forward_nominees"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
