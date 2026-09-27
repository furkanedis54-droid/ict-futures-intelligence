from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest

from features.derivative_crowding import CrowdingEpisodeLifecycleStatus
from features.derivative_crowding_cohort import orchestrate_crowding_cohort
from scripts.derivative_crowding_blind_adapter import (
    audit_prefix_invariance,
    cohort_orchestration_to_blind_batch,
    run_write_once_preflight,
)
from scripts.validate_derivative_crowding_blind_preflight import CONTRACT_PATH
from scripts.run_derivative_crowding_locked_runner import (
    derive_terminal_rank_prefix_cutoffs,
    load_frozen_registration_order,
    load_runner_policy,
    run_locked_end_to_end,
)


UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class FakeSnapshot:
    cutoff_at: datetime
    cohort: tuple[str, ...]
    database_sha256: str = "a" * 64
    klines: tuple = ()
    open_interest: tuple = ()
    premiums: tuple = ()
    funding: tuple = ()
    instruments: tuple = ()


def contract():
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


def lifecycle(index, symbol, status, *, terminal_at=None):
    started = START + timedelta(hours=index)
    if status is CrowdingEpisodeLifecycleStatus.ACTIVE:
        return SimpleNamespace(
            episode_key=f"{symbol}|active-{index}",
            symbol=symbol,
            episode_started_at=started,
            terminal=False,
            terminal_at=None,
            status=status,
        )
    terminal_at = terminal_at or started + timedelta(minutes=5)
    eligible = status is CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN
    lengths = {
        CrowdingEpisodeLifecycleStatus.REQUIRED_DATA_UNAVAILABLE_OR_CORRUPT: 1,
        CrowdingEpisodeLifecycleStatus.FUNDING_EPISODE_EXPIRED_OR_RESET: 2,
        CrowdingEpisodeLifecycleStatus.FIRST_TRADE_THROUGH_NOT_RECLAIMED: 3,
        CrowdingEpisodeLifecycleStatus.MSS_EXPIRED: 4,
        CrowdingEpisodeLifecycleStatus.PARTICIPATION_NOT_CONFIRMED: 5,
        CrowdingEpisodeLifecycleStatus.NO_ELIGIBLE_FVG: 6,
        CrowdingEpisodeLifecycleStatus.CLOSE_BEYOND_RAID_EXTREME: 7,
        CrowdingEpisodeLifecycleStatus.FVG_FULLY_MITIGATED: 7,
        CrowdingEpisodeLifecycleStatus.FIRST_TOUCH_NO_REJECTION: 7,
        CrowdingEpisodeLifecycleStatus.ENTRY_EXPIRED_OR_MISSING_CONTIGUOUS_BAR: 8,
        CrowdingEpisodeLifecycleStatus.NO_CAUSAL_DESTINATION: 9,
        CrowdingEpisodeLifecycleStatus.INSUFFICIENT_NET_ROOM: 9,
        CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN: 10,
    }
    length = lengths[status]
    component = SimpleNamespace()
    points = tuple(
        SimpleNamespace(multiplier=multiple, net_rr=Decimal(value))
        for multiple, value in ((1, "1.8"), (2, "1.65"), (3, "1.5"))
    )
    return SimpleNamespace(
        episode_key=f"{symbol}|episode-{index}",
        symbol=symbol,
        episode_started_at=started,
        terminal_at=terminal_at,
        terminal=True,
        status=status,
        reason_code=f"REASON_{status.value}",
        reference_plan_count=int(eligible),
        observation_only=True,
        funding_or_path_outcome_read=False,
        oi_buildup=SimpleNamespace(qualifies=length >= 2),
        raid=component if length >= 3 else None,
        mss=component if length >= 4 else None,
        participation=(component,) if length >= 5 else (),
        fvg=component if length >= 6 else None,
        rejection=component if length >= 7 else None,
        entry=component if length >= 8 else None,
        stop=component if length >= 9 else None,
        target=component if length >= 9 else None,
        payoff=component if length >= 9 else None,
        cost_stress=SimpleNamespace(points=points) if eligible else None,
    )


def registration_order():
    return load_frozen_registration_order(contract())


