"""Run the preregistered EXP-0004 pending-order TTL ablation."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median

from cli.main import load_candles
from core.domain import ExitPolicy
from data.aggregation import TimeframeAggregator
from engine.backtest import (
    DeterministicBacktestEngine,
    ExecutionEngine,
    IntrabarPathAuditor,
    PartialExitBacktester,
)
from engine.strategy import LiquidityTargetSelector


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_value(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ("git", *args), cwd=root, text=True, encoding="utf-8"
    ).strip()


def implementation_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for relative in (
        "src/core/domain/order_lifecycle.py",
        "src/engine/backtest/engine.py",
        "src/engine/backtest/partial_exits.py",
        "scripts/run_pending_order_lifecycle_ablation.py",
    ):
        digest.update(relative.encode())
        digest.update((root / relative).read_bytes())
    return digest.hexdigest()


def _engine(config: dict, execution: dict, variant: dict):
    return DeterministicBacktestEngine(
        execution_engine=ExecutionEngine(
            commission_rate=float(execution["commission_rate"]),
            slippage_pct=float(execution["slippage_rate"]),
        ),
        enable_cost_feasibility_guard=True,
        max_stop_cost_r=execution["max_stop_cost_r"],
        min_net_reward_r=execution["min_net_reward_r"],
        require_htf_alignment=config["require_htf_alignment"],
        swing_left=config["swing_left"],
        swing_right=config["swing_right"],
        liquidity_lookback=config["liquidity_lookback"],
        po3_lookback=config["po3_lookback"],
        min_rr=config["min_rr"],
        min_stop_ticks=config["min_stop_ticks"],
        price_step=config["price_step"],
        pending_order_max_age_bars=variant["max_pending_bars"],
        pending_order_policy_version=variant["policy_version"],
    )


def _baseline_plans(signals):
    selector = LiquidityTargetSelector()
    return {
        PartialExitBacktester.signal_key(signal): selector.select(
            signal,
            swings=(),
            pools=(),
            fvgs=(),
            htf_swings=(),
            policy=ExitPolicy.BASELINE,
            shadow=True,
            as_of=signal.created_at,
        )
        for signal in signals
    }


def _variant_result(
    variant,
    config,
    execution,
    parent,
    htf,
    intrabar,
    oos_start,
):
    engine = _engine(config, execution, variant)
    result = engine.run_backtest(parent, htf)
    coarse_report = engine.last_exit_policy_reports.get("BASELINE")
    filled_ids = {
        trade.signal_id for trade in coarse_report.trades
    } if coarse_report is not None else set()
    signals = [
        signal for signal in result.generated_signals
        if PartialExitBacktester.signal_id(signal) in filled_ids
    ]
    signal_by_id = {
        PartialExitBacktester.signal_id(signal): signal for signal in signals
    }
    if signals:
        intrabar_report = PartialExitBacktester(
            commission_rate=float(execution["commission_rate"])
        ).evaluate(signals, _baseline_plans(signals), intrabar)
        trades = intrabar_report.trades
    else:
        intrabar_report = None
        trades = ()
    oos_trades = tuple(trade for trade in trades if trade.opened_at >= oos_start)
    oos_report = (
        PartialExitBacktester.summarize(ExitPolicy.BASELINE, oos_trades)
        if oos_trades else None
    )

    auditor = IntrabarPathAuditor()
    entry_delays = []
    path_counts = Counter()
    for trade in oos_trades:
        signal = signal_by_id[trade.signal_id]
        audit = auditor.audit(signal, intrabar, signal_id=trade.signal_id)
        if audit.entry_time is None:
            raise RuntimeError("coarse fill has no causal one-minute fill")
        max_bars = variant["max_pending_bars"]
        if max_bars is not None:
            expires_at = signal.created_at + timedelta(minutes=15 * max_bars)
            if audit.entry_time > expires_at:
                raise RuntimeError("TTL variant admitted a one-minute fill after expiry")
        entry_delays.append(audit.minutes_to_entry)
        path_counts[audit.path_class.value] += 1

    expiry_reasons = Counter(
        item.reason_code for item in engine.last_order_expiries
        if item.evaluated_at >= oos_start
    )
    payload = {
        "name": variant["name"],
        "policy_version": variant["policy_version"],
        "max_pending_bars": variant["max_pending_bars"],
        "full_history": {
            "generated_signals": len(result.generated_signals),
            "filled_signals": len(trades),
            "expired_orders": len(engine.last_order_expiries),
            "cost_rejections": len(engine.last_cost_rejections),
        },
        "oos": {
            "trade_count": len(oos_trades),
            "net_expectancy_r": oos_report.expectancy_r if oos_report else 0.0,
            "profit_factor": oos_report.profit_factor if oos_report else 0.0,
            "max_drawdown_r": oos_report.max_drawdown_r if oos_report else 0.0,
            "net_r": oos_report.net_r if oos_report else 0.0,
            "median_minutes_to_entry": median(entry_delays) if entry_delays else 0.0,
            "max_minutes_to_entry": max(entry_delays) if entry_delays else 0,
            "path_counts": dict(sorted(path_counts.items())),
            "expired_orders": sum(expiry_reasons.values()),
            "expiry_reasons": dict(sorted(expiry_reasons.items())),
        },
    }
    return payload


def markdown(payload: dict) -> str:
    rows = []
    for item in payload["variants"]:
        oos = item["oos"]
        ttl = "unlimited" if item["max_pending_bars"] is None else str(item["max_pending_bars"])
        rows.append(
            f"| {item['name']} | {ttl} | {oos['trade_count']} | "
            f"{oos['expired_orders']} | {oos['net_expectancy_r']:.4f} | "
            f"{oos['profit_factor']:.4f} | {oos['max_drawdown_r']:.4f} | "
            f"{oos['median_minutes_to_entry']:.1f} |"
        )
    table = "\n".join(rows)
    return f"""# EXP-0004 - Pending Order Lifecycle Ablation

