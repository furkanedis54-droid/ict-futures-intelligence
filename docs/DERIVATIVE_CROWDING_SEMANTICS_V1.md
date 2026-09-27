# Derivative Crowding Exhaustion-Reversal Semantics V1

Status: **FROZEN FOR DATA COLLECTION AND CAUSAL TESTS — NO OUTCOME AUTHORITY**

Identity: `ICT_DERIVATIVE_CROWDING_EXHAUSTION_REVERSAL`

This contract resolves the single-branch requirement from the user-nominated
strategy intake. It defines one symmetric setup without using price outcomes.
It does not assign EXP-0046, authorize a historical replay, change the active
HTF baseline, or modify the running Shadow collector.

## Market thesis

An extreme funding tail identifies one-sided leverage pressure. A strong rise
in contract open interest shows that outstanding exposure is building rather
than merely being repriced. If price then squeezes against the crowded side,
raids already-known 4H liquidity with exceptional participation, reclaims the
level, and confirms a lower-timeframe ICT structure shift, the first causal FVG
retrace may offer a post-squeeze exhaustion reversal toward already-known
opposing liquidity.

Funding, OI, and volume do not independently determine direction. They define
crowding and participation around an ICT price event.

## Direction symmetry

- Funding in the lower tail means shorts are the crowded side and the squeeze
  direction is up. Only an upper-liquidity raid followed by bearish reversal
  structure may propose a short.
- Funding in the upper tail means longs are the crowded side and the squeeze
  direction is down. Only a lower-liquidity raid followed by bullish reversal
  structure may propose a long.
- Funding sign alone never creates a trade. Continuation in the squeeze
  direction remains a different, deferred hypothesis.

## Clock and universe

- Venue/instrument: Binance USD-M linear perpetuals for the primary candidate.
- Research universe: the immutable EXP-0022C 100-symbol registration cohort.
  A symbol not trading or lacking any required point-in-time fact becomes
  `DATA_INELIGIBLE`; it is not retrospectively replaced.
- Context: UTC 4H structure. Evaluation and execution reference: closed UTC 5m
  bars. Crypto trades 24/7; session labels are metadata, not gates.
- Every source fact carries exchange event time, receive time, `available_at`,
  venue, contract, units, and quality state.

## Crowding episode

### Funding tail

At each closed 5m decision boundary:

1. Require 91 causally available raw settlements. Convert the latest 90 funding
   observations to rate per hour using the elapsed event-time interval from the
   immediately preceding settlement. The extra leading settlement defines the
   first interval; it is not itself a baseline value.
2. Require all 90 observations to precede the decision boundary and be valid.
3. Normalize the currently observable indicative rate by the interval from the
   latest settlement to the snapshot's next scheduled settlement, then compare
   it with the past-only empirical distribution.
4. Lower-tail crowding is at or below the 5th percentile; upper-tail crowding
   is at or above the 95th percentile. Percentiles use the empirical nearest-
   rank definition; ties include the boundary. With 90 baseline values these
   are ranks 5 and 86 respectively.

No fixed `0.10%`, `-2`, annualized, or cross-venue number is substituted for
this symbol-relative rule.

### Episode identity and reset

An episode starts on the first valid transition from the central 5th–95th
percentile band into either tail. It owns at most one qualifying liquidity raid
and one terminal decision. It expires after 24 hours if unused. After expiry,
trade, or non-trade terminality, the symbol cannot rearm until one complete
settled funding observation is inside the central band. This prevents repeated
5m signals from one persistent funding condition.

The transition machine uses each premium snapshot's 5m `event_at` for market
identity and the funding-tail observation's `decision_at` for availability.
Only a contiguous pair of ready states can create the initial central-to-tail
transition. Missing, late, or availability-reordered observations break the
transition chain and cannot be repaired retrospectively. Further tail states
while an episode is active are counted but suppressed.

