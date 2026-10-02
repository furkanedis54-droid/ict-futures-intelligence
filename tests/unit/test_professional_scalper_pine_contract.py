from pathlib import Path
import re

import pytest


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


def test_phase47_setup_a_resumption_anchor_covers_pre_reclaim_pullback_history() -> None:
    source = _source()
    first_touch = "aResumptionAnchor := aDirection == DIR_LONG ? high : low"
    pullback_update = "aResumptionAnchor := aDirection == DIR_LONG ? math.max(aResumptionAnchor, high) : math.min(aResumptionAnchor, low)"
    assert source.count(first_touch) == 1
    assert source.count(pullback_update) == 2
    assert source.index(first_touch) < source.index("if reclaimed")
    reclaim_block = source[source.index("if reclaimed") : source.index("// Setup B")]
    assert first_touch not in reclaim_block
    assert "bar_index > aArmedBar" in source

    # A reclaim bar is not necessarily the most extreme bar in the pullback.
    # The causal pre-trigger threshold must retain the earlier extreme.
    long_pullback_highs = [103.0, 105.0, 104.0]
    short_pullback_lows = [97.0, 95.0, 96.0]
    assert max(long_pullback_highs) == 105.0
    assert not (104.5 > max(long_pullback_highs))
    assert 105.1 > max(long_pullback_highs)
    assert min(short_pullback_lows) == 95.0
    assert not (95.5 < min(short_pullback_lows))
    assert 94.9 < min(short_pullback_lows)


def test_phase47_setup_a_gate_order_and_immutability_contract() -> None:
    source = _source()
    a_block = source[source.index("// Setup A") : source.index("// Setup B")]
    assert a_block.index("originBreached") < a_block.index("targetTouched") < a_block.index("ttlElapsed")
    assert a_block.index("levelTouched") < a_block.index("if reclaimed") < a_block.index("bool resumption")
    assert "aTarget := newTarget" in a_block
    assert a_block.count("aTarget :=") == 1
    assert "aOrigin := direction == DIR_LONG ? math.min(microLower, low) : math.max(microUpper, high)" in a_block
    assert "aPullbackExtreme - TICK" in a_block
    assert "aPullbackExtreme + TICK" in a_block
    assert "bar_index - aCreationBar > setupTTL" in a_block


def test_phase47_directional_hysteresis_requires_distinct_newer_bos() -> None:
    source = _source()
    assert "directionalState == DS_UP and bearBos" in source
    assert "pendingBosId := bearBosId" in source
    assert "bearBosId > pendingBosId" in source
    assert "directionalState == DS_DOWN and bullBos" in source
    assert "pendingBosId := bullBosId" in source
    assert "bullBosId > pendingBosId" in source
    assert "if qualifiedBull" in source
    assert "if qualifiedBear" in source
    assert "rangePersistenceCount >= rangePersistence" in source


def test_phase47_bos_lifecycle_is_consume_once_and_pivot_is_added_after_scan() -> None:
    source = _source()
    structure = source[source.index("if supportedTimeframe and barstate.isconfirmed and new15Publication") : source.index("// Confirmed 1H BOS context")]
    assert structure.index("if s15Close > levelPrice + TICK") < structure.index("if not na(s15PH)")
    assert structure.index("if s15Close < levelPrice - TICK") < structure.index("if not na(s15PL)")
    assert "array.remove(active15HighPrices, hiIndex)" in structure
    assert "array.remove(active15HighIds, hiIndex)" in structure
    assert "array.remove(active15LowPrices, loIndex)" in structure
    assert "array.remove(active15LowIds, loIndex)" in structure
    assert "if s15PH > last15High + TICK" in structure
    assert "f_removeLevel(active15HighIds, active15HighPrices, last15HighId)" in structure
    assert "if s15PL < last15Low - TICK" in structure
    assert "f_removeLevel(active15LowIds, active15LowPrices, last15LowId)" in structure


def test_phase47_setup_b_range_breakout_retest_contract_is_causal_and_symmetric() -> None:
    source = _source()
    b_block = source[source.index("// Setup B") : source.index("// N/O/P")]
    assert b_block.index("if bState == SS_WATCH") < b_block.index("if bState == SS_IDLE")
    assert "bar_index - bRangeCreationBar > setupTTL" in b_block
    assert "bar_index - bBreakoutBar > setupTTL" in b_block
    assert "bZoneLow := boundary - retestToleranceATR * previousAtr" in b_block
    assert "bZoneHigh := boundary + retestToleranceATR * previousAtr" in b_block
    assert "bool zoneIntersection = high >= bZoneLow and low <= bZoneHigh" in b_block
    assert "close > bRangeHigh and close > open" in b_block
    assert "close < bRangeLow and close < open" in b_block
    assert "close <= bRangeLow" in b_block
    assert "close >= bRangeHigh" in b_block
    assert b_block.count("bRangeHigh :=") == 1
    assert b_block.count("bRangeLow :=") == 1
    assert b_block.count("bRangeAtr := previousAtr") == 1
    assert b_block.count("bTarget :=") == 1


