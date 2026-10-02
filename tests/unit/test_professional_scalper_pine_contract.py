from pathlib import Path
from dataclasses import dataclass, replace
import re
from statistics import median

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


@dataclass(frozen=True)
class _ResearchPlan:
    plan_id: str
    setup: str
    direction: int
    quality: str
    plan_bar: int
    entry: float
    stop: float
    target: float
    net_rr: float
    horizon: int = 48


class _ResearchTracker:
    """Small independent oracle for the Phase 5 observation contract."""

    def __init__(self) -> None:
        self.seen: set[str] = set()
        self.pending: list[_ResearchPlan] = []
        self.outcomes: dict[str, str] = {}
        self.duplicates = 0

    def add(self, plan: _ResearchPlan) -> bool:
        if plan.plan_id in self.seen:
            self.duplicates += 1
            return False
        self.seen.add(plan.plan_id)
        # Store a value copy so later replacement of the caller's fixture
        # cannot mutate the ledger record.
        self.pending.append(replace(plan))
        return True

    def step(self, bar: int, high: float, low: float) -> None:
        # Reverse removal is deliberately part of the reference contract.
        for index in range(len(self.pending) - 1, -1, -1):
            plan = self.pending[index]
            if bar <= plan.plan_bar:
                continue
            target = high >= plan.target if plan.direction == 1 else low <= plan.target
            stop = low <= plan.stop if plan.direction == 1 else high >= plan.stop
            outcome = (
                "AMBIGUOUS"
                if target and stop
                else "TARGET"
                if target
                else "STOP"
                if stop
                else "EXPIRED"
                if bar >= plan.plan_bar + plan.horizon
                else "PENDING"
            )
            if outcome != "PENDING":
                self.outcomes.setdefault(plan.plan_id, outcome)
                self.pending.pop(index)


def _plan(
    plan_id: str = "P1",
    *,
    setup: str = "A",
    direction: int = 1,
    quality: str = "VALID",
    plan_bar: int = 10,
    horizon: int = 48,
) -> _ResearchPlan:
    if direction == 1:
        return _ResearchPlan(plan_id, setup, direction, quality, plan_bar, 100.0, 99.0, 102.0, 1.7, horizon)
    return _ResearchPlan(plan_id, setup, direction, quality, plan_bar, 100.0, 101.0, 98.0, 1.7, horizon)


def test_phase5_one_selected_plan_creates_one_immutable_record_and_duplicate_is_rejected() -> None:
    tracker = _ResearchTracker()
    original = _plan()
    assert tracker.add(original)
    assert not tracker.add(original)
    assert len(tracker.pending) == 1
    assert tracker.duplicates == 1
    changed_fixture = replace(original, target=110.0)
    assert changed_fixture.target == 110.0
    assert tracker.pending[0].target == 102.0


@pytest.mark.parametrize(
    ("direction", "bar_high", "bar_low", "expected"),
    (
        (1, 102.1, 99.5, "TARGET"),
        (1, 101.0, 98.9, "STOP"),
        (1, 102.1, 98.9, "AMBIGUOUS"),
        (-1, 100.5, 97.9, "TARGET"),
        (-1, 101.1, 99.0, "STOP"),
        (-1, 101.1, 97.9, "AMBIGUOUS"),
    ),
)
def test_phase5_long_short_ohlc_outcome_contract(
    direction: int, bar_high: float, bar_low: float, expected: str
) -> None:
    tracker = _ResearchTracker()
    tracker.add(_plan(direction=direction))
    tracker.step(11, bar_high, bar_low)
    assert tracker.outcomes["P1"] == expected


def test_phase5_plan_bar_is_excluded_and_no_touch_stays_pending() -> None:
    tracker = _ResearchTracker()
    tracker.add(_plan())
    tracker.step(10, 103.0, 98.0)
    assert tracker.outcomes == {}
    tracker.step(11, 101.0, 99.5)
    assert tracker.outcomes == {}
    assert len(tracker.pending) == 1


