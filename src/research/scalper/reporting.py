from __future__ import annotations

import csv
from dataclasses import asdict
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import subprocess
from typing import Any, Iterable

from .config import ScalperResearchConfig
from .models import Dataset, EngineResult, OutcomeStatus, ParityStatus


def _serialize(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    if hasattr(value, "value"):
        return value.value
    if isinstance(value, dict):
        return {str(key): _serialize(item) for key, item in value.items()}
    return value


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: _serialize(row.get(field)) for field in fieldnames})


def _git_revision(root: Path) -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def dataset_manifest(dataset: Dataset, config: ScalperResearchConfig, *, provider: str, root: Path, tick_sizes: dict[str, float] | None = None, pine_symbol_ids: dict[str, str] | None = None) -> dict[str, Any]:
    symbols = sorted({candle.symbol for candle in dataset.candles})
    rows = {symbol: sum(candle.symbol == symbol for candle in dataset.candles) for symbol in symbols}
    start = min((candle.timestamp_open for candle in dataset.candles), default=None)
    end = max((candle.timestamp_close for candle in dataset.candles), default=None)
    manifest = {
        "provider": provider,
        "market_type": "USDT_PERPETUAL_RESEARCH_INPUT",
        "symbols": symbols,
        "declared_initial_cohort": list(config.initial_cohort),
        "initial_cohort_complete": set(symbols) == set(config.initial_cohort),
        "symbols_outside_initial_cohort": sorted(set(symbols) - set(config.initial_cohort)),
        "timeframe": "5m",
        "tick_sizes": dict(sorted((tick_sizes or {}).items())),
        "pine_symbol_ids": dict(sorted((pine_symbol_ids or {}).items())),
        "start_utc": _serialize(start),
        "end_utc": _serialize(end),
        "row_counts": rows,
        "missing_bars": sum(issue.code == "MISSING_BAR" for issue in dataset.issues),
        "duplicate_bars": sum(issue.code == "DUPLICATE_BAR" for issue in dataset.issues),
        "invalid_bars": sum(issue.code not in {"MISSING_BAR", "DUPLICATE_BAR"} for issue in dataset.issues),
        "source_files": list(dataset.source_files),
        "source_file_hashes": dataset.source_hashes,
        "config_fingerprint": config.fingerprint,
        "engine_commit": _git_revision(root),
    }
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    manifest["dataset_fingerprint"] = sha256(canonical.encode("utf-8")).hexdigest()
    return manifest


def research_summary(results: Iterable[EngineResult], total_bars: int) -> dict[str, Any]:
    materialized = list(results)
    plans = [plan for result in materialized for plan in result.plans]
    outcomes = [outcome for result in materialized for outcome in result.outcomes]
    funnel: dict[str, int] = {}
    terminal: dict[str, int] = {}
    for result in materialized:
        for (setup, stage), count in result.funnel.items():
            funnel[f"{setup}.{stage}"] = funnel.get(f"{setup}.{stage}", 0) + count
        for key, count in result.terminal_reasons.items():
            rendered = "|".join(map(str, key))
            terminal[rendered] = terminal.get(rendered, 0) + count
    counts = {status.value: sum(outcome.status == status for outcome in outcomes) for status in OutcomeStatus}
    pending = len(plans) - len(outcomes)
    targets, stops, ambiguous = counts["TARGET"], counts["STOP"], counts["AMBIGUOUS"]
    strict_n = targets + stops
    pessimistic_n = targets + stops + ambiguous
    strict_proxy_values = [outcome.planned_net_rr if outcome.status == OutcomeStatus.TARGET else -1.0 for outcome in outcomes if outcome.status in (OutcomeStatus.TARGET, OutcomeStatus.STOP)]
    pessimistic_values = [outcome.planned_net_rr if outcome.status == OutcomeStatus.TARGET else -1.0 for outcome in outcomes if outcome.status in (OutcomeStatus.TARGET, OutcomeStatus.STOP, OutcomeStatus.AMBIGUOUS)]
    net_rr = [plan.net_rr for plan in plans]
    sample = "INSUFFICIENT SAMPLE" if len(plans) < 30 else "SMALL SAMPLE" if len(plans) < 100 else "DEVELOPING SAMPLE" if len(plans) < 300 else "LARGER SAMPLE"
    return {
        "labels": ["HISTORICAL RESEARCH OUTCOME", "HYPOTHETICAL MODEL-R", "OFFLINE RESULTS ARE NOT REALIZED TRADING PERFORMANCE"],
        "total_loaded_bars": total_bars,
        "valid_analysis_bars": sum(bool(row.get("data_ready")) for result in materialized for row in result.series),
        "funnel": dict(sorted(funnel.items())),
        "terminal_reasons": dict(sorted(terminal.items())),
        "plans": {
            "total": len(plans),
            "A": sum(plan.setup == "A" for plan in plans),
            "B": sum(plan.setup == "B" for plan in plans),
            "LONG": sum(int(plan.direction) == 1 for plan in plans),
            "SHORT": sum(int(plan.direction) == -1 for plan in plans),
            "VALID": sum(plan.quality == "VALID" for plan in plans),
            "STRONG": sum(plan.quality == "STRONG" for plan in plans),
        },
        "outcomes": {**counts, "PENDING": pending},
        "planned_net_rr": {
            "count": len(net_rr),
            "mean": sum(net_rr) / len(net_rr) if net_rr else None,
            "median": median(net_rr) if net_rr else None,
            "minimum": min(net_rr) if net_rr else None,
            "maximum": max(net_rr) if net_rr else None,
            "distribution": {
                "1.50-1.74": sum(1.5 <= value < 1.75 for value in net_rr),
                "1.75-1.99": sum(1.75 <= value < 2.0 for value in net_rr),
                "2.00-2.49": sum(2.0 <= value < 2.5 for value in net_rr),
                "2.50-2.99": sum(2.5 <= value < 3.0 for value in net_rr),
                ">=3.00": sum(value >= 3.0 for value in net_rr),
            },
        },
        "strict_historical_outcome_rate": targets / strict_n if strict_n else None,
        "pessimistic_historical_outcome_rate": targets / pessimistic_n if pessimistic_n else None,
        "strict_hypothetical_model_r_expectancy": sum(strict_proxy_values) / len(strict_proxy_values) if strict_proxy_values else None,
        "pessimistic_hypothetical_model_r_expectancy": sum(pessimistic_values) / len(pessimistic_values) if pessimistic_values else None,
        "sample_size_label": sample,
        "parity_status": ParityStatus.REAL_PINE_PARITY_PENDING.value,
    }


