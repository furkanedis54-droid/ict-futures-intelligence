# Professional Scalper - Phase 3 Mathematical Specification

Status: **IMPLEMENTATION READY**  
Date: **2026-10-02**  
Scope: standalone TradingView research indicator only. It has no project
baseline, paper-order, live-order, or profitability authority. Every provisional
number below is a **RESEARCH DEFAULT - NOT VALIDATED**.

## 1. Frozen MVP contract

- 5m execution, 15m structure, 1H context; closed bars only.
- Enabled: `TREND_PULLBACK_CONTINUATION` (A) and
  `COMPRESSION_BREAKOUT_RETEST` (B).
- `STRUCTURAL_LEVEL_REJECTION` is disabled.
- ATR is normalization only. No conventional indicator stack, 0-100 score, or
  probability display.
- Every plan has immutable analytical entry, structural stop, causal target,
  cost-adjusted R:R, and deterministic ID. A plan is not a fill.
- MVP long/short rules are symmetric.

## 2. Information availability contract

- `event_time`: close of source event bar.
- `available_time`: first close at which all required inputs are known.
- `decision_time`: confirmed 5m close evaluating the setup.
- Required: `available_time <= decision_time`.
- 5m reads closed 5m OHLCV and already-published HTF state. 15m/1H values are
  published only after source-bar close. A pivot at bar `e` with right flank
  `p` has event time `close(e)` and availability `close(e+p)`.
- HTF implementation uses the previous confirmed source value with historical
  offset and lookahead-on alignment. Forming HTF bars, future extrema,
  retroactive labels, and pivot backdating are forbidden.

## 3. Mathematical primitive definitions

`TR_t=max(H-L,abs(H-Cprev),abs(L-Cprev))`. `ATR_L` is Wilder RMA seeded by
SMA; `L=14`. Slow ATR is derived as `ATR_(4L)=ATR_56`. Minimum history is 56
closed bars. Event normalization uses `ATR_(t-1)` so an event cannot enlarge its
own denominator. `ND(a,b;A)=abs(a-b)/A`; if `A<=tick` or NA, no setup advances.

15m directional efficiency, `n=12`:

`DE=abs(C_t-C_(t-n))/sum(i=0..n-1,abs(C_(t-i)-C_(t-i-1)))`.

Range is `[0,1]`; zero denominator returns 0. Directional threshold is 0.20.
DE is not repeated on 1H.

5m signed displacement: long `DB=(C-O)/ATRprev`; short
`DB=(O-C)/ATRprev`; event displacement requires `DB>=0.60`.

## 4. Confirmed structure specification

Symmetric pivot flank `p=2` is used on 15m and 1H. A high at `e` is accepted at
`close(e+p)` if it is strictly above all `p` left highs and greater/equal to all
`p` right highs. Low mirrors with strict `<` left and `<=` right. This selects
the earliest equal-price plateau. Equality is within one tick.

Swings alternate. A same-type candidate before an opposite swing replaces the
stored one only if more extreme. Same-type pairs classify HH/EH/LH or HL/EL/LL.
If one HTF event bar satisfies both pivot-high and pivot-low definitions,
intrabar ordering is unknowable; both candidates are ignored and counted as an
ambiguous structural event.

Bullish BOS is the first 15m close above an active confirmed high by one tick;
bearish BOS mirrors below a low. The level must have been available by BOS-bar
open and emits BOS once. An active level deactivates after such a close.

Nearest target is the closest still-active confirmed 15m swing high above long
entry or swing low below short entry. It must exist at setup creation and is
frozen. No session or hindsight levels are in MVP.

## 5. Directional-state state machine

Outputs: UP, DOWN, RANGE, TRANSITION, UNCERTAIN. Readiness requires ATR/DE and
two accepted highs/lows.

- Qualified bull: bullish BOS + latest low HL/EL + `DE>=0.20`.
- Qualified bear: bearish BOS + latest high LH/EH + `DE>=0.20`.
- Range candidate: `DE<0.20`, close bracketed by active confirmed low/high, for
  `p+1=3` consecutive 15m closes.
- UNCERTAIN: qualified bull -> UP; bear -> DOWN; persistent range -> RANGE.
- RANGE: qualified bull -> UP; bear -> DOWN.
- UP: first distinct bearish BOS -> TRANSITION(pending DOWN); bullish BOS keeps
  UP. Low DE alone does not end UP. DOWN mirrors this.
- Pending DOWN: second bearish BOS on a different newer low, latest high LH/EH,
  and DE threshold -> DOWN; qualified bull -> UP; post-transition persistent
  range -> RANGE. Pending UP mirrors this.

State becomes usable only after its 15m close. This is the reversal hysteresis.

## 6. Volatility-state specification

