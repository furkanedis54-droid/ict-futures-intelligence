"""Materialize the preregistered EXP-0022B forward-shadow cohort.

The symbol list is intentionally fixed in source.  Re-running this script can
refresh neither membership nor selection rank; it only downloads the common
causal 1H seed window and writes its hashes to a new manifest.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen

from fetch_binance_data import fetch_klines, write_csv


COHORT_ID = "EXP-0022B-FORWARD-60-V1"
REGISTERED_AT = "2026-09-20T05:21:16Z"
SYMBOLS = (
    "ETHUSDT", "BTCUSDT", "ZECUSDT", "SOLUSDT", "XRPUSDT", "ONEUSDT",
    "ENAUSDT", "DOGEUSDT", "UNIUSDT", "NEARUSDT", "SUIUSDT", "AVAXUSDT",
    "1000PEPEUSDT", "GUSDT", "BNBUSDT", "FILUSDT", "ADAUSDT", "ARUSDT",
    "TAOUSDT", "INJUSDT", "ARBUSDT", "ONDOUSDT", "WLDUSDT", "LINKUSDT",
    "CELRUSDT", "LSKUSDT", "AAVEUSDT", "LTCUSDT", "XLMUSDT", "BCHUSDT",
    "APTUSDT", "STRKUSDT", "XTZUSDT", "SYNUSDT", "DASHUSDT", "XMRUSDT",
    "DOTUSDT", "HBARUSDT", "1000SHIBUSDT", "OPUSDT", "FETUSDT", "ETCUSDT",
    "TRXUSDT", "JTOUSDT", "COTIUSDT", "CRVUSDT", "TIAUSDT", "ICPUSDT",
    "JUPUSDT", "ETHFIUSDT", "STXUSDT", "SAGAUSDT", "SKLUSDT", "ATOMUSDT",
    "ZENUSDT", "PENDLEUSDT", "ZILUSDT", "WIFUSDT", "1000BONKUSDT", "LDOUSDT",
)
CORE_SYMBOLS = (
    "BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT"
)


def _read_json(url: str) -> object:
    request = Request(url, headers={"User-Agent": "ict-forward-research/1.0"})
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _selection_snapshot() -> dict[str, dict[str, object]]:
    exchange = _read_json("https://fapi.binance.com/fapi/v1/exchangeInfo")
    tickers = _read_json("https://fapi.binance.com/fapi/v1/ticker/24hr")
    contracts = {item["symbol"]: item for item in exchange["symbols"]}
    volumes = {item["symbol"]: item.get("quoteVolume") for item in tickers}
    snapshot: dict[str, dict[str, object]] = {}
    for rank, symbol in enumerate(SYMBOLS, start=1):
        contract = contracts.get(symbol)
        if contract is None:
            raise RuntimeError(f"registered symbol is absent from exchangeInfo: {symbol}")
        if not (
            contract.get("status") == "TRADING"
            and contract.get("quoteAsset") == "USDT"
            and contract.get("contractType") == "PERPETUAL"
        ):
            raise RuntimeError(f"registered contract is no longer eligible: {symbol}")
        snapshot[symbol] = {
            "registration_rank": rank,
            "base_asset": contract.get("baseAsset"),
            "onboard_date_ms": contract.get("onboardDate"),
            "registration_24h_quote_volume": volumes.get(symbol),
        }
    return snapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=731)
    parser.add_argument("--data-dir", default="data/exp0022b_forward_60")
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0022B-expanded-forward-cohort/manifest.json",
    )
    args = parser.parse_args(argv)
    if args.days < 731:
        parser.error("EXP-0022B requires at least 731 seed days")
    manifest_path = Path(args.manifest)
    if manifest_path.exists():
        parser.error("manifest already exists; cohort membership is immutable")

    registered_now = datetime.now(timezone.utc)
    snapshot = _selection_snapshot()
    datasets: dict[str, dict[str, object]] = {}
    data_dir = Path(args.data_dir)
    for index, symbol in enumerate(SYMBOLS, start=1):
        output = data_dir / f"{symbol.lower()}_usdm_1h.csv"
        rows = fetch_klines(symbol, "1h", args.days, market="usdm", now=registered_now)
        if len(rows) < 17_000:
            raise RuntimeError(f"insufficient 1H history for {symbol}: {len(rows)}")
        write_csv(rows, output, "1h")
        datasets[symbol] = {
            "path": output.as_posix(),
            "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "closed_bars": len(rows),
        }
        print(f"[{index:02d}/{len(SYMBOLS)}] {symbol}: {len(rows)} closed bars", flush=True)

    manifest = {
        "schema_version": 1,
        "experiment_id": "EXP-0022B",
        "cohort_id": COHORT_ID,
        "status": "REGISTERED_FORWARD_COLLECTION",
        "registered_at": REGISTERED_AT,
        "materialized_at": registered_now.isoformat().replace("+00:00", "Z"),
        "authority": "OBSERVATION_ONLY",
        "venue": "BINANCE_USD_M_FUTURES",
        "timeframe": "1h",
        "selection": {
            "method": "Top 60 current 24h quote-volume contracts among TRADING USDT PERPETUAL contracts listed at least 730 days; stablecoin base assets excluded.",
            "ranking_snapshot_at": REGISTERED_AT,
            "membership_is_fixed": True,
            "core_symbols_preserved": list(CORE_SYMBOLS),
            "symbols_in_registration_rank_order": list(SYMBOLS),
            "limitation": "A current-contract cohort has survivorship and one-day liquidity-ranking limitations; it supports forward operational collection, not historical portfolio edge claims.",
            "snapshot": snapshot,
        },
        "seed_window": {
            "requested_days": args.days,
            "download_now_utc": registered_now.isoformat().replace("+00:00", "Z"),
            "closed_bars_only": True,
        },
        "datasets": datasets,
        "strategy_policy": "unchanged-exp0022-frozen-htf-model",
        "decision_rule": "No membership or threshold changes after forward outcomes are observed. Step 16 remains gated by Step 15.",
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"wrote immutable cohort manifest to {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
