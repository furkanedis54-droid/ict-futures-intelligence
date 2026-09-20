"""Register a nested 100-symbol forward cohort without rewriting EXP-0022B."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen

from fetch_binance_data import fetch_klines, write_csv


COHORT_ID = "EXP-0022C-FORWARD-100-V1"
BASE_MANIFEST = "experiments/EXP-0022B-expanded-forward-cohort/manifest.json"
TARGET_SIZE = 100
MIN_LISTING_DAYS = 730
STABLE_BASE_ASSETS = {
    "BUSD", "DAI", "FDUSD", "PAX", "PYUSD", "TUSD", "USDC", "USDD",
    "USDE", "USDP", "USDS", "USD1", "UST", "USTC",
}


def _read_json(url: str) -> object:
    request = Request(url, headers={"User-Agent": "ict-forward-research/1.0"})
    with urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _eligible_contracts(registered_at: datetime) -> list[dict]:
    exchange = _read_json("https://fapi.binance.com/fapi/v1/exchangeInfo")
    tickers = _read_json("https://fapi.binance.com/fapi/v1/ticker/24hr")
    volume = {
        str(item["symbol"]): float(item.get("quoteVolume", 0.0))
        for item in tickers
    }
    cutoff_ms = int(
        (registered_at - timedelta(days=MIN_LISTING_DAYS)).timestamp() * 1000
    )
    eligible = []
    for contract in exchange["symbols"]:
        base = str(contract.get("baseAsset", "")).upper()
        if not (
            contract.get("status") == "TRADING"
            and contract.get("quoteAsset") == "USDT"
            and contract.get("contractType") == "PERPETUAL"
            and int(contract.get("onboardDate", 0)) <= cutoff_ms
            and base not in STABLE_BASE_ASSETS
        ):
            continue
        item = dict(contract)
        item["quote_volume"] = volume.get(str(contract["symbol"]), 0.0)
        eligible.append(item)
    return sorted(
        eligible,
        key=lambda item: (-item["quote_volume"], str(item["symbol"])),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=731)
    parser.add_argument("--data-dir", default="data/exp0022c_forward_extension_40")
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0022C-capacity-gated-forward-100/manifest.json",
    )
    parser.add_argument(
        "--selection-only",
        action="store_true",
        help="Print the immutable candidate selection without downloading data.",
    )
    args = parser.parse_args(argv)
    if args.days < 731:
        parser.error("EXP-0022C requires at least 731 seed days")
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    if manifest_path.exists():
        parser.error("manifest already exists; cohort membership is immutable")

    registered_at = datetime.now(timezone.utc)
    base_path = root / BASE_MANIFEST
    base_manifest = json.loads(base_path.read_text(encoding="utf-8"))
    base_symbols = list(
        base_manifest["selection"]["symbols_in_registration_rank_order"]
    )
    if len(base_symbols) != 60 or len(set(base_symbols)) != 60:
        raise RuntimeError("EXP-0022B base cohort is not the expected immutable 60")

    eligible = _eligible_contracts(registered_at)
    by_symbol = {str(item["symbol"]): item for item in eligible}
    unavailable = sorted(set(base_symbols).difference(by_symbol))
    if unavailable:
        raise RuntimeError(
            "base cohort is no longer eligible; do not silently change membership: "
            + ",".join(unavailable)
        )
    extension = [
        str(item["symbol"])
        for item in eligible
        if item["symbol"] not in set(base_symbols)
    ][: TARGET_SIZE - len(base_symbols)]
    if len(extension) != TARGET_SIZE - len(base_symbols):
        raise RuntimeError("insufficient eligible contracts for the 100-symbol cohort")
    symbols = base_symbols + extension
    selection = {
        "cohort_id": COHORT_ID,
        "registered_at": registered_at.isoformat().replace("+00:00", "Z"),
        "base_symbols": base_symbols,
        "extension_symbols": extension,
        "symbols": symbols,
    }
    if args.selection_only:
        print(json.dumps(selection, indent=2))
        return 0

    datasets = dict(base_manifest["datasets"])
    data_dir = root / args.data_dir
    for index, symbol in enumerate(extension, start=1):
        output = data_dir / f"{symbol.lower()}_usdm_1h.csv"
        rows = fetch_klines(
            symbol, "1h", args.days, market="usdm", now=registered_at
        )
        if len(rows) < 17_000:
            raise RuntimeError(f"insufficient 1H history for {symbol}: {len(rows)}")
        write_csv(rows, output, "1h")
        datasets[symbol] = {
            "path": output.relative_to(root).as_posix(),
            "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
            "closed_bars": len(rows),
            "seed_source": "EXP-0022C_EXTENSION_DOWNLOAD",
        }
        print(f"[{index:02d}/{len(extension)}] {symbol}: {len(rows)} closed bars", flush=True)

    snapshot = {}
    for rank, symbol in enumerate(symbols, start=1):
        contract = by_symbol[symbol]
        snapshot[symbol] = {
            "cohort_rank": rank,
            "source": "EXP-0022B_CORE" if symbol in set(base_symbols) else "EXP-0022C_EXTENSION",
            "base_asset": contract.get("baseAsset"),
            "onboard_date_ms": contract.get("onboardDate"),
            "registration_24h_quote_volume": str(contract["quote_volume"]),
        }
        if symbol in base_manifest["datasets"]:
            datasets[symbol] = dict(base_manifest["datasets"][symbol])
            datasets[symbol]["seed_source"] = "REUSED_IMMUTABLE_EXP0022B"

    manifest = {
        "schema_version": 1,
        "experiment_id": "EXP-0022C",
        "cohort_id": COHORT_ID,
        "status": "REGISTERED_FORWARD_COLLECTION",
        "registered_at": selection["registered_at"],
        "authority": "OBSERVATION_ONLY",
        "venue": "BINANCE_USD_M_FUTURES",
        "timeframe": "1h",
        "parent_cohort_manifest": BASE_MANIFEST,
        "selection": {
            "method": (
                "Immutable EXP-0022B 60-symbol core plus the next 40 highest "
                "registration-time 24h quote-volume TRADING USDT perpetuals "
                "listed at least 730 days; stablecoin base assets excluded."
            ),
            "ranking_snapshot_at": selection["registered_at"],
            "membership_is_fixed": True,
            "nested_core_symbols": base_symbols,
            "extension_symbols": extension,
            "symbols_in_registration_rank_order": symbols,
            "snapshot": snapshot,
            "limitation": (
                "The nested current-contract cohort has survivorship and "
                "registration-day liquidity-ranking limitations; it supports "
                "forward operations, not historical edge claims."
            ),
        },
        "capacity_gate": {
            "new_fvg_prefilter_enabled": True,
            "indexed_structure_and_sweep_detection": True,
            "maximum_projected_serial_full_scan_seconds": 40.0,
            "maximum_confirmation_quote_age_seconds": 60.0,
        },
        "seed_window": {
            "requested_days": args.days,
            "download_now_utc": selection["registered_at"],
            "closed_bars_only": True,
            "core_seed_reused_without_mutation": True,
        },
        "datasets": datasets,
        "strategy_policy": "unchanged-exp0022-frozen-htf-model",
        "decision_rule": (
            "The 60-symbol core and 40-symbol extension must be reported both "
            "jointly and separately. No threshold changes follow observed outcomes."
        ),
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote immutable cohort manifest to {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
