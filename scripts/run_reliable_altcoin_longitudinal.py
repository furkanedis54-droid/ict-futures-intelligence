"""Evaluate immutable daily censuses and optional execution-quality evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from data.reliable_universe import (
    evaluate_longitudinal_admission,
    load_reliable_universe_policy,
)


def _atomic_write(path: Path, payload: dict) -> None:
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
    parser.add_argument("--daily-dir", default="data/reliable_universe_census")
    parser.add_argument(
        "--execution-quality",
        default="artifacts/universe/reliable-altcoin-execution-quality-latest.json",
    )
    parser.add_argument(
        "--output",
        default="artifacts/universe/reliable-altcoin-longitudinal-latest.json",
    )
    args = parser.parse_args(argv)
    policy = load_reliable_universe_policy(ROOT / args.policy)
    snapshots = [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((ROOT / args.daily_dir).glob("*.json"))
    ]
    quality_path = ROOT / args.execution_quality
    quality = None
    if quality_path.exists():
        payload = json.loads(quality_path.read_text(encoding="utf-8"))
        if payload.get("schema_version") != 1:
            raise ValueError("unsupported execution-quality schema")
        if payload.get("authority") != "OBSERVATION_ONLY":
            raise ValueError("unsafe execution-quality authority")
        quality = payload.get("symbols")
        if not isinstance(quality, dict):
            raise ValueError("execution-quality symbols must be an object")
    report = evaluate_longitudinal_admission(
        snapshots, policy=policy, execution_quality=quality
    )
    _atomic_write(ROOT / args.output, report)
    print(json.dumps({
        "status": report["status"],
        "window": report["window"],
        "counts": report["counts"],
        "authority": report["authority"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