def test_phase5_horizon_expiration_and_terminal_outcome_immutability() -> None:
    tracker = _ResearchTracker()
    tracker.add(_plan(horizon=2))
    tracker.step(11, 101.0, 99.5)
    tracker.step(12, 101.0, 99.5)
    assert tracker.outcomes["P1"] == "EXPIRED"
    tracker.step(13, 103.0, 98.0)
    assert tracker.outcomes["P1"] == "EXPIRED"


def test_phase5_multiple_pending_plans_resolve_independently_without_removal_skip() -> None:
    tracker = _ResearchTracker()
    tracker.add(_plan("LONG", direction=1))
    tracker.add(replace(_plan("SHORT", setup="B", direction=-1), stop=103.0))
    tracker.step(11, 102.1, 99.5)
    assert tracker.outcomes == {"LONG": "TARGET"}
    assert [plan.plan_id for plan in tracker.pending] == ["SHORT"]
    tracker.step(12, 100.5, 97.9)
    assert tracker.outcomes == {"LONG": "TARGET", "SHORT": "TARGET"}
    assert tracker.pending == []


def test_phase5_dimension_counters_and_histogram_partition_plan_population() -> None:
    plans = (
        _plan("A-L-V", setup="A", direction=1, quality="VALID"),
        _plan("A-S-S", setup="A", direction=-1, quality="STRONG"),
        _plan("B-L-S", setup="B", direction=1, quality="STRONG"),
        replace(_plan("B-S-V", setup="B", direction=-1, quality="VALID"), net_rr=3.2),
    )
    assert sum(plan.setup == "A" for plan in plans) + sum(plan.setup == "B" for plan in plans) == len(plans)
    assert sum(plan.direction == 1 for plan in plans) + sum(plan.direction == -1 for plan in plans) == len(plans)
    assert sum(plan.quality == "VALID" for plan in plans) + sum(plan.quality == "STRONG" for plan in plans) == len(plans)
    buckets = [0, 0, 0, 0, 0]
    for plan in plans:
        index = 0 if plan.net_rr < 1.75 else 1 if plan.net_rr < 2.0 else 2 if plan.net_rr < 2.5 else 3 if plan.net_rr < 3.0 else 4
        buckets[index] += 1
    assert sum(buckets) == len(plans)


def test_phase5_strict_and_pessimistic_statistics_preserve_ambiguity() -> None:
    outcomes = {"T": "TARGET", "S": "STOP", "A": "AMBIGUOUS", "E": "EXPIRED"}
    targets = sum(value == "TARGET" for value in outcomes.values())
    stops = sum(value == "STOP" for value in outcomes.values())
    ambiguous = sum(value == "AMBIGUOUS" for value in outcomes.values())
    strict_rate = targets / (targets + stops)
    pessimistic_rate = targets / (targets + stops + ambiguous)
    strict_expectancy = (2.0 - 1.0) / 2
    pessimistic_expectancy = (2.0 - 1.0 - 1.0) / 3
    assert strict_rate == 0.5
    assert pessimistic_rate == pytest.approx(1 / 3)
    assert strict_expectancy == 0.5
    assert pessimistic_expectancy == 0.0
    assert outcomes["A"] == "AMBIGUOUS"
    assert "E" not in {key for key, value in outcomes.items() if value in {"TARGET", "STOP", "AMBIGUOUS"}}


def test_phase5_rr_median_contract_for_odd_and_even_samples() -> None:
    assert median([1.5, 2.0, 3.0]) == 2.0
    assert median([1.5, 2.0, 2.5, 3.0]) == 2.25


