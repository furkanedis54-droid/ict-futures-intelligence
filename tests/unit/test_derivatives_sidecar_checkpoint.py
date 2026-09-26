from __future__ import annotations

from datetime import datetime, timedelta, timezone

from scripts.run_derivatives_sidecar_checkpoint import (
    expected_targets,
    panel_continuity,
    readiness_status,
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
            (symbol, target.isoformat()) for target in targets for symbol in symbols
        ],
        oi_rows=[
            (symbol, (target + timedelta(minutes=5)).isoformat())
            for target in targets for symbol in symbols
        ],
    )
    assert result["expected_panel_count"] == 2
    assert result["complete_panel_count"] == 2
    assert result["contiguous_prefix_panel_count"] == 2
    assert result["all_expected_panels_complete"] is True


def test_panel_continuity_stops_prefix_at_first_missing_symbol() -> None:
    epoch = datetime(2026, 9, 26, 14, 0, tzinfo=UTC)
    symbols = {"BTCUSDT", "ETHUSDT"}
    result = panel_continuity(
        eligible_symbols=symbols,
        epoch=epoch,
        interval_seconds=300,
        kline_rows=[
            ("BTCUSDT", epoch.isoformat()), ("ETHUSDT", epoch.isoformat()),
            ("BTCUSDT", (epoch + timedelta(minutes=5)).isoformat()),
        ],
        oi_rows=[
            (symbol, (epoch + timedelta(minutes=5)).isoformat()) for symbol in symbols
        ] + [
            (symbol, (epoch + timedelta(minutes=10)).isoformat()) for symbol in symbols
        ],
    )
    assert result["expected_panel_count"] == 2
    assert result["complete_panel_count"] == 1
    assert result["contiguous_prefix_panel_count"] == 1
    assert result["missing_or_invalid_panel_count"] == 1
    assert result["missing_or_invalid_panels"][0]["missing_kline_symbols"] == ["ETHUSDT"]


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