def population(order):
    items = []
    development = order[:4]
    held_out = (order[4], order[9])
    for index in range(30):
        items.append(
            lifecycle(
                index,
                development[index % len(development)],
                CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN,
            )
        )
    for index in range(30, 50):
        items.append(
            lifecycle(
                index,
                held_out[index % len(held_out)],
                CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN,
            )
        )
    rejected = [
        status
        for status in CrowdingEpisodeLifecycleStatus
        if status
        not in (
            CrowdingEpisodeLifecycleStatus.ACTIVE,
            CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN,
        )
    ]
    for index in range(50, 100):
        items.append(lifecycle(index, order[index], rejected[index % len(rejected)]))
    for offset, symbol in enumerate(("BTCUSDT", "ETHUSDT", "XRPUSDT"), 120):
        items.append(
            lifecycle(
                offset,
                symbol,
                CrowdingEpisodeLifecycleStatus.MSS_EXPIRED,
                terminal_at=START + timedelta(hours=offset),
            )
        )
    items.append(lifecycle(190, order[-1], CrowdingEpisodeLifecycleStatus.ACTIVE))
    return tuple(items)


def projector_for(items):
    def project(snapshot, *, symbol):
        selected = tuple(
            item
            for item in items
            if item.symbol == symbol
            and item.episode_started_at <= snapshot.cutoff_at
            and (not item.terminal or item.terminal_at <= snapshot.cutoff_at)
        )
        terminal = tuple(item for item in selected if item.terminal)
        active = tuple(item for item in selected if not item.terminal)
        return SimpleNamespace(
            symbol=symbol,
            cutoff_at=snapshot.cutoff_at,
            observation_only=True,
            lifecycles=selected,
            terminal_lifecycles=terminal,
            active_lifecycles=active,
        )

    return project


def test_cohort_orchestrator_is_canonical_and_preserves_active_reconciliation():
    order = registration_order()
    snapshot = FakeSnapshot(START + timedelta(hours=200), tuple(reversed(order)))
    result = orchestrate_crowding_cohort(
        snapshot,
        registration_order=order,
        projector=projector_for(population(order)),
    )

    assert tuple(item.symbol for item in result.symbol_results) == order
    assert len(result.terminal_lifecycles) == 103
    assert len(result.active_lifecycles) == 1
    assert result.lifecycle_count == 104
    batch = cohort_orchestration_to_blind_batch(
        result,
        contract(),
        database_sha256="a" * 64,
    )
    assert len(batch.records) == 103
    assert len(batch.terminal_episode_keys) == 103
    assert len(batch.active_episode_keys) == 1


def test_cohort_orchestrator_rejects_membership_and_projection_conflicts():
    order = registration_order()
    snapshot = FakeSnapshot(START + timedelta(hours=200), order)
    with pytest.raises(ValueError, match="exactly match"):
        orchestrate_crowding_cohort(
            snapshot,
            registration_order=order[:-1],
            projector=projector_for(()),
        )

    def wrong_symbol(source, *, symbol):
        result = projector_for(())(source, symbol=symbol)
        return SimpleNamespace(**{**result.__dict__, "symbol": "WRONGUSDT"})

    with pytest.raises(ValueError, match="wrong symbol"):
        orchestrate_crowding_cohort(
            snapshot,
            registration_order=order,
            projector=wrong_symbol,
        )


def test_atomic_projector_failure_cannot_create_write_once_report():
    order = registration_order()
    snapshot = FakeSnapshot(START + timedelta(hours=200), order)
    calls = []

    def broken_projector(source, *, symbol):
        calls.append(symbol)
        if len(calls) == 3:
            raise RuntimeError("synthetic symbol failure")
        return projector_for(())(source, symbol=symbol)

    def load():
        result = orchestrate_crowding_cohort(
            snapshot,
            registration_order=order,
            projector=broken_projector,
        )
        return cohort_orchestration_to_blind_batch(
            result,
            contract(),
            database_sha256="a" * 64,
        )

    Path("artifacts").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="artifacts") as directory:
        output = Path(directory) / "must-not-exist.json"
        with pytest.raises(RuntimeError, match="synthetic symbol failure"):
            run_write_once_preflight(
                output_path=output,
                contract=contract(),
                registration_order=order,
                record_loader=load,
                prefix_loader=lambda _: (),
                synthetic=True,
            )
        assert calls == list(order[:3])
        assert not output.exists()