def test_phase5_funnel_and_terminal_reason_events_count_once_per_identity() -> None:
    seen_stages: set[tuple[str, str]] = set()
    seen_reasons: set[tuple[str, str]] = set()
    stage_count = 0
    reason_count = 0
    for key in (("A1", "CREATED"), ("A1", "CREATED"), ("A1", "ARMED"), ("A1", "ARMED")):
        if key not in seen_stages:
            seen_stages.add(key)
            stage_count += 1
    for key in (("A1", "RR_TOO_LOW"), ("A1", "RR_TOO_LOW")):
        if key not in seen_reasons:
            seen_reasons.add(key)
            reason_count += 1
    assert stage_count == 2
    assert reason_count == 1


def test_phase5_source_is_downstream_debug_independent_and_unsupported_tf_safe() -> None:
    source = _source()
    phase5 = source[source.index("// Phase 5 research accounting") :]
    assert source.index("// Phase 5 research accounting") > source.index("alertcondition(anyExpiredEvent,")
    assert "if supportedTimeframe and barstate.isconfirmed" in phase5
    assert "if debugMode" not in phase5.split("// Phase 4.7B DEBUG-only historical self-audit", maxsplit=1)[0]
    assert 'supportedTimeframe ? researchPlanCount : na' in source
    assert '"5m REQUIRED"' in source


def test_phase5_source_uses_authoritative_selected_plan_snapshots_and_next_bar_observation() -> None:
    source = _source()
    phase5 = source[source.index("// Phase 5 research accounting") : source.index("// Phase 4.7B DEBUG-only historical self-audit")]
    assert "researchCandidateIndex == 0 ? aSelected : bSelected" in phase5
    assert "researchIsA ? aCandidateEntry : bCandidateEntry" in phase5
    assert "researchIsA ? aCandidateStop : bCandidateStop" in phase5
    assert "researchIsA ? aCandidateTarget : bCandidateTarget" in phase5
    assert "researchIsA ? aCandidateNetRR : bCandidateNetRR" in phase5
    assert "if bar_index > storedPlanBar" in phase5
    assert "bar_index >= storedDeadline ? OUTCOME_EXPIRED" in phase5


def test_phase5_source_preserves_outcome_ambiguity_multiple_pending_and_immutability_audits() -> None:
    source = _source()
    phase5 = source[source.index("// Phase 5 research accounting") : source.index("// Phase 4.7B DEBUG-only historical self-audit")]
    assert "researchTargetTouched and researchStopTouched ? OUTCOME_AMBIGUOUS" in phase5
    assert "int pendingIndex = array.size(researchPendingId) - 1" in phase5
    assert "array.remove(researchPendingId, pendingIndex)" in phase5
    for counter in (
        "duplicatePlanIdFailures",
        "ledgerMutationFailures",
        "outcomeMutationFailures",
        "planBarResolutionFailures",
    ):
        assert counter in phase5


def test_phase5_horizon_and_presentation_have_no_path_into_trading_authority() -> None:
    source = _source()
    authority = source[: source.index("// Phase 5 research accounting")]
    authority_logic = authority[authority.index("// C. Pure mathematical primitives") :]
    assert "researchOutcomeHorizon" not in authority_logic
    assert "showPhase5Research" not in authority_logic
    assert "int researchOutcomeHorizon = input.int(48" in source
    assert "bar_index + researchOutcomeHorizon" in source


def test_phase5_source_has_required_data_window_exports_and_preserves_phase47b() -> None:
    source = _source()
    for title in (
        "RESEARCH Cumulative Plans",
        "RESEARCH Cumulative Targets",
        "RESEARCH Cumulative Stops",
        "RESEARCH Cumulative Ambiguous",
        "RESEARCH Cumulative Expired",
        "RESEARCH Setup A Plans",
        "RESEARCH Setup B Plans",
        "RESEARCH LONG Plans",
        "RESEARCH SHORT Plans",
        "RESEARCH Strict Historical Outcome Rate",
        "RESEARCH Pessimistic Historical Outcome Rate",
        "RESEARCH Strict Expectancy Proxy",
        "RESEARCH Pessimistic Expectancy Proxy",
    ):
        assert f'"{title}", display = display.data_window' in source
    assert "Phase 4.7B DEBUG-only historical self-audit" in source
    assert "auditAAnchorFailures" in source


