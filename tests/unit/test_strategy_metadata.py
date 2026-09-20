from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from adapters.database import SQLiteTradeJournal
from core.domain import (
    DailyValueLocation,
    FVGBodyBand,
    FVGWidthBand,
    MarketTrend,
    ParticipationObservation,
    PDArrayQualityObservation,
    PlaybookClassification,
    PlaybookClassificationReason,
    PlaybookFamily,
    RelativeVolumeBand,
    SignalSide,
    StrategyMetadataObservation,
    StrategyMetadataQuality,
    StructureBreakType,
)


OBSERVED_AT = datetime(2026, 9, 20, 22, tzinfo=timezone.utc)


def observation() -> StrategyMetadataObservation:
    playbook = PlaybookClassification(
        signal_id="base",
        candidate_ref="candidate",
        family=PlaybookFamily.HTF_LIQUIDITY_REVERSAL,
        reason=PlaybookClassificationReason.DAILY_STRUCTURE_OPPOSED,
        signal_side=SignalSide.BUY,
        daily_direction_at_sweep=MarketTrend.BEARISH,
        daily_break_type_at_sweep=StructureBreakType.BOS,
        policy_version="playbook-v1",
    )
    pd_array = PDArrayQualityObservation(
        base_signal_id="base",
        confirmed_signal_id="confirmation",
        observed_at=OBSERVED_AT,
        daily_value_location=DailyValueLocation.ALIGNED,
        daily_range_position=0.4,
        fvg_width_atr20=0.5,
        fvg_width_band=FVGWidthBand.BALANCED,
        fvg_middle_body_fraction=0.8,
        fvg_body_band=FVGBodyBand.HIGH,
        aligned_active_ob_overlap=False,
        aligned_active_breaker_overlap=False,
        policy_version="pd-v1",
    )
    participation = ParticipationObservation(
        base_signal_id="base",
        confirmed_signal_id="confirmation",
        observed_at=OBSERVED_AT,
        mss_4h_relative_volume=1.1,
        mss_4h_band=RelativeVolumeBand.TYPICAL,
        confirmation_1h_relative_volume=1.8,
        confirmation_1h_band=RelativeVolumeBand.ELEVATED,
        policy_version="participation-v1",
    )
    return StrategyMetadataObservation(
        cohort_id="EXP-0022C-FORWARD-100-V1",
        symbol="BTCUSDT",
        observed_at=OBSERVED_AT,
        quality=StrategyMetadataQuality.LIVE,
        playbook=playbook,
        pd_array=pd_array,
        participation=participation,
        policy_version="exp0033-forward-strategy-metadata-v1",
    )


def test_strategy_metadata_is_immutable_and_idempotent() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        item = observation()
        first = journal.save_htf_strategy_metadata(item)
        second = journal.save_htf_strategy_metadata(item)
        row = journal.all_htf_strategy_metadata()[0]

        assert first[1] is True
        assert second == (first[0], False)
        assert row["cohort_id"] == "EXP-0022C-FORWARD-100-V1"
        assert row["playbook_family"] == "HTF_LIQUIDITY_REVERSAL"
        assert row["daily_value_location"] == "ALIGNED"
        assert row["fvg_body_band"] == "HIGH"
        assert row["confirmation_1h_band"] == "ELEVATED"
        assert row["quality"] == "LIVE"
        assert row["shadow"] == 1
    finally:
        journal.close()


def test_same_identity_cannot_be_rewritten_from_live_to_recovered() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        item = observation()
        journal.save_htf_strategy_metadata(item)
        with pytest.raises(ValueError, match="immutable strategy metadata conflicts"):
            journal.save_htf_strategy_metadata(
                replace(item, quality=StrategyMetadataQuality.RECOVERED)
            )
    finally:
        journal.close()


def test_component_identity_or_time_mismatch_is_rejected() -> None:
    item = observation()
    with pytest.raises(ValueError, match="confirmation identities"):
        replace(
            item,
            participation=replace(
                item.participation, confirmed_signal_id="different"
            ),
        )
    with pytest.raises(ValueError, match="observation time"):
        replace(item, observed_at=OBSERVED_AT + timedelta(hours=1))