def test_synthetic_100_symbol_cohort_passes_independent_prefix_recomputation():
    order = registration_order()
    items = population(order)
    project = projector_for(items)
    full_snapshot = FakeSnapshot(START + timedelta(hours=200), order)
    full = orchestrate_crowding_cohort(
        full_snapshot,
        registration_order=order,
        projector=project,
    )
    batch = cohort_orchestration_to_blind_batch(
        full,
        contract(),
        database_sha256="a" * 64,
    )
    prefix_runs = []
    for fraction, hours in ((0.50, 100), (0.75, 150)):
        prefix = orchestrate_crowding_cohort(
            replace(full_snapshot, cutoff_at=START + timedelta(hours=hours)),
            registration_order=order,
            projector=project,
        )
        prefix_batch = cohort_orchestration_to_blind_batch(
            prefix,
            contract(),
            database_sha256="a" * 64,
        )
        for symbol in contract()["prefix_audit"]["symbols"]:
            prefix_runs.append(
                {
                    "symbol": symbol,
                    "fraction": fraction,
                    "cutoff": prefix.cutoff_at.isoformat(),
                    "records": tuple(
                        row for row in prefix_batch.records if row["symbol"] == symbol
                    ),
                }
            )
    checks = audit_prefix_invariance(batch.records, prefix_runs, contract())
    assert len(checks) == 6
    assert all(item["exact_match"] for item in checks)

    Path("artifacts").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="artifacts") as directory:
        output = Path(directory) / "cohort-report.json"
        report = run_write_once_preflight(
            output_path=output,
            contract=contract(),
            registration_order=order,
            record_loader=lambda: batch,
            prefix_loader=lambda _: prefix_runs,
            synthetic=True,
        )
        assert report["status"] == "BLIND_PREFLIGHT_PASSED"
        assert report["terminal_episode_count"] == 103
        assert len(report["input_hashes"]["one_symbol_orchestration"]) == 64
        assert len(report["input_hashes"]["cohort_orchestration"]) == 64
        assert report["lifecycle_reconciliation"] == {
            "registration_order": list(order),
            "terminal_episode_count": 103,
            "active_episode_count": 1,
            "lifecycle_episode_count": 104,
            "terminal_records_reconciled": True,
        }


def test_terminal_nearest_rank_prefix_cutoffs_are_deterministic_and_inclusive():
    rows = []
    for symbol in contract()["prefix_audit"]["symbols"]:
        for index in range(1, 5):
            rows.append(
                {
                    "symbol": symbol,
                    "episode_key": f"{symbol}-{index}",
                    "terminal_at": (START + timedelta(hours=index)).isoformat(),
                }
            )
    cutoffs = derive_terminal_rank_prefix_cutoffs(
        rows,
        contract(),
        load_runner_policy(),
    )

    assert len(cutoffs) == 6
    assert {fraction for _, fraction, _ in cutoffs} == {0.5, 0.75}
    assert {
        cutoff.hour for _, _, cutoff in cutoffs
    } == {2, 3}


def test_locked_end_to_end_runner_wires_full_and_six_prefix_snapshots_atomically():
    order = registration_order()
    items = population(order)
    project = projector_for(items)
    calls = []

    def snapshot_loader(database_path, *, cutoff_at, cohort, resource_limits):
        calls.append((str(database_path), cutoff_at, cohort, resource_limits.maximum_symbols))
        return FakeSnapshot(cutoff_at=cutoff_at, cohort=cohort)

    def cohort_runner(snapshot, *, registration_order):
        return orchestrate_crowding_cohort(
            snapshot,
            registration_order=registration_order,
            projector=project,
        )

    Path("artifacts").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="artifacts") as directory:
        output = Path(directory) / "locked-runner-report.json"
        report = run_locked_end_to_end(
            output_path=output,
            database_path="synthetic-closed.sqlite3",
            full_cutoff_at=START + timedelta(hours=200),
            registration_order=order,
            contract=contract(),
            policy=load_runner_policy(),
            synthetic=True,
            snapshot_loader=snapshot_loader,
            cohort_runner=cohort_runner,
        )

        assert report["status"] == "BLIND_PREFLIGHT_PASSED"
        assert len(calls) == 7
        assert calls[0][2] == order
        assert calls[0][3] == 100
        assert all(len(item[2]) == item[3] == 1 for item in calls[1:])
        assert len(report["runner_evidence"]["prefix_runs"]) == 6
        assert report["runner_evidence"]["outcomes_accessed"] is False
        assert len(report["input_hashes"]["locked_runner"]) == 64
        assert len(report["input_hashes"]["runner_policy"]) == 64
        assert output.is_file()


