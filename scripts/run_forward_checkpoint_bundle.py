"""Build one read-only status bundle for every active forward evidence gate."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_forward_edge_readiness import evaluate as evaluate_edge
from scripts.run_operational_soak_checkpoint import (
    build_checkpoint as build_operational_soak_checkpoint,
)
from scripts.run_derivatives_sidecar_checkpoint import (
    build_checkpoint as build_derivatives_checkpoint,
    load_policy as load_derivatives_policy,
)
from scripts.run_forward_regime_session_stability import evaluate as evaluate_context
from scripts.run_forward_stratified_attribution import evaluate as evaluate_attribution
from scripts.run_portfolio_dependence_readiness import run as evaluate_dependence
from scripts.run_research_trial_ledger import evaluate as evaluate_trial_ledger
from scripts.run_strategy_metadata_checkpoint import evaluate as evaluate_metadata
from scripts.run_strategy_pipeline_liveness import evaluate as evaluate_strategy_liveness
from scripts.run_twap_necessity_gate import evaluate as evaluate_twap
from adapters.derivatives_launch_status import (
    read_sealed_launch_status as sealed_launch_status,
)
from adapters.derivatives_readiness_status import read_derivatives_readiness_status
from adapters.derivative_data_maturity_status import (
    read_derivative_data_maturity_status,
)
from adapters.forward_shadow_report import build_forward_shadow_report
from adapters.live_readiness_path import build_live_readiness_path
from adapters.reliable_altcoin_status import read_reliable_altcoin_status
from adapters.strategy_portfolio_registry import read_strategy_portfolio_registry


MANIFESTS = {
    "EXP-0028": "experiments/EXP-0028-portfolio-dependence-readiness/manifest.json",
    "EXP-0028B": "experiments/EXP-0028B-portfolio-dependence-readiness-100/manifest.json",
    "EXP-0030": "experiments/EXP-0030-twap-necessity-gate/manifest.json",
    "EXP-0032": "experiments/EXP-0032-forward-edge-readiness/manifest.json",
    "EXP-0033": "experiments/EXP-0033-forward-strategy-metadata/manifest.json",
    "EXP-0034": "experiments/EXP-0034-forward-stratified-attribution/manifest.json",
    "EXP-0035": "experiments/EXP-0035-research-trial-ledger/manifest.json",
    "EXP-0036": "experiments/EXP-0036-forward-regime-session-stability/manifest.json",
    "EXP-0037": "experiments/EXP-0037-strategy-pipeline-liveness/manifest.json",
}
SUPERVISOR_CONFIG = "configs/operations/forward_shadow_supervisor_v1.json"
DERIVATIVES_READINESS_CONFIG = (
    "configs/operations/derivatives_sidecar_readiness_v1.json"
)
OPERATIONAL_SOAK_CONFIG = "configs/operations/operational_soak_trend_v1.json"


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def supervisor_event_history(
    path: Path,
    *,
    now: datetime,
    attestation_interval_seconds: int | None = None,
    backup_interval_seconds: int | None = None,
    heartbeat_interval_seconds: int = 60,
) -> dict:
    """Summarize the append-only operational audit without changing health."""
    if not path.exists():
        return {
            "status": "JOURNAL_MISSING",
            "event_count": 0,
            "invalid_line_count": 0,
            "restart_requests_total": 0,
            "restart_requests_24h": 0,
            "restart_requests_7d": 0,
            "coverage_disruptions_total": 0,
            "coverage_disruptions_24h": 0,
            "coverage_disruptions_7d": 0,
            "attestations_24h": 0,
            "attestations_7d": 0,
            "attestation_status": "JOURNAL_MISSING",
            "last_attestation": None,
            "last_attestation_age_seconds": None,
            "maximum_attestation_age_seconds": (
                attestation_interval_seconds + heartbeat_interval_seconds * 3
                if attestation_interval_seconds is not None else None
            ),
            "maximum_attestation_gap_seconds": None,
            "overdue_attestation_gap_count": 0,
            "backup_successes_total": 0,
            "backup_successes_24h": 0,
            "backup_successes_7d": 0,
            "backup_failures_total": 0,
            "backup_failures_24h": 0,
            "backup_failures_7d": 0,
            "maximum_backup_gap_seconds": None,
            "overdue_backup_gap_count": 0,
            "last_backup_event": None,
            "session_count": 0,
            "last_event": None,
            "last_symbol_coverage": None,
        }
    events: list[dict] = []
    invalid_lines = 0
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            try:
                event = json.loads(line)
                occurred_at = datetime.fromisoformat(
                    str(event["occurred_at"]).replace("Z", "+00:00")
                )
                if (
                    event.get("schema_version") != 1
                    or event.get("authority") != "OBSERVATION_ONLY"
                    or occurred_at.tzinfo is None
                ):
                    raise ValueError("invalid supervisor event contract")
                event["_occurred_at"] = occurred_at.astimezone(timezone.utc)
                events.append(event)
            except (json.JSONDecodeError, KeyError, TypeError, ValueError):
                invalid_lines += 1
    events.sort(key=lambda item: item["_occurred_at"])
    restarts = [
        event
        for event in events
        if event.get("event_type") == "COLLECTOR_RESTART_REQUESTED"
    ]
    coverage_events = [
        event
        for event in events
        if event.get("event_type") == "SYMBOL_COVERAGE_CHANGED"
    ]
    coverage_disruptions = [
        event
        for event in coverage_events
        if int(event.get("details", {}).get("missing_count", 0)) > 0
    ]
    attestations = [
        event for event in events if event.get("event_type") == "HEALTH_ATTESTATION"
    ]
    backup_successes = [
        event
        for event in events
        if event.get("event_type") == "JOURNAL_BACKUP_SUCCEEDED"
    ]
    backup_failures = [
        event
        for event in events
        if event.get("event_type") == "JOURNAL_BACKUP_FAILED"
    ]

    def recent_count(items: list[dict], hours: int) -> int:
        return sum(
            1
            for event in items
            if 0 <= (now - event["_occurred_at"]).total_seconds() <= hours * 3600
        )

    last_event = None
    if events:
        last = events[-1]
        last_event = {
            "event_type": last.get("event_type"),
            "occurred_at": last.get("occurred_at"),
            "session_id": last.get("session_id"),
        }
    last_symbol_coverage = None
    if coverage_events:
        last_coverage = coverage_events[-1]
        details = last_coverage.get("details", {})
        last_symbol_coverage = {
            "occurred_at": last_coverage.get("occurred_at"),
            "latest_observed_event_time": details.get("latest_observed_event_time"),
            "missing_symbols": details.get("missing_symbols", []),
            "missing_count": details.get("missing_count", 0),
            "observed_symbol_count": details.get("observed_symbol_count"),
            "coverage": details.get("coverage"),
        }
    maximum_attestation_age_seconds = (
        attestation_interval_seconds + heartbeat_interval_seconds * 3
        if attestation_interval_seconds is not None else None
    )
    attestation_gaps = [
        (current["_occurred_at"] - previous["_occurred_at"]).total_seconds()
        for previous, current in zip(attestations, attestations[1:])
    ]
    last_attestation = None
    last_attestation_age_seconds = None
    if attestations:
        latest_attestation = attestations[-1]
        details = latest_attestation.get("details", {})
        last_attestation_age_seconds = max(
            0.0, (now - latest_attestation["_occurred_at"]).total_seconds()
        )
        last_attestation = {
            "occurred_at": latest_attestation.get("occurred_at"),
            "panel_health_status": details.get("panel_health_status"),
            "collector_running": details.get("collector_running"),
            "latest_complete_event_time": details.get(
                "latest_complete_event_time"
            ),
            "observed_symbol_count": details.get("observed_symbol_count"),
            "missing_symbol_count": details.get("missing_symbol_count"),
            "coverage": details.get("coverage"),
        }
    if not attestations:
        attestation_status = "MISSING"
    elif (
        last_attestation is not None
        and (
            last_attestation["collector_running"] is not True
            or last_attestation["panel_health_status"] != "FRESH"
        )
    ):
        attestation_status = "DEGRADED"
    elif (
        maximum_attestation_age_seconds is not None
        and last_attestation_age_seconds is not None
        and last_attestation_age_seconds > maximum_attestation_age_seconds
    ):
        attestation_status = "STALE"
    else:
        attestation_status = "FRESH"
    maximum_backup_age_seconds = (
        backup_interval_seconds + heartbeat_interval_seconds * 3
        if backup_interval_seconds is not None else None
    )
    backup_gaps = [
        (current["_occurred_at"] - previous["_occurred_at"]).total_seconds()
        for previous, current in zip(backup_successes, backup_successes[1:])
    ]
    backup_events = sorted(
        [*backup_successes, *backup_failures],
        key=lambda event: event["_occurred_at"],
    )
    last_backup_event = None
    if backup_events:
        latest_backup_event = backup_events[-1]
        last_backup_event = {
            "event_type": latest_backup_event.get("event_type"),
            "occurred_at": latest_backup_event.get("occurred_at"),
            "details": latest_backup_event.get("details", {}),
        }
    return {
        "status": "OK" if invalid_lines == 0 else "INVALID_LINES_PRESENT",
        "event_count": len(events),
        "invalid_line_count": invalid_lines,
        "restart_requests_total": len(restarts),
        "restart_requests_24h": recent_count(restarts, 24),
        "restart_requests_7d": recent_count(restarts, 24 * 7),
        "coverage_disruptions_total": len(coverage_disruptions),
        "coverage_disruptions_24h": recent_count(coverage_disruptions, 24),
        "coverage_disruptions_7d": recent_count(coverage_disruptions, 24 * 7),
        "attestations_24h": recent_count(attestations, 24),
        "attestations_7d": recent_count(attestations, 24 * 7),
        "attestation_status": attestation_status,
        "last_attestation": last_attestation,
        "last_attestation_age_seconds": last_attestation_age_seconds,
        "maximum_attestation_age_seconds": maximum_attestation_age_seconds,
        "maximum_attestation_gap_seconds": max(attestation_gaps, default=None),
        "overdue_attestation_gap_count": sum(
            gap > maximum_attestation_age_seconds
            for gap in attestation_gaps
        ) if maximum_attestation_age_seconds is not None else 0,
        "backup_successes_total": len(backup_successes),
        "backup_successes_24h": recent_count(backup_successes, 24),
        "backup_successes_7d": recent_count(backup_successes, 24 * 7),
        "backup_failures_total": len(backup_failures),
        "backup_failures_24h": recent_count(backup_failures, 24),
        "backup_failures_7d": recent_count(backup_failures, 24 * 7),
        "maximum_backup_gap_seconds": max(backup_gaps, default=None),
        "overdue_backup_gap_count": sum(
            gap > maximum_backup_age_seconds for gap in backup_gaps
        ) if maximum_backup_age_seconds is not None else 0,
        "last_backup_event": last_backup_event,
        "session_count": len({event.get("session_id") for event in events}),
        "last_event": last_event,
        "last_symbol_coverage": last_symbol_coverage,
    }


def supervisor_heartbeat(root: Path, *, now: datetime) -> dict:
    config_path = root / SUPERVISOR_CONFIG
    if not config_path.exists():
        return {"status": "CONFIG_MISSING", "fresh": False}
    config = _json(config_path)
    heartbeat_path = root / config["heartbeat_path"]
    event_path_value = config.get("event_journal_path")
    event_history = (
        supervisor_event_history(
            root / event_path_value,
            now=now,
            attestation_interval_seconds=int(
                config["health_attestation_interval_seconds"]
            ),
            backup_interval_seconds=int(config["backup_interval_seconds"]),
            heartbeat_interval_seconds=int(config["heartbeat_interval_seconds"]),
        )
        if event_path_value
        else {"status": "NOT_CONFIGURED"}
    )
    maximum_age_seconds = int(config["heartbeat_interval_seconds"]) * 3
    if not heartbeat_path.exists():
        return {
            "status": "HEARTBEAT_MISSING",
            "fresh": False,
            "maximum_age_seconds": maximum_age_seconds,
            "event_history": event_history,
        }
    try:
        heartbeat = _json(heartbeat_path)
        generated_at = datetime.fromisoformat(
            str(heartbeat["generated_at"]).replace("Z", "+00:00")
        )
        age_seconds = max(0.0, (now - generated_at).total_seconds())
        fresh = (
            age_seconds <= maximum_age_seconds
            and bool(heartbeat.get("collector_running"))
            and heartbeat.get("authority") == "OBSERVATION_ONLY"
            and heartbeat.get("real_order_submission") is False
        )
        backup = heartbeat.get("journal_backup", {})
        backup_maximum_age_seconds = (
            int(config["backup_interval_seconds"])
            + int(config["heartbeat_interval_seconds"]) * 3
        )
        try:
            backup_generated_at = datetime.fromisoformat(
                str(backup["generated_at"]).replace("Z", "+00:00")
            )
            backup_age_seconds = max(
                0.0, (now - backup_generated_at).total_seconds()
            )
            configured_backup_directory = Path(config["backup_directory"])
            if not configured_backup_directory.is_absolute():
                configured_backup_directory = root / configured_backup_directory
            configured_backup_directory = configured_backup_directory.resolve()
            backup_path = Path(str(backup["backup_path"])).resolve()
            path_scoped = backup_path.parent == configured_backup_directory
            file_exists = path_scoped and backup_path.is_file()
            size_matches = (
                file_exists and backup_path.stat().st_size == int(backup["size_bytes"])
            )
            hash_matches = (
                file_exists and _sha256(backup_path) == str(backup["file_sha256"])
            )
            backup_fresh = (
                backup.get("schema_version") == 2
                and backup.get("status") == "VERIFIED"
                and backup.get("quick_check") == "ok"
                and backup.get("restore_probe") == "PASS"
                and backup.get("source_mutated") is False
                and path_scoped
                and size_matches
                and hash_matches
                and backup_age_seconds <= backup_maximum_age_seconds
            )
            backup_health = {
                **backup,
                "fresh": backup_fresh,
                "age_seconds": backup_age_seconds,
                "maximum_age_seconds": backup_maximum_age_seconds,
                "path_scoped": path_scoped,
                "file_exists": file_exists,
                "size_matches": size_matches,
                "hash_matches": hash_matches,
            }
        except (KeyError, TypeError, ValueError, OSError):
            backup_health = {
                "status": backup.get("status", "MISSING"),
                "fresh": False,
                "maximum_age_seconds": backup_maximum_age_seconds,
            }
        return {
            "status": "FRESH" if fresh else "STALE_OR_STOPPED",
            "fresh": fresh,
            "heartbeat_path": str(heartbeat_path.relative_to(root)),
            "generated_at": heartbeat["generated_at"],
            "age_seconds": age_seconds,
            "maximum_age_seconds": maximum_age_seconds,
            "supervisor_pid": heartbeat.get("supervisor_pid"),
            "collector_pid": heartbeat.get("collector_pid"),
            "restart_count": heartbeat.get("restart_count"),
            "action": heartbeat.get("action"),
            "strategy_pipeline_within_startup_grace": heartbeat.get(
                "strategy_pipeline_within_startup_grace", False
            ),
            "strategy_pipeline": {
                "status": heartbeat.get("strategy_pipeline_health", {}).get(
                    "status"
                ),
                "latest_complete_event_time": heartbeat.get(
                    "strategy_pipeline_health", {}
                ).get("latest_complete_event_time"),
                "latest_bad_statuses": heartbeat.get(
                    "strategy_pipeline_health", {}
                ).get("latest_bad_statuses", {}),
                "missing_symbols": heartbeat.get(
                    "strategy_pipeline_health", {}
                ).get("latest_observed_missing_symbols", []),
                "observed_symbol_count": heartbeat.get(
                    "strategy_pipeline_health", {}
                ).get("latest_observed_symbol_count"),
            },
            "symbol_coverage": {
                "latest_observed_event_time": heartbeat.get("panel_health", {}).get(
                    "latest_observed_event_time"
                ),
                "missing_symbols": heartbeat.get("panel_health", {}).get(
                    "latest_observed_missing_symbols", []
                ),
                "observed_symbol_count": heartbeat.get("panel_health", {}).get(
                    "latest_observed_symbol_count"
                ),
                "coverage": heartbeat.get("panel_health", {}).get(
                    "latest_observed_coverage"
                ),
                "age_seconds": heartbeat.get("panel_health", {}).get(
                    "latest_observed_age_seconds"
                ),
                "settled": heartbeat.get("panel_health", {}).get(
                    "latest_observed_settled"
                ),
            },
            "journal_backup": backup_health,
            "extended_soak_telemetry": heartbeat.get(
                "extended_soak_telemetry",
                {
                    "status": "UNAVAILABLE",
                    "reason_codes": ["SUPERVISOR_NOT_YET_DEPLOYED_WITH_TELEMETRY"],
                    "changes_restart_decisions": False,
                    "real_order_submission": False,
                },
            ),
            "event_history": event_history,
        }
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {
            "status": "HEARTBEAT_INVALID",
            "fresh": False,
            "error": f"{type(exc).__name__}: {exc}",
            "maximum_age_seconds": maximum_age_seconds,
            "event_history": event_history,
        }


def summarize(reports: dict[str, dict], *, generated_at: str) -> dict:
    """Reduce detailed reports without inventing one combined promotion gate."""
    operational = reports["OPERATIONAL"]
    gates = {
        experiment_id: {
            "status": reports[experiment_id]["status"],
            "ready": reports[experiment_id]["status"].startswith("READY_"),
        }
        for experiment_id in MANIFESTS
    }
    gates["EXP-0035"]["ready"] = (
        reports["EXP-0035"]["status"]
        == "SELECTION_RISK_ACCOUNTING_READY_PBO_DEFERRED"
    )
    freshness = {
        "core_60": reports["EXP-0028"]["operational_freshness"],
        "cohort_100": reports["EXP-0028B"]["operational_freshness"],
    }
    panels_fresh = all(
        item["status"] == "FRESH" for item in freshness.values()
    )
    strategy_pipeline_evidence_ready = (
        reports["EXP-0037"]["status"] == "READY_STRATEGY_PIPELINE_LIVENESS"
    )
    supervisor = reports["SUPERVISOR"]
    current_strategy = supervisor.get("strategy_pipeline", {})
    if current_strategy.get("status") is not None:
        strategy_pipeline_fresh = bool(
            current_strategy.get("status") == "FRESH"
            and not current_strategy.get("latest_bad_statuses", {})
            and not current_strategy.get("missing_symbols", [])
        )
    else:
        # Backward-compatible fallback for an older heartbeat/test fixture.
        strategy_pipeline_fresh = strategy_pipeline_evidence_ready
    strategy_pipeline_initializing = bool(
        not strategy_pipeline_fresh
        and reports["EXP-0037"]["status"]
        == "COLLECTING_STRATEGY_PIPELINE_LIVENESS"
        and supervisor.get("strategy_pipeline_within_startup_grace") is True
    )
    strategy_pipeline_healthy = (
        strategy_pipeline_fresh or strategy_pipeline_initializing
    )
    lifecycle_health = operational.get("lifecycle_health", {})
    lifecycle_healthy = lifecycle_health.get("status") != "ATTENTION_REQUIRED"
    backup_healthy = bool(
        supervisor.get("journal_backup", {"fresh": True})["fresh"]
    )
    collector_fresh = (
        panels_fresh
        and strategy_pipeline_healthy
        and lifecycle_healthy
        and bool(supervisor["fresh"])
        and backup_healthy
    )
    return {
        "schema_version": 1,
        "mode": "READ_ONLY_FORWARD_MONITOR",
        "generated_at": generated_at,
        "overall_status": (
            "OPERATIONAL_ATTENTION_REQUIRED"
            if not collector_fresh else "FORWARD_REVIEW_GATES_READY"
            if operational["checkpoints"]["operational_ready"]
            and all(item["ready"] for item in gates.values())
            else "COLLECTING_FORWARD_EVIDENCE"
        ),
        "operational": {
            "funnel": operational["funnel"],
            "confirmation_quality": operational.get("confirmation_quality", {}),
            "capture": operational["capture"],
            "data_quality": {
                "issue_count": operational["data_quality"]["issue_count"],
                "issues": operational["data_quality"]["issues"],
                "gap_summary": operational["data_quality"]["gap_summary"],
            },
            "lifecycle_health": lifecycle_health,
            "checkpoints": operational["checkpoints"],
        },
        "gates": gates,
        "evidence": {
            "core_60_panel_hours": reports["EXP-0028"]["complete_panel_hours"],
            "cohort_100_panel_hours": reports["EXP-0028B"]["complete_panel_hours"],
            "cohort_100_panel_coverage": reports["EXP-0028B"]["panel_coverage"],
            "genuine_confirmations": reports["EXP-0030"]["genuine_confirmations"],
            "closed_forward_trades": reports["EXP-0032"]["overall"]["count"],
            "live_metadata_capture_rate": reports["EXP-0033"][
                "live_metadata_capture_rate"
            ],
            "ready_stratified_contrasts": reports["EXP-0034"]["ready_contrasts"],
            "ready_context_dimensions": reports["EXP-0036"]["ready_dimensions"],
            "strategy_complete_live_hours": reports["EXP-0037"]["complete_live_hours"],
            "strategy_latest_symbol_coverage": reports["EXP-0037"]["latest_symbol_coverage"],
        },
        "collector_health": {
            "fresh": collector_fresh,
            "panels_fresh": panels_fresh,
            "strategy_pipeline_fresh": strategy_pipeline_fresh,
            "strategy_pipeline_evidence_ready": strategy_pipeline_evidence_ready,
            "strategy_pipeline_initializing": strategy_pipeline_initializing,
            "prospective_lifecycle_healthy": lifecycle_healthy,
            "strategy_pipeline": {
                "status": reports["EXP-0037"]["status"],
                "latest_complete_event_time": reports["EXP-0037"]["latest_complete_event_time"],
                "latest_complete_age_hours": reports["EXP-0037"]["latest_complete_age_hours"],
                "latest_observed_missing_symbols": reports["EXP-0037"]["latest_observed_missing_symbols"],
                "live_status_counts": reports["EXP-0037"]["live_status_counts"],
            },
            "panels": freshness,
            "supervisor": supervisor,
            "journal_backup_fresh": backup_healthy,
            "changes_trading_decisions": False,
        },
        "authority": {
            "strategy_decisions_changed": False,
            "portfolio_policy_changed": False,
            "twap_implemented": False,
            "feature_nomination_authorized": False,
            "edge_claim_authorized": False,
            "live_order_authorized": False,
        },
    }


def collect(root: Path, *, generated_at: str | None = None) -> dict:
    manifests = {
        experiment_id: _json(root / relative_path)
        for experiment_id, relative_path in MANIFESTS.items()
    }
    journal_path = root / manifests["EXP-0032"]["journal_path"]
    evaluated_at = (
        datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
        if generated_at else datetime.now(timezone.utc)
    )
    connection = sqlite3.connect(f"file:{journal_path.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        cohort = _json(root / manifests["EXP-0034"]["cohort_manifest"])["selection"]
        reports = {
            "OPERATIONAL": build_forward_shadow_report(connection),
            "EXP-0028": evaluate_dependence(
                root, root / MANIFESTS["EXP-0028"], now=evaluated_at
            ),
            "EXP-0028B": evaluate_dependence(
                root, root / MANIFESTS["EXP-0028B"], now=evaluated_at
            ),
            "EXP-0030": evaluate_twap(connection, manifests["EXP-0030"]),
            "EXP-0032": evaluate_edge(connection, manifests["EXP-0032"]),
            "EXP-0033": evaluate_metadata(connection, manifests["EXP-0033"]),
            "EXP-0034": evaluate_attribution(
                connection,
                manifests["EXP-0034"],
                core_symbols=set(cohort["nested_core_symbols"]),
                extension_symbols=set(cohort["extension_symbols"]),
            ),
            "EXP-0036": evaluate_context(connection, manifests["EXP-0036"]),
            "EXP-0037": evaluate_strategy_liveness(
                connection,
                manifests["EXP-0037"],
                expected_symbols=set(cohort["symbols_in_registration_rank_order"]),
                now=evaluated_at,
            ),
        }
    finally:
        connection.close()

    ledger_manifest = manifests["EXP-0035"]
    ledger = _json(root / ledger_manifest["ledger_path"])
    manifest_ids = {
        str(_json(path)["experiment_id"])
        for path in (root / "experiments").glob("*/manifest.json")
    }
    reports["EXP-0035"] = evaluate_trial_ledger(manifest_ids, ledger)
    reports["SUPERVISOR"] = supervisor_heartbeat(root, now=evaluated_at)
    report = summarize(
        reports,
        generated_at=evaluated_at.isoformat(),
    )
    derivatives_policy_path = root / DERIVATIVES_READINESS_CONFIG
    derivatives_policy = load_derivatives_policy(root, derivatives_policy_path)
    derivatives_checkpoint = build_derivatives_checkpoint(
        derivatives_policy, now=evaluated_at
    )
    launch_status = sealed_launch_status(root, now=evaluated_at)
    reliable_altcoins = read_reliable_altcoin_status(root, now=evaluated_at)
    report = attach_parallel_collectors(
        report,
        derivatives_checkpoint,
        launch_status=launch_status,
        reliable_altcoins=reliable_altcoins,
    )
    report["live_readiness"] = build_live_readiness_path(
        checkpoints=report["operational"]["checkpoints"],
        derivatives=read_derivatives_readiness_status(root, now=evaluated_at),
        sealed_launch=launch_status,
        reliable_altcoins=reliable_altcoins,
    )
    report = attach_derivative_data_maturity(
        report, read_derivative_data_maturity_status(root, now=evaluated_at)
    )
    soak_checkpoint = build_operational_soak_checkpoint(
        root,
        root / OPERATIONAL_SOAK_CONFIG,
        now=evaluated_at,
    )
    report = attach_operational_soak(report, soak_checkpoint)
    return attach_strategy_portfolio(
        report, read_strategy_portfolio_registry(root)
    )


def attach_parallel_collectors(
    report: dict,
    derivatives_checkpoint: dict,
    *,
    launch_status: dict | None = None,
    reliable_altcoins: dict | None = None,
) -> dict:
    """Attach independent collectors without turning warm-up into an edge gate."""
    derivatives = dict(derivatives_checkpoint)
    if launch_status is not None:
        derivatives["sealed_launch"] = launch_status
    report["parallel_collectors"] = {
        "derivatives_sidecar": derivatives,
    }
    if reliable_altcoins is not None:
        report["parallel_collectors"]["reliable_altcoins"] = reliable_altcoins
    launch_observability_healthy = bool(
        launch_status is None or launch_status.get("fresh", False)
    )
    if (
        not derivatives_checkpoint.get("health_ok", False)
        or not launch_observability_healthy
        or (
            reliable_altcoins is not None
            and not reliable_altcoins.get("fresh", False)
        )
    ):
        report["overall_status"] = "OPERATIONAL_ATTENTION_REQUIRED"
    return report


def attach_operational_soak(report: dict, soak_checkpoint: dict) -> dict:
    """Expose local soak evidence without making collection an edge gate."""
    report["operational_soak"] = soak_checkpoint
    if (
        soak_checkpoint.get("status") == "WARNING"
        and soak_checkpoint.get("current_healthy") is not True
    ):
        report["overall_status"] = "OPERATIONAL_ATTENTION_REQUIRED"
    return report


def attach_derivative_data_maturity(report: dict, status: dict) -> dict:
    """Expose maturity evidence without turning natural warm-up into failure."""
    report["derivative_data_maturity"] = status
    if status.get("attention_required") is True:
        report["overall_status"] = "OPERATIONAL_ATTENTION_REQUIRED"
    return report


def attach_strategy_portfolio(report: dict, registry: dict) -> dict:
    """Expose governance state without changing any strategy role or decision."""
    report["strategy_portfolio"] = registry
    if registry.get("status") != "VALID_OBSERVATION_ONLY":
        report["overall_status"] = "OPERATIONAL_ATTENTION_REQUIRED"
    return report


def markdown(report: dict) -> str:
    gate_rows = "\n".join(
        f"| `{experiment_id}` | {item['status']} | "
        f"{'READY' if item['ready'] else 'WAIT'} |"
        for experiment_id, item in report["gates"].items()
    )
    evidence = report["evidence"]
    health = report["collector_health"]
    checkpoints = report["operational"]["checkpoints"]
    derivatives = report.get("parallel_collectors", {}).get(
        "derivatives_sidecar", {}
    )
    reliable = report.get("parallel_collectors", {}).get("reliable_altcoins", {})
    attestation = derivatives.get("attestation_24h", {})
    warmup = derivatives.get("warmup_30d", {})
    funding = derivatives.get("funding_warmup", {})
    sealed_launch = derivatives.get("sealed_launch", {})
    maturity = report.get("derivative_data_maturity", {})
    derivatives_lines = ""
    if derivatives:
        derivatives_lines = f"""
