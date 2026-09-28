"""Write a point-in-time, observation-only reliable-altcoin discovery census."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from adapters.binance_client import fetch_24h_tickers, fetch_usdm_exchange_info
from data.reliable_universe import (
    build_reliable_universe_census,
    load_reliable_universe_policy,
    plan_provisional_extension_shards,
    project_discovery_capacity,
)


def _write_atomic(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--policy",
        default="configs/operations/reliable_altcoin_discovery_v1.json",
    )
    parser.add_argument(
        "--core-manifest",
        default="experiments/EXP-0022C-capacity-gated-forward-100/manifest.json",
    )
    parser.add_argument(
        "--output",
        default="artifacts/universe/reliable-altcoin-census-latest.json",
    )
    parser.add_argument(
        "--daily-dir",
        default="data/reliable_universe_census",
        help="Immutable first observation for each UTC day",
    )
    parser.add_argument(
        "--shard-plan-output",
        default="artifacts/universe/reliable-altcoin-shard-plan-latest.json",
    )
    args = parser.parse_args(argv)
    policy = load_reliable_universe_policy(ROOT / args.policy)
    core_manifest = json.loads((ROOT / args.core_manifest).read_text(encoding="utf-8"))
    core = core_manifest["selection"]["symbols_in_registration_rank_order"]
    census = build_reliable_universe_census(
        exchange_info=fetch_usdm_exchange_info(timeout=30.0),
        tickers=fetch_24h_tickers(timeout=30.0),
        observed_at=datetime.now(timezone.utc),
        core_symbols=core,
        policy=policy,
    )
    resilience = json.loads(
        (ROOT / "configs/operations/htf_public_request_resilience_v1.json").read_text(
            encoding="utf-8"
        )
    )
    census["capacity_projection"] = project_discovery_capacity(
        census,
        request_weight_capacity=int(resilience["request_weight_capacity"]),
    )
    shard_plan = plan_provisional_extension_shards(census)
    output = ROOT / args.output
    _write_atomic(output, census)
    shard_plan_path = ROOT / args.shard_plan_output
    _write_atomic(shard_plan_path, shard_plan)
    daily_path = ROOT / args.daily_dir / f"{census['observed_at'][:10]}.json"
    daily_path.parent.mkdir(parents=True, exist_ok=True)
    daily_created = False
    try:
        with daily_path.open("x", encoding="utf-8") as handle:
            json.dump(census, handle, indent=2)
            handle.write("\n")
        daily_created = True
    except FileExistsError:
        pass
    print(json.dumps({
        "output": str(output.relative_to(ROOT)),
        "daily_snapshot": str(daily_path.relative_to(ROOT)),
        "daily_snapshot_created": daily_created,
        "shard_plan": str(shard_plan_path.relative_to(ROOT)),
        "provisional_shards": [
            {"shard_id": item["shard_id"], "symbol_count": len(item["symbols"])}
            for item in shard_plan["shards"]
        ],
        "observed_at": census["observed_at"],
        "counts": census["counts"],
        "capacity_projection": census["capacity_projection"],
        "missing_core_symbols": census["missing_core_symbols"],
        "authority": census["authority"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