def test_phase47_target_selection_is_nearest_by_price_and_directionally_symmetric() -> None:
    source = _source()
    target_fn = source[source.index("f_nearestTarget") : source.index("f_bracketed")]
    assert "candidate > referencePrice and (na(bestPrice) or candidate < bestPrice)" in target_fn
    assert "candidate < referencePrice and (na(bestPrice) or candidate > bestPrice)" in target_fn
    assert "bestId := array.get(highIds, i)" in target_fn
    assert "bestId := array.get(lowIds, i)" in target_fn
    assert "f_levelActive(active15HighIds, aTargetId)" in source
    assert "f_levelActive(active15LowIds, aTargetId)" in source
    assert "f_levelActive(active15HighIds, bTargetId)" in source
    assert "f_levelActive(active15LowIds, bTargetId)" in source


def test_phase47_transaction_cost_math_is_symmetric_and_single_application() -> None:
    source = _source()
    assert "(entryFeePct + entrySlippagePct + roundTripSpreadPct / 2.0) / 100.0" in source
    assert "(exitFeePct + exitSlippagePct + roundTripSpreadPct / 2.0) / 100.0" in source

    entry_rate = exit_rate = 0.001

    def net_rr(direction: int, entry: float, stop: float, target: float) -> float:
        gross_risk = entry - stop if direction == 1 else stop - entry
        gross_reward = target - entry if direction == 1 else entry - target
        target_cost = entry * entry_rate + target * exit_rate
        stop_cost = entry * entry_rate + stop * exit_rate
        return (gross_reward - target_cost) / (gross_risk + stop_cost)

    assert net_rr(1, 100.0, 99.0, 103.0) == pytest.approx(2.3327773144)
    assert net_rr(-1, 100.0, 101.0, 97.0) == pytest.approx(2.3338884263)


def test_phase47_concurrency_resolves_before_events_and_preserves_distinct_targets() -> None:
    source = _source()
    conflict_pos = source.index("bool sameTargetConflict")
    event_pos = source.index("bool aValidLongEvent")
    assert conflict_pos < event_pos
    assert "aCandidateDirection == bCandidateDirection" in source
    assert "aCandidateTargetId == bCandidateTargetId" in source
    assert "aCandidateNetRR > bCandidateNetRR" in source
    assert "keepA := false" in source
    assert "bool aSelected = aPlanCandidate" in source
    assert "bool bSelected = bPlanCandidate" in source


def test_phase47_debug_projection_cannot_control_authoritative_logic() -> None:
    source = _source()
    logic_prefix, diagnostic_suffix = source.split("// Phase 4.6 diagnostic projection", maxsplit=1)
    for line in logic_prefix.splitlines():
        stripped = line.strip()
        if re.match(r"(?:if|else if)\b", stripped):
            assert "diagnostic" not in stripped.lower()
    for event_name in (
        "aValidLongEvent",
        "aStrongLongEvent",
        "aValidShortEvent",
        "aStrongShortEvent",
        "bValidLongEvent",
        "bStrongLongEvent",
        "bValidShortEvent",
        "bStrongShortEvent",
    ):
        declaration = source.index(f"bool {event_name} =")
        assert declaration < source.index("// Phase 4.6 diagnostic projection")
        assert f"alertcondition({event_name}," in diagnostic_suffix


def test_phase47_transition_diagnostics_snapshot_required_hysteresis_evidence() -> None:
    source = _source()
    for token in (
        "diagnosticTransitionBosDirection",
        "diagnosticTransitionBosId",
        "diagnosticTransitionPendingBefore",
        "diagnosticTransitionPendingAfter",
        "diagnosticTransitionDE",
        "diagnosticTransitionHighClass",
        "diagnosticTransitionLowClass",
        "diagnosticTransitionRangePersistence",
        "diagnosticTransitionRegimeEpoch",
        "transitionAuditDashboard",
        "DEBUG A Resumption Anchor",
    ):
        assert token in source


def test_phase47_reason_codes_prefer_persisted_terminal_and_match_breakout_gates() -> None:
    source = _source()
    a_reasons = source[source.index('string aDiagnosticReason') : source.index('string bDiagnosticReason')]
    b_reasons = source[source.index('string bDiagnosticReason') : source.index('// Q/S.')]
    assert a_reasons.index('if aState == SS_TERMINAL') < a_reasons.index('else if aPlanCandidate')
    assert b_reasons.index('if bState == SS_TERMINAL') < b_reasons.index('else if bPlanCandidate')
    assert 'diagnosticLongBreakAttempt' in b_reasons
    assert 'diagnosticShortBreakAttempt' in b_reasons
    assert 'diagnosticQualifiedBodyBreakAttempt and shock ? "B_SHOCK"' in b_reasons
    assert 'diagnosticQualifiedBodyBreakAttempt and volatilityState == VS_EXTREME ? "B_EXTREME_VOL"' in b_reasons


