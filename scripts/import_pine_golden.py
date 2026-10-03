"""Create and normalize a real TradingView Phase 5D golden fixture."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from research.scalper.config import load_frozen_config
from research.scalper.data import LocalCsvProvider, parse_utc
from research.scalper.golden import GoldenFixtureManifest, PAGES, SCHEMA_VERSION, export_canonical_ohlcv_from_tradingview, export_normalized_golden, file_sha256, load_tradingview_page


def _mapping(values: list[str]) -> dict[str, Path]:
    mapped: dict[str, Path] = {}
    for value in values:
        if "=" not in value:
            raise argparse.ArgumentTypeError("page must be PAGE=FILE")
        page, raw_path = value.split("=", 1)
        mapped[page.strip().upper()] = Path(raw_path.strip()).resolve()
    return mapped


def _git_head() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def _relative(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve())).replace("\\", "/")
    except ValueError as exc:
        raise ValueError(f"{path} must be inside fixture directory {root}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture-dir", type=Path, required=True)
    parser.add_argument("--fixture-name", default="btc_binance_perp_5m_golden_001")
    parser.add_argument("--symbol-id", required=True)
    parser.add_argument("--data-symbol", required=True)
    parser.add_argument("--mintick", type=float, required=True)
    parser.add_argument("--ohlcv", type=Path, help="Optional canonical same-feed file; omitted means normalize OHLCV from CORE export")
    parser.add_argument("--pine-log", type=Path, required=True)
    parser.add_argument("--page", action="append", default=[], metavar="PAGE=FILE", required=True)
    parser.add_argument("--data-start", required=True)
    parser.add_argument("--comparison-start", required=True)
    parser.add_argument("--comparison-end", required=True)
    parser.add_argument("--pine-source-commit")
    args = parser.parse_args()

    fixture_dir = args.fixture_dir.resolve()
    fixture_dir.mkdir(parents=True, exist_ok=True)
    pages = _mapping(args.page)
    missing = sorted(set(PAGES) - set(pages))
    if missing:
        parser.error(f"missing pages: {', '.join(missing)}")
    config = load_frozen_config()
    ohlcv_path = args.ohlcv.resolve() if args.ohlcv else fixture_dir / "ohlcv.csv"
    if args.ohlcv is None:
        export_canonical_ohlcv_from_tradingview(pages["CORE"], ohlcv_path, args.data_symbol)
    dataset = LocalCsvProvider(ohlcv_path, strict=True).load()
    if {candle.symbol for candle in dataset.candles} != {args.data_symbol}:
        parser.error("canonical OHLCV symbol must exactly equal --data-symbol")
    start, end = parse_utc(args.comparison_start), parse_utc(args.comparison_end)
    declared_data_start = parse_utc(args.data_start)
    actual_data_start = min(candle.timestamp_open for candle in dataset.candles)
    if actual_data_start != declared_data_start:
        parser.error(f"--data-start {declared_data_start.isoformat()} differs from first OHLCV open {actual_data_start.isoformat()}")
    warmup_bars = sum(candle.timestamp_close < start for candle in dataset.candles)
    core_rows = load_tradingview_page(pages["CORE"], "CORE")
    compared_bars = sum(start <= datetime.fromtimestamp(int(row["time_close"]) / 1000, tz=start.tzinfo) <= end for row in core_rows if row["time_close"] is not None)
    commit = _git_head()
    manifest = GoldenFixtureManifest(
        fixture_name=args.fixture_name,
        pine_symbol_id=args.symbol_id,
        data_symbol=args.data_symbol,
        market_type="USDT_PERPETUAL",
        timeframe="5m",
        mintick=args.mintick,
        config_fingerprint=config.fingerprint,
        pine_source_commit=args.pine_source_commit or commit,
        python_engine_commit=commit,
        data_start=args.data_start,
        comparison_start=args.comparison_start,
        comparison_end=args.comparison_end,
        source_bars=len(dataset.candles),
        warmup_bars=warmup_bars,
        compared_bars=compared_bars,
        tradingview_export_hashes={page: file_sha256(path) for page, path in pages.items()},
        ohlcv_file=_relative(ohlcv_path, fixture_dir),
        ohlcv_file_hash=file_sha256(ohlcv_path),
        page_files={page: _relative(path, fixture_dir) for page, path in pages.items()},
        log_file=_relative(args.pine_log.resolve(), fixture_dir),
        pine_log_hash=file_sha256(args.pine_log.resolve()),
        export_schema_version=SCHEMA_VERSION,
    )
    manifest.validate()
    manifest_path = fixture_dir / "fixture_manifest.json"
    manifest.write(manifest_path)
    normalized = fixture_dir / "normalized"
    export_normalized_golden(manifest_path, normalized)
    print(f"fixture: {manifest.fixture_name}")
    print(f"config fingerprint: {manifest.config_fingerprint}")
    print(f"source/comparison bars: {manifest.source_bars}/{manifest.compared_bars}")
    print(f"manifest: {manifest_path}")
    print(f"normalized: {normalized}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
