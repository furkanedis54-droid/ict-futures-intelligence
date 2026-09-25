"""Materialize the frozen EXP-0040 100-symbol funding cohort without outcomes."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import sys
import time
from urllib.error import HTTPError, URLError

try:
    from scripts.register_exp0038_funding_cohort import (
        audit_csv,
        fetch_funding_between,
        iso,
        parse_utc,
        sha256,
        write_csv,
    )
except ModuleNotFoundError:
    from register_exp0038_funding_cohort import (
        audit_csv,
        fetch_funding_between,
        iso,
        parse_utc,
        sha256,
        write_csv,
    )


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/EXP-0040-mi01-mechanism-identity-charter"
CONTRACT_PATH = EXPERIMENT / "funding_cohort_v1.json"
DEFAULT_MANIFEST = EXPERIMENT / "funding_cohort_manifest_v1.json"
DEFAULT_DATA_DIR = ROOT / "data/exp0040_usdm_funding_100_v1"


def _population(contract: dict) -> tuple[list[str], list[str]]:
    source = contract["population_source"]
    path = ROOT / source["path"]
    if sha256(path) != source["sha256"]:
        raise ValueError("population contract hash mismatch")
    value = json.loads(path.read_text(encoding="utf-8"))
    development = value["development_symbols"]
    held_out = value["held_out_symbols"]
    if len(development) != source["development_symbols"] or len(held_out) != source["held_out_symbols"]:
        raise ValueError("population counts differ from funding registration")
    if set(development) & set(held_out):
        raise ValueError("funding partitions overlap")
    return development, held_out


def materialize(contract: dict, data_dir: Path) -> dict:
    development, held_out = _population(contract)
    windows = contract["windows"]
    starts = {
        "DEVELOPMENT": parse_utc(windows["development_start_utc"]),
        "HELD_OUT": parse_utc(windows["held_out_start_utc"]),
    }
    end = parse_utc(windows["end_utc"])
    max_gap = int(windows["maximum_boundary_or_internal_gap_hours"])
    ordered = [(symbol, "DEVELOPMENT") for symbol in development] + [
        (symbol, "HELD_OUT") for symbol in held_out
    ]
    datasets = {}
    reused = 0
    for index, (symbol, partition) in enumerate(ordered, 1):
        start = starts[partition]
        output = data_dir / f"{symbol.lower()}_funding.csv"
        if output.is_file():
            existing = audit_csv(output, start, end, max_gap)
            if existing["valid"]:
                datasets[symbol] = {"partition": partition, **existing}
                reused += 1
                print(f"[{index:03d}/100] {symbol}: reused {existing['rows']} valid rows", flush=True)
                continue
        rows = fetch_funding_between(symbol, start, end)
        temporary = output.with_suffix(".csv.tmp")
        write_csv(rows, temporary)
        audit = audit_csv(temporary, start, end, max_gap)
        if not audit["valid"]:
            temporary.unlink(missing_ok=True)
            raise RuntimeError(f"funding quality gate failed for {symbol}: {audit}")
        os.replace(temporary, output)
        datasets[symbol] = {"partition": partition, **audit_csv(output, start, end, max_gap)}
        print(f"[{index:03d}/100] {symbol}: downloaded {datasets[symbol]['rows']} valid rows", flush=True)
        time.sleep(0.20)
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0040",
        "cohort_id": contract["contract_id"],
        "status": "MATERIALIZED_VALID",
        "authority": "RESEARCH_DATA_ONLY",
        "materialized_at": iso(datetime.now(timezone.utc)),
        "contract_path": CONTRACT_PATH.relative_to(ROOT).as_posix(),
        "contract_sha256": sha256(CONTRACT_PATH),
        "venue": contract["venue"],
        "windows": windows,
        "selection": {
            "development_symbols": development,
            "held_out_symbols": held_out,
            "all_symbols": development + held_out,
        },
        "datasets": datasets,
        "summary": {
            "symbols": len(datasets),
            "rows": sum(item["rows"] for item in datasets.values()),
            "reused_valid_files": reused,
            "downloaded_files": len(datasets) - reused,
        },
        "outcomes_computed": False,
        "strategy_decisions_changed": False,
        "forward_shadow_changed": False,
        "production_authorized": False,
        "live_order_authorized": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    args = parser.parse_args(argv)
    for path in (args.data_dir, args.manifest):
        try:
            path.resolve().relative_to(ROOT.resolve())
        except ValueError:
            parser.error("outputs must remain inside the repository")
    if args.manifest.exists():
        parser.error("manifest already exists; funding cohort is immutable")
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    try:
        manifest = materialize(contract, args.data_dir)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, RuntimeError) as exc:
        print(f"funding acquisition failed: {exc}", file=sys.stderr)
        return 1
    temporary = args.manifest.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, args.manifest)
    print(f"wrote immutable manifest to {args.manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
