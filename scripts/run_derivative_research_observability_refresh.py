"""Refresh derivative regime and maturity evidence without research authority."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for path in (ROOT, SRC):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from adapters.process_lock import SingleInstanceLock
from scripts.run_derivative_data_maturity_review import (
    build_report as build_maturity_report,
    load_config as load_maturity_config,
    write_report as write_maturity_report,
)
from scripts.run_derivative_regime_summary import (
    build_report as build_regime_report,
    load_config as load_regime_config,
    write_report as write_regime_report,
)


DEFAULT_CONFIG = (
    ROOT
    / "configs"
    / "operations"
    / "derivative_research_observability_refresh_v1.json"
)
POLICY_VERSION = "derivative-research-observability-refresh-v1"
FALSE_FIELDS = (
    "annotation_authorized",
    "outcomes_read",
    "strategy_decisions_changed",
    "runtime_changed",
    "paper_orders",
    "real_orders",
)


def _resolve(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def _append_event(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n")


def load_policy(root: Path, path: Path) -> dict[str, Any]:
    policy = json.loads(path.read_text(encoding="utf-8"))
    if policy.get("schema_version") != 1:
        raise ValueError("unexpected refresh schema_version")
    if policy.get("policy_version") != POLICY_VERSION:
        raise ValueError("unexpected refresh policy_version")
    if policy.get("authority") != "READ_ONLY_RESEARCH_OBSERVABILITY":
        raise ValueError("refresh authority must remain observation only")
    for field in FALSE_FIELDS:
        if policy.get(field) is not False:
            raise ValueError(f"{field} must be false")
    resolved = {
        **policy,
        "regime_config_path": _resolve(root, policy["regime_config_path"]),
        "maturity_config_path": _resolve(root, policy["maturity_config_path"]),
        "heartbeat_path": _resolve(root, policy["heartbeat_path"]),
        "event_journal_path": _resolve(root, policy["event_journal_path"]),
        "lock_path": _resolve(root, policy["lock_path"]),
    }
    for field in ("regime_config_path", "maturity_config_path"):
        if not resolved[field].is_file():
            raise FileNotFoundError(resolved[field])
    return resolved


def refresh_once(
    root: Path, policy: dict[str, Any], *, now: datetime
) -> dict[str, Any]:
    """Refresh the two replaceable reports in dependency order."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("refresh timestamp must be timezone-aware")
    now = now.astimezone(timezone.utc)
    steps: dict[str, Any] = {}
    try:
        regime_config = load_regime_config(policy["regime_config_path"])
        regime = build_regime_report(regime_config)
        regime_output = _resolve(root, regime_config["output_path"])
        write_regime_report(regime_output, regime)
        steps["regime"] = {
            "status": "COMPLETE",
            "report_status": regime["status"],
            "cutoff_at": regime["cutoff_at"],
            "output_path": str(regime_output),
        }

        maturity_config = load_maturity_config(policy["maturity_config_path"])
        maturity = build_maturity_report(maturity_config)
        maturity_output = _resolve(root, maturity_config["output_path"])
        write_maturity_report(maturity_output, maturity)
        steps["maturity"] = {
            "status": "COMPLETE",
            "report_status": maturity["status"],
            "generated_at": maturity["generated_at"],
            "output_path": str(maturity_output),
        }
        status = "COMPLETE"
        error = None
    except Exception as exc:
        status = "FAILED"
        error = f"{type(exc).__name__}: {str(exc)[:240]}"

    heartbeat = {
        "schema_version": 1,
        "policy_version": POLICY_VERSION,
        "generated_at": now.isoformat(),
        "status": status,
        "steps": steps,
        "error": error,
        "authority": "READ_ONLY_RESEARCH_OBSERVABILITY",
        "annotation_authorized": False,
        "outcomes_read": False,
        "strategy_decisions_changed": False,
        "runtime_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }
    _atomic_json(policy["heartbeat_path"], heartbeat)
    _append_event(policy["event_journal_path"], heartbeat)
    return heartbeat


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    args = parser.parse_args(argv)
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = ROOT / config_path
    policy = load_policy(ROOT, config_path)
    with SingleInstanceLock(policy["lock_path"]):
        heartbeat = refresh_once(ROOT, policy, now=datetime.now(timezone.utc))
    print(json.dumps(heartbeat, indent=2, sort_keys=True))
    return 0 if heartbeat["status"] == "COMPLETE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
