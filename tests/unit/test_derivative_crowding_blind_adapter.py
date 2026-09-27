from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest

from features.derivative_crowding import CrowdingEpisodeLifecycleStatus
from scripts.derivative_crowding_blind_adapter import (
    BlindRecordBatch,
    audit_prefix_invariance,
    lifecycle_to_terminal_record,
    run_write_once_preflight,
)
from scripts.validate_derivative_crowding_blind_preflight import CONTRACT_PATH


UTC = timezone.utc


def _contract():
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


def _component():
    return SimpleNamespace()


def _lifecycle(index, symbol, status, *, start=None):
    started = start or datetime(2026, 1, 1, tzinfo=UTC) + timedelta(hours=index)
    eligible = status is CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN
    points = tuple(
        SimpleNamespace(multiplier=multiplier, net_rr=Decimal(value))
        for multiplier, value in ((1, "1.8"), (2, "1.65"), (3, "1.5"))
    )
    prefix_components = {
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
    length = prefix_components[status]
    return SimpleNamespace(
        episode_key=f"episode-{index}",
        symbol=symbol,
        episode_started_at=started,
        terminal_at=started + timedelta(minutes=5),
        terminal=True,
        status=status,
        reason_code=f"REASON_{status.value}",
        reference_plan_count=int(eligible),
        observation_only=True,
        funding_or_path_outcome_read=False,
        oi_buildup=SimpleNamespace(qualifies=length >= 2),
        raid=_component() if length >= 3 else None,
        mss=_component() if length >= 4 else None,
        participation=(_component(),) if length >= 5 else (),
        fvg=_component() if length >= 6 else None,
        rejection=_component() if length >= 7 else None,
        entry=_component() if length >= 8 else None,
        stop=_component() if length >= 9 else None,
        target=_component() if length >= 9 else None,
        payoff=_component() if length >= 9 else None,
        cost_stress=SimpleNamespace(points=points) if eligible else None,
    )


def test_adapter_covers_all_thirteen_frozen_terminal_states():
    contract = _contract()
    statuses = [
        status
        for status in CrowdingEpisodeLifecycleStatus
        if status is not CrowdingEpisodeLifecycleStatus.ACTIVE
    ]
    records = [
        lifecycle_to_terminal_record(_lifecycle(i, "BTCUSDT", status), contract)
        for i, status in enumerate(statuses)
    ]
    assert len(records) == 13
    assert {record["status"] for record in records} == set(
        contract["funnel"]["terminal_statuses"]
    )
    assert all(record["outcomes_accessed"] is False for record in records)
    assert len(records[-1]["reached_stages"]) == 10
    assert records[-1]["net_rr_1x"] == 1.8
    assert len(records[0]["reached_stages"]) == 1


def test_adapter_rejects_active_nonterminal_and_outcome_tainted_lifecycle():
    contract = _contract()
    item = _lifecycle(0, "BTCUSDT", CrowdingEpisodeLifecycleStatus.MSS_EXPIRED)
    item.terminal = False
    with pytest.raises(ValueError, match="terminal lifecycle"):
        lifecycle_to_terminal_record(item, contract)
    item.terminal = True
    item.funding_or_path_outcome_read = True
    with pytest.raises(ValueError, match="outcome-blind"):
        lifecycle_to_terminal_record(item, contract)


def _synthetic_population():
    symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT"]
    symbols.extend(f"S{i:03d}" for i in range(7, 101))
    dev = [symbols[i - 1] for i in (1, 2, 3, 4)]
    held = [symbols[i - 1] for i in (5, 10)]
    observations = []
    for index in range(30):
        observations.append(
            _lifecycle(index, dev[index % 4], CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN)
        )
    for index in range(30, 50):
        observations.append(
            _lifecycle(index, held[index % 2], CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN)
        )
    noneligible = [
        status
        for status in CrowdingEpisodeLifecycleStatus
        if status not in (
            CrowdingEpisodeLifecycleStatus.ACTIVE,
            CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN,
        )
    ]
    for index in range(50, 100):
        observations.append(_lifecycle(index, symbols[index], noneligible[index % len(noneligible)]))
    records = [lifecycle_to_terminal_record(item, _contract()) for item in observations]
    return symbols, records


def _prefix_runs(records):
    runs = []
    contract = _contract()
    for symbol in contract["prefix_audit"]["symbols"]:
        selected = [record for record in records if record["symbol"] == symbol]
        cutoff = max(record["terminal_at"] for record in selected)
        for fraction in contract["prefix_audit"]["cutoff_fractions"]:
            runs.append(
                {
                    "symbol": symbol,
                    "fraction": fraction,
                    "cutoff": cutoff,
                    "records": selected,
                }
            )
    return runs


def test_six_prefix_harness_detects_future_suffix_mutation():
    _, records = _synthetic_population()
    runs = _prefix_runs(records)
    checks = audit_prefix_invariance(records, runs, _contract())
    assert len(checks) == 6
    assert all(check["exact_match"] for check in checks)
    runs[0]["records"][0] = {**runs[0]["records"][0], "reason_code": "MUTATED"}
    checks = audit_prefix_invariance(records, runs, _contract())
    assert checks[0]["exact_match"] is False


def test_synthetic_100_symbol_write_once_dry_run():
    symbols, records = _synthetic_population()
    Path("artifacts").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="artifacts") as directory:
        output = Path(directory) / "synthetic-report.json"
        report = run_write_once_preflight(
            output_path=output,
            contract=_contract(),
            registration_order=symbols,
            record_loader=lambda: records,
            prefix_loader=_prefix_runs,
            synthetic=True,
        )
        assert report["status"] == "BLIND_PREFLIGHT_PASSED"
        assert report["terminal_episode_count"] == 100
        assert report["run_mode"] == "SYNTHETIC_VALIDATION"
        assert json.loads(output.read_text(encoding="utf-8"))["outcomes_accessed"] is False
        with pytest.raises(FileExistsError, match="write-once"):
            run_write_once_preflight(
                output_path=output,
                contract=_contract(),
                registration_order=symbols,
                record_loader=lambda: records,
                prefix_loader=_prefix_runs,
                synthetic=True,
            )