Expiry and lifecycle terminal facts disarm the symbol. Indicative central
states alone cannot rearm it; a complete settled central funding fact must
become available strictly after terminality. Expiry precedes a reset arriving
at the same timestamp. A central settlement that itself resets an active
episode may arm the following contiguous tail transition. Exact fact
redelivery collapses, conflicting identities fail closed, and future suffixes
are ignored at the declared decision timestamp. The machine's canonical start
record is the only episode-start input accepted by the lifecycle assembler.

## OI buildup

- Use closed 5m contract open interest, not quote-value OI, for the eligibility
  change. Quote-value OI remains descriptive because price mechanically affects
  it.
- Compute `log(OI_contracts_t / OI_contracts_t-12)` over exactly one hour.
- Construct the comparison distribution from 8,640 one-hour changes whose
  endpoints run from `t-30d` through `t-5m`, using only observations available
  before `t`. Computing the earliest endpoint also requires its `t-30d-1h`
  source, so the complete source window through the current observation is
  8,653 consecutive 5m observations, not 8,640.
- The change must be positive and at or above the past-only 75th percentile.
  Percentiles use the empirical nearest-rank definition and include ties at the
  boundary.
- Require complete 5m continuity for both endpoints and the comparison window.

OI does not reveal which side opened the contracts. Funding tail supplies the
crowding-side hypothesis; the later ICT event supplies reversal direction.

## Liquidity raid and participation

- The raided level is the nearest eligible 4H swing in the squeeze direction.
  A 4H swing uses two left and two right source bars and becomes available only
  when the second right bar closes.
- The target must already be confirmed when the funding episode starts and must
  sit directionally beyond the episode reference price. Equal-distance targets
  resolve deterministically by latest confirmation, latest event, then bar
  index; the supplied eligible set must already exclude consumed levels.
- The first closed 5m bar in the episode whose wick trades strictly beyond the
  level owns the only attempt. A close at or inside the level confirms the raid
  at that bar's close. A close beyond it is terminal
  `FIRST_TRADE_THROUGH_NOT_RECLAIMED`; a later reclaim cannot replace it.
- Every 5m bar from episode start through the declared observation boundary
  must be present and available at the decision timestamp. Missing or late bars
  return `DATA_CONTINUITY_UNAVAILABLE` rather than being skipped.
- From the raid bar through the eventual MSS bar, at least one closed 5m bar's
  perpetual quote-notional volume must be at or above the symbol's past-only
  90th percentile over the prior 2,016 closed 5m bars (seven days).
- Each candidate bar is excluded from its own baseline. Its evaluation
  therefore requires 2,017 consecutive bars: 2,016 strictly earlier closed
  bars plus the closed candidate bar. Percentiles use empirical nearest rank;
  equality at the 90th-percentile boundary qualifies.
- Missing bars or missing volume terminate the setup as
  `PARTICIPATION_DATA_UNAVAILABLE`.
- Spot volume, taker imbalance, account ratios, top-trader ratios, basis, and
  liquidations are recorded as separate metadata. They are not hard gates in
  V1 and cannot be stacked as additional confidence.

## Exhaustion confirmation

- The raid/reclaim bar is price evidence but is not an entry.
- Within the next six closed 5m bars, price must close through the latest
  confirmed internal 5m swing opposite the squeeze direction. That swing must
  have completed its two-right-bar confirmation before the MSS bar opened.
- The anchor is evaluated separately at each candidate bar open: an upside/
  bullish squeeze seeks a strict close below the latest available internal
  swing low; a downside/bearish squeeze seeks a strict close above the latest
  available internal swing high. Recency is confirmation time, then event time,
  then bar index. An anchor confirmed exactly at bar open is available; one
  confirmed at that bar's close is not.
- A close through the internal swing is the single MSS definition. Heikin-Ashi,
  RSI, Stochastic RSI, Nadaraya-Watson, Bollinger/Keltner, and proprietary
  Visivero scores have no eligibility role.
