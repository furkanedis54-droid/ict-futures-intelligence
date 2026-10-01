"""Compare local/VPS prestart proposals without authorizing either start."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data.vps_staging_pair import evaluate_pair_plan


DEFAULT_CONFIG = ROOT / "configs/operations/vps_staging_pair_v1.json"


def _resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    args = parser.parse_args(argv)
    config = _json(_resolve(args.config))
    now = datetime.now(timezone.utc)
    try:
        local_path = _resolve(config["local_proposal_path"])
        vps_path = _resolve(config["vps_proposal_path"])
        missing = [
            role
            for role, path in (
                ("LOCAL_CANONICAL", local_path),
                ("VPS_NON_CANONICAL", vps_path),
            )
            if not path.exists()
        ]
        if missing:
            raise FileNotFoundError(
                "missing host proposals: " + ",".join(missing)
            )
        report = evaluate_pair_plan(
            local=_json(local_path),
            vps=_json(vps_path),
            policy=config,
            generated_at=now,
        )
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        report = {
            "schema_version": 1,
            "policy_version": "vps-staging-pair-v1",
            "generated_at": now.isoformat(),
            "status": "PROPOSAL_MISSING_OR_INVALID",
            "error": type(exc).__name__,
            "reason": str(exc),
            "authority": {
                "observation_only": True,
                "start_attestations_authorized": False,
                "service_start_authorized": False,
                "canonical_role_changed": False,
                "strategy_decisions_changed": False,
                "paper_orders": False,
                "real_orders": False,
            },
        }
    _write(_resolve(config["pair_plan_path"]), report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "READY_FOR_START_ATTESTATION_REVIEW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
