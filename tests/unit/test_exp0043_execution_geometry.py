from datetime import datetime, timezone
from decimal import Decimal

from scripts.run_exp0040_oos_replay import ReplayPlan
from scripts.run_exp0043_execution_geometry import diagnose_plan


NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _plan(*, side="BUY", entry="100", stop="90", target="120"):
    return ReplayPlan(
        "PRIMARY:TEST", "TESTUSDT", side, NOW,
        Decimal(entry), Decimal(stop), Decimal(target),
    )


def test_diagnostic_separates_raw_geometry_failure_from_slippage_crossing():
    raw_failure = diagnose_plan(
        _plan(target="114"), Decimal("100"), Decimal("99"),
        slippage=Decimal("0.0002"), minimum_live_rr=Decimal("1.5"),
    )
    crossing = diagnose_plan(
        _plan(target="115.02"), Decimal("100"), Decimal("99"),
        slippage=Decimal("0.0002"), minimum_live_rr=Decimal("1.5"),
    )
    assert raw_failure["classification"] == "RAW_GEOMETRY_BELOW_1_5"
    assert crossing["raw_rr"] >= 1.5
    assert crossing["live_rr_after_1x_slippage"] < 1.5
    assert crossing["classification"] == "SLIPPAGE_CROSSED_1_5"


def test_diagnostic_preserves_directional_symmetry_and_passes_good_geometry():
    buy = diagnose_plan(
        _plan(), Decimal("100"), Decimal("99"),
        slippage=Decimal("0.0002"), minimum_live_rr=Decimal("1.5"),
    )
    sell = diagnose_plan(
        _plan(side="SELL", stop="110", target="80"), Decimal("100"), Decimal("101"),
        slippage=Decimal("0.0002"), minimum_live_rr=Decimal("1.5"),
    )
    assert buy["classification"] == sell["classification"] == "EXECUTION_RR_PASS"
    assert buy["raw_rr"] == sell["raw_rr"] == 2.0
    assert buy["signed_confirmation_to_entry_gap_bps"] > 0
    assert sell["signed_confirmation_to_entry_gap_bps"] > 0


def test_diagnostic_marks_open_beyond_structure_as_missed():
    row = diagnose_plan(
        _plan(), Decimal("121"), Decimal("120"),
        slippage=Decimal("0.0002"), minimum_live_rr=Decimal("1.5"),
    )
    assert row["classification"] == "MISSED_NOT_EXECUTED"