- Failure to confirm within six bars is terminal `MSS_EXPIRED`.
- The raid bar is excluded from the six-bar count. Wick-only penetration and an
  equal close do not qualify. Missing or late bars are
  `DATA_CONTINUITY_UNAVAILABLE`; if the sixth bar closes without any available
  matching anchor, terminality is `INTERNAL_SWING_UNAVAILABLE`.

## FVG route and entry

- Use the earliest directional three-candle 5m FVG created no earlier than the
  raid bar and no later than the MSS bar close, in the reversal direction.
- The FVG becomes available only when its third source bar closes.
- Its three source bars must lie inside the inclusive raid-through-MSS window;
  pre-raid and post-MSS bars cannot create or replace the owned gap. The whole
  source window must be contiguous and available at the decision timestamp.
- At most one FVG is owned per episode. If several reversal-direction gaps
  exist, earliest `created_at` wins with source-event/bounds as deterministic
  tie-breaks; later gaps cannot replace it. No matching gap is explicit
  `NO_ELIGIBLE_FVG`, not a forced entry route.
- Only its first partial retrace after availability is eligible. Full
  mitigation before or on that first touch is terminal `FVG_FULLY_MITIGATED`.
- Bearish partial touch means high at or above the FVG bottom but strictly below
  its top; bullish is symmetric at the top/bottom edges. Full mitigation is
  evaluated first.
- The first partial touch must close back beyond the proximal edge in the
  reversal direction: strictly below FVG bottom for bearish or strictly above
  FVG top for bullish. Merely printing a same-colour candle is insufficient.
  A non-rejecting first touch is terminal `FIRST_TOUCH_NO_REJECTION`; a later
  touch cannot repair it.
- A close strictly beyond the owned raid extreme is terminal and precedes FVG
  mitigation/touch classification on the same bar. Wick-only breach is not
  enough for this thesis invalidation.
- The reference entry is the next exactly contiguous 5m open. A missing next
  bar is `ENTRY_DATA_UNAVAILABLE`; there is no later substitute.
- In closed-bar preflight, `reference_entry_at` is that bar's event/open time,
  while `evidence_available_at` is its close. This is a retrospective causal
  reference, not a claim that the closed OHLC record or a live fill was known at
  the open. High, low, close, volume, and later bars cannot affect ownership or
  its open price. A late exact bar is unavailable rather than silently retimed.
- The first partial touch must occur within six closed 5m bars after FVG
  availability. Otherwise it is terminal `ENTRY_EXPIRED`.

## Stop, target, and payoff

- Structural stop is one venue-valid adverse tick beyond the owned raid
  extreme. The tick is rounding protection, not the entire stop distance.
- Use the latest instrument snapshot available by reference-entry event time;
  that latest fact must itself be eligible, `TRADING`, chronologically valid,
  and contain a tick. Do not skip a bad latest fact in favour of an older good
  one. Later metadata cannot rewrite the stop; missing/invalid metadata fails
  closed.
- Use Decimal arithmetic. Bullish stops floor raid low to the tick grid and
  subtract one tick; bearish stops ceil raid high to the grid and add one tick.
  This preserves a full adverse tick beyond an off-grid raw extreme.
- Stop distance must be positive after tick rounding. No ATR-derived stop and
  no universal 2–3 bps stop is allowed.
- Target hierarchy is frozen at plan creation: nearest already-confirmed 1H
  external swing in the trade direction; if none exists, nearest already-
  confirmed 4H external swing in that direction. A level must lie beyond entry
  and have been available before the entry decision.
- This is strict timeframe priority, not a global nearest-distance contest. A
  valid 1H target outranks every 4H target. Bullish requires a swing high
  strictly above entry; bearish requires a swing low strictly below it.
- Confirmation at the reference-entry event boundary is eligible. Equal-price,
  wrong-side/type, late-confirmed, or future-event swings are excluded. Equal-
  distance ties use latest confirmation, event time, then bar index. No valid
  level is explicit `NO_CAUSAL_DESTINATION`; future swings cannot replace it.