def test_real_loader_is_never_called_before_readiness_passes():
    calls = []

    def forbidden_loader():
        calls.append("READ")
        raise AssertionError("loader must remain closed")

    Path("artifacts").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="artifacts") as directory:
        output = Path(directory) / "must-not-exist.json"
        with pytest.raises(PermissionError, match="readiness-locked"):
            run_write_once_preflight(
                output_path=output,
                contract=_contract(),
                registration_order=[f"S{i:03d}" for i in range(100)],
                record_loader=forbidden_loader,
                prefix_loader=lambda _: (),
                readiness_attestation={"minimum_contiguous_oi_panels": 1},
            )
        assert calls == []
        assert not output.exists()


def test_real_runner_rejects_loaded_database_identity_mismatch():
    symbols, records = _synthetic_population()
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
        "input_cutoff": "2026-01-31T00:00:00Z",
        "database_sha256": "a" * 64,
    }
    Path("artifacts").mkdir(exist_ok=True)
    with TemporaryDirectory(dir="artifacts") as directory:
        output = Path(directory) / "must-not-exist.json"
        with pytest.raises(ValueError, match="conflicts with readiness"):
            run_write_once_preflight(
                output_path=output,
                contract=_contract(),
                registration_order=symbols,
                record_loader=lambda: BlindRecordBatch(
                    records=tuple(records),
                    input_cutoff=attestation["input_cutoff"],
                    database_sha256="b" * 64,
                ),
                prefix_loader=_prefix_runs,
                readiness_attestation=attestation,
            )
        assert not output.exists()
