"""Preserve supplied Pine evidence and execute the frozen real-parity gate.

This script is research I/O only. It never changes the Pine or Python trading
engine. The original TradingView export and Binance cache stay uncommitted.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from research.scalper.golden import file_sha256
from research.scalper.log_bridge import normalize_tradingview_log, parse_bounded_log
from build_and_compare_pine_log_golden import run


def _iso(value: int) -> str:
    return datetime.fromtimestamp(value / 1000, timezone.utc).isoformat().replace("+00:00", "Z")


def _json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def _csv(path: Path, rows: list[dict], fields: tuple[str, ...]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _find_attachment() -> Path:
    candidates = sorted(ROOT.glob("pine-logs*"))
    matching = [path for path in candidates if path.is_file() and b"P5D_BEGIN" in path.read_bytes() and b"P5D_END" in path.read_bytes()]
    if len(matching) != 1:
        raise ValueError(f"expected one supplied TradingView log, found {len(matching)}")
    return matching[0]


def _git_head() -> str | None:
    proc = subprocess.run(["git", "-c", f"safe.directory={ROOT.as_posix()}", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else None


def execute(source: Path, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    original = output / "original_tradingview_pine_logs.csv"
    if source.resolve() != original.resolve():
        shutil.copyfile(source, original)
    normalized = output / "normalized_pine.log"
    normalization = normalize_tradingview_log(original, normalized)
    parsed = parse_bounded_log(normalized)
    # Reuse exact already-downloaded canonical candles on repeat runs. The
    # frozen orchestrator checks coverage and all 190 feed checkpoints again.
    local = output / "ohlcv.csv"
    result = run(output, output / "engine", local_ohlcv=local if local.exists() else None, log_path=normalized)
    if not local.exists() and (output / "engine" / "ohlcv.csv").exists():
        shutil.copyfile(output / "engine" / "ohlcv.csv", local)

    market: dict[int, dict[str, str]] = {}
    if local.exists():
        with local.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                stamp = int(datetime.fromisoformat(row["timestamp_close"].replace("Z", "+00:00")).timestamp() * 1000)
                market[stamp] = row
    differences: list[dict] = []
    max_price = 0.0
    max_volume = 0.0
    matched = 0
    for pine in parsed["series"]:
        other = market.get(pine["time_close"])
        bar_ok = other is not None
        for field in ("open", "high", "low", "close", "volume"):
            left = pine[field]
            right = float(other[field]) if other is not None and other[field] else None
            difference = abs(float(left) - right) if left is not None and right is not None else None
            if difference is not None:
                if field == "volume":
                    max_volume = max(max_volume, difference)
                else:
                    max_price = max(max_price, difference)
            tolerance = max(1e-8, abs(float(left)) * 1e-9) if field == "volume" and left is not None else parsed["begin"]["mintick"] / 2
            if difference is None or difference > tolerance:
                bar_ok = False
                differences.append({"timestamp": pine["time_close"], "field": field, "pine_value": left, "binance_value": right, "absolute_difference": difference, "tolerance": tolerance})
        matched += int(bar_ok)
    feed = {"status": result["feed"]["status"], "compared_bars": len(parsed["series"]), "matched_bars": matched, "mismatched_bars": len(parsed["series"]) - matched, "first_mismatch": differences[0] if differences else None, "max_price_deviation": max_price, "max_volume_deviation": max_volume, "price_tolerance": parsed["begin"]["mintick"] / 2, "volume_tolerance": "max(1e-8, abs(volume)*1e-9)"}
    _json(output / "feed_equivalence_report.json", feed)
    _json(output / "parity_report.json", result)

    first = result.get("first_causal_divergence")
    _json(output / "first_divergence.json", {"observed_first_mismatch": first, "note": "First mismatch is an export pulse at the comparison boundary; source-level causality analysis is in parity_summary.md."})
    diff_rows = []
    for layer, level in result["levels"].items():
        for mismatch in level["mismatches"]:
            diff_rows.append({"timestamp": mismatch.get("timestamp"), "layer": layer, "field": mismatch.get("field"), "pine_value": mismatch.get("pine_value"), "python_value": mismatch.get("python_value"), "absolute_difference": mismatch.get("absolute_difference"), "tolerance": mismatch.get("tolerance"), "category": mismatch.get("category")})
    diff_rows.sort(key=lambda row: (row["timestamp"], row["layer"], row["field"]))
    _csv(output / "event_diff.csv", diff_rows, ("timestamp", "layer", "field", "pine_value", "python_value", "absolute_difference", "tolerance", "category"))

    start, end = parsed["series"][0]["time_close"], parsed["series"][-1]["time_close"]
    pine_events = []
    for key in ("setups", "terminals", "plans", "outcomes"):
        for row in parsed["sparse"][key]:
            stamp = int(row.get("decision_time") or row.get("time") or row.get("plan_time") or row.get("outcome_time") or 0)
            if start <= stamp <= end:
                pine_events.append({"timestamp": stamp, "event_type": row.get("event_type") or (f"{row['setup']}_TERMINAL" if key == "terminals" else key.upper()), "entity_id": row.get("entity_id") or row.get("plan_id"), "details": json.dumps(row, sort_keys=True)})
    pine_events.sort(key=lambda row: (row["timestamp"], row["event_type"], row["entity_id"] or ""))
    _csv(output / "pine_events.csv", pine_events, ("timestamp", "event_type", "entity_id", "details"))
    python_events = []
    events_file = output / "engine" / "python" / "events.csv"
    if events_file.exists():
        with events_file.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                raw = row.get("decision_time") or row.get("available_time") or row.get("event_time")
                if not raw:
                    continue
                stamp = int(datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp() * 1000)
                if start <= stamp <= end:
                    python_events.append({"timestamp": stamp, "event_type": row.get("event_type"), "entity_id": row.get("entity_id"), "details": json.dumps(row, sort_keys=True)})
    python_events.sort(key=lambda row: (row["timestamp"], row["event_type"] or "", row["entity_id"] or ""))
    _csv(output / "python_events.csv", python_events, ("timestamp", "event_type", "entity_id", "details"))

    fixture_file = output / "engine" / "fixture_manifest.json"
    fixture = json.loads(fixture_file.read_text(encoding="utf-8")) if fixture_file.exists() else {}
    from research.scalper.log_bridge import required_ohlcv_range
    data_start, _ = required_ohlcv_range(parsed)
    hashes = {name: file_sha256(path) for name, path in (("original", original), ("normalized", normalized), ("ohlcv", local), ("config", ROOT / "configs" / "pro_scalper_phase5c_v1.json"), ("parity_report", output / "parity_report.json"), ("feed_report", output / "feed_equivalence_report.json")) if path.exists()}
    raw_cache_files = sorted((output / "cache").glob("*.json"))
    if len(raw_cache_files) == 1:
        hashes["binance_raw_cache"] = file_sha256(raw_cache_files[0])
    manifest = {"pine_schema": parsed["begin"]["schema"], "ticker": parsed["begin"]["ticker_id"], "binance_symbol": "BTCUSDT", "timeframe": parsed["begin"]["timeframe"], "mintick": parsed["begin"]["mintick"], "config_fingerprint": parsed["begin"]["config_fingerprint"], "parity_start": _iso(start), "parity_end": _iso(end), "data_start": _iso(data_start), "warmup_bars": parsed["begin"]["first_bar_index"], "pine_bar_count": len(parsed["series"]), "binance_bar_count": len(market), "hashes": hashes, "raw_cache": {"path": str(raw_cache_files[0]), "sha256": hashes["binance_raw_cache"]} if len(raw_cache_files) == 1 else fixture.get("raw_source"), "engine_commit": _git_head(), "pine_source_commit": None, "pine_source_commit_note": "TradingView-deployed source commit was not embedded in the supplied Pine log; current repository HEAD cannot prove it.", "comparison_tolerances": {"price": "half tick", "volume": "max(1e-8, abs(volume)*1e-9)", "ratio": "1e-9"}, "final_classification": result["status"], "normalization": normalization, "pine_event_count": len(pine_events), "python_event_count": len(python_events), "mismatch_count": len(diff_rows)}
    _json(output / "manifest.json", manifest)
    level_lines = [f"- {name}: {item['compared_observations']} observations; {item['mismatch_count']} mismatches." for name, item in result["levels"].items()]
    summary = "\n".join(["# Phase 5E real Pine parity", "", f"Classification: **{result['status']}**. No strategy parameters or authoritative Pine code were changed.", "", f"Pine: {manifest['ticker']}, 5m, {_iso(start)} through {_iso(end)}, {len(parsed['series'])} complete bars.", f"Feed: {matched}/{len(parsed['series'])} Binance OHLCV checkpoints matched; maximum price deviation {max_price}, maximum volume deviation {max_volume}.", "", "## Layer results", "", *level_lines, "", "Level 5 plans and Level 6 outcomes have zero observations in this window; neither is empirically proven by this fixture.", "", "## First divergence and interpretation", "", f"The first recorded mismatch is {first['field']} at {_iso(first['timestamp'])}, Pine={first['pine_value']}, Python={first['python_value']}.", "At that first comparison bar, P5D_STRUCT reports no new 15m publication yet reports both pivot-acceptance pulses. Pine's pivot engine is guarded by new15Publication; the P5D export pulse compares last15 IDs to their `[1]` history inside a function first called at the window boundary. This is strong source-level evidence of a first-call export artifact, not proof of an actionable pivot on that bar. It has not been corrected in this validation run.", "Pine accepted-high and accepted-low cumulative counters each exceed Python by one throughout the window; that pre-window divergence cannot be localized without earlier real Pine evidence. Setup B frozen range IDs/prices also differ at the first window bar (Pine 85785.9 / 84522.1; Python 85837.2 / 85604.1). Pine calls ta.highest/ta.lowest conditionally at range creation, whereas Python computes the 12 consecutive completed bars; conditional built-in history is a candidate cause, not a proven repair. Exact setup identities therefore differ. No engine or Pine correction was made.", "", "Broad historical research remains blocked. Offline results are not realized trading performance.", ""])
    (output / "parity_summary.md").write_text(summary, encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "research_output" / "phase5e")
    args = parser.parse_args()
    result = execute(args.source or _find_attachment(), args.output)
    print(result["status"])
    print(f"Artifacts: {args.output.resolve()}")
    return 0 if result["status"] == "REAL_PINE_PARITY_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
