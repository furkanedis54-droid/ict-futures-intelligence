"""Scheduled wrapper that records census success/failure atomically."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import traceback

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from run_reliable_altcoin_census import main as run_census
from run_reliable_altcoin_longitudinal import main as run_longitudinal


ROOT = Path(__file__).resolve().parents[1]
STATUS = ROOT / "artifacts/universe/reliable-altcoin-census-task-status.json"


def _write_status(payload: dict) -> None:
    STATUS.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATUS.with_suffix(STATUS.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    temporary.replace(STATUS)


def main() -> int:
    started_at = datetime.now(timezone.utc)
    try:
        result = run_census([])
        if result == 0:
            result = run_longitudinal([])
    except Exception as exc:
        _write_status({
            "schema_version": 1,
            "status": "FAILED",
            "started_at": started_at.isoformat(),
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback_tail": traceback.format_exc().splitlines()[-8:],
            "authority": "OBSERVATION_ONLY",
            "real_order_submission": False,
        })
        return 1
    _write_status({
        "schema_version": 1,
        "status": "COMPLETE",
        "started_at": started_at.isoformat(),
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "exit_code": result,
        "authority": "OBSERVATION_ONLY",
        "real_order_submission": False,
    })
    return result


if __name__ == "__main__":
    raise SystemExit(main())
