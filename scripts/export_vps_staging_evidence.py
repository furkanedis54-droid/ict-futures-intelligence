"""Export deterministic local/VPS staging evidence from read-only sources."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data.vps_staging_evidence import build_staging_evidence
from data.vps_staging_window import (
    evaluate_window_continuity,
    runtime_snapshot_from_heartbeats,
)


DEFAULT_CONFIG = ROOT / "configs/operations/vps_staging_evidence_v1.json"


def _resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("timestamp must use UTC")
    return parsed


def _read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _connect_read_only(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(
        f"file:{path.resolve().as_posix()}?mode=ro", uri=True, timeout=30
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    connection.execute("PRAGMA busy_timeout=30000")
    return connection


def _rows(
    connection: sqlite3.Connection,
    sql: str,
    parameters: tuple[Any, ...],
) -> list[dict[str, Any]]:
    return [dict(row) for row in connection.execute(sql, parameters).fetchall()]


def _git_revision() -> str:
    result = subprocess.run(
        ["git", "-c", f"safe.directory={ROOT.as_posix()}", "rev-parse", "HEAD"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip().lower()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fresh(payload: dict[str, Any], now: datetime, maximum_age: int) -> bool:
    generated = _utc(str(payload["generated_at"]))
    age = (now - generated).total_seconds()
    return 0 <= age <= maximum_age


def _verified_backup(
    payload: dict[str, Any], now: datetime, maximum_age: int
) -> bool:
    if not _fresh(payload, now, maximum_age):
        return False
    if not (
        payload.get("schema_version") == 2
        and payload.get("status") == "VERIFIED"
        and payload.get("quick_check") == "ok"
        and payload.get("restore_probe") == "PASS"
    ):
        return False
    path = Path(str(payload.get("backup_path", "")))
    return bool(
        path.is_file()
        and path.stat().st_size == payload.get("size_bytes")
        and _sha256(path) == payload.get("sha256")
    )


def _nested(payload: dict[str, Any], *keys: str, default: Any = None) -> Any:
    current: Any = payload
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key)
    return default if current is None else current


def _health(
    *,
    config: dict[str, Any],
    now: datetime,
    htf: sqlite3.Connection,
    derivatives: sqlite3.Connection,
) -> tuple[dict[str, Any], dict[str, Any]]:
    shadow = _read_json(_resolve(config["shadow_heartbeat_path"]))
    derivative = _read_json(
        _resolve(config["derivatives_supervisor_heartbeat_path"])
    )
    shadow_backup = _read_json(_resolve(config["shadow_backup_status_path"]))
    derivative_backup = _read_json(
        _resolve(config["derivatives_backup_status_path"])
    )
    fresh_seconds = int(config["heartbeat_fresh_seconds"])
    shadow_fresh = _fresh(shadow, now, fresh_seconds)
    derivative_fresh = _fresh(derivative, now, fresh_seconds)

    shadow_requests = _nested(
        shadow, "extended_soak_telemetry", "requests", default={}
    )
    derivative_requests = _nested(
        derivative, "extended_soak_telemetry", "requests", default={}
    )
    offsets = (
        _nested(
            shadow,
            "extended_soak_telemetry",
            "clock",
            "effective_absolute_offset_seconds",
            default=float("inf"),
        ),
        _nested(
            derivative,
            "extended_soak_telemetry",
            "clock",
            "effective_absolute_offset_seconds",
            default=float("inf"),
        ),
    )
    htf_gaps = int(
        htf.execute(
            "SELECT COUNT(*) FROM collector_data_gaps WHERE status<>'RECOVERED'"
        ).fetchone()[0]
    )
    derivative_gaps = int(
        derivatives.execute(
            """SELECT COUNT(*) FROM collection_gap_events detected
               WHERE detected.event_type='DETECTED' AND NOT EXISTS (
                   SELECT 1 FROM collection_gap_events recovered
                   WHERE recovered.family=detected.family
                     AND recovered.symbol=detected.symbol
                     AND recovered.expected_event_at=detected.expected_event_at
                     AND recovered.event_type='RECOVERED'
               )"""
        ).fetchone()[0]
    )
    htf_check = str(htf.execute("PRAGMA quick_check").fetchone()[0])
    derivative_check = str(derivatives.execute("PRAGMA quick_check").fetchone()[0])
    backups_verified = _verified_backup(
        shadow_backup, now, int(config["backup_fresh_seconds"])
    ) and _verified_backup(
        derivative_backup, now, int(config["backup_fresh_seconds"])
    )
    authority_safe = all(
        payload.get(field) is False
        for payload, fields in (
            (shadow, ("real_order_submission", "telegram_mutation")),
            (
                derivative,
                (
                    "real_order_submission",
                    "paper_orders",
                    "strategy_decisions",
                    "telegram_mutation",
                ),
            ),
        )
        for field in fields
    )
    if not authority_safe:
        raise ValueError("runtime authority is unsafe")
    health = {
        "shadow_status": (
            "FRESH"
            if shadow_fresh and _nested(shadow, "panel_health", "status") == "FRESH"
            else "STALE"
        ),
        "strategy_status": (
            "FRESH"
            if shadow_fresh
            and _nested(shadow, "strategy_pipeline_health", "status") == "FRESH"
            else "STALE"
        ),
        "derivatives_status": (
            "FRESH"
            if derivative_fresh
            and _nested(derivative, "sidecar_health", "status") == "FRESH"
            else "STALE"
        ),
        "database_quick_check": (
            "ok" if htf_check == derivative_check == "ok" else "failed"
        ),
        "backup_status": "VERIFIED" if backups_verified else "UNVERIFIED",
        "unresolved_gap_count": htf_gaps + derivative_gaps,
        "http_418_count": int(shadow_requests.get("http_418_count", 0))
        + int(derivative_requests.get("http_418_count", 0)),
        "http_429_count": int(shadow_requests.get("http_429_count", 0))
        + int(derivative_requests.get("http_429_count", 0)),
        "terminal_failure_count": int(
            shadow_requests.get("terminal_failure_count", 0)
        )
        + int(derivative_requests.get("terminal_failure_count", 0)),
        "absolute_clock_offset_seconds": max(float(value) for value in offsets),
    }
    return health, runtime_snapshot_from_heartbeats(shadow, derivative)


def _load_inputs(
    config: dict[str, Any], started: datetime, ended: datetime, now: datetime
) -> dict[str, Any]:
    manifest = _read_json(_resolve(config["cohort_manifest_path"]))
    cohort_id = str(manifest["cohort_id"])
    htf_symbols = tuple(manifest["selection"]["symbols_in_registration_rank_order"])
    excluded = set(config["expected_derivative_ineligible_symbols"])
    derivative_symbols = tuple(symbol for symbol in htf_symbols if symbol not in excluded)
    htf_path = _resolve(config["htf_database_path"])
    derivative_path = _resolve(config["derivatives_database_path"])
    with _connect_read_only(htf_path) as htf, _connect_read_only(
        derivative_path
    ) as derivatives:
        htf.execute("BEGIN")
        derivatives.execute("BEGIN")
        common = (cohort_id, started.isoformat(), ended.isoformat())
        market = _rows(
            htf,
            """SELECT symbol,event_time,previous_close,close,return_fraction,
                      quality,policy_version
               FROM portfolio_return_observations
               WHERE cohort_id=? AND timeframe='1h'
                 AND event_time>? AND event_time<=?
               ORDER BY event_time,symbol""",
            common,
        )
        strategy = _rows(
            htf,
            """SELECT symbol,event_time,quality,status,reason_code,
                      active_candidate_count,new_entry_gap_count,
                      generated_signal_count,error_type,strategy_policy_version,
                      policy_version
               FROM htf_strategy_evaluations
               WHERE cohort_id=? AND timeframe='1h'
                 AND event_time>? AND event_time<=?
               ORDER BY event_time,symbol""",
            common,
        )
        derivative_end = ended + timedelta(
            seconds=int(config["derivatives_interval_seconds"])
        )
        derivative_common = (started.isoformat(), ended.isoformat())
        klines = _rows(
            derivatives,
            """SELECT symbol,event_at,open,high,low,close,base_volume,
                      quote_volume,trade_count,taker_buy_base,taker_buy_quote,
                      quality,fact_sha256
               FROM perpetual_klines_5m
               WHERE event_at>? AND event_at<=?
               ORDER BY event_at,symbol""",
            derivative_common,
        )
        oi = _rows(
            derivatives,
            """SELECT symbol,event_at,contracts,quote_value,quality,fact_sha256
               FROM open_interest_5m
               WHERE event_at>? AND event_at<=?
               ORDER BY event_at,symbol""",
            (
                (
                    started
                    + timedelta(seconds=int(config["derivatives_interval_seconds"]))
                ).isoformat(),
                derivative_end.isoformat(),
            ),
        )
        health, runtime = _health(
            config=config, now=now, htf=htf, derivatives=derivatives
        )
    return {
        "htf_symbols": htf_symbols,
        "derivative_symbols": derivative_symbols,
        "htf_market_rows": market,
        "strategy_rows": strategy,
        "derivative_kline_rows": klines,
        "derivative_oi_rows": oi,
        "health": health,
        "runtime": runtime,
    }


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
    parser.add_argument(
        "--role", required=True, choices=("LOCAL_CANONICAL", "VPS_NON_CANONICAL")
    )
    parser.add_argument("--host-id", default=socket.gethostname())
    parser.add_argument("--window-start", required=True)
    parser.add_argument("--window-end", required=True)
    parser.add_argument("--output")
    args = parser.parse_args(argv)
    config = _read_json(_resolve(args.config))
    now = datetime.now(timezone.utc)
    output = _resolve(
        args.output
        or config[
            "local_output_path"
            if args.role == "LOCAL_CANONICAL"
            else "vps_output_path"
        ]
    )
    try:
        started = _utc(args.window_start)
        ended = _utc(args.window_end)
        revision = _git_revision()
        inputs = _load_inputs(config, started, ended, now)
        runtime = inputs.pop("runtime")
        window_policy = _read_json(_resolve(config["staging_window_policy_path"]))
        attestation = _read_json(
            _resolve(
                config[
                    "local_start_attestation_path"
                    if args.role == "LOCAL_CANONICAL"
                    else "vps_start_attestation_path"
                ]
            )
        )
        continuity = evaluate_window_continuity(
            attestation=attestation,
            role=args.role,
            host_id=args.host_id,
            revision=revision,
            window_started_at=started,
            window_ended_at=ended,
            current_runtime=runtime,
            policy=window_policy,
        )
        if not continuity["safe"]:
            raise ValueError("staging-window continuity check failed")
        deltas = continuity["request_counter_deltas"]
        inputs["health"].update(
            {
                "http_418_count": deltas["shadow"]["http_418_count"]
                + deltas["derivatives"]["http_418_count"],
                "http_429_count": deltas["shadow"]["http_429_count"]
                + deltas["derivatives"]["http_429_count"],
                "terminal_failure_count": deltas["shadow"]["terminal_failure_count"]
                + deltas["derivatives"]["terminal_failure_count"],
            }
        )
        evidence = build_staging_evidence(
            role=args.role,
            host_id=args.host_id,
            revision=revision,
            window_started_at=started,
            window_ended_at=ended,
            policy=config,
            generated_at=now,
            **inputs,
        )
        evidence["window_attestation"] = {
            "attestation_sha256": continuity["attestation_sha256"],
            "process_identity_continuous": continuity[
                "process_identity_continuous"
            ],
            "restart_counts_continuous": continuity[
                "restart_counts_continuous"
            ],
            "request_counters_monotonic": continuity[
                "request_counters_monotonic"
            ],
        }
        _write(output, evidence)
        print(json.dumps(evidence, indent=2, sort_keys=True))
        return 0
    except (OSError, KeyError, TypeError, ValueError, sqlite3.Error, subprocess.SubprocessError) as exc:
        failure = {
            "schema_version": 1,
            "policy_version": "vps-staging-evidence-v1",
            "generated_at": now.isoformat(),
            "status": "EVIDENCE_EXPORT_BLOCKED",
            "error": type(exc).__name__,
            "reason": str(exc),
            "authority": {
                "observation_only": True,
                "canonical_write": False,
                "paper_orders": False,
                "real_orders": False,
                "strategy_decisions_changed": False,
            },
        }
        _write(output, failure)
        print(json.dumps(failure, indent=2, sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
