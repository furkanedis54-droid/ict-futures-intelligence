from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json

from scripts.run_derivatives_sidecar_checkpoint import (
    append_trend_observation,
    collection_run_health,
    compact_trend_observation,
    expected_targets,
    panel_continuity,
    readiness_status,
    supervisor_event_audit,
)


UTC = timezone.utc


def test_expected_targets_are_inclusive_and_strictly_five_minute() -> None:
    epoch = datetime(2026, 9, 26, 14, 0, tzinfo=UTC)
    assert expected_targets(
        epoch, epoch + timedelta(minutes=10), interval_seconds=300
    ) == (epoch, epoch + timedelta(minutes=5), epoch + timedelta(minutes=10))


def test_panel_continuity_aligns_oi_to_the_closed_kline_target() -> None:
    epoch = datetime(2026, 9, 26, 14, 0, tzinfo=UTC)
    symbols = {"BTCUSDT", "ETHUSDT"}
    targets = (epoch, epoch + timedelta(minutes=5))
    result = panel_continuity(
        eligible_symbols=symbols,
        epoch=epoch,
        interval_seconds=300,
        kline_rows=[
            (symbol, target.isoformat(), "LIVE")
            for target in targets for symbol in symbols
        ],
        oi_rows=[
            (symbol, (target + timedelta(minutes=5)).isoformat(), "LIVE")
            for target in targets for symbol in symbols
        ],
    )
    assert result["expected_panel_count"] == 2
    assert result["complete_panel_count"] == 2
    assert result["contiguous_prefix_panel_count"] == 2
    assert result["live_contiguous_suffix_panel_count"] == 2
    assert result["all_expected_panels_complete"] is True


def test_panel_continuity_stops_prefix_at_first_missing_symbol() -> None:
    epoch = datetime(2026, 9, 26, 14, 0, tzinfo=UTC)
    symbols = {"BTCUSDT", "ETHUSDT"}
    result = panel_continuity(
        eligible_symbols=symbols,
        epoch=epoch,
        interval_seconds=300,
        kline_rows=[
            ("BTCUSDT", epoch.isoformat(), "LIVE"),
            ("ETHUSDT", epoch.isoformat(), "LIVE"),
            ("BTCUSDT", (epoch + timedelta(minutes=5)).isoformat(), "LIVE"),
        ],
        oi_rows=[
            (symbol, (epoch + timedelta(minutes=5)).isoformat(), "LIVE")
            for symbol in symbols
        ] + [
            (symbol, (epoch + timedelta(minutes=10)).isoformat(), "LIVE")
            for symbol in symbols
        ],
    )
    assert result["expected_panel_count"] == 2
    assert result["complete_panel_count"] == 1
    assert result["contiguous_prefix_panel_count"] == 1
    assert result["missing_or_invalid_panel_count"] == 1
    assert result["missing_or_invalid_panels"][0]["missing_kline_symbols"] == ["ETHUSDT"]


def test_recovered_panel_is_complete_but_resets_live_attestation_suffix() -> None:
    epoch = datetime(2026, 9, 26, 14, 0, tzinfo=UTC)
    symbols = {"BTCUSDT"}
    targets = tuple(epoch + timedelta(minutes=5 * index) for index in range(3))
    result = panel_continuity(
        eligible_symbols=symbols,
        epoch=epoch,
        interval_seconds=300,
        kline_rows=[
            ("BTCUSDT", target.isoformat(), "RECOVERED" if index == 1 else "LIVE")
            for index, target in enumerate(targets)
        ],
        oi_rows=[
            (
                "BTCUSDT",
                (target + timedelta(minutes=5)).isoformat(),
                "RECOVERED" if index == 1 else "LIVE",
            )
            for index, target in enumerate(targets)
        ],
    )

    assert result["complete_panel_count"] == 3
    assert result["contiguous_prefix_panel_count"] == 3
    assert result["non_live_panel_count"] == 1
    assert result["live_contiguous_suffix_panel_count"] == 1


def test_readiness_status_never_skips_operational_or_warmup_gates() -> None:
    assert readiness_status(
        health_ok=False, attestation_24h_ready=False,
        warmup_30d_ready=False, funding_ready=False,
    ) == "DEGRADED"
    assert readiness_status(
        health_ok=True, attestation_24h_ready=False,
        warmup_30d_ready=False, funding_ready=False,
    ) == "COLLECTING_24H_ATTESTATION"
    assert readiness_status(
        health_ok=True, attestation_24h_ready=True,
        warmup_30d_ready=False, funding_ready=True,
    ) == "COLLECTING_30D_AND_90_FUNDING_WARMUP"
    assert readiness_status(
        health_ok=True, attestation_24h_ready=True,
        warmup_30d_ready=True, funding_ready=True,
    ) == "READY_FOR_CAUSAL_PREFIX_PREFLIGHT"