## Derivatives sidecar

- Status: {derivatives.get('status')}
- Health: {'HEALTHY' if derivatives.get('health_ok') else 'ATTENTION REQUIRED'}
- 24h continuity: {attestation.get('observed_contiguous_panels')} / {attestation.get('required_panels')} panels ({attestation.get('progress', 0):.1%})
- 30d warm-up: {warmup.get('observed_contiguous_panels')} / {warmup.get('required_panels')} panels ({warmup.get('progress', 0):.1%})
- Funding minimum: {funding.get('minimum_observed_per_eligible_symbol')} / {funding.get('required_per_eligible_symbol')} per eligible symbol ({funding.get('progress', 0):.1%})
- Sealed launch dry run: {sealed_launch.get('status', 'NOT_ATTACHED')} ({'FRESH' if sealed_launch.get('fresh') else 'ATTENTION REQUIRED'})
- Launch blockers: {', '.join(sealed_launch.get('blocker_codes', [])) or 'none'}
- Authority: {derivatives.get('authority', {}).get('mode')}
"""
    reliable_lines = ""
    if reliable:
        soak = reliable.get("soak", {})
        census = reliable.get("census", {})
        quality = reliable.get("execution_quality", {})
        reliable_lines = f"""
## Reliable altcoin discovery

- Status: {reliable.get('status')} ({'FRESH' if reliable.get('fresh') else 'ATTENTION REQUIRED'})
- Soak coverage: {soak.get('configured_symbols')} symbols / {soak.get('symbol_coverage', 0):.1%}
- Soak messages / closed H1: {soak.get('message_count')} / {soak.get('closed_h1_rows')}
- Longitudinal census: {census.get('observed_days')} / {census.get('required_days')} days
- Execution buckets captured / closed / missing: {quality.get('captured_closed_buckets')} / {quality.get('closed_buckets')} / {quality.get('missing_closed_buckets')}
- Latest execution aggregate present: {quality.get('aggregate_present')}
- Authority: {reliable.get('authority')}; real orders: {reliable.get('real_order_submission')}
"""
    maturity_lines = ""
    if maturity:
        lanes = maturity.get("lanes", {})
        collection = lanes.get("collection_maturity", {})
        regime = maturity.get("regime_scope_preview", {})
        regime_summary = regime.get("summary", {})
        refresh = maturity.get("refresh", {})
        maturity_lines = f"""
