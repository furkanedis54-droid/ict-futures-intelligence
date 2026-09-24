import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from scripts.validate_exp0038_trade_plan_semantics import (
    DEFAULT_PATH,
    classify_daily_trend,
    evaluate,
    lifecycle_state,
    room_label,
    structural_invalidation,
    target_price,
)


CONTRACT = json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))
NOW = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)


def test_contract_is_valid_and_cannot_authorize_outcomes() -> None:
    result = evaluate(deepcopy(CONTRACT))
    assert result["status"] == "TRADE_PLAN_SEMANTICS_V1_VALID"
    assert all(result["checks"].values())
    assert result["outcome_replay_authorized"] is False
    assert result["production_authorized"] is False


def test_daily_trend_requires_both_swing_sequences() -> None:
    assert classify_daily_trend([Decimal("100"), Decimal("110")], [Decimal("90"), Decimal("95")]) == "BULLISH"
    assert classify_daily_trend([Decimal("110"), Decimal("100")], [Decimal("95"), Decimal("90")]) == "BEARISH"
    assert classify_daily_trend([Decimal("100"), Decimal("110")], [Decimal("95"), Decimal("90")]) == "UNRESOLVED"
    assert classify_daily_trend([Decimal("100")], [Decimal("90"), Decimal("95")]) == "UNRESOLVED"


def test_structural_stop_targets_and_room_are_directional() -> None:
    bullish_stop = structural_invalidation("BULLISH", Decimal("98"), Decimal("99"), Decimal("101"))
    assert bullish_stop == Decimal("98")
    assert target_price("BULLISH", Decimal("100"), bullish_stop, Decimal("2")) == Decimal("104")
    assert room_label("BULLISH", Decimal("100"), bullish_stop, Decimal("106")) == "GE_3R"

    bearish_stop = structural_invalidation("BEARISH", Decimal("102"), Decimal("99"), Decimal("101"))
    assert bearish_stop == Decimal("102")
    assert target_price("BEARISH", Decimal("100"), bearish_stop, Decimal("3")) == Decimal("94")
    assert room_label("BEARISH", Decimal("100"), bearish_stop, Decimal("95")) == "GE_2R_LT_3R"

    with pytest.raises(ValueError):
        target_price("BULLISH", Decimal("100"), Decimal("101"), Decimal("2"))
    with pytest.raises(ValueError):
        structural_invalidation("BULLISH", Decimal("98"), Decimal("101"), Decimal("99"))
    with pytest.raises(ValueError):
        room_label("SIDEWAYS", Decimal("100"), Decimal("98"), Decimal("106"))


def test_lifecycle_priority_is_fail_closed_and_missed_is_terminal() -> None:
    entry_at = NOW + timedelta(minutes=1)
    window_end = NOW + timedelta(hours=1)
    assert lifecycle_state(reference_entry_at=None, assessed_at=NOW, window_end=window_end, invalidated_before_entry=False, data_available=False) == "DATA_UNAVAILABLE"
    assert lifecycle_state(reference_entry_at=entry_at, assessed_at=NOW, window_end=window_end, invalidated_before_entry=True, data_available=True) == "INVALIDATED"
    assert lifecycle_state(reference_entry_at=window_end, assessed_at=NOW, window_end=window_end, invalidated_before_entry=False, data_available=True) == "EXPIRED"
    assert lifecycle_state(reference_entry_at=NOW - timedelta(minutes=1), assessed_at=NOW, window_end=window_end, invalidated_before_entry=False, data_available=True) == "MISSED"
    assert lifecycle_state(reference_entry_at=entry_at, assessed_at=NOW, window_end=window_end, invalidated_before_entry=False, data_available=True) == "PROPOSED"
    assert lifecycle_state(reference_entry_at=None, assessed_at=window_end + timedelta(minutes=1), window_end=window_end, invalidated_before_entry=False, data_available=True) == "EXPIRED"
    with pytest.raises(ValueError):
        lifecycle_state(reference_entry_at=None, assessed_at=datetime(2026, 1, 1), window_end=window_end, invalidated_before_entry=False, data_available=True)


def test_mutated_contract_fails_closed() -> None:
    contract = deepcopy(CONTRACT)
    contract["gates"]["outcome_replay_authorized"] = True
    result = evaluate(contract)
    assert result["status"] == "TRADE_PLAN_SEMANTICS_INVALID"
    assert result["blind_feasibility_annotation_authorized"] is False
