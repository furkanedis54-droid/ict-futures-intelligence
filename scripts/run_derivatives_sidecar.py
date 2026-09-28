"""Run the isolated, observation-only Binance derivatives data sidecar."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
from typing import Any
from uuid import uuid4

from adapters.binance_derivatives_sidecar import (
    BinanceDerivativesPublicClient,
    VenueCircuitOpen,
    WeightedRateBudget,
    parse_funding_settlements,
    parse_instrument_snapshots,
    parse_latest_closed_kline,
    parse_latest_open_interest,
    parse_premium_snapshots,
)
from adapters.derivatives_sidecar_store import DerivativesSidecarStore, REQUIRED_TABLES
from adapters.process_lock import SingleInstanceLock


POLICY_VERSION = "derivatives-observation-sidecar-v1"


@dataclass(frozen=True, slots=True)
class SidecarPolicy:
    authority: str
    cohort_manifest: Path
    cohort_manifest_sha256: str
    database_path: Path
    lock_path: Path
    heartbeat_path: Path
    backup_directory: Path
    backup_status_path: Path
    poll_interval_seconds: int
    boundary_delay_seconds: int
    request_timeout_seconds: float
    request_max_attempts: int
    request_weight_capacity: int
    request_weight_window_seconds: int
    backup_retention_count: int
    recovery_floor_target_at: datetime
    recovery_lookback_intervals: int
    recovery_max_targets_per_cycle: int
    real_order_submission: bool
    telegram_mutation: bool
    strategy_decisions: bool


def _resolve(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_utc_datetime(value: str, *, field: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a UTC offset")
    return parsed.astimezone(timezone.utc)


def load_policy(root: Path, path: Path) -> SidecarPolicy:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("policy_version") != POLICY_VERSION:
        raise ValueError("unexpected sidecar policy_version")
    if payload.get("authority") != "OBSERVATION_ONLY":
        raise ValueError("sidecar authority must be OBSERVATION_ONLY")
    for forbidden in ("real_order_submission", "telegram_mutation", "strategy_decisions"):
        if payload.get(forbidden) is not False:
            raise ValueError(f"{forbidden} must be false")
    policy = SidecarPolicy(
        authority=payload["authority"],
        cohort_manifest=_resolve(root, payload["cohort_manifest"]),
        cohort_manifest_sha256=payload["cohort_manifest_sha256"],
        database_path=_resolve(root, payload["database_path"]),
        lock_path=_resolve(root, payload["lock_path"]),
        heartbeat_path=_resolve(root, payload["heartbeat_path"]),
        backup_directory=_resolve(root, payload["backup_directory"]),
        backup_status_path=_resolve(root, payload["backup_status_path"]),
        poll_interval_seconds=int(payload["poll_interval_seconds"]),
        boundary_delay_seconds=int(payload["boundary_delay_seconds"]),
        request_timeout_seconds=float(payload["request_timeout_seconds"]),
        request_max_attempts=int(payload["request_max_attempts"]),
        request_weight_capacity=int(payload["request_weight_capacity"]),
        request_weight_window_seconds=int(payload["request_weight_window_seconds"]),
        backup_retention_count=int(payload["backup_retention_count"]),
        recovery_floor_target_at=_parse_utc_datetime(
            payload["recovery_floor_target_at"], field="recovery_floor_target_at"
        ),
        recovery_lookback_intervals=int(payload["recovery_lookback_intervals"]),
        recovery_max_targets_per_cycle=int(
            payload["recovery_max_targets_per_cycle"]
        ),
        real_order_submission=payload["real_order_submission"],
        telegram_mutation=payload["telegram_mutation"],
        strategy_decisions=payload["strategy_decisions"],
    )
    if _sha256(policy.cohort_manifest) != policy.cohort_manifest_sha256:
        raise ValueError("cohort manifest hash mismatch")
    if policy.database_path.resolve() == (root / "data/trade_journal.sqlite3").resolve():
        raise ValueError("sidecar database must be isolated from the HTF journal")
    if min(
        policy.poll_interval_seconds,
        policy.request_weight_capacity,
        policy.request_weight_window_seconds,
        policy.backup_retention_count,
        policy.recovery_lookback_intervals,
        policy.recovery_max_targets_per_cycle,
    ) <= 0:
        raise ValueError("sidecar timing, budget, and retention values must be positive")
    if not 0 <= policy.boundary_delay_seconds < policy.poll_interval_seconds:
        raise ValueError("boundary delay must fit inside poll interval")
    if (
        policy.recovery_floor_target_at.second != 0
        or policy.recovery_floor_target_at.microsecond != 0
        or policy.recovery_floor_target_at.minute % 5 != 0
    ):
        raise ValueError("recovery floor must align to a five-minute target")
    return policy


def load_cohort(policy: SidecarPolicy) -> tuple[str, tuple[str, ...]]:
    manifest = json.loads(policy.cohort_manifest.read_text(encoding="utf-8"))
    symbols = tuple(manifest["selection"]["symbols_in_registration_rank_order"])
    if len(symbols) != 100 or len(set(symbols)) != 100:
        raise ValueError("frozen cohort must contain exactly 100 unique symbols")
    return str(manifest["cohort_id"]), symbols


def target_boundary(now: datetime) -> datetime:
    now = now.astimezone(timezone.utc)
    current = now.replace(minute=(now.minute // 5) * 5, second=0, microsecond=0)
    return current - timedelta(minutes=5)


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _error_code(exc: Exception) -> str:
    return f"{type(exc).__name__.upper()}:{str(exc)[:160]}"


def recovery_targets(
    through_target: datetime,
    *,
    lookback_intervals: int,
    floor_target_at: datetime | None = None,
) -> tuple[datetime, ...]:
    through_target = through_target.astimezone(timezone.utc)
    first_target = through_target - timedelta(minutes=5 * (lookback_intervals - 1))
    if floor_target_at is not None:
        first_target = max(first_target, floor_target_at.astimezone(timezone.utc))
    if first_target > through_target:
        return ()
    count = int((through_target - first_target).total_seconds() // 300) + 1
    return tuple(first_target + timedelta(minutes=5 * offset) for offset in range(count))


def recover_missing_panels(
    *,
    store: DerivativesSidecarStore,
    client: BinanceDerivativesPublicClient,
    eligible: tuple[str, ...],
    now: datetime,
    floor_target_at: datetime | None = None,
    lookback_intervals: int,
    max_targets_per_cycle: int,
) -> dict[str, Any]:
    """Recover bounded kline/OI holes without relabeling them as live facts."""
    # The newest closed target belongs to the normal live cycle immediately
    # following catch-up. Only older targets are eligible for recovery.
    through_target = target_boundary(now) - timedelta(minutes=5)
    recovered_facts = 0
    failures: list[dict[str, str]] = []
    missing_targets: set[datetime] = set()
    for target in recovery_targets(
        through_target,
        lookback_intervals=lookback_intervals,
        floor_target_at=floor_target_at,
    ):
        for family in ("KLINE_5M", "OPEN_INTEREST_5M"):
            missing = store.missing_panel_symbols(
                family=family,
                target_event_at=target,
                eligible_symbols=eligible,
            )
            if missing:
                missing_targets.add(target)
            for symbol in missing:
                expected_event_at = (
                    target if family == "KLINE_5M" else target + timedelta(minutes=5)
                )
                store.record_gap(
                    family=family,
                    symbol=symbol,
                    expected_event_at=expected_event_at,
                    occurred_at=now,
                    reason_code="BOUNDED_CATCHUP_MISSING_PANEL",
                )
                try:
                    if family == "KLINE_5M":
                        payload = client.closed_klines(symbol, event_at=target)
                        store.store_raw(family, payload)
                        observation = parse_latest_closed_kline(
                            symbol, payload, now=now
                        )
                        if observation.event_at != target:
                            raise ValueError("exact kline boundary was not returned")
                        observation = replace(
                            observation,
                            available_at=max(
                                observation.available_at, payload.received_at
                            ),
                            quality="RECOVERED",
                        )
                        store.insert_kline(observation)
                    else:
                        payload = client.open_interest_history(
                            symbol, event_at=expected_event_at
                        )
                        store.store_raw(family, payload)
                        observation = parse_latest_open_interest(
                            symbol,
                            payload,
                            expected_event_at=expected_event_at,
                        )
                        observation = replace(observation, quality="RECOVERED")
                        store.insert_open_interest(observation)
                    store.record_recovery(
                        family=family,
                        symbol=symbol,
                        event_at=expected_event_at,
                        occurred_at=payload.received_at,
                    )
                    recovered_facts += 1
                except VenueCircuitOpen:
                    raise
                except Exception as exc:
                    failures.append({
                        "family": family,
                        "symbol": symbol,
                        "target_event_at": target.isoformat(),
                        "error": _error_code(exc),
                    })
        if len(missing_targets) >= max_targets_per_cycle:
            break
    store.commit()
    return {
        "through_target_at": through_target.isoformat(),
        "floor_target_at": (
            floor_target_at.astimezone(timezone.utc).isoformat()
            if floor_target_at is not None
            else None
        ),
        "lookback_intervals": lookback_intervals,
        "max_targets_per_cycle": max_targets_per_cycle,
        "missing_target_count": len(missing_targets),
        "recovered_fact_count": recovered_facts,
        "failure_count": len(failures),
        "failures": failures[:100],
    }


def collect_once(
    *,
    store: DerivativesSidecarStore,
    client: BinanceDerivativesPublicClient,
    cohort_id: str,
    cohort: tuple[str, ...],
    now: datetime,
    poll_funding: bool = False,
) -> dict[str, Any]:
    started_at = now.astimezone(timezone.utc)
    target = target_boundary(started_at)
    run_id = f"{started_at.strftime('%Y%m%dT%H%M%S%fZ')}-{uuid4().hex[:8]}"
    store.begin_run(run_id=run_id, started_at=started_at, target_event_at=target)
    failures: list[dict[str, str]] = []

    snapshot_at = started_at.replace(hour=0, minute=0, second=0, microsecond=0)
    eligible = store.latest_instrument_eligibility(
        snapshot_at=snapshot_at, cohort=cohort
    )
    if eligible is None:
        exchange_payload = client.exchange_info()
        store.store_raw("INSTRUMENT_SNAPSHOT", exchange_payload)
        instruments = parse_instrument_snapshots(
            exchange_payload, cohort, snapshot_at=snapshot_at
        )
        for instrument in instruments:
            store.insert_instrument(instrument)
        eligible = tuple(item.symbol for item in instruments if item.eligible)

    premium_payload = client.premium_index()
    store.store_raw("PREMIUM_SNAPSHOT", premium_payload)
    premiums = parse_premium_snapshots(premium_payload, set(eligible))
    for premium in premiums:
        store.insert_premium(premium)

    for symbol in eligible:
        try:
            payload = client.closed_klines(symbol, event_at=target)
            store.store_raw("KLINE_5M", payload)
            observation = parse_latest_closed_kline(symbol, payload, now=started_at)
            store.insert_kline(observation)
            store.record_recovery(
                family="KLINE_5M", symbol=symbol,
                event_at=observation.event_at, occurred_at=payload.received_at,
            )
            if observation.event_at != target:
                store.record_gap(
                    family="KLINE_5M", symbol=symbol, expected_event_at=target,
                    occurred_at=payload.received_at, reason_code="TARGET_BOUNDARY_NOT_RETURNED",
                )
        except VenueCircuitOpen:
            raise
        except Exception as exc:
            failures.append({"family": "KLINE_5M", "symbol": symbol, "error": _error_code(exc)})
            store.record_gap(
                family="KLINE_5M", symbol=symbol, expected_event_at=target,
                occurred_at=datetime.now(timezone.utc), reason_code="REQUEST_OR_PARSE_FAILED",
            )

        try:
            expected_oi_at = target + timedelta(minutes=5)
            payload = client.open_interest_history(symbol, event_at=expected_oi_at)
            store.store_raw("OPEN_INTEREST_5M", payload)
            observation = parse_latest_open_interest(
                symbol, payload, expected_event_at=expected_oi_at
            )
            store.insert_open_interest(observation)
            store.record_recovery(
                family="OPEN_INTEREST_5M", symbol=symbol,
                event_at=observation.event_at, occurred_at=payload.received_at,
            )
        except VenueCircuitOpen:
            raise
        except Exception as exc:
            failures.append({"family": "OPEN_INTEREST_5M", "symbol": symbol, "error": _error_code(exc)})
            store.record_gap(
                family="OPEN_INTEREST_5M", symbol=symbol,
                expected_event_at=expected_oi_at,
                occurred_at=datetime.now(timezone.utc), reason_code="REQUEST_OR_PARSE_FAILED",
            )

        if poll_funding or started_at.minute < 5:
            try:
                payload = client.funding_history(symbol)
                store.store_raw("FUNDING_SETTLEMENT", payload)
                for observation in parse_funding_settlements(symbol, payload):
                    store.insert_funding(observation)
            except VenueCircuitOpen:
                raise
            except Exception as exc:
                failures.append({"family": "FUNDING_SETTLEMENT", "symbol": symbol, "error": _error_code(exc)})

    received_premiums = {item.symbol for item in premiums}
    for symbol in sorted(set(eligible) - received_premiums):
        failures.append({"family": "PREMIUM_SNAPSHOT", "symbol": symbol, "error": "MISSING_FROM_BULK_RESPONSE"})
        store.record_gap(
            family="PREMIUM_SNAPSHOT", symbol=symbol, expected_event_at=target,
            occurred_at=datetime.now(timezone.utc), reason_code="MISSING_FROM_BULK_RESPONSE",
        )

    completed_at = datetime.now(timezone.utc)
    status = "COMPLETE" if not failures else "DEGRADED"
    details: dict[str, Any] = {
        "cohort_id": cohort_id,
        "cohort_size": len(cohort),
        "eligible_size": len(eligible),
        "ineligible_symbols": sorted(set(cohort) - set(eligible)),
        "failure_count": len(failures),
        "failures": failures[:100],
    }
    store.complete_run(
        run_id=run_id, completed_at=completed_at, status=status, details=details
    )
    store.commit()
    return {
        "run_id": run_id,
        "started_at": started_at.isoformat(),
        "completed_at": completed_at.isoformat(),
        "target_event_at": target.isoformat(),
        "status": status,
        **details,
    }


def _utc_text(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("backup provenance timestamp must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def derive_closed_backup_cutoff_attestation(
    connection: sqlite3.Connection,
    *,
    operational_epoch_target_at: datetime,
    interval_seconds: int,
) -> dict[str, Any]:
    """Derive a causal launch cutoff solely from one closed backup."""
    epoch = operational_epoch_target_at.astimezone(timezone.utc)
    interval = timedelta(seconds=interval_seconds)
    latest_snapshot = connection.execute(
        "SELECT MAX(snapshot_at) FROM instrument_snapshots"
    ).fetchone()[0]
    if latest_snapshot is None:
        return {
            "panel_target_at": None,
            "input_cutoff": None,
            "eligible_symbol_count": 0,
            "minimum_contiguous_oi_panels": 0,
            "minimum_candidate_volume_bars": 0,
            "minimum_raw_funding_settlements": 0,
            "contiguous_live_hours": 0.0,
            "unresolved_gaps": 0,
        }
    instrument_rows = connection.execute(
        """SELECT symbol,snapshot_at,available_at,received_at
           FROM instrument_snapshots
           WHERE snapshot_at=? AND eligible=1 ORDER BY symbol""",
        (latest_snapshot,),
    ).fetchall()
    eligible = tuple(str(row["symbol"]) for row in instrument_rows)
    if not eligible:
        return {
            "panel_target_at": None,
            "input_cutoff": None,
            "eligible_symbol_count": 0,
            "minimum_contiguous_oi_panels": 0,
            "minimum_candidate_volume_bars": 0,
            "minimum_raw_funding_settlements": 0,
            "contiguous_live_hours": 0.0,
            "unresolved_gaps": 0,
        }
    placeholders = ",".join("?" for _ in eligible)
    kline_groups = {
        _utc_text(str(row["event_at"])): (
            int(row["fact_count"]),
            int(row["live_count"]),
        )
        for row in connection.execute(
            f"""SELECT event_at,COUNT(*) AS fact_count,
                       SUM(CASE WHEN quality='LIVE' THEN 1 ELSE 0 END) AS live_count
                FROM perpetual_klines_5m
                WHERE symbol IN ({placeholders}) AND event_at>=?
                GROUP BY event_at""",
            (*eligible, epoch.isoformat()),
        )
    }
    oi_groups = {
        _utc_text(str(row["event_at"])) - interval: (
            int(row["fact_count"]),
            int(row["live_count"]),
        )
        for row in connection.execute(
            f"""SELECT event_at,COUNT(*) AS fact_count,
                       SUM(CASE WHEN quality='LIVE' THEN 1 ELSE 0 END) AS live_count
                FROM open_interest_5m
                WHERE symbol IN ({placeholders}) AND event_at>=?
                GROUP BY event_at""",
            (*eligible, (epoch + interval).isoformat()),
        )
    }
    expected_count = len(eligible)
    latest_common = (
        min(max(kline_groups), max(oi_groups))
        if kline_groups and oi_groups
        else None
    )
    complete_targets: list[datetime] = []
    live_targets: set[datetime] = set()
    if latest_common is not None:
        target = epoch
        while target <= latest_common:
            kline_count, kline_live = kline_groups.get(target, (0, 0))
            oi_count, oi_live = oi_groups.get(target, (0, 0))
            if kline_count != expected_count or oi_count != expected_count:
                break
            complete_targets.append(target)
            if kline_live == expected_count and oi_live == expected_count:
                live_targets.add(target)
            target += interval
    live_suffix = 0
    for target in reversed(complete_targets):
        if target not in live_targets:
            break
        live_suffix += 1

    panel_target = complete_targets[-1] if complete_targets else None
    input_cutoff = None
    if panel_target is not None:
        panel_times: list[datetime] = []
        for table, event_at in (
            ("perpetual_klines_5m", panel_target),
            ("open_interest_5m", panel_target + interval),
        ):
            rows = connection.execute(
                f"""SELECT event_at,available_at,received_at FROM {table}
                    WHERE symbol IN ({placeholders}) AND event_at=?""",
                (*eligible, event_at.isoformat()),
            ).fetchall()
            if len(rows) != expected_count:
                raise sqlite3.DatabaseError("complete backup panel lost fact identity")
            for row in rows:
                panel_times.extend(
                    _utc_text(str(row[name]))
                    for name in ("event_at", "available_at", "received_at")
                )
        for row in instrument_rows:
            panel_times.extend(
                _utc_text(str(row[name]))
                for name in ("snapshot_at", "available_at", "received_at")
            )
        input_cutoff = max(panel_times)

    funding_counts = {
        str(row["symbol"]): int(row["fact_count"])
        for row in connection.execute(
            f"""SELECT symbol,COUNT(*) AS fact_count FROM funding_settlements
                WHERE symbol IN ({placeholders}) GROUP BY symbol""",
            eligible,
        )
    }
    minimum_funding = min(funding_counts.get(symbol, 0) for symbol in eligible)
    unresolved_gaps = int(
        connection.execute(
            """SELECT COUNT(*) FROM collection_gap_events detected
               WHERE detected.event_type='DETECTED' AND NOT EXISTS (
                   SELECT 1 FROM collection_gap_events recovered
                   WHERE recovered.family=detected.family
                     AND recovered.symbol=detected.symbol
                     AND recovered.expected_event_at=detected.expected_event_at
                     AND recovered.event_type='RECOVERED')"""
        ).fetchone()[0]
    )
    return {
        "panel_target_at": panel_target.isoformat() if panel_target else None,
        "input_cutoff": input_cutoff.isoformat() if input_cutoff else None,
        "eligible_symbol_count": expected_count,
        "minimum_contiguous_oi_panels": len(complete_targets),
        "minimum_candidate_volume_bars": len(complete_targets),
        "minimum_raw_funding_settlements": minimum_funding,
        "contiguous_live_hours": live_suffix * interval_seconds / 3600,
        "unresolved_gaps": unresolved_gaps,
    }


def create_verified_backup(
    store_path: Path, destination_directory: Path, status_path: Path,
    *, now: datetime, retention_count: int,
    operational_epoch_target_at: datetime,
    interval_seconds: int,
) -> dict[str, Any]:
    destination_directory.mkdir(parents=True, exist_ok=True)
    destination = destination_directory / now.strftime("derivatives-sidecar-%Y%m%dT%H%M%SZ.sqlite3")
    temporary = destination.with_suffix(".sqlite3.tmp")
    source = sqlite3.connect(f"file:{store_path.as_posix()}?mode=ro", uri=True, timeout=30)
    target = sqlite3.connect(temporary, timeout=30)
    try:
        source.backup(target)
        target.commit()
    finally:
        target.close()
        source.close()
    verifier = sqlite3.connect(f"file:{temporary.as_posix()}?mode=ro", uri=True)
    verifier.row_factory = sqlite3.Row
    try:
        quick_check = str(verifier.execute("PRAGMA quick_check").fetchone()[0])
        tables = {row[0] for row in verifier.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        cutoff_attestation = derive_closed_backup_cutoff_attestation(
            verifier,
            operational_epoch_target_at=operational_epoch_target_at,
            interval_seconds=interval_seconds,
        )
        if (
            cutoff_attestation["input_cutoff"] is not None
            and _utc_text(cutoff_attestation["input_cutoff"])
            > now.astimezone(timezone.utc)
        ):
            raise sqlite3.DatabaseError("backup cutoff provenance exceeds backup time")
    finally:
        verifier.close()
    if quick_check != "ok" or not set(REQUIRED_TABLES).issubset(tables):
        temporary.unlink(missing_ok=True)
        raise sqlite3.DatabaseError("sidecar backup verification failed")
    os.replace(temporary, destination)
    for suffix in ("-wal", "-shm", "-journal"):
        Path(str(temporary) + suffix).unlink(missing_ok=True)
    backups = sorted(destination_directory.glob("derivatives-sidecar-*.sqlite3"), reverse=True)
    for obsolete in backups[retention_count:]:
        if obsolete.resolve().parent != destination_directory.resolve():
            raise ValueError("backup retention target escaped directory")
        obsolete.unlink()
    payload = {
        "schema_version": 2, "status": "VERIFIED", "generated_at": now.isoformat(),
        "backup_path": str(destination), "size_bytes": destination.stat().st_size,
        "sha256": _sha256(destination), "quick_check": quick_check,
        "restore_probe": "PASS", "authority": "OBSERVATION_ONLY",
        "cutoff_attestation_source": "CLOSED_BACKUP_CONTENT_V1",
        **cutoff_attestation,
    }
    _atomic_json(status_path, payload)
    return payload


def write_heartbeat(
    policy: SidecarPolicy,
    *,
    store: DerivativesSidecarStore,
    cohort_id: str,
    cohort_size: int,
    eligible_size: int,
    run: dict[str, Any],
    backup: dict[str, Any] | None,
    request_telemetry: dict[str, object] | None = None,
) -> dict[str, Any]:
    health = store.health(cohort_size=cohort_size, eligible_size=eligible_size)
    payload = {
        "schema_version": 1,
        "policy_version": POLICY_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pid": os.getpid(),
        "cohort_id": cohort_id,
        "last_run": run,
        "storage": health,
        "backup": backup or {"status": "NOT_DUE"},
        "request_telemetry": request_telemetry or {"status": "UNAVAILABLE"},
        "authority": "OBSERVATION_ONLY",
        "strategy_decisions": False,
        "telegram_mutation": False,
        "paper_orders": False,
        "real_order_submission": False,
    }
    _atomic_json(policy.heartbeat_path, payload)
    return payload


def seconds_until_next_cycle(now: datetime, policy: SidecarPolicy) -> float:
    now = now.astimezone(timezone.utc)
    base = now.replace(second=0, microsecond=0)
    next_minute = ((now.minute // 5) + 1) * 5
    if next_minute >= 60:
        boundary = base.replace(minute=0) + timedelta(hours=1)
    else:
        boundary = base.replace(minute=next_minute)
    due = boundary + timedelta(seconds=policy.boundary_delay_seconds)
    return max(0.1, (due - now).total_seconds())


def run(root: Path, policy: SidecarPolicy, *, once: bool) -> int:
    cohort_id, cohort = load_cohort(policy)
    budget = WeightedRateBudget(
        policy.request_weight_capacity, policy.request_weight_window_seconds
    )
    client = BinanceDerivativesPublicClient(
        budget=budget,
        timeout_seconds=policy.request_timeout_seconds,
        max_attempts=policy.request_max_attempts,
    )
    lock = SingleInstanceLock(policy.lock_path)
    lock.acquire()
    try:
        with DerivativesSidecarStore(policy.database_path) as store:
            last_backup_at: datetime | None = None
            last_backup: dict[str, Any] | None = None
            while True:
                now = datetime.now(timezone.utc)
                try:
                    snapshot_at = now.replace(
                        hour=0, minute=0, second=0, microsecond=0
                    )
                    eligible = store.latest_instrument_eligibility(
                        snapshot_at=snapshot_at, cohort=cohort
                    )
                    recovery = (
                        recover_missing_panels(
                            store=store,
                            client=client,
                            eligible=eligible,
                            now=now,
                            floor_target_at=policy.recovery_floor_target_at,
                            lookback_intervals=policy.recovery_lookback_intervals,
                            max_targets_per_cycle=(
                                policy.recovery_max_targets_per_cycle
                            ),
                        )
                        if eligible is not None
                        else {
                            "through_target_at": target_boundary(now).isoformat(),
                            "floor_target_at": (
                                policy.recovery_floor_target_at.isoformat()
                            ),
                            "lookback_intervals": policy.recovery_lookback_intervals,
                            "max_targets_per_cycle": (
                                policy.recovery_max_targets_per_cycle
                            ),
                            "missing_target_count": 0,
                            "recovered_fact_count": 0,
                            "failure_count": 0,
                            "failures": [],
                            "status": "DEFERRED_UNTIL_INVENTORY",
                        }
                    )
                    result = collect_once(
                        store=store, client=client, cohort_id=cohort_id,
                        cohort=cohort, now=now, poll_funding=once,
                    )
                    result["recovery"] = recovery
                    if recovery["failure_count"]:
                        result["status"] = "DEGRADED"
                        result["failure_count"] += recovery["failure_count"]
                        result["failures"] = (
                            result["failures"] + recovery["failures"]
                        )[:100]
                    backup_due = (
                        last_backup_at is None
                        or (datetime.now(timezone.utc) - last_backup_at) >= timedelta(days=1)
                    )
                    if backup_due:
                        backup_at = datetime.now(timezone.utc)
                        last_backup = create_verified_backup(
                            policy.database_path, policy.backup_directory,
                            policy.backup_status_path, now=backup_at,
                            retention_count=policy.backup_retention_count,
                            operational_epoch_target_at=(
                                policy.recovery_floor_target_at
                            ),
                            interval_seconds=policy.poll_interval_seconds,
                        )
                        last_backup_at = backup_at
                    write_heartbeat(
                        policy, store=store, cohort_id=cohort_id,
                        cohort_size=len(cohort), eligible_size=result["eligible_size"],
                        run=result, backup=last_backup,
                        request_telemetry=client.telemetry_snapshot(),
                    )
                except VenueCircuitOpen as exc:
                    _atomic_json(policy.heartbeat_path, {
                        "schema_version": 1, "policy_version": POLICY_VERSION,
                        "generated_at": datetime.now(timezone.utc).isoformat(),
                        "status": "CIRCUIT_OPEN", "error": str(exc),
                        "authority": "OBSERVATION_ONLY", "real_order_submission": False,
                    })
                    return 2
                except Exception as exc:
                    _atomic_json(policy.heartbeat_path, {
                        "schema_version": 1, "policy_version": POLICY_VERSION,
                        "generated_at": datetime.now(timezone.utc).isoformat(),
                        "status": "FAILED", "error": _error_code(exc),
                        "authority": "OBSERVATION_ONLY", "strategy_decisions": False,
                        "telegram_mutation": False, "paper_orders": False,
                        "real_order_submission": False,
                    })
                    if once:
                        return 3
                if once:
                    return 0 if result["status"] == "COMPLETE" else 1
                time.sleep(seconds_until_next_cycle(datetime.now(timezone.utc), policy))
    finally:
        lock.release()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/operations/derivatives_sidecar_v1.json")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    policy = load_policy(root, _resolve(root, args.config))
    return run(root, policy, once=args.once)


if __name__ == "__main__":
    raise SystemExit(main())