def export_run(output: Path, dataset: Dataset, config: ScalperResearchConfig, results: list[EngineResult], *, provider: str, root: Path, tick_sizes: dict[str, float] | None = None, pine_symbol_ids: dict[str, str] | None = None) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    plans = sorted((plan for result in results for plan in result.plans), key=lambda item: (item.symbol, item.plan_time, item.plan_id))
    outcomes = sorted((outcome for result in results for outcome in result.outcomes), key=lambda item: (item.symbol, item.outcome_time, item.plan_id))
    events = sorted((event for result in results for event in result.events), key=lambda item: (item.symbol, item.decision_time, item.event_type, item.entity_id))
    series = sorted((row for result in results for row in result.series), key=lambda row: (row["symbol"], row["bar_index"]))
    plan_rows = [
        {
            **{key: _serialize(value) for key, value in asdict(plan).items()},
            "year": plan.plan_time.year,
            "quarter": f"{plan.plan_time.year}-Q{(plan.plan_time.month - 1) // 3 + 1}",
        }
        for plan in plans
    ]
    outcome_rows = [{key: _serialize(value) for key, value in asdict(outcome).items()} for outcome in outcomes]
    terminal_plan_ids = {outcome.plan_id for outcome in outcomes}
    outcome_rows.extend(
        {
            "plan_id": item.plan_id,
            "symbol": item.symbol,
            "status": OutcomeStatus.PENDING.value,
            "outcome_bar": None,
            "outcome_time": None,
            "bars_to_outcome": None,
            "planned_net_rr": item.net_rr,
        }
        for item in plans
        if item.plan_id not in terminal_plan_ids
    )
    outcome_rows.sort(key=lambda row: (row["symbol"], row["plan_id"]))
    event_rows = [
        {
            "symbol": event.symbol,
            "bar_index": event.bar_index,
            "event_time": _serialize(event.event_time),
            "available_time": _serialize(event.available_time),
            "decision_time": _serialize(event.decision_time),
            "event_type": event.event_type,
            "entity_id": event.entity_id,
            "values_json": json.dumps(_serialize(event.values), sort_keys=True, separators=(",", ":")),
            "config_fingerprint": event.config_fingerprint,
        }
        for event in events
    ]
    funnel_rows = [
        {"symbol": result.symbol, "setup": setup, "stage": stage, "count": count}
        for result in sorted(results, key=lambda item: item.symbol)
        for (setup, stage), count in sorted(result.funnel.items())
    ]
    terminal_rows = [
        {"symbol": key[0], "setup": key[1], "reason": key[2], "direction": key[3], "regime": key[4], "calendar_period": key[5], "count": count}
        for result in results for key, count in sorted(result.terminal_reasons.items())
    ]
    plan_fields = ["sequence", "plan_id", "symbol", "setup", "direction", "quality", "creation_bar", "creation_time", "armed_bar", "armed_time", "plan_bar", "plan_time", "entry", "stop", "target", "target_id", "gross_reward", "gross_risk", "net_reward", "net_risk", "net_rr", "momentum_vote", "participation_vote", "context_vote", "directional_state", "volatility_state", "regime_epoch", "config_fingerprint", "year", "quarter"]
    _write_csv(output / "plans.csv", plan_rows, plan_fields)
    _write_csv(output / "outcomes.csv", outcome_rows, list(outcome_rows[0]) if outcome_rows else ["plan_id", "symbol", "status", "outcome_bar", "outcome_time", "bars_to_outcome", "planned_net_rr"])
    _write_csv(output / "events.csv", event_rows, ["symbol", "bar_index", "event_time", "available_time", "decision_time", "event_type", "entity_id", "values_json", "config_fingerprint"])
    _write_csv(output / "series.csv", series, list(series[0]) if series else ["symbol", "bar_index", "time_close"])
    _write_csv(output / "funnel.csv", funnel_rows, ["symbol", "setup", "stage", "count"])
    _write_csv(output / "terminal_reasons.csv", terminal_rows, ["symbol", "setup", "reason", "direction", "regime", "calendar_period", "count"])
    summary = research_summary(results, len(dataset.candles))
    manifest = dataset_manifest(dataset, config, provider=provider, root=root, tick_sizes=tick_sizes, pine_symbol_ids=pine_symbol_ids)
    (output / "summary.json").write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    (output / "dataset_manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    pending_parity = {"status": ParityStatus.REAL_PINE_PARITY_PENDING.value, "reason": "real TradingView bar-for-bar golden CSV not imported"}
    (output / "parity_report.json").write_text(json.dumps(pending_parity, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return {"summary": summary, "manifest": manifest, "parity": pending_parity}