- Fixed 1.5R, 2R, and 3R are reporting controls, not selected destinations.
- Reference 1x friction is 4 bps taker fee per side plus 2 bps adverse slippage
  per side, for 12 bps round trip, plus signed funding if the holding interval
  crosses settlement. The same registered components are stressed at 2x/3x.
- Twelve bps is the flat-price reference total, not an entry-notional shortcut.
  Apply adverse slippage separately to entry and target prices, then charge each
  4 bps fee on its own adverse executed price. Divide resulting target-path net
  reward by raw structural entry-to-stop risk. This pre-entry room gate reads no
  holding path and excludes funding, which requires an actual holding interval.
- The causal target must retain at least 1.5R after 1x friction. Otherwise the
  terminal outcome is `INSUFFICIENT_NET_ROOM`; equality at 1.5R qualifies.
- Report 1x/2x/3x stress on the identical entry/stop/target geometry by
  multiplying both adverse-slippage and fee legs. The 1x point must reconcile
  exactly with the room gate; total cost must be non-decreasing and net R
  non-increasing. Each point reports whether it retains 1.5R, but 2x/3x cannot
  change the frozen 1x eligibility decision. Funding and holding path remain
  excluded from this pre-entry diagnostic.

## Lifecycle precedence

Before entry, terminal precedence is:

1. missing/corrupt required data;
2. funding episode expiry or reset;
3. first trade-through not reclaimed;
4. close beyond the raid extreme;
5. MSS expiry;
6. raid-to-MSS participation not confirmed;
7. no eligible FVG;
8. full mitigation;
9. first-touch non-rejection;
10. entry expiry or missing contiguous entry bar;
11. missing causal destination;
12. insufficient net room;
13. eligible reference plan.

The two explicit additions prevent the complete-chain assembler from
misclassifying an unreclaimed first raid or a completed raid-to-MSS window with
no qualifying volume as some later failure. They close attribution gaps before
real cohort annotation and do not weaken any eligibility rule.

The immutable episode key is symbol, episode-start timestamp, and funding-tail
side. Assembly requires an explicit prior `CENTRAL` state, so a persistent tail
cannot generate repeated five-minute episodes; any reset timestamp must come
from a complete settled observation inside the central band and becomes
terminal only at that settlement fact's availability time. Terminal selection
uses the earliest causal terminal event; frozen
precedence resolves only equal-time conflicts, so a later 24-hour expiry cannot
rewrite an earlier completed plan or non-trade. Deduplication applies to
terminal episode records: exact redelivery collapses, while conflicting facts
under the same key fail closed. Complete payoff
geometry must carry its reporting-only 1x/2x/3x stress record, and one episode
can emit at most one reference plan. Future component evidence, holding paths,
funding PnL, outcomes, and order authority remain excluded.

One symbol and one crowding episode can produce at most one plan. Simultaneous
symbols remain separate strategy candidates but later portfolio clustering may
veto all except the permitted exposure; portfolio rules cannot change this
strategy population.

## Falsification controls

The maximum two controls remain:

1. A matched ICT raid/MSS/FVG population with comparable volatility and volume
   but without the funding-tail/OI-buildup condition, testing the incremental
   value of derivative crowding.
2. A preregistered within-symbol time-shift of the derivative context while
   leaving price events fixed, testing whether alignment is causal rather than
   ubiquitous.

Controls are never promoted as alternate routes. No threshold grid, direction
selection, session selection, symbol rescue, or continuation/reversal union is
authorized.

## Required causal tests before any annotation

- funding settlement and variable-interval boundary tests;
- percentile warm-up, ties, and past-only prefix invariance;
- OI one-hour window and 30-day comparison-window continuity;
- 4H and 5m swing availability boundaries;
- first-raid ownership, six-bar MSS deadline, and episode reset;
- volume percentile causality and missingness;
- FVG ownership, partial/full mitigation precedence, contiguous entry;
- long/short symmetry, tick rounding, target availability, and friction RR;
- duplicate suppression and future-suffix invariance for the complete chain.

These semantics are frozen for data acquisition and synthetic causal tests.
They are not permission to read returns or weaken a rule after counts appear.
