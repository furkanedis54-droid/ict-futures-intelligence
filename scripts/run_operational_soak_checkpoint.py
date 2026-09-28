"""Build a read-only trend checkpoint from append-only soak attestations."""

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

from adapters.operational_soak_trend import (
    POLICY_VERSION,
    SoakTrendPolicy,
    build_soak_trend_report,
    load_attestations,
)


def _resolve(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def load_policy(root: Path, path: Path) -> tuple[SoakTrendPolicy, dict[str, Path], Path]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("policy_version") != POLICY_VERSION:
        raise ValueError("unexpected operational soak policy_version")
    if payload.get("authority") != "READ_ONLY_OBSERVATION_AUDIT":
        raise ValueError("operational soak authority must be read-only")
    for field in (
        "off_host_dead_man_configured",
        "changes_strategy_decisions",
        "changes_restart_decisions",
        "real_order_submission",
    ):
        if payload.get(field) is not False:
            raise ValueError(f"{field} must remain false")
    policy = SoakTrendPolicy(
        minimum_span_seconds=int(payload["minimum_span_seconds"]),
        minimum_samples_per_collector=int(payload["minimum_samples_per_collector"]),
        minimum_same_process_deltas=int(payload["minimum_same_process_deltas"]),
        maximum_attestation_gap_seconds=int(payload["maximum_attestation_gap_seconds"]),
        rss_growth_warning_bytes_per_day=float(
            payload["rss_growth_warning_bytes_per_day"]
        ),
        handle_growth_warning_per_day=float(payload["handle_growth_warning_per_day"]),
        clock_offset_warning_seconds=float(payload["clock_offset_warning_seconds"]),
    )
    sources = {
        str(name): _resolve(root, str(value))
        for name, value in payload["sources"].items()
    }
    return policy, sources, _resolve(root, payload["report_path"])


def build_checkpoint(root: Path, config_path: Path, *, now: datetime) -> dict[str, Any]:
    policy, source_paths, _report_path = load_policy(root, config_path)
    sources = {name: load_attestations(path) for name, path in source_paths.items()}
    return build_soak_trend_report(sources, policy=policy, now=now)


def write_checkpoint(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config", default="configs/operations/operational_soak_trend_v1.json"
    )
    args = parser.parse_args()
    config_path = _resolve(ROOT, args.config)
    _policy, _sources, report_path = load_policy(ROOT, config_path)
    report = build_checkpoint(ROOT, config_path, now=datetime.now(timezone.utc))
    write_checkpoint(report_path, report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 1 if report["status"] == "WARNING" else 0


if __name__ == "__main__":
    raise SystemExit(main())