def test_locked_runner_checks_readiness_before_calling_snapshot_loader():
    order = registration_order()
    calls = []

    def forbidden_loader(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("snapshot loader must remain closed")

    Path("artifacts").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="artifacts") as directory:
        output = Path(directory) / "must-not-exist.json"
        with pytest.raises(PermissionError, match="readiness-locked"):
            run_locked_end_to_end(
                output_path=output,
                database_path="real-closed.sqlite3",
                full_cutoff_at=START + timedelta(hours=200),
                registration_order=order,
                contract=contract(),
                policy=load_runner_policy(),
                readiness_attestation={"minimum_contiguous_oi_panels": 1},
                snapshot_loader=forbidden_loader,
            )
        assert calls == []
        assert not output.exists()


def test_locked_runner_rejects_noncanonical_cohort_before_snapshot_read():
    order = registration_order()
    calls = []

    def forbidden_loader(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("snapshot loader must remain closed")

    Path("artifacts").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="artifacts") as directory:
        output = Path(directory) / "must-not-exist.json"
        with pytest.raises(ValueError, match="frozen cohort manifest"):
            run_locked_end_to_end(
                output_path=output,
                database_path="synthetic-closed.sqlite3",
                full_cutoff_at=START + timedelta(hours=200),
                registration_order=tuple(reversed(order)),
                contract=contract(),
                policy=load_runner_policy(),
                synthetic=True,
                snapshot_loader=forbidden_loader,
            )
        assert calls == []
        assert not output.exists()


def test_locked_runner_rejects_attested_cutoff_mismatch_before_snapshot_read():
    order = registration_order()
    calls = []
    attested_cutoff = START + timedelta(hours=199)
    attestation = {
        "minimum_contiguous_oi_panels": 8653,
        "minimum_raw_funding_settlements": 91,
        "minimum_candidate_volume_bars": 2017,
        "contiguous_live_hours": 24,
        "unresolved_gaps": 0,
        "sqlite_quick_check": "ok",
        "worker_status": "FRESH",
        "supervisor_status": "FRESH",
        "authority": "OBSERVATION_ONLY",
        "input_cutoff": attested_cutoff.isoformat(),
        "database_sha256": "a" * 64,
    }

    def forbidden_loader(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("snapshot loader must remain closed")

    Path("artifacts").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="artifacts") as directory:
        output = Path(directory) / "must-not-exist.json"
        with pytest.raises(ValueError, match="cutoff conflicts"):
            run_locked_end_to_end(
                output_path=output,
                database_path="real-closed.sqlite3",
                full_cutoff_at=START + timedelta(hours=200),
                registration_order=order,
                contract=contract(),
                policy=load_runner_policy(),
                readiness_attestation=attestation,
                snapshot_loader=forbidden_loader,
            )
        assert calls == []
        assert not output.exists()


def test_locked_runner_prefix_failure_leaves_no_partial_report():
    order = registration_order()
    items = population(order)
    project = projector_for(items)
    calls = []

    def snapshot_loader(database_path, *, cutoff_at, cohort, resource_limits):
        calls.append(cohort)
        if len(calls) == 4:
            raise RuntimeError("synthetic prefix failure")
        return FakeSnapshot(cutoff_at=cutoff_at, cohort=cohort)

    def cohort_runner(snapshot, *, registration_order):
        return orchestrate_crowding_cohort(
            snapshot,
            registration_order=registration_order,
            projector=project,
        )

    Path("artifacts").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="artifacts") as directory:
        output = Path(directory) / "must-not-exist.json"
        with pytest.raises(RuntimeError, match="synthetic prefix failure"):
            run_locked_end_to_end(
                output_path=output,
                database_path="synthetic-closed.sqlite3",
                full_cutoff_at=START + timedelta(hours=200),
                registration_order=order,
                contract=contract(),
                policy=load_runner_policy(),
                synthetic=True,
                snapshot_loader=snapshot_loader,
                cohort_runner=cohort_runner,
            )
        assert len(calls) == 4
        assert not output.exists()
