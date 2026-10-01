"""Compare frozen local/VPS staging evidence without authorizing cutover."""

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

from data.vps_staging_comparison import evaluate_staging_comparison


DEFAULT_CONFIG = ROOT / "configs/operations/vps_staging_comparison_v1.json"


def load_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    # Trigger the complete policy validation with deliberately invalid evidence.
    evaluate_staging_comparison(
        local={},
        vps={},
        authority_flags=_authority_flags(payload),
        policy=payload,
        generated_at=datetime.now(timezone.utc),
    )
    return payload


def build_report(config: dict[str, Any]) -> dict[str, Any]:
    local = json.loads(_resolve(config["local_evidence_path"]).read_text(encoding="utf-8"))
    vps = json.loads(_resolve(config["vps_evidence_path"]).read_text(encoding="utf-8"))
    return evaluate_staging_comparison(
        local=local,
        vps=vps,
        authority_flags=_authority_flags(config),
        policy=config,
        generated_at=datetime.now(timezone.utc),
    )


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def _resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _authority_flags(config: dict[str, Any]) -> dict[str, bool]:
    return {
        field: config.get(field)
        for field in (
            "cutover_authorized",
            "canonical_role_changed",
            "service_stop_authorized",
            "data_migration_authorized",
            "strategy_decisions_changed",
            "paper_orders",
            "real_orders",
        )
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    args = parser.parse_args(argv)
    config = load_config(_resolve(args.config))
    try:
        report = build_report(config)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        report = {
            "schema_version": 1,
            "policy_version": "vps-staging-comparison-v1",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "status": "EVIDENCE_INVALID",
            "error": type(exc).__name__,
            "authority": {
                "cutover_authorized": False,
                "canonical_role_changed": False,
                "service_stop_authorized": False,
                "data_migration_authorized": False,
                "strategy_decisions_changed": False,
                "paper_orders": False,
                "real_orders": False,
            },
        }
    write_report(_resolve(config["output_path"]), report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "READY_FOR_CUTOVER_REVIEW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