## Derivative data maturity and regime scope

- Status: {maturity.get('status')} ({'FRESH' if maturity.get('fresh') else 'ATTENTION REQUIRED'})
- Automatic refresh: {refresh.get('status')} ({'FRESH' if refresh.get('fresh') else 'ATTENTION REQUIRED'})
- Natural collection complete: {collection.get('complete')}
- Data integrity safe: {lanes.get('data_integrity', {}).get('safe')}
- Research authority safe: {lanes.get('research_authority', {}).get('safe')}
- Maturity regime lane: {lanes.get('regime_representation', {}).get('status')}
- Independent regime preview: {regime.get('status')} ({'FRESH' if regime.get('fresh') else 'STALE'})
- Contiguous complete UTC days: {regime_summary.get('latest_contiguous_day_count')} / {regime_summary.get('required_contiguous_day_count')}
- Annotation / orders authorized: {maturity.get('annotation_authorized')} / {maturity.get('order_authority')}
"""
    return f"""# Forward Checkpoint Bundle

Status: **{report['overall_status']}**

- Genuine confirmations: {evidence['genuine_confirmations']} / {checkpoints['operational_confirmation_target']}
- Closed forward trades: {evidence['closed_forward_trades']} / {checkpoints['edge_closed_trade_target']}
- Complete core-60 panel hours: {evidence['core_60_panel_hours']}
- Complete 100-symbol panel hours: {evidence['cohort_100_panel_hours']}
- 100-symbol panel coverage: {evidence['cohort_100_panel_coverage']:.1%}
- Collector freshness: {'FRESH' if health['fresh'] else 'ATTENTION REQUIRED'}
- Strategy pipeline freshness: {'FRESH' if health['strategy_pipeline_fresh'] else 'INITIALIZING' if health['strategy_pipeline_initializing'] else 'ATTENTION REQUIRED'}
- Supervisor restart requests (24h / 7d / total): {health['supervisor'].get('event_history', {}).get('restart_requests_24h', 0)} / {health['supervisor'].get('event_history', {}).get('restart_requests_7d', 0)} / {health['supervisor'].get('event_history', {}).get('restart_requests_total', 0)}
- Symbol coverage disruptions (24h / 7d / total): {health['supervisor'].get('event_history', {}).get('coverage_disruptions_24h', 0)} / {health['supervisor'].get('event_history', {}).get('coverage_disruptions_7d', 0)} / {health['supervisor'].get('event_history', {}).get('coverage_disruptions_total', 0)}
- Durable health attestation: {health['supervisor'].get('event_history', {}).get('attestation_status', 'NOT_CONFIGURED')} (age seconds: {health['supervisor'].get('event_history', {}).get('last_attestation_age_seconds')})
- Verified journal backup: {health['supervisor'].get('journal_backup', {}).get('status', 'MISSING')} (age seconds: {health['supervisor'].get('journal_backup', {}).get('age_seconds')})
- Core-60 complete-panel age: {health['panels']['core_60']['latest_complete_age_hours']}
- 100-symbol complete-panel age: {health['panels']['cohort_100']['latest_complete_age_hours']}

| Gate | Status | State |
| --- | --- | --- |
{gate_rows}
{derivatives_lines}
{maturity_lines}
{reliable_lines}

This bundle is read-only. It does not combine the gates into an edge claim and
cannot change strategy, risk, portfolio, execution, Telegram, or order state.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default="artifacts/forward-checkpoints")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    report = collect(root)
    output_dir = root / args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output_dir / "report.md").write_text(markdown(report), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