On 5m, `VR=ATR14/ATR56`: COMPRESSED `<=0.80`; NORMAL `(0.80,1.25)`;
EXPANDING `[1.25,2.00)`; EXTREME `>=2.00`. `SHOCK` is
`TR_t/ATR_(t-1)>=3.00`. SHOCK independently vetoes setup creation/promotion.
No percentile or separate CHOP variable is used; RANGE+DE already answers it.

## 7. Micro-trigger specification

With `w=6`, known at bar open:
`U=max(H[t-w..t-1])`, `D=min(L[t-w..t-1])`. Bull micro break is
`C>U+tick`; bear break `C<D-tick` at close. Anchor ID includes symbol,
timeframe, direction, window-end time, and tick-normalized price.

Bull reclaim of pre-existing `x`: `L<=x and C>x`; bear:
`H>=x and C<x`. It describes price behavior, not actual liquidity.

Post-pullback bull resumption closes above by one tick the maximum high from
first pullback bar through the preceding bar. Short mirrors. Parent TTL applies.

## 8. Risk and transaction-cost formulas

Decimal inputs: entry/exit fees `f_e,f_x`, adverse entry/exit slippage
`s_e,s_x`, round-trip spread `q`. `c_e=f_e+s_e+q/2` and
`c_x=f_x+s_x+q/2`.

Long (`S<E<T`): `GR=E-S`, `GW=T-E`, `K_T=E*c_e+T*c_x`,
`K_S=E*c_e+S*c_x`, `NW=GW-K_T`, `NR=GR+K_S`, `NRR=NW/NR`.

Short (`T<E<S`): `GR=S-E`, `GW=E-T`; the same cost formulas;
`NW=GW-K_T`, `NR=GR+K_S`, `NRR=NW/NR`.

Require `NW>0`, `NR>0`, and `NRR>=1.50`. Defaults: fees 0.06% each,
slippage 0.03% each, round-trip spread 0.02%. These are configurable assumptions,
not OHLCV measurements. Late entry is defined by failed current net geometry,
target already touched, or target no longer beyond entry; it becomes MISSED.

## 9. Setup A complete mathematical contract

Long environment: published 15m UP; 5m NORMAL/EXPANDING; not SHOCK.
Creation is bullish micro break plus DB threshold. Freeze broken `U`, time,
ATRprev, origin `O=min(D,L_event)`, nearest active target above price, regime
epoch, and IDs. No target means no setup.

From next bar, within six bars, pullback begins on first `L<=U`. ARMED is first
close at/after that touch with `C>U`. No percentage/Fibonacci depth exists.
Before plan `L<=O` invalidates. Earliest trigger is bar after ARMED and requires
close above by one tick the maximum high from pullback start through prior bar.
UP must persist; trigger cannot be SHOCK/EXTREME.

At trigger close freeze `E=C`, `S=min(low from pullback start through
trigger)-tick`, and creation target `T`. Require `S<E<T`, untouched active target,
positive cost geometry, and NRR gate. Consumed/bad geometry -> MISSED; state
loss, SHOCK/EXTREME, origin breach, target deactivation, or missing data ->
INVALIDATED; no plan by creation+6 bars -> EXPIRED.

Short mirrors: DOWN, break `D`, origin `max(U,H_event)`, target below, touch
`H>=D`, arm `C<D`, trigger below minimum prior pullback low, stop maximum
pullback-to-trigger high plus tick, `T<E<S`.

```text
IDLE -> on environment+break+DB+target: freeze; WATCH
WATCH -> invalid: INVALIDATED | target: MISSED | TTL: EXPIRED
WATCH -> broken level touched/reclaimed: freeze pullback; ARMED
ARMED -> invalid/target/TTL as above
ARMED -> causal resumption: freeze E/S; geometry pass -> PLAN_ISSUED
                               geometry fail -> MISSED
```

## 10. Setup B complete mathematical contract

Range age is derived `r=2w=12`. In IDLE, on COMPRESSED close freeze last
12-bar `RH=max(H)`, `RL=min(L)`, range-end, ATR, and ID. Boundaries exist before
breakout and never update.

Within six later bars, bull breakout requires `C>RH+tick`, long DB threshold,
NORMAL/EXPANDING, no SHOCK, and published 15m state UP or RANGE; bear mirrors
RL and requires DOWN or RANGE. TRANSITION and UNCERTAIN cannot authorize a
breakout. This closes the concurrency ambiguity without making HTF a sequential
confirmation. Freeze breakout time/direction, ATR, closest active directional
target, and zone. Missing target invalidates.

Retest zone is boundary `+-0.15*ATR_breakout`. A later bar retests when its
range intersects the zone. Accumulate extreme from first touch. Long confirms
on that or a later close `C>RH and C>O`; short requires `C<RL and C<O`. It must
occur within six breakout bars and not on SHOCK/EXTREME.

