"""Run preregistered EXP-0008 active trade-management ablations."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from cli.main import load_candles
from core.domain import TradeManagementPolicy
from data.aggregation import TimeframeAggregator
from engine.backtest import ActiveTradeManager, PartialExitBacktester
from scripts.run_liquidity_sweep_alpha_ablation import build_engine
from scripts.run_pending_order_lifecycle_ablation import _baseline_plans, git_value, sha256


def implementation_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for relative in (
        "src/core/domain/trade_management.py",
        "src/engine/backtest/active_management.py",
        "scripts/run_dynamic_take_profit_ablation.py",
    ):
        digest.update(relative.encode())
        digest.update((root / relative).read_bytes())
    return digest.hexdigest()


def _metrics(report):
    exits = Counter(trade.exit_reason for trade in report.trades)
    return {
        "trade_count": len(report.trades),
        "net_expectancy_r": report.expectancy_r,
        "gross_expectancy_r": report.gross_expectancy_r,
        "profit_factor": report.profit_factor,
        "max_drawdown_r": report.max_drawdown_r,
        "net_r": report.net_r,
        "fee_drag_r": report.fee_drag_r,
        "win_rate": report.win_rate,
        "action_counts": dict(report.action_counts),
        "exit_reasons": dict(sorted(exits.items())),
    }


def markdown(payload):
    rows = []
    for item in payload["policies"]:
        m = item["oos"]
        rows.append(
            f"| {item['name']} | {m['trade_count']} | {m['net_expectancy_r']:.4f} | "
            f"{m['profit_factor']:.4f} | {m['max_drawdown_r']:.4f} | "
            f"{m['net_r']:.4f} | {m['fee_drag_r']:.4f} |"
        )
    return f"""# EXP-0008 - Dynamic Take-Profit & Active Trade Management

Status: **{payload['status']}**

| Policy | Trades | Expectancy R | Profit factor | Max DD R | Net R | Fee drag R |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(rows)}

## Decision

{payload['interpretation']}

## Causality and scope

- Entry, structural stop, structural target and `STRONG_RECLAIM` population were frozen before management replay.
- A dynamic stop armed by a 1m candle becomes executable only on the following 1m candle. Same-candle stop/trigger collisions resolve to the pre-existing stop.
- The 1R scale-out is a standing, predeclared limit; the breakeven stop for its remainder still starts on the next candle.
- This is a fixed-entry counterfactual. It does not claim that earlier exits free capital for later overlapping entries.
- `LOCK_1R_AFTER_1_5R` is exploratory because its threshold followed the inspected 1.61R median MFE.

## Data integrity

- Parent 15m exact reconstruction: {payload['data_integrity']['parent_15m_exact_matches']}/{payload['data_integrity']['parent_15m_rows']}
- Development 1m rows: {payload['data_integrity']['development_1m_rows']}
- Reserved sealed-forward 1m rows: {payload['sealed_forward_oos']['reserved_1m_rows']} from {payload['sealed_forward_oos']['start']}
- Static benchmark reproduced EXP-0007: {payload['data_integrity']['reference_reproduced']}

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
        raise RuntimeError("sealed forward-OOS data entered EXP-0008")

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
    engine = build_engine(
        manifest["shared_strategy_config"], manifest["execution_config"], thresholds, variant,
    )
    result = engine.run_backtest(parent, htf)
    coarse = engine.last_exit_policy_reports.get("BASELINE")
    filled_ids = {trade.signal_id for trade in coarse.trades} if coarse else set()
    signals = [
        signal for signal in result.generated_signals
        if PartialExitBacktester.signal_id(signal) in filled_ids
    ]
    plans = _baseline_plans(signals)
    manager = ActiveTradeManager(
        commission_rate=float(manifest["execution_config"]["commission_rate"])
    )
    policies = []
    for registered in manifest["management_policies"]:
        policy = TradeManagementPolicy(registered["name"])
        full_report = manager.evaluate(signals, plans, intrabar, policy)
        oos_trades = tuple(trade for trade in full_report.trades if trade.opened_at >= oos_start)
        report = ActiveTradeManager.summarize(policy, oos_trades)
        policies.append({"name": policy.value, "rule": registered["rule"], "oos": _metrics(report)})

    baseline = policies[0]["oos"]
    reference = manifest["reference_metrics"]
    reference_reproduced = (
        baseline["trade_count"] == reference["trade_count"]
        and abs(baseline["net_expectancy_r"] - reference["net_expectancy_r"]) < 1e-12
        and abs(baseline["max_drawdown_r"] - reference["max_drawdown_r"]) < 1e-12
    )
    if not reference_reproduced:
        raise RuntimeError("STATIC_BASELINE failed to reproduce EXP-0007")
    for item in policies:
        item["versus_static"] = {
            "expectancy_r_delta": item["oos"]["net_expectancy_r"] - baseline["net_expectancy_r"],
            "max_drawdown_r_delta": item["oos"]["max_drawdown_r"] - baseline["max_drawdown_r"],
            "profit_factor_delta": item["oos"]["profit_factor"] - baseline["profit_factor"],
        }
    nominees = [
        item["name"] for item in policies[1:]
        if item["oos"]["trade_count"] == baseline["trade_count"]
        and item["oos"]["net_expectancy_r"] > baseline["net_expectancy_r"]
        and item["oos"]["max_drawdown_r"] < baseline["max_drawdown_r"]
    ]
    interpretation = (
        "Sealed-forward management nominees: "
        f"{', '.join(nominees) if nominees else 'none'}. "
        "All metrics come from the already inspected development OOS window; "
        "the sealed-forward suffix remains untouched."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "DIAGNOSTIC_ONLY",
        "generated_at": datetime.now().astimezone().isoformat(),
        "oos_window": {"start": oos_start.isoformat(), "end": cutoff.isoformat()},
        "policies": policies,
        "sealed_forward_nominees": nominees,
        "interpretation": interpretation,
        "data_integrity": {
            "parent_15m_rows": len(parent),
            "parent_15m_exact_matches": exact,
            "development_1m_rows": len(intrabar),
            "reference_reproduced": reference_reproduced,
        },
        "sealed_forward_oos": {"start": sealed_start.isoformat(), "reserved_1m_rows": len(reserved)},
        "limitations": [
            "Fixed-entry counterfactual; capital release and overlapping-position changes are not simulated.",
            "The 1.5R ratchet threshold was selected after observing median MFE and is exploratory.",
            "Eleven OOS trades are insufficient for an edge or production-readiness claim.",
        ],
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "implementation_sha256": implementation_hash(root),
            "parent_15m_sha256": sha256(paths["parent"]),
            "htf_1h_sha256": sha256(paths["htf"]),
            "intrabar_1m_sha256": sha256(paths["intrabar"]),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="experiments/EXP-0008-dynamic-take-profit/manifest.json")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    (manifest_path.parent / "report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (manifest_path.parent / "report.md").write_text(markdown(payload), encoding="utf-8")
    print(json.dumps({item["name"]: item["oos"] for item in payload["policies"]}, indent=2))
    print(json.dumps({"nominees": payload["sealed_forward_nominees"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