Status: **{payload['status']}**

This is a diagnostic comparison on a previously inspected OOS window. It may
nominate policies for sealed forward evaluation but cannot promote production.

## OOS comparison (1m execution replay)

| Variant | TTL bars | Trades | Expired | Expectancy R | Profit factor | Max DD R | Median entry delay min |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{table}

## Result

{payload['interpretation']}

## Data integrity

- Parent 15m exact reconstruction: {payload['data_integrity']['parent_15m_exact_matches']}/{payload['data_integrity']['parent_15m_rows']}
- Development 1m rows: {payload['data_integrity']['development_1m_rows']}
- Sealed forward-OOS rows not consumed: {payload['sealed_forward_oos']['reserved_1m_rows']}
- Sealed forward-OOS start: `{payload['sealed_forward_oos']['start']}`

## Reproducibility

- Git revision: `{payload['reproducibility']['git_revision']}`
- Dirty working tree: `{payload['reproducibility']['git_dirty']}`
- Implementation hash: `{payload['reproducibility']['implementation_sha256']}`
- 1m dataset hash: `{payload['reproducibility']['intrabar_1m_sha256']}`
"""


def run(root: Path, manifest_path: Path) -> dict:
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
    all_intrabar = load_candles(
        paths["intrabar"], symbol=data["symbol"], timeframe="1m"
    )
    cutoff = datetime.fromisoformat(
        data["development_cutoff_available_at"].replace("Z", "+00:00")
    )
    sealed_start = datetime.fromisoformat(
        data["sealed_forward_oos_15m_start"].replace("Z", "+00:00")
    )
    oos_start = datetime.fromisoformat(
        data["reference_oos_start_available_at"].replace("Z", "+00:00")
    )
    intrabar = [item for item in all_intrabar if item.available_at <= cutoff]
    reserved = [item for item in all_intrabar if item.available_at > cutoff]
    if any(item.available_at >= sealed_start for item in intrabar):
        raise RuntimeError("sealed forward-OOS data entered EXP-0004")

    reconstructed = TimeframeAggregator().aggregate_candles(intrabar, "15m")
    by_time = {item.event_time: item for item in reconstructed}
    exact = 0
    for candle in parent:
        derived = by_time.get(candle.event_time)
        if derived is None or any(
            abs(left - right) > 1e-8
            for left, right in zip(
                (candle.open, candle.high, candle.low, candle.close, candle.volume),
                (derived.open, derived.high, derived.low, derived.close, derived.volume),
            )
        ):
            raise RuntimeError("1m data does not reconstruct the 15m parent stream")
        exact += 1

    variants = [
        _variant_result(
            variant,
            manifest["strategy_config"],
            manifest["execution_config"],
            parent,
            htf,
            intrabar,
            oos_start,
        )
        for variant in manifest["variants"]
    ]
    baseline = variants[0]["oos"]
    for item in variants:
        item["versus_baseline"] = {
            "expectancy_r_delta": item["oos"]["net_expectancy_r"] - baseline["net_expectancy_r"],
            "max_drawdown_r_delta": item["oos"]["max_drawdown_r"] - baseline["max_drawdown_r"],
            "trade_count_delta": item["oos"]["trade_count"] - baseline["trade_count"],
        }
    improved = [
        item["name"] for item in variants[1:]
        if item["oos"]["net_expectancy_r"] > baseline["net_expectancy_r"]
        and item["oos"]["max_drawdown_r"] < baseline["max_drawdown_r"]
    ]
    interpretation = (
        "Policies improving both descriptive expectancy and drawdown on this known "
        f"window: {', '.join(improved) if improved else 'none'}. The sample is "
        "selection-sensitive and already inspected; no lifecycle policy is approved "
        "until sealed forward evaluation. Structural stops and targets are unchanged."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "DIAGNOSTIC_ONLY",
        "generated_at": datetime.now().astimezone().isoformat(),
        "oos_window": {"start": oos_start.isoformat(), "end": cutoff.isoformat()},
        "variants": variants,
        "interpretation": interpretation,
        "data_integrity": {
            "parent_15m_rows": len(parent),
            "parent_15m_exact_matches": exact,
            "development_1m_rows": len(intrabar),
        },
        "sealed_forward_oos": {
            "start": sealed_start.isoformat(),
            "reserved_1m_rows": len(reserved),
        },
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
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0004-pending-order-lifecycle/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    output_dir = manifest_path.parent
    (output_dir / "report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output_dir / "report.md").write_text(markdown(payload), encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
