"""Run the frozen Phase 5C offline harness on canonical local 5m CSV data."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Callable, TypeVar

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from research.scalper import ScalperResearchEngine, load_frozen_config
from research.scalper.data import LocalCsvProvider, partition_by_symbol
from research.scalper.reporting import export_run


T = TypeVar("T")


def _symbol_mapping(values: list[str], cast: Callable[[str], T]) -> dict[str, T]:
    parsed: dict[str, T] = {}
    for value in values:
        if "=" not in value:
            raise argparse.ArgumentTypeError("mapping must be SYMBOL=VALUE")
        symbol, raw = value.split("=", 1)
        parsed[symbol.strip()] = cast(raw.strip())
    return parsed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="canonical CSV file or directory")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tick-size", action="append", default=[], metavar="SYMBOL=VALUE", help="required exchange tick size; repeat per symbol")
    parser.add_argument("--pine-symbol-id", action="append", default=[], metavar="SYMBOL=TICKERID", help="optional syminfo.tickerid mapping required for exact plan-ID parity")
    args = parser.parse_args()
    config = load_frozen_config()
    dataset = LocalCsvProvider(args.data, strict=True).load()
    grouped = partition_by_symbol(dataset.candles)
    ticks = _symbol_mapping(args.tick_size, float)
    pine_ids = _symbol_mapping(args.pine_symbol_id, str)
    missing = sorted(set(grouped) - set(ticks))
    if missing:
        parser.error(f"missing --tick-size for {', '.join(missing)}")
    results = [ScalperResearchEngine(config, symbol=symbol, tick_size=ticks[symbol], identity_symbol=pine_ids.get(symbol, symbol)).run(rows) for symbol, rows in grouped.items()]
    report = export_run(args.output, dataset, config, results, provider="LOCAL_CANONICAL_CSV", root=ROOT, tick_sizes=ticks, pine_symbol_ids={symbol: str(pine_ids.get(symbol, symbol)) for symbol in grouped})
    manifest = report["manifest"]
    print(f"config fingerprint: {config.fingerprint}")
    print(f"dataset fingerprint: {manifest['dataset_fingerprint']}")
    print(f"coverage: {manifest['symbols']} {manifest['start_utc']} -> {manifest['end_utc']}")
    print(f"parity status: {report['parity']['status']}")
    print(f"output directory: {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
