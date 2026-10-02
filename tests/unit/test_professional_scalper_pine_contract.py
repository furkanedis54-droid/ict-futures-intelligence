from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PINE = ROOT / "tools" / "tradingview" / "PROFESSIONAL_SCALPER_RESEARCH_MVP_V0_1.pine"


def _source() -> str:
    return PINE.read_text(encoding="utf-8")


def test_professional_scalper_is_indicator_with_required_header() -> None:
    source = _source()
    assert source.startswith("//@version=6")
    assert 'indicator("Professional Scalper — Research MVP v0.1"' in source
    assert "strategy(" not in source
    for notice in (
        "RESEARCH SOFTWARE",
        "NO PROFITABILITY CLAIM",
        "CONFIRMED-BAR SIGNALS",
        "NO EXCHANGE FILL KNOWLEDGE",
        "RESEARCH DEFAULTS NOT VALIDATED",
    ):
        assert notice in source


def test_professional_scalper_preserves_causal_publication_contract() -> None:
    source = _source()
    assert source.count("request.security(") == 2
    assert source.count("lookahead = barmerge.lookahead_on") == 2
    assert "close[1]" in source
    assert "time_close[1]" in source
    assert "barmerge.lookahead_off" not in source
    assert "barstate.isconfirmed" in source
    assert "ta.highest(high[1], microWindow)" in source
    assert "ta.lowest(low[1], microWindow)" in source
    assert "high[flank] > high[flank + i] + TICK" in source
    assert "high[flank] >= high[flank - i] - TICK" in source
    assert "low[flank] < low[flank + i] - TICK" in source
    assert "low[flank] <= low[flank - i] + TICK" in source


def test_professional_scalper_contains_only_frozen_information_families() -> None:
    source = _source().lower()
    for prohibited in (
        "ta.rsi",
        "ta.macd",
        "ta.stoch",
        "supertrend",
        "ichimoku",
        "ta.ema",
        "ta.vwap",
        "exceptional",
        "confidence %",
        "probability %",
    ):
        assert prohibited not in source
    assert "f_momentumvote" in source
    assert "currentrvol" in source
    assert "latest1hbosdirection" in source


def test_professional_scalper_has_cost_and_immutable_plan_fields() -> None:
    source = _source()
    for token in (
        "grossRisk",
        "grossReward",
        "targetCost",
        "stopCost",
        "netReward",
        "netRisk",
        "netRR",
        "latestPlanId",
        "latestEntry",
        "latestStop",
        "latestTarget",
        "latestNetRR",
    ):
        assert token in source
    assert "netReward > 0.0 and netRisk > 0.0" in source
    assert "aNRR >= minimumNetRR" in source
    assert "bNRR >= minimumNetRR" in source


def test_chart_and_alerts_share_exact_actionable_events() -> None:
    source = _source()
    event_names = (
        "aValidLongEvent",
        "aStrongLongEvent",
        "aValidShortEvent",
        "aStrongShortEvent",
        "bValidLongEvent",
        "bStrongLongEvent",
        "bValidShortEvent",
        "bStrongShortEvent",
    )
    for event_name in event_names:
        assert f"bool {event_name} =" in source
        assert f"alertcondition({event_name}," in source
        assert f"if {event_name}" in source


def test_setup_a_identity_contains_causal_micro_anchor_and_target() -> None:
    source = _source()
    assert "int microAnchorWindowEnd = time_close[1]" in source
    assert "int microAnchorTicks = math.round(aBrokenLevel / TICK)" in source
    assert '"|M|" + str.tostring(microAnchorWindowEnd)' in source
    assert '"|T|" + str.tostring(newTargetId)' in source


def test_unsupported_timeframe_and_disabled_research_tracker_fail_closed() -> None:
    source = _source()
    assert "supportedTimeframe and barstate.isconfirmed" in source
    assert '"UNSUPPORTED TF"' in source
    assert "HYPOTHETICAL_ACTIVE" not in source
    assert "ENTRY_TOUCHED_UNVERIFIED" not in source
