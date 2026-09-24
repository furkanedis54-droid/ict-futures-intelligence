import json
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

from scripts.validate_exp0038_entry_semantics import evaluate, is_wick_rejection


ROOT = Path(__file__).resolve().parents[2]
CONTRACT = json.loads(
    (ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/entry_semantics_v1.json").read_text(encoding="utf-8")
)


def test_registered_entry_semantics_are_outcome_blind_and_fail_closed() -> None:
    report = evaluate(deepcopy(CONTRACT))

    assert report["status"] == "ENTRY_SEMANTICS_V1_REGISTERED"
    assert all(report["checks"].values())
    assert report["blind_entry_fact_annotation_authorized"] is True
    assert report["outcome_replay_authorized"] is False
    assert report["production_authorized"] is False


def test_enabling_generic_reaction_route_invalidates_contract() -> None:
    contract = deepcopy(CONTRACT)
    contract["principles"]["generic_discretionary_reaction_route_allowed"] = True

    report = evaluate(contract)

    assert report["status"] == "ENTRY_SEMANTICS_INVALID"
    assert report["checks"]["generic_reaction_excluded"] is False


def test_bullish_wick_requires_ratio_and_directional_close() -> None:
    assert is_wick_rejection(
        open_price=Decimal("100"),
        high=Decimal("104"),
        low=Decimal("94"),
        close=Decimal("103"),
        direction="BULLISH",
    )
    assert not is_wick_rejection(
        open_price=Decimal("100"),
        high=Decimal("104"),
        low=Decimal("98"),
        close=Decimal("103"),
        direction="BULLISH",
    )


def test_bearish_wick_requires_ratio_and_directional_close() -> None:
    assert is_wick_rejection(
        open_price=Decimal("100"),
        high=Decimal("106"),
        low=Decimal("96"),
        close=Decimal("97"),
        direction="BEARISH",
    )
    assert not is_wick_rejection(
        open_price=Decimal("100"),
        high=Decimal("102"),
        low=Decimal("96"),
        close=Decimal("97"),
        direction="BEARISH",
    )


def test_zero_body_is_not_a_wick_confirmation() -> None:
    assert not is_wick_rejection(
        open_price=Decimal("100"),
        high=Decimal("105"),
        low=Decimal("95"),
        close=Decimal("100"),
        direction="BULLISH",
    )
