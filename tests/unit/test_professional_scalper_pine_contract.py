from pathlib import Path
import re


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


def test_phase46_diagnostics_are_bounded_and_observation_only() -> None:
    source = _source()
    for token in (
        "aDiagnosticReason",
        "bDiagnosticReason",
        "aTerminalSubreason",
        "bTerminalSubreason",
        "diagnosticDirectionalTransitionEvent",
        "diagnosticTransition15mTime",
        "diagnosticActiveHigh",
        "diagnosticActiveLow",
        "diagnosticDashboard",
        "diagnosticLabels",
        "diagnosticHistory",
    ):
        assert token in source
    for reason in (
        "A_WAIT_DIRECTION",
        "A_WAIT_VOLATILITY",
        "A_WAIT_MICRO_BREAK",
        "A_DISPLACEMENT_TOO_WEAK",
        "A_NO_CAUSAL_TARGET",
        "A_WAIT_RESUMPTION",
        "A_RR_TOO_LOW",
        "B_WAIT_COMPRESSION",
        "B_WAIT_BREAKOUT",
        "B_BREAKOUT_DISPLACEMENT_WEAK",
        "B_NO_CAUSAL_TARGET",
        "B_WAIT_RETEST",
        "B_WAIT_RETEST_CONFIRM",
        "B_RR_TOO_LOW",
    ):
        assert reason in source
    assert "while array.size(labels) > history" in source
    assert "max_labels_count = 250" in source

    # Diagnostic facts may be assigned beside authoritative events, but no
    # pre-projection state transition or eligibility branch may depend on them.
    logic_prefix = source.split("// Phase 4.6 diagnostic projection", maxsplit=1)[0]
    for line in logic_prefix.splitlines():
        stripped = line.strip()
        if re.match(r"(?:if|else if)\b", stripped):
            assert "diagnostic" not in stripped.lower()


def test_phase46_does_not_change_actionable_contract_surface() -> None:
    source = _source()
    assert source.count("request.security(") == 2
    assert source.count("alertcondition(") == 11
    assert source.count("bool aValidLongEvent =") == 1
    assert source.count("bool aStrongLongEvent =") == 1
    assert source.count("bool aValidShortEvent =") == 1
    assert source.count("bool aStrongShortEvent =") == 1
    assert source.count("bool bValidLongEvent =") == 1
    assert source.count("bool bStrongLongEvent =") == 1
    assert source.count("bool bValidShortEvent =") == 1
    assert source.count("bool bStrongShortEvent =") == 1
    assert "sameTargetConflict = aPlanCandidate and bPlanCandidate" in source
    assert "aNRR >= minimumNetRR" in source
    assert "bNRR >= minimumNetRR" in source