At confirmation freeze entry close, long stop minimum retest-episode low minus
tick (short maximum high plus tick), and breakout target. Apply direction,
untouched target, NW/NR, and NRR gates. Target before plan or bad late geometry
-> MISSED. Long close `<=RL` (short `>=RH`) -> FAILED. SHOCK/EXTREME,
unavailable/deactivated target, or bad data -> INVALIDATED. No breakout or
retest by its TTL -> EXPIRED.

```text
IDLE -> compressed: freeze range; WATCH
WATCH -> TTL: EXPIRED
WATCH -> qualified breakout+target: freeze zone/target; ARMED
ARMED -> opposite boundary close: FAILED | target: MISSED
ARMED -> shock/extreme/data/target invalid: INVALIDATED | TTL: EXPIRED
ARMED -> zone touch: store/update extreme
ARMED -> confirmed retest: freeze E/S; geometry pass -> PLAN_ISSUED
                                      geometry fail -> MISSED
```

## 11. Modifier definitions

Structure/location are gates, not votes. Three families remain, each -1/0/+1.

- Momentum on final trigger: aligned body/ATRprev `>=0.60` => +1; aligned body
  `<=0` => -1; else 0.
- Participation: event volume / SMA of preceding 14 volumes, excluding current.
  A uses impulse; B uses breakout. NA/nonpositive => 0; RVOL `>=1.20` => +1;
  `<=0.80` => -1; else 0.
- HTF context: latest confirmed 1H BOS from section 4; aligned => +1; opposite
  => -1; none => 0.

Modifiers never alter eligibility or levels.

## 12. VALID / STRONG classification

VALID means all setup hard, causal, geometry, and cost gates pass. STRONG means
VALID, at least two of three family votes are +1, none is -1, and Momentum or
Participation is positive. No EXCEPTIONAL class exists.

## 13. Setup identity specification

Stable ID fields: schema, symbol, 5m, setup, direction, creation close time,
and 15m regime epoch. A's setup identity begins at its impulse and adds the
micro-anchor and target IDs. B has a precursor `range_candidate_id` at range
freeze; its actionable setup identity begins only at the later breakout, when
direction, breakout time, and target are known, and includes range-end plus
tick-normalized RH/RL. Identity persists to a terminal state. Replacement
requires a new causal creation event. One identity emits one actionable
boolean/label/alert.

## 14. Live state machine

`IDLE`, `WATCH`, `ARMED`, `PLAN_ISSUED`, `TERMINAL(reason)` only. Terminal
reasons: MISSED, INVALIDATED, FAILED, EXPIRED. Next bar may return to IDLE while
retaining last ID. There is no FILLED state.

## 15. Optional research/journal state machine

After plan: `HYPOTHETICAL_ACTIVE -> TARGET_TOUCHED | STOP_TOUCHED | AMBIGUOUS |
EXPIRED`. A future pending-entry model may add `ENTRY_TOUCHED_UNVERIFIED`.
These are OHLC counterfactuals and never affect live signals.

## 16. Same-bar ambiguity policy

MVP analytical entry is confirmed trigger close; tracking begins next bar, so
the signal bar cannot claim an outcome. Once hypothetical-active: stop only ->
STOP; target only -> TARGET; both -> AMBIGUOUS unless bar open is already beyond
exactly one boundary, processed first and adversely at open. In any future
pending model, entry+stop, entry+target, or all three in one bar is AMBIGUOUS
unless open proves unique order. Candle color/path assumptions are forbidden.

## 17. Parameter registry

| Parameter | Setup | TF | Purpose | Default | Type | User? | Hypothesis? | Overfit risk |
|---|---|---|---|---:|---|---|---|---|
| ATR L | Both | 5m | normalize | 14 | structural | yes | yes | medium |
| DE lookback | Both | 15m | efficiency | 12 | structural | yes | yes | medium |
| DE boundary | Both | 15m | range/direction | .20 | threshold | yes | yes | high |
| Pivot flank p | Both | 15m/1H | swings | 2 | structural | yes | yes | high |
| Compression VR | B | 5m | state | .80 | threshold | yes | yes | high |
| Expansion VR | Both | 5m | state | 1.25 | threshold | yes | yes | high |
| Extreme VR | Both | 5m | veto | 2.00 | safety | yes | yes | medium |
| Shock TR/ATR | Both | 5m | veto | 3.00 | safety | yes | yes | medium |
| Micro w | Both | 5m | anchors | 6 | structural | yes | yes | high |
| Displacement DB | Both | 5m | event | .60 | threshold | yes | yes | high |
| Setup TTL | Both | 5m | latency | 6 bars | structural | yes | yes | high |
| B zone | B | 5m | retest | .15 ATR | threshold | yes | yes | high |
| Minimum NRR | Both | 5m | economics | 1.50 | risk | yes | yes | high |
| RVOL + | Both | 5m | modifier | 1.20 | modifier | yes | yes | high |
| RVOL - | Both | 5m | modifier | .80 | modifier | yes | yes | high |
| Entry fee | Both | exec | cost | .06% | input | yes | no | low |
| Exit fee | Both | exec | cost | .06% | input | yes | no | low |
| Entry slip | Both | exec | cost | .03% | input | yes | no | medium |
| Exit slip | Both | exec | cost | .03% | input | yes | no | medium |
| RT spread | Both | exec | cost | .02% | input | yes | no | medium |