def test_supervisor_event_audit_preserves_restart_evidence_and_continuity(
    tmp_path,
) -> None:
    epoch = datetime(2026, 9, 26, 14, 0, tzinfo=UTC)
    path = tmp_path / "events.jsonl"
    events = [
        ("SUPERVISOR_STARTED", epoch + timedelta(minutes=1), {}),
        ("CHILD_STARTED", epoch + timedelta(minutes=1), {}),
        ("SIDECAR_HEALTH_CHANGED", epoch + timedelta(minutes=1), {"to_status": "FRESH"}),
        ("HEALTH_ATTESTATION", epoch + timedelta(minutes=1), {"health_status": "FRESH"}),
        ("SUPERVISOR_STARTED", epoch + timedelta(hours=2), {}),
        ("CHILD_STARTED", epoch + timedelta(hours=2), {}),
        ("SIDECAR_HEALTH_CHANGED", epoch + timedelta(hours=2), {"to_status": "FRESH"}),
        ("HEALTH_ATTESTATION", epoch + timedelta(hours=2), {"health_status": "FRESH"}),
    ]
    payloads = []
    for index, (event_type, occurred_at, details) in enumerate(events):
        payloads.append({
            "schema_version": 1,
            "event_type": event_type,
            "session_id": f"session-{index // 4}",
            "occurred_at": occurred_at.isoformat(),
            "details": details,
            "authority": "OBSERVATION_ONLY",
            "strategy_decisions": False,
            "telegram_mutation": False,
            "real_order_submission": False,
        })
    path.write_text(
        "\n".join(json.dumps(payload) for payload in payloads) + "\n",
        encoding="utf-8",
    )

    result = supervisor_event_audit(
        path,
        epoch=epoch,
        now=epoch + timedelta(hours=3),
        maximum_attestation_gap_seconds=7200,
    )

    assert result["healthy"] is True
    assert result["session_count"] == 2
    assert result["supervisor_start_count"] == 2
    assert result["child_start_count"] == 2
    assert result["restart_request_count"] == 0
    assert result["attestation_count"] == 2
    assert result["latest_health_status"] == "FRESH"


def test_supervisor_event_audit_fails_closed_on_overdue_or_unsafe_history(
    tmp_path,
) -> None:
    epoch = datetime(2026, 9, 26, 14, 0, tzinfo=UTC)
    path = tmp_path / "events.jsonl"
    path.write_text(json.dumps({
        "schema_version": 1,
        "event_type": "HEALTH_ATTESTATION",
        "session_id": "session",
        "occurred_at": (epoch + timedelta(minutes=1)).isoformat(),
        "details": {"health_status": "FRESH"},
        "authority": "OBSERVATION_ONLY",
        "strategy_decisions": False,
        "telegram_mutation": False,
        "real_order_submission": True,
    }) + "\n", encoding="utf-8")

    result = supervisor_event_audit(
        path,
        epoch=epoch,
        now=epoch + timedelta(hours=7),
        maximum_attestation_gap_seconds=7200,
    )

    assert result["healthy"] is False
    assert result["authority_violation_count"] == 1
    assert result["attestation_continuity_ok"] is False


def test_historical_attestation_gap_stays_visible_without_poisoning_current_health(
    tmp_path,
) -> None:
    epoch = datetime(2026, 9, 26, 14, 0, tzinfo=UTC)
    now = epoch + timedelta(hours=20)
    path = tmp_path / "events.jsonl"
    events = []
    for index, occurred_at in enumerate((
        epoch + timedelta(minutes=1),
        now - timedelta(hours=7),
        now - timedelta(hours=1),
    )):
        events.append({
            "schema_version": 1,
            "event_type": "HEALTH_ATTESTATION",
            "session_id": f"session-{index}",
            "occurred_at": occurred_at.isoformat(),
            "details": {"health_status": "FRESH"},
            "authority": "OBSERVATION_ONLY",
            "strategy_decisions": False,
            "telegram_mutation": False,
            "real_order_submission": False,
        })
    path.write_text(
        "\n".join(json.dumps(event) for event in events) + "\n",
        encoding="utf-8",
    )

    result = supervisor_event_audit(
        path,
        epoch=epoch,
        now=now,
        maximum_attestation_gap_seconds=7200,
    )

    assert result["status"] == "HEALTHY"
    assert result["current_healthy"] is True
    assert result["historical_status"] == "INCIDENTS_RECORDED"
    assert result["attestation_continuity_ok"] is False
    assert result["maximum_attestation_gap_seconds"] > 7200


def test_recovered_run_incident_is_preserved_without_permanent_current_alarm() -> None:
    report = collection_run_health(
        [
            {"status": "DEGRADED"},
            {"status": "COMPLETE"},
        ],
        unresolved_gap_count=0,
    )

    assert report == {
        "current_healthy": True,
        "latest_status": "COMPLETE",
        "historical_non_complete_count": 1,
        "historical_incidents_preserved": True,
    }


def test_latest_failed_run_or_unresolved_gap_fails_current_health() -> None:
    assert collection_run_health(
        [{"status": "COMPLETE"}, {"status": "DEGRADED"}],
        unresolved_gap_count=0,
    )["current_healthy"] is False
    assert collection_run_health(
        [{"status": "DEGRADED"}, {"status": "COMPLETE"}],
        unresolved_gap_count=1,
    )["current_healthy"] is False


def test_compact_trend_history_is_append_only_and_idempotent(tmp_path) -> None:
    checkpoint = {
        "generated_at": "2026-09-29T15:15:00+00:00",
        "continuity": {
            "expected_panel_count": 880,
            "complete_panel_count": 800,
            "missing_or_invalid_panel_count": 80,
            "contiguous_prefix_panel_count": 725,
            "live_contiguous_suffix_panel_count": 75,
        },
        "funding_warmup": {"minimum_observed_per_eligible_symbol": 14},
    }
    history = tmp_path / "trend.jsonl"

    compact = compact_trend_observation(checkpoint)
    assert compact["missing_or_invalid_panel_count"] == 80
    assert compact["changes_trading_decisions"] is False
    assert compact["real_order_submission"] is False
    assert append_trend_observation(history, checkpoint) is True
    assert append_trend_observation(history, checkpoint) is False

    rows = [json.loads(line) for line in history.read_text(encoding="utf-8").splitlines()]
    assert rows == [compact]
