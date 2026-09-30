"""Read-only integrity and warm-up checkpoint for the derivatives sidecar."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
from typing import Any, Iterable, Mapping


POLICY_VERSION = "derivatives-sidecar-readiness-v1"


@dataclass(frozen=True, slots=True)
class ReadinessPolicy:
    authority: str
    cohort_manifest: Path
    cohort_manifest_sha256: str
    database_path: Path
    sidecar_heartbeat_path: Path
    supervisor_heartbeat_path: Path
    supervisor_event_journal_path: Path
    backup_status_path: Path
    report_path: Path
    trend_history_path: Path
    operational_epoch_target_at: datetime
    interval_seconds: int
    expected_cohort_size: int
    expected_eligible_size: int
    expected_ineligible_symbols: tuple[str, ...]
    supervisor_fresh_seconds: int
    supervisor_attestation_max_gap_seconds: int
    sidecar_fresh_seconds: int
    backup_fresh_seconds: int
    storage_baseline_at: datetime
    storage_baseline_logical_bytes: int
    minimum_free_bytes: int
    attestation_24h_required_panels: int
    warmup_30d_required_panels: int
    funding_required_per_symbol: int


def _resolve(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def load_policy(root: Path, path: Path) -> ReadinessPolicy:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("policy_version") != POLICY_VERSION:
        raise ValueError("unexpected readiness policy_version")
    if payload.get("authority") != "READ_ONLY_OBSERVATION_AUDIT":
        raise ValueError("readiness authority must be READ_ONLY_OBSERVATION_AUDIT")
    for forbidden in (
        "strategy_decisions", "telegram_mutation", "paper_orders",
        "real_order_submission", "annotation_authorized",
    ):
        if payload.get(forbidden) is not False:
            raise ValueError(f"{forbidden} must be false")
    policy = ReadinessPolicy(
        authority=payload["authority"],
        cohort_manifest=_resolve(root, payload["cohort_manifest"]),
        cohort_manifest_sha256=payload["cohort_manifest_sha256"],
        database_path=_resolve(root, payload["database_path"]),
        sidecar_heartbeat_path=_resolve(root, payload["sidecar_heartbeat_path"]),
        supervisor_heartbeat_path=_resolve(root, payload["supervisor_heartbeat_path"]),
        supervisor_event_journal_path=_resolve(
            root, payload["supervisor_event_journal_path"]
        ),
        backup_status_path=_resolve(root, payload["backup_status_path"]),
        report_path=_resolve(root, payload["report_path"]),
        trend_history_path=_resolve(root, payload["trend_history_path"]),
        operational_epoch_target_at=_utc(payload["operational_epoch_target_at"]),
        interval_seconds=int(payload["interval_seconds"]),
        expected_cohort_size=int(payload["expected_cohort_size"]),
        expected_eligible_size=int(payload["expected_eligible_size"]),
        expected_ineligible_symbols=tuple(payload["expected_ineligible_symbols"]),
        supervisor_fresh_seconds=int(payload["supervisor_fresh_seconds"]),
        supervisor_attestation_max_gap_seconds=int(
            payload["supervisor_attestation_max_gap_seconds"]
        ),
        sidecar_fresh_seconds=int(payload["sidecar_fresh_seconds"]),
        backup_fresh_seconds=int(payload["backup_fresh_seconds"]),
        storage_baseline_at=_utc(payload["storage_baseline_at"]),
        storage_baseline_logical_bytes=int(payload["storage_baseline_logical_bytes"]),
        minimum_free_bytes=int(payload["minimum_free_bytes"]),
        attestation_24h_required_panels=int(payload["attestation_24h_required_panels"]),
        warmup_30d_required_panels=int(payload["warmup_30d_required_panels"]),
        funding_required_per_symbol=int(payload["funding_required_per_symbol"]),
    )
    if _sha256(policy.cohort_manifest) != policy.cohort_manifest_sha256:
        raise ValueError("cohort manifest hash mismatch")
    numeric = (
        policy.interval_seconds, policy.expected_cohort_size,
        policy.expected_eligible_size, policy.supervisor_fresh_seconds,
        policy.supervisor_attestation_max_gap_seconds,
        policy.sidecar_fresh_seconds, policy.backup_fresh_seconds,
        policy.storage_baseline_logical_bytes, policy.minimum_free_bytes,
        policy.attestation_24h_required_panels,
        policy.warmup_30d_required_panels, policy.funding_required_per_symbol,
    )
    if min(numeric) <= 0:
        raise ValueError("readiness thresholds must be positive")
    if policy.attestation_24h_required_panels * policy.interval_seconds != 86400:
        raise ValueError("24h panel threshold must equal one UTC day")
    expected_oi_warmup = policy.attestation_24h_required_panels * 30 + 12 + 1
    if policy.warmup_30d_required_panels != expected_oi_warmup:
        raise ValueError(
            "OI warmup must include 30d comparison endpoints, the 1h lag, "
            "and the current observation"
        )
    return policy


def expected_targets(
    epoch: datetime, latest: datetime, *, interval_seconds: int
) -> tuple[datetime, ...]:
    if latest < epoch:
        return ()
    count = int((latest - epoch).total_seconds() // interval_seconds) + 1
    return tuple(epoch + timedelta(seconds=index * interval_seconds) for index in range(count))


def panel_continuity(
    *,
    eligible_symbols: set[str],
    epoch: datetime,
    interval_seconds: int,
    kline_rows: Iterable[tuple[str, str, str]],
    oi_rows: Iterable[tuple[str, str, str]],
) -> dict[str, Any]:
    kline: dict[datetime, set[str]] = {}
    oi_by_target: dict[datetime, set[str]] = {}
    kline_quality: dict[datetime, dict[str, str]] = {}
    oi_quality_by_target: dict[datetime, dict[str, str]] = {}
    interval = timedelta(seconds=interval_seconds)
    for symbol, event_at, quality in kline_rows:
        timestamp = _utc(event_at)
        if timestamp >= epoch:
            kline.setdefault(timestamp, set()).add(symbol)
            kline_quality.setdefault(timestamp, {})[symbol] = quality
    for symbol, event_at, quality in oi_rows:
        target = _utc(event_at) - interval
        if target >= epoch:
            oi_by_target.setdefault(target, set()).add(symbol)
            oi_quality_by_target.setdefault(target, {})[symbol] = quality
    common_latest_candidates = []
    if kline:
        common_latest_candidates.append(max(kline))
    if oi_by_target:
        common_latest_candidates.append(max(oi_by_target))
    latest_common = min(common_latest_candidates) if len(common_latest_candidates) == 2 else None
    targets = expected_targets(epoch, latest_common, interval_seconds=interval_seconds) if latest_common else ()
    complete: list[datetime] = []
    live_complete: list[datetime] = []
    missing: list[dict[str, Any]] = []
    non_live: list[dict[str, Any]] = []
    for target in targets:
        missing_kline = sorted(eligible_symbols - kline.get(target, set()))
        missing_oi = sorted(eligible_symbols - oi_by_target.get(target, set()))
        extra_kline = sorted(kline.get(target, set()) - eligible_symbols)
        extra_oi = sorted(oi_by_target.get(target, set()) - eligible_symbols)
        if not (missing_kline or missing_oi or extra_kline or extra_oi):
            complete.append(target)
            non_live_kline = sorted(
                symbol for symbol in eligible_symbols
                if kline_quality.get(target, {}).get(symbol) != "LIVE"
            )
            non_live_oi = sorted(
                symbol for symbol in eligible_symbols
                if oi_quality_by_target.get(target, {}).get(symbol) != "LIVE"
            )
            if not (non_live_kline or non_live_oi):
                live_complete.append(target)
            else:
                non_live.append({
                    "target_event_at": target.isoformat(),
                    "non_live_kline_symbols": non_live_kline,
                    "non_live_oi_symbols": non_live_oi,
                })
        else:
            missing.append({
                "target_event_at": target.isoformat(),
                "missing_kline_symbols": missing_kline,
                "missing_oi_symbols": missing_oi,
                "unexpected_kline_symbols": extra_kline,
                "unexpected_oi_symbols": extra_oi,
            })
    contiguous_prefix = 0
    for target in targets:
        if target not in complete:
            break
        contiguous_prefix += 1
    live_contiguous_suffix = 0
    for target in reversed(targets):
        if target not in live_complete:
            break
        live_contiguous_suffix += 1
    return {
        "epoch_target_at": epoch.isoformat(),
        "latest_common_target_at": latest_common.isoformat() if latest_common else None,
        "expected_panel_count": len(targets),
        "complete_panel_count": len(complete),
        "contiguous_prefix_panel_count": contiguous_prefix,
        "live_complete_panel_count": len(live_complete),
        "live_contiguous_suffix_panel_count": live_contiguous_suffix,
        "missing_or_invalid_panel_count": len(missing),
        "missing_or_invalid_panels": missing[:20],
        "non_live_panel_count": len(non_live),
        "non_live_panels": non_live[:20],
        "all_expected_panels_complete": bool(targets) and not missing,
    }


def readiness_status(
    *, health_ok: bool, attestation_24h_ready: bool,
    warmup_30d_ready: bool, funding_ready: bool,
) -> str:
    if not health_ok:
        return "DEGRADED"
    if not attestation_24h_ready:
        return "COLLECTING_24H_ATTESTATION"
    if not (warmup_30d_ready and funding_ready):
        return "COLLECTING_30D_AND_90_FUNDING_WARMUP"
    return "READY_FOR_CAUSAL_PREFIX_PREFLIGHT"


def _load_json_health(path: Path, *, now: datetime, maximum_age: int) -> dict[str, Any]:
    if not path.exists():
        return {"status": "MISSING", "fresh": False, "age_seconds": None}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        generated = _utc(str(payload["generated_at"]))
        age = max(0.0, (now - generated).total_seconds())
        authority_safe = bool(
            payload.get("real_order_submission") is False
            and payload.get("telegram_mutation") is False
            and payload.get("strategy_decisions") is False
            and payload.get("paper_orders") is False
        )
        return {
            "status": "FRESH" if age <= maximum_age and authority_safe else "STALE",
            "fresh": age <= maximum_age and authority_safe,
            "generated_at": generated.isoformat(),
            "age_seconds": age,
            "authority_safe": authority_safe,
            "extended_soak_telemetry": payload.get(
                "extended_soak_telemetry",
                {
                    "status": "UNAVAILABLE",
                    "reason_codes": ["SUPERVISOR_NOT_YET_DEPLOYED_WITH_TELEMETRY"],
                    "changes_restart_decisions": False,
                    "real_order_submission": False,
                },
            ),
        }
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {"status": "INVALID", "fresh": False, "error": f"{type(exc).__name__}: {exc}"}


def _backup_health(path: Path, *, now: datetime, maximum_age: int) -> dict[str, Any]:
    if not path.exists():
        return {"status": "MISSING", "fresh": False, "verified": False}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        generated = _utc(str(payload["generated_at"]))
        age = max(0.0, (now - generated).total_seconds())
        backup_path = Path(payload["backup_path"])
        exists = backup_path.exists()
        size_matches = exists and backup_path.stat().st_size == int(payload["size_bytes"])
        hash_matches = exists and _sha256(backup_path) == payload["sha256"]
        verified = bool(
            payload.get("schema_version") == 2
            and payload.get("status") == "VERIFIED"
            and payload.get("quick_check") == "ok"
            and payload.get("restore_probe") == "PASS"
            and payload.get("cutoff_attestation_source")
            == "CLOSED_BACKUP_CONTENT_V1"
            and size_matches and hash_matches
        )
        return {
            "status": "FRESH" if verified and age <= maximum_age else "STALE",
            "fresh": verified and age <= maximum_age,
            "verified": verified,
            "generated_at": generated.isoformat(),
            "age_seconds": age,
            "backup_path": str(backup_path),
            "file_exists": exists,
            "size_matches": size_matches,
            "hash_matches": hash_matches,
            "schema_version": payload.get("schema_version"),
            "sha256": payload.get("sha256"),
            "size_bytes": payload.get("size_bytes"),
            "cutoff_attestation_source": payload.get(
                "cutoff_attestation_source"
            ),
            "panel_target_at": payload.get("panel_target_at"),
            "input_cutoff": payload.get("input_cutoff"),
            "eligible_symbol_count": payload.get("eligible_symbol_count"),
            "minimum_contiguous_oi_panels": payload.get(
                "minimum_contiguous_oi_panels"
            ),
            "minimum_candidate_volume_bars": payload.get(
                "minimum_candidate_volume_bars"
            ),
            "minimum_raw_funding_settlements": payload.get(
                "minimum_raw_funding_settlements"
            ),
            "contiguous_live_hours": payload.get("contiguous_live_hours"),
            "unresolved_gaps": payload.get("unresolved_gaps"),
        }
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError) as exc:
        return {"status": "INVALID", "fresh": False, "verified": False, "error": f"{type(exc).__name__}: {exc}"}


def supervisor_event_audit(
    path: Path,
    *,
    epoch: datetime,
    now: datetime,
    maximum_attestation_gap_seconds: int,
) -> dict[str, Any]:
    """Validate durable supervisor continuity without treating restarts as gaps."""
    if not path.exists():
        return {
            "status": "MISSING",
            "healthy": False,
            "event_count": 0,
            "invalid_line_count": 0,
            "authority_violation_count": 0,
            "attestation_continuity_ok": False,
        }
    events: list[dict[str, Any]] = []
    invalid_lines = 0
    authority_violations = 0
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                event = json.loads(line)
                occurred_at = _utc(str(event["occurred_at"]))
                if event.get("schema_version") != 1:
                    raise ValueError("unexpected supervisor event schema")
                authority_safe = bool(
                    event.get("authority") == "OBSERVATION_ONLY"
                    and event.get("strategy_decisions") is False
                    and event.get("telegram_mutation") is False
                    and event.get("real_order_submission") is False
                )
                if not authority_safe:
                    authority_violations += 1
                if occurred_at >= epoch:
                    events.append({**event, "_occurred_at": occurred_at})
            except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                invalid_lines += 1
    events.sort(key=lambda item: item["_occurred_at"])
    attestations = [
        event for event in events if event.get("event_type") == "HEALTH_ATTESTATION"
    ]
    attestation_times = [event["_occurred_at"] for event in attestations]
    attestation_gaps = [
        (current - previous).total_seconds()
        for previous, current in zip(attestation_times, attestation_times[1:])
    ]
    first_attestation_delay = (
        (attestation_times[0] - epoch).total_seconds() if attestation_times else None
    )
    last_attestation_age = (
        max(0.0, (now - attestation_times[-1]).total_seconds())
        if attestation_times else None
    )
    maximum_observed_gap = max(attestation_gaps, default=0.0)
    attestation_continuity_ok = bool(
        attestation_times
        and first_attestation_delay is not None
        and first_attestation_delay <= maximum_attestation_gap_seconds
        and last_attestation_age is not None
        and last_attestation_age <= maximum_attestation_gap_seconds
        and maximum_observed_gap <= maximum_attestation_gap_seconds
    )
    health_changes = [
        event for event in events if event.get("event_type") == "SIDECAR_HEALTH_CHANGED"
    ]
    latest_health_status = None
    if health_changes:
        latest_health_status = health_changes[-1].get("details", {}).get("to_status")
    elif attestations:
        latest_health_status = attestations[-1].get("details", {}).get("health_status")
    health_status_counts: dict[str, int] = {}
    for event in health_changes:
        status = str(event.get("details", {}).get("to_status", "UNKNOWN"))
        health_status_counts[status] = health_status_counts.get(status, 0) + 1
    historical_continuity_ok = attestation_continuity_ok
    current_healthy = bool(
        invalid_lines == 0
        and authority_violations == 0
        and last_attestation_age is not None
        and last_attestation_age <= maximum_attestation_gap_seconds
        and latest_health_status == "FRESH"
    )
    return {
        "status": "HEALTHY" if current_healthy else "DEGRADED",
        "healthy": current_healthy,
        "current_healthy": current_healthy,
        "historical_status": (
            "CONTINUOUS" if historical_continuity_ok else "INCIDENTS_RECORDED"
        ),
        "event_count": len(events),
        "invalid_line_count": invalid_lines,
        "authority_violation_count": authority_violations,
        "session_count": len({event.get("session_id") for event in events}),
        "supervisor_start_count": sum(
            event.get("event_type") == "SUPERVISOR_STARTED" for event in events
        ),
        "child_start_count": sum(
            event.get("event_type") == "CHILD_STARTED" for event in events
        ),
        "restart_request_count": sum(
            event.get("event_type") == "CHILD_RESTART_REQUESTED" for event in events
        ),
        "attestation_count": len(attestations),
        "attestation_continuity_ok": historical_continuity_ok,
        "first_attestation_delay_seconds": first_attestation_delay,
        "last_attestation_age_seconds": last_attestation_age,
        "maximum_attestation_gap_seconds": maximum_observed_gap,
        "allowed_attestation_gap_seconds": maximum_attestation_gap_seconds,
        "latest_health_status": latest_health_status,
        "health_transition_counts": health_status_counts,
        "last_event_at": events[-1]["_occurred_at"].isoformat() if events else None,
    }


def collection_run_health(
    runs: Iterable[Mapping[str, Any]], *, unresolved_gap_count: int
) -> dict[str, Any]:
    """Separate current collector recovery from immutable incident history."""
    ordered = list(runs)
    non_complete = sum(row.get("status") != "COMPLETE" for row in ordered)
    latest_status = ordered[-1].get("status") if ordered else None
    current_healthy = bool(
        latest_status == "COMPLETE" and unresolved_gap_count == 0
    )
    return {
        "current_healthy": current_healthy,
        "latest_status": latest_status,
        "historical_non_complete_count": non_complete,
        "historical_incidents_preserved": non_complete > 0,
    }


def write_checkpoint(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def compact_trend_observation(checkpoint: dict[str, Any]) -> dict[str, Any]:
    continuity = checkpoint["continuity"]
    return {
        "schema_version": 1,
        "generated_at": checkpoint["generated_at"],
        "expected_panel_count": int(continuity["expected_panel_count"]),
        "complete_panel_count": int(continuity["complete_panel_count"]),
        "missing_or_invalid_panel_count": int(
            continuity["missing_or_invalid_panel_count"]
        ),
        "contiguous_prefix_panel_count": int(
            continuity["contiguous_prefix_panel_count"]
        ),
        "live_contiguous_suffix_panel_count": int(
            continuity["live_contiguous_suffix_panel_count"]
        ),
        "minimum_funding_count": int(
            checkpoint["funding_warmup"]["minimum_observed_per_eligible_symbol"]
        ),
        "authority": "READ_ONLY_OBSERVATION_AUDIT",
        "changes_trading_decisions": False,
        "real_order_submission": False,
    }


def append_trend_observation(path: Path, checkpoint: dict[str, Any]) -> bool:
    """Append one idempotent compact checkpoint without rewriting history."""
    observation = compact_trend_observation(checkpoint)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line]
        if lines:
            latest = json.loads(lines[-1])
            if latest.get("generated_at") == observation["generated_at"]:
                return False
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(observation, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    return True


def build_checkpoint(policy: ReadinessPolicy, *, now: datetime) -> dict[str, Any]:
    now = now.astimezone(timezone.utc)
    manifest = json.loads(policy.cohort_manifest.read_text(encoding="utf-8"))
    cohort = tuple(manifest["selection"]["symbols_in_registration_rank_order"])
    connection = sqlite3.connect(
        f"file:{policy.database_path.as_posix()}?mode=ro", uri=True, timeout=30
    )
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA busy_timeout=30000")
        quick_check = str(connection.execute("PRAGMA quick_check").fetchone()[0])
        user_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        page_count = int(connection.execute("PRAGMA page_count").fetchone()[0])
        page_size = int(connection.execute("PRAGMA page_size").fetchone()[0])
        latest_snapshot = connection.execute(
            "SELECT MAX(snapshot_at) FROM instrument_snapshots"
        ).fetchone()[0]
        instrument_rows = connection.execute(
            "SELECT symbol, eligible FROM instrument_snapshots WHERE snapshot_at=?",
            (latest_snapshot,),
        ).fetchall() if latest_snapshot else []
        eligible = {str(row["symbol"]) for row in instrument_rows if row["eligible"]}
        ineligible = {str(row["symbol"]) for row in instrument_rows if not row["eligible"]}
        kline_rows = [tuple(row) for row in connection.execute(
            "SELECT symbol,event_at,quality FROM perpetual_klines_5m WHERE event_at>=?",
            (policy.operational_epoch_target_at.isoformat(),),
        )]
        oi_epoch = policy.operational_epoch_target_at + timedelta(seconds=policy.interval_seconds)
        oi_rows = [tuple(row) for row in connection.execute(
            "SELECT symbol,event_at,quality FROM open_interest_5m WHERE event_at>=?",
            (oi_epoch.isoformat(),),
        )]
        continuity = panel_continuity(
            eligible_symbols=eligible,
            epoch=policy.operational_epoch_target_at,
            interval_seconds=policy.interval_seconds,
            kline_rows=kline_rows,
            oi_rows=oi_rows,
        )
        funding_counts = {
            str(row["symbol"]): int(row["count"])
            for row in connection.execute(
                "SELECT symbol,COUNT(*) AS count FROM funding_settlements GROUP BY symbol"
            )
        }
        minimum_funding = min((funding_counts.get(symbol, 0) for symbol in eligible), default=0)
        unresolved_gaps = int(connection.execute(
            """SELECT COUNT(*) FROM collection_gap_events detected
               WHERE detected.event_type='DETECTED' AND NOT EXISTS (
                   SELECT 1 FROM collection_gap_events recovered
                   WHERE recovered.family=detected.family
                     AND recovered.symbol=detected.symbol
                     AND recovered.expected_event_at=detected.expected_event_at
                     AND recovered.event_type='RECOVERED')"""
        ).fetchone()[0])
        post_epoch_runs = [dict(row) for row in connection.execute(
            """SELECT status,target_event_at,completed_at,run_id
               FROM collection_runs WHERE target_event_at>=?
               ORDER BY target_event_at,completed_at,run_id""",
            (policy.operational_epoch_target_at.isoformat(),),
        )]
    finally:
        connection.close()

    inventory_ok = bool(
        len(cohort) == policy.expected_cohort_size
        and len(eligible) == policy.expected_eligible_size
        and ineligible == set(policy.expected_ineligible_symbols)
        and set(cohort) == eligible | ineligible
    )
    panel_count = int(continuity["contiguous_prefix_panel_count"])
    live_panel_count = int(continuity["live_contiguous_suffix_panel_count"])
    attestation_ready = bool(
        live_panel_count >= policy.attestation_24h_required_panels
        and unresolved_gaps == 0
    )
    warmup_ready = bool(
        panel_count >= policy.warmup_30d_required_panels
        and continuity["all_expected_panels_complete"]
        and unresolved_gaps == 0
    )
    funding_ready = minimum_funding >= policy.funding_required_per_symbol
    supervisor = _load_json_health(
        policy.supervisor_heartbeat_path, now=now,
        maximum_age=policy.supervisor_fresh_seconds,
    )
    sidecar = _load_json_health(
        policy.sidecar_heartbeat_path, now=now,
        maximum_age=policy.sidecar_fresh_seconds,
    )
    backup = _backup_health(
        policy.backup_status_path, now=now,
        maximum_age=policy.backup_fresh_seconds,
    )
    supervisor_events = supervisor_event_audit(
        policy.supervisor_event_journal_path,
        epoch=policy.operational_epoch_target_at,
        now=now,
        maximum_attestation_gap_seconds=(
            policy.supervisor_attestation_max_gap_seconds
        ),
    )
    storage_paths = (
        policy.database_path,
        Path(str(policy.database_path) + "-wal"),
        Path(str(policy.database_path) + "-shm"),
    )
    storage_bytes = sum(path.stat().st_size for path in storage_paths if path.exists())
    logical_database_bytes = page_count * page_size
    growth_elapsed_seconds = max(
        0.0, (now - policy.storage_baseline_at).total_seconds()
    )
    logical_growth_bytes = logical_database_bytes - policy.storage_baseline_logical_bytes
    growth_bytes_per_day = (
        logical_growth_bytes * 86400 / growth_elapsed_seconds
        if growth_elapsed_seconds > 0 else None
    )
    disk = shutil.disk_usage(policy.database_path.parent)
    disk_safe = disk.free >= policy.minimum_free_bytes
    run_health = collection_run_health(
        post_epoch_runs, unresolved_gap_count=unresolved_gaps
    )
    health_ok = bool(
        quick_check == "ok" and user_version == 2 and inventory_ok
        and supervisor["fresh"] and sidecar["fresh"] and backup["fresh"]
        and supervisor_events["current_healthy"]
        and run_health["current_healthy"]
        and continuity["missing_or_invalid_panel_count"] == 0
        and disk_safe
    )
    status = readiness_status(
        health_ok=health_ok,
        attestation_24h_ready=attestation_ready,
        warmup_30d_ready=warmup_ready,
        funding_ready=funding_ready,
    )
    return {
        "schema_version": 1,
        "policy_version": POLICY_VERSION,
        "generated_at": now.isoformat(),
        "status": status,
        "health_ok": health_ok,
        "inventory": {
            "cohort_id": manifest["cohort_id"],
            "cohort_size": len(cohort),
            "eligible_size": len(eligible),
            "ineligible_symbols": sorted(ineligible),
            "matches_frozen_expectation": inventory_ok,
        },
        "continuity": continuity,
        "attestation_24h": {
            "required_panels": policy.attestation_24h_required_panels,
            "observed_contiguous_panels": live_panel_count,
            "progress": min(
                1.0, live_panel_count / policy.attestation_24h_required_panels
            ),
            "ready": attestation_ready,
        },
        "warmup_30d": {
            "required_panels": policy.warmup_30d_required_panels,
            "observed_contiguous_panels": panel_count,
            "progress": min(1.0, panel_count / policy.warmup_30d_required_panels),
            "ready": warmup_ready,
        },
        "funding_warmup": {
            "required_per_eligible_symbol": policy.funding_required_per_symbol,
            "minimum_observed_per_eligible_symbol": minimum_funding,
            "progress": min(1.0, minimum_funding / policy.funding_required_per_symbol),
            "ready": funding_ready,
        },
        "operations": {
            "supervisor": supervisor,
            "sidecar": sidecar,
            "backup": backup,
            "supervisor_events": supervisor_events,
            "database_quick_check": quick_check,
            "database_user_version": user_version,
            "storage_bytes_including_wal_shm": storage_bytes,
            "logical_database_bytes": logical_database_bytes,
            "storage_baseline_at": policy.storage_baseline_at.isoformat(),
            "storage_baseline_logical_bytes": policy.storage_baseline_logical_bytes,
            "logical_growth_bytes": logical_growth_bytes,
            "growth_measurement_elapsed_seconds": growth_elapsed_seconds,
            "projected_logical_growth_bytes_per_day": growth_bytes_per_day,
            "projected_logical_growth_bytes_30d": (
                growth_bytes_per_day * 30 if growth_bytes_per_day is not None else None
            ),
            "projected_logical_growth_bytes_365d": (
                growth_bytes_per_day * 365 if growth_bytes_per_day is not None else None
            ),
            "disk_free_bytes": disk.free,
            "minimum_free_bytes": policy.minimum_free_bytes,
            "disk_space_safe": disk_safe,
            "unresolved_gap_count": unresolved_gaps,
            "post_epoch_run_count": len(post_epoch_runs),
            "post_epoch_non_complete_run_count": run_health[
                "historical_non_complete_count"
            ],
            "current_run_health": run_health,
        },
        "authority": {
            "mode": "READ_ONLY_OBSERVATION_AUDIT",
            "strategy_decisions": False,
            "telegram_mutation": False,
            "paper_orders": False,
            "real_order_submission": False,
            "annotation_authorized": False,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config", default="configs/operations/derivatives_sidecar_readiness_v1.json"
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    policy = load_policy(root, _resolve(root, args.config))
    checkpoint = build_checkpoint(policy, now=datetime.now(timezone.utc))
    write_checkpoint(policy.report_path, checkpoint)
    append_trend_observation(policy.trend_history_path, checkpoint)
    print(json.dumps(checkpoint, indent=2, sort_keys=True))
    return 0 if checkpoint["health_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