def test_phase5_actionable_alerts_and_research_defaults_are_frozen() -> None:
    source = _source()
    assert source.count("alertcondition(") == 11
    assert 'input.float(1.50, "Minimum net R:R"' in source
    assert 'input.int(6, "Causal micro window"' in source
    assert "int rangeAge = microWindow * 2" in source
    assert 'input.int(48, "Research outcome horizon (5m bars)"' in source


def test_phase51_table_rendering_is_extracted_from_pine_main_body() -> None:
    source = _source()
    helper_start = source.index("// BEGIN TABLE RENDER HELPERS")
    helper_end = source.index("// END TABLE RENDER HELPERS")
    helper = source[helper_start:helper_end]
    main_without_helper = source[:helper_start] + source[helper_end:]

    renderer_names = (
        "f_renderMainDashboard",
        "f_renderDiagnosticDashboard",
        "f_renderDiagnosticSetupA",
        "f_renderDiagnosticSetupB",
        "f_renderDirectionalDashboard",
        "f_renderPhase47Audit",
        "f_renderPhase5ResearchSummary",
        "f_renderPhase5ResearchDetails",
    )
    assert "f_renderAllTables(" not in source
    for renderer_name in renderer_names:
        assert f"{renderer_name}(" in helper
        assert source.count(f"    {renderer_name}(") == 1
    assert helper.count("table.cell(") >= 300
    assert "table.cell(" not in main_without_helper
    assert "alertcondition(" not in helper
    assert re.search(r"(?m)^plot(?:shape)?\(", helper) is None
    assert ":=" not in helper
    assert helper_end < source.index("var table dashboard = table.new")


def test_phase52_each_presentation_helper_stays_below_external_element_guard() -> None:
    source = _source()
    helper_start = source.index("// BEGIN TABLE RENDER HELPERS")
    helper_end = source.index("// END TABLE RENDER HELPERS")
    helper = source[helper_start:helper_end]
    renderer_names = (
        "f_renderMainDashboard",
        "f_renderDiagnosticDashboard",
        "f_renderDiagnosticSetupA",
        "f_renderDiagnosticSetupB",
        "f_renderDirectionalDashboard",
        "f_renderPhase47Audit",
        "f_renderPhase5ResearchSummary",
        "f_renderPhase5ResearchDetails",
    )

    declaration_pattern = re.compile(
        r"(?m)^(?:var\s+)?(int|float|bool|string|color|table|array<[^>]+>)\s+(\w+)"
    )
    global_types = {name: value_type for value_type, name in declaration_pattern.findall(source)}

    for index, renderer_name in enumerate(renderer_names):
        start = helper.index(f"{renderer_name}(")
        end = helper.index(f"{renderer_names[index + 1]}(") if index + 1 < len(renderer_names) else len(helper)
        body = helper[start:end]
        local_names = {
            match.group(2)
            for match in re.finditer(
                r"(?m)^\s+(?:var\s+)?(int|float|bool|string|color|table|array<[^>]+>)\s+(\w+)",
                body,
            )
        }
        signature = re.match(r"^[^(]+\(([^)]*)\)", body)
        assert signature is not None
        local_names.update(re.findall(r"\b(\w+)\s*(?:,|$)", signature.group(1)))
        referenced_globals = {
            token
            for token in re.findall(r"\b[A-Za-z_]\w*\b", body)
            if token in global_types and token not in local_names
        }
        typed_score = 1 + sum(
            2 if global_types[token] in {"int", "float", "bool"} else 1
            for token in referenced_globals
        )
        conservative_estimate = int(typed_score * 1.15 + 8.999999)
        assert conservative_estimate <= 180, (
            f"{renderer_name} external-element estimate {conservative_estimate} exceeds guard"
        )