def test_phase47_static_pine_safety_guards() -> None:
    source = _source()
    assert source.count("(") == source.count(")")
    assert source.count("[") == source.count("]")
    assert source.count("request.security(") == 2
    assert "string text," not in source
    suspicious = re.compile(r"^\s*[+*/?:,]\s|[+*/?:]\s*$")
    for line_number, line in enumerate(source.splitlines(), start=1):
        if line.strip().startswith("//"):
            continue
        assert not suspicious.search(line), f"suspicious continuation at line {line_number}: {line}"


def test_phase47b_historical_audit_is_downstream_and_observation_only() -> None:
    source = _source()
    audit_marker = "// Phase 4.7B DEBUG-only historical self-audit"
    audit_position = source.index(audit_marker)
    assert audit_position > source.index("bool bStrongShortEvent =")
    assert audit_position > source.index("alertcondition(bStrongShortEvent,")
    authoritative_prefix = source[:audit_position]
    audit_suffix = source[audit_position:]
    assert "auditAExpectedAnchor" not in authoritative_prefix
    assert "auditDirectionalFailures" not in authoritative_prefix
    for event_name in (
        "aValidLongEvent",
        "aStrongLongEvent",
        "aValidShortEvent",
        "aStrongShortEvent",
        "bValidLongEvent",
        "bStrongLongEvent",
        "bValidShortEvent",
        "bStrongShortEvent",
    ):
        assert f"bool {event_name} =" in authoritative_prefix
        assert f"{event_name} :=" not in audit_suffix


def test_phase47b_expected_anchor_is_independently_derived() -> None:
    source = _source()
    audit = source[source.index("// Phase 4.7B DEBUG-only historical self-audit") : source.index("// T. Compact dashboard")]
    assert "auditAExpectedAnchor := auditADirection == DIR_LONG ? high : low" in audit
    assert "auditAExpectedAnchor := auditADirection == DIR_LONG ? math.max(auditAExpectedAnchor, high) : math.min(auditAExpectedAnchor, low)" in audit
    assert "auditLevelTouched = auditADirection == DIR_LONG ? low <= auditABrokenLevel : high >= auditABrokenLevel" in audit
    assert "auditReclaimed = auditADirection == DIR_LONG ? close > auditABrokenLevel : close < auditABrokenLevel" in audit
    assert "auditAExpectedAnchor := aResumptionAnchor" not in audit
    assert "auditAExpectedAnchor := aPullbackExtreme" not in audit
    assert "auditAPullbackStarted := not na(aPullbackStartBar)" not in audit
    assert "auditAArmed := not na(aArmedBar)" not in audit


def test_phase47b_anchor_pass_and_fail_fixtures() -> None:
    def audit_anchor(direction: int, highs: list[float], lows: list[float], actual: float) -> str:
        expected = max(highs) if direction == 1 else min(lows)
        return "A_ANCHOR_PASS" if actual == expected else "A_ANCHOR_FAIL"

    assert audit_anchor(1, [103.0, 105.0, 104.0], [99.0, 98.0, 100.0], 105.0) == "A_ANCHOR_PASS"
    assert audit_anchor(1, [103.0, 105.0, 104.0], [99.0, 98.0, 100.0], 104.0) == "A_ANCHOR_FAIL"
    assert audit_anchor(-1, [101.0, 102.0, 100.0], [97.0, 95.0, 96.0], 95.0) == "A_ANCHOR_PASS"
    assert audit_anchor(-1, [101.0, 102.0, 100.0], [97.0, 95.0, 96.0], 96.0) == "A_ANCHOR_FAIL"


def test_phase47b_same_bar_and_bos_confirmation_fixtures() -> None:
    def resumption_is_causal(armed_bar: int, trigger_bar: int) -> bool:
        return trigger_bar > armed_bar

    def second_bos_is_valid(pending_bos_id: int, candidate_bos_id: int) -> bool:
        return candidate_bos_id > pending_bos_id

    assert not resumption_is_causal(100, 100)
    assert resumption_is_causal(100, 101)
    assert not second_bos_is_valid(200, 200)
    assert not second_bos_is_valid(200, 199)
    assert second_bos_is_valid(200, 201)

    source = _source()
    assert "auditATriggerOnArmedBar := bar_index == auditAArmedBar or bar_index == aArmedBar" in source
    assert "auditDuplicateBosConfirmationFailures += 1" in source
    assert "auditInvalidBosOrderingFailures += 1" in source
    assert "diagnosticTransitionBosId > diagnosticTransitionPendingBefore" in source