Derived: ATR baseline `4L`, range age `2w`, volume baseline `L`, range
persistence `p+1`, one-tick buffers. Exactly 15 strategy research degrees plus
five execution assumptions exist. No hidden tunable parameter may be added.

## 18. System invariants

1. No datum acts before availability; no forming HTF bar or pivot backdating.
2. Signals occur only on confirmed 5m close.
3. No setup without frozen invalidation origin and causal active target.
4. No plan without immutable ID, entry, stop, target, and positive NRR gate.
5. No target unavailable at creation or already deactivated.
6. No modifier overrides a gate; no SHOCK/EXTREME plan.
7. One ID emits once; plan geometry never moves.
8. Later HTF information cannot rewrite a plan.
9. Ambiguous event order is never optimistic.
10. No actual fill/partial-fill/exchange-state claim.
11. Long/short thresholds remain symmetric.
12. Missing hard-gate data fails closed; missing optional volume is neutral.
13. Plotted signal and alert use the identical boolean.
14. Symbol/timeframe changes reset transient state.
15. Historical and realtime confirmed-bar expressions are identical.
16. Disabled Setup C emits nothing.

## 19. Edge-case behavior

Insufficient history -> UNCERTAIN/no signal. NA/zero volume -> neutral. ATR NA
or <=tick -> no advance. Equal levels follow tick/plateau rule. Gaps enter TR
and may SHOCK; issued-plan research gaps are adverse at open. Non-5m chart ->
unsupported/no signals. HTF values update only on confirmed source close.
Frozen range never updates. Pre-plan TRANSITION invalidates. Target deactivation
before plan invalidates; no replacement target. Post-plan state/target changes
do not rewrite. Concurrent plans with identical direction and frozen target ID
are deduplicated by higher net R:R (lexicographic setup type on an exact tie)
and the other is journaled `CONCURRENT_DUPLICATE_SUPPRESSED`; distinct targets
remain distinct plans. Opposite plans cannot pass directional gates together.
Visual history is bounded without altering state.

## 20. Remaining empirical hypotheses

ATR/DE/pivot defaults; two-BOS hysteresis; VR/shock thresholds; six-bar anchor
and TTL; displacement threshold; A broken-level pullback; B 12-bar frozen range
and .15 ATR retest; close-reference actionability; 1.5 net-R gate; 15m target
quality; three modifiers and VALID/STRONG separation; symmetry; same-target
concurrency deduplication; stability by asset/session/regime/cost; nonspam frequency;
and paper execution decay all remain unproven.

## 21. Implementation-readiness audit

Qualitative CHOP/liquidity/healthy/clean/strong-trend language is removed.
Formulas are causal/noncircular; event and availability differ; plans/targets
freeze; information families do not multiply votes. Pine can implement the
required RMA, rolling extrema, confirmed pivots, state, bounded arrays/objects,
confirmed HTF publication, and exact alerts. Confirmed-bar mode prevents
historical/realtime design divergence. Actual fill remains intentionally outside
indicator knowledge. Compile, Bar Replay, prefix-causality, transition,
duplicate, immutable-plan, ambiguity, and visual checks are post-code gates.

## 22. FINAL IMPLEMENTATION SPECIFICATION

Build a confirmed-close 5m indicator with confirmed 15m pivots/BOS and
directional state, confirmed 1H BOS modifier, ATR14/56 volatility, SHOCK veto,
and causal six-bar anchors. Implement only Setup A and B exactly above. Freeze
identity/target/ATR/context at creation; freeze entry/stop at plan. Require an
active causal 15m target and cost-adjusted NRR>=1.50. Late geometry is MISSED;
SHOCK/EXTREME cannot plan; issued levels never move. VALID equals all gates;
STRONG requires two independent positive modifier families, no negative, and
positive Momentum or Participation. One ID equals one plot and identical alert.
Never claim fill. Optional research begins after plan and preserves ambiguous
OHLC ordering.

**IMPLEMENTATION READY**
