"""Bounded development-only diagnosis of EXP-0042 execution-RR attrition."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import argparse
import json
from pathlib import Path
import subprocess
from typing import Any, Iterable

from cli.main import load_candles
from data.aggregation import TimeframeAggregator
try:
    from scripts.run_exp0042_oos_replay import (
        ReplayPlan, ROOT, SOURCE_MANIFEST_PATH, PROTOCOL_PATH,
        REPORT_PATH as EXP0042_REPORT_PATH, _partition_symbols,
        build_primary_plans, parse_time, sha256,
    )
except ModuleNotFoundError:
    from run_exp0042_oos_replay import (
        ReplayPlan, ROOT, SOURCE_MANIFEST_PATH, PROTOCOL_PATH,
        REPORT_PATH as EXP0042_REPORT_PATH, _partition_symbols,
        build_primary_plans, parse_time, sha256,
    )


DIRECTORY = ROOT / "experiments/EXP-0043-exp0042-execution-geometry-diagnostic"
CONTRACT_PATH = DIRECTORY / "diagnostic_contract_v1.json"
REPORT_PATH = DIRECTORY / "execution_geometry_report_v1.json"


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value))


def _rounded(value: Decimal | float, places: int = 8) -> float:
    return round(float(value), places)


def diagnose_plan(
    plan: ReplayPlan,
    entry_open: Decimal,
    confirmation_close: Decimal,
    *,
    slippage: Decimal,
    minimum_live_rr: Decimal,
) -> dict[str, Any]:
    """Describe frozen geometry without changing eligibility or reading exits."""
    if plan.side == "BUY":
        if not plan.stop_loss < entry_open < plan.take_profit:
            classification = "MISSED_NOT_EXECUTED"
        else:
            classification = "GEOMETRY_PENDING"
        filled = entry_open * (Decimal("1") + slippage)
        raw_risk = entry_open - plan.stop_loss
        raw_reward = plan.take_profit - entry_open
        live_risk = filled - plan.stop_loss
        live_reward = plan.take_profit - filled
        signed_entry_gap = entry_open - confirmation_close
    else:
        if not plan.take_profit < entry_open < plan.stop_loss:
            classification = "MISSED_NOT_EXECUTED"
        else:
            classification = "GEOMETRY_PENDING"
        filled = entry_open * (Decimal("1") - slippage)
        raw_risk = plan.stop_loss - entry_open
        raw_reward = entry_open - plan.take_profit
        live_risk = plan.stop_loss - filled
        live_reward = filled - plan.take_profit
        signed_entry_gap = confirmation_close - entry_open

    raw_rr = raw_reward / raw_risk if raw_risk > 0 else Decimal("-Infinity")
    live_rr = live_reward / live_risk if live_risk > 0 else Decimal("-Infinity")
    if classification == "GEOMETRY_PENDING":
        if raw_rr < minimum_live_rr:
            classification = "RAW_GEOMETRY_BELOW_1_5"
        elif live_rr < minimum_live_rr:
            classification = "SLIPPAGE_CROSSED_1_5"
        else:
            classification = "EXECUTION_RR_PASS"

    scale = Decimal("10000") / entry_open
    return {
        "opportunity_id": plan.opportunity_id,
        "symbol": plan.symbol,
        "side": plan.side,
        "confirmation_at": plan.confirmation_at.isoformat(),
        "classification": classification,
        "raw_rr": _rounded(raw_rr),
        "live_rr_after_1x_slippage": _rounded(live_rr),
        "rr_erosion_from_slippage": _rounded(raw_rr - live_rr),
        "structural_risk_bps": _rounded(raw_risk * scale),
        "destination_room_bps": _rounded(raw_reward * scale),
        "signed_confirmation_to_entry_gap_bps": _rounded(
            signed_entry_gap * Decimal("10000") / confirmation_close
        ),
    }


def _quantile(values: Iterable[float], probability: float) -> float | None:
    ordered = sorted(values)
    if not ordered:
        return None
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return round(ordered[lower] * (1 - weight) + ordered[upper] * weight, 8)


def _distribution(rows: list[dict[str, Any]], field: str) -> dict[str, float | None]:
    values = [float(row[field]) for row in rows]
    return {
        "minimum": _quantile(values, 0),
        "p10": _quantile(values, 0.10),
        "p25": _quantile(values, 0.25),
        "median": _quantile(values, 0.50),
        "p75": _quantile(values, 0.75),
        "p90": _quantile(values, 0.90),
        "maximum": _quantile(values, 1),
    }


def validate_contract() -> dict[str, Any]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    checks = {
        "development_only": contract["population"]["held_out_price_or_funding_access"] is False,
        "no_outcome_metrics": not any(contract["data_access"][key] for key in (
            "exit_paths", "funding", "pnl", "mfe", "mae"
        )),
        "no_rescue_authority": not any(contract["authority"].values()),
        "write_once": contract["immutability"]["report_write_once"] is True,
        "source_hashes_match": all(
            (ROOT / item["path"]).is_file()
            and sha256(ROOT / item["path"]) == item["sha256"]
            for item in contract["source_pins"].values()
        ),
    }
    if not all(checks.values()):
        raise RuntimeError(f"EXP-0043 diagnostic contract invalid: {checks}")
    return checks


def build_report() -> dict[str, Any]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    source = json.loads(SOURCE_MANIFEST_PATH.read_text(encoding="utf-8"))
    exp0042 = json.loads(EXP0042_REPORT_PATH.read_text(encoding="utf-8"))
    development, held_out = _partition_symbols(source)
    start = parse_time(protocol["windows"]["development_oos_start_utc"])
    end = parse_time(protocol["windows"]["development_oos_entry_end_utc_exclusive"])
    slippage = _decimal(protocol["cost_model"]["adverse_slippage_fraction_per_fill"])
    minimum_rr = _decimal(protocol["execution_model"]["minimum_live_rr_after_1x_entry_slippage"])
    rows: list[dict[str, Any]] = []
    opened_paths: list[str] = []

    for symbol in development:
        meta = source["datasets"][symbol]
        path = ROOT / meta["path"]
        if sha256(path) != meta["sha256"]:
            raise RuntimeError(f"input hash mismatch: {symbol}")
        opened_paths.append(meta["path"])
        bars = tuple(load_candles(path, symbol=symbol, timeframe="1h"))
        confirmations = {
            bar.available_at: _decimal(bar.close)
            for bar in TimeframeAggregator().aggregate_candles(bars, "4h")
        }
        entries = {bar.event_time: _decimal(bar.open) for bar in bars}
        for plan in build_primary_plans(bars):
            if not start <= plan.confirmation_at < end:
                continue
            if plan.confirmation_at not in entries or plan.confirmation_at not in confirmations:
                raise RuntimeError(f"missing causal geometry bar: {plan.opportunity_id}")
            rows.append(diagnose_plan(
                plan,
                entries[plan.confirmation_at],
                confirmations[plan.confirmation_at],
                slippage=slippage,
                minimum_live_rr=minimum_rr,
            ))

    held_paths = {source["datasets"][symbol]["path"] for symbol in held_out}
    if held_paths.intersection(opened_paths):
        raise RuntimeError("held-out path opened during development-only diagnostic")
    counts = Counter(row["classification"] for row in rows)
    expected_veto = exp0042["development_oos"]["exclusions"]["PRIMARY"].get(
        "EXECUTION_RR_VETO", 0
    )
    expected_pass = exp0042["development_oos"]["primary_summary"]["trade_count"]
    reconciliation = {
        "expected_candidate_count": contract["population"]["expected_development_plans"],
        "actual_candidate_count": len(rows),
        "expected_rr_veto_count": expected_veto,
        "actual_rr_veto_count": counts["RAW_GEOMETRY_BELOW_1_5"] + counts["SLIPPAGE_CROSSED_1_5"],
        "expected_execution_pass_count": expected_pass,
        "actual_execution_pass_count": counts["EXECUTION_RR_PASS"],
    }
    if not (
        reconciliation["actual_candidate_count"] == reconciliation["expected_candidate_count"]
        and reconciliation["actual_rr_veto_count"] == reconciliation["expected_rr_veto_count"]
        and reconciliation["actual_execution_pass_count"] == reconciliation["expected_execution_pass_count"]
    ):
        raise RuntimeError(f"EXP-0042 reconciliation mismatch: {reconciliation}")

    fields = (
        "raw_rr", "live_rr_after_1x_slippage", "rr_erosion_from_slippage",
        "structural_risk_bps", "destination_room_bps",
        "signed_confirmation_to_entry_gap_bps",
    )
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0043",
        "status": "BOUNDED_DIAGNOSTIC_COMPLETE",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "code_revision": subprocess.check_output(
            ["git", "-c", f"safe.directory={ROOT.as_posix()}", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
        ).strip(),
        "source_hashes": {
            name: item["sha256"] for name, item in contract["source_pins"].items()
        },
        "population": {
            "development_symbol_count": len(development),
            "held_out_symbol_count": len(held_out),
            "held_out_files_opened": False,
            "funding_files_opened": False,
            "exit_paths_simulated": False,
        },
        "reconciliation": reconciliation,
        "classification_counts": dict(sorted(counts.items())),
        "distributions": {field: _distribution(rows, field) for field in fields},
        "side_counts": dict(sorted(Counter(row["side"] for row in rows).items())),
        "rows": sorted(rows, key=lambda row: (row["confirmation_at"], row["symbol"], row["opportunity_id"])),
        "interpretation_limits": contract["interpretation_limits"],
        "authority": {
            "threshold_change": False,
            "stop_or_target_change": False,
            "subgroup_selection": False,
            "held_out_access": False,
            "baseline_change": False,
            "forward_shadow_change": False,
            "production": False,
            "live_orders": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute-bounded-diagnostic", action="store_true")
    args = parser.parse_args()
    if not args.execute_bounded_diagnostic:
        raise SystemExit("explicit --execute-bounded-diagnostic acknowledgement required")
    validate_contract()
    if REPORT_PATH.exists():
        raise SystemExit("write-once EXP-0043 diagnostic report already exists")
    if subprocess.check_output(
        ["git", "-c", f"safe.directory={ROOT.as_posix()}", "status", "--porcelain"],
        cwd=ROOT,
        text=True,
    ).strip():
        raise SystemExit("bounded diagnostic requires a clean committed worktree")
    report = build_report()
    temporary = REPORT_PATH.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(REPORT_PATH)
    print(json.dumps({
        "status": report["status"],
        "classification_counts": report["classification_counts"],
        "held_out_files_opened": report["population"]["held_out_files_opened"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
