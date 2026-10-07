"""One-command, no-Premium real Pine Log golden parity gate."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from research.scalper import ScalperResearchEngine, load_frozen_config
from research.scalper.data import LocalCsvProvider, partition_by_symbol
from research.scalper.golden import GoldenDataError, file_sha256
from research.scalper.log_bridge import (
    BAR_MS, canonical_rows, compare_log_to_python, feed_equivalence,
    fetch_binance_usdm_5m, map_binance_perpetual, parse_bounded_log,
    required_ohlcv_range, validate_frozen_params, write_canonical_csv,
)
from research.scalper.reporting import export_run


def _utc(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat().replace("+00:00", "Z")


def _head() -> str | None:
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else None


def run(input_dir: Path, output_dir: Path, *, local_ohlcv: Path | None = None, offline: bool = False, log_path: Path | None = None) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    parsed = parse_bounded_log(log_path if log_path is not None else input_dir / "pine.log")
    config = load_frozen_config()
    metadata = parsed["begin"]
    if metadata["config_fingerprint"] != config.fingerprint:
        raise GoldenDataError("Pine config fingerprint differs from frozen Phase 5C")
    validate_frozen_params(parsed, config)
    symbol = map_binance_perpetual(metadata["ticker_id"])
    first_open, last_open = required_ohlcv_range(parsed)
    print(f"Pine symbol: {metadata['ticker_id']} -> Binance USD-M {symbol}")
    print(f"Required OHLCV: {_utc(first_open)} through {_utc(last_open + BAR_MS)} UTC")
    canonical_path = output_dir / "ohlcv.csv"
    if local_ohlcv is not None:
        dataset = LocalCsvProvider(local_ohlcv, strict=True).load()
        candles = [item for item in dataset.candles if item.symbol == symbol and first_open <= item.open_ms <= last_open]
        if len(candles) != (last_open - first_open) // BAR_MS + 1:
            raise GoldenDataError("local OHLCV does not cover exact warm-up/window/outcome range")
        raw_rows = [{"timestamp_open": item.open_ms, "timestamp_close": item.close_ms, "open": item.open, "high": item.high, "low": item.low, "close": item.close, "volume": item.volume, "symbol": symbol, "timeframe": "5m"} for item in candles]
        source = {"source": "LOCAL", "sha256": file_sha256(local_ohlcv), "path": str(local_ohlcv.resolve())}
    else:
        cache = output_dir / "cache"
        if offline and not list(cache.glob("*.json")):
            raise GoldenDataError(f"offline cache absent; supply --ohlcv or download Binance USD-M {symbol} 5m {_utc(first_open)}..{_utc(last_open + BAR_MS)}")
        if offline:
            def no_network(_url: str) -> bytes:
                raise GoldenDataError("offline cache miss; supply --ohlcv")
            reader = no_network
        else:
            reader = None
        raw, source = fetch_binance_usdm_5m(symbol, first_open, last_open, cache, reader=reader)
        raw_rows = canonical_rows(raw, symbol)
    feed = feed_equivalence(parsed, raw_rows)
    if feed["status"] != "FEED_EQUIVALENT":
        report = {"status": "DATA_FEED_MISMATCH", "feed": feed, "config_fingerprint": config.fingerprint}
        (output_dir / "parity_report.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return report
    write_canonical_csv(canonical_path, raw_rows)
    dataset = LocalCsvProvider(canonical_path, strict=True).load()
    grouped = partition_by_symbol(dataset.candles)
    python_output = output_dir / "python"
    result = ScalperResearchEngine(config, symbol=symbol, tick_size=metadata["mintick"], identity_symbol=metadata["ticker_id"]).run(grouped[symbol])
    exported = export_run(python_output, dataset, config, [result], provider="BINANCE_USDM_PUBLIC_OR_EXACT_LOCAL", root=ROOT, tick_sizes={symbol: metadata["mintick"]}, pine_symbol_ids={symbol: metadata["ticker_id"]})
    comparison = compare_log_to_python(parsed, python_output)
    manifest = {
        "fixture_name": "btc_binance_perp_5m_log_golden_001" if symbol == "BTCUSDT" else f"{symbol.lower()}_binance_perp_5m_log_golden_001",
        "schema_version": metadata["schema"], "pine_symbol_id": metadata["ticker_id"], "binance_symbol": symbol,
        "market_type": "USDT_PERPETUAL", "timeframe": "5m", "mintick": metadata["mintick"],
        "config_fingerprint": config.fingerprint, "pine_source_commit": _head(), "python_engine_commit": _head(),
        "data_start": _utc(first_open), "comparison_start": _utc(parsed["series"][0]["time_close"]),
        "comparison_end": _utc(parsed["series"][-1]["time_close"]), "source_bars": len(raw_rows),
        "compared_bars": len(parsed["series"]), "pine_log_sha256": parsed["log_sha256"],
        "ohlcv_sha256": file_sha256(canonical_path), "raw_source": source,
        "python_dataset_fingerprint": exported["manifest"]["dataset_fingerprint"], "feed_gate": feed,
    }
    (output_dir / "fixture_manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    comparison["feed"] = feed
    comparison["config_fingerprint"] = config.fingerprint
    comparison["dataset_fingerprint"] = exported["manifest"]["dataset_fingerprint"]
    (output_dir / "parity_report.json").write_text(json.dumps(comparison, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return comparison


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "research_input" / "pine_golden")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts" / "pine_log_golden")
    parser.add_argument("--ohlcv", type=Path, help="exact-feed canonical 5m CSV if public Binance access is unavailable")
    parser.add_argument("--offline", action="store_true", help="use only an existing deterministic cache or --ohlcv")
    args = parser.parse_args()
    try:
        result = run(args.input.resolve(), args.output.resolve(), local_ohlcv=args.ohlcv.resolve() if args.ohlcv else None, offline=args.offline)
    except (GoldenDataError, OSError, HTTPError, URLError, TimeoutError, ValueError, KeyError) as exc:
        print(f"REAL_PINE_PARITY_INCOMPLETE\nReason: {exc}")
        return 2
    print(result["status"])
    if result.get("first_causal_divergence"):
        print(f"First divergence: {result['first_causal_divergence']}")
    if result.get("feed", {}).get("status") == "DATA_FEED_MISMATCH":
        print(f"Feed mismatch: {result['feed']}")
    print(f"Report: {(args.output / 'parity_report.json').resolve()}")
    return 0 if result["status"] == "REAL_PINE_PARITY_PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
