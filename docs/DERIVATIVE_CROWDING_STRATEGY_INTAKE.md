# Derivative Crowding Strategy Intake

Status: **CONDITIONAL_INTAKE_PASS — SINGLE_BRANCH_FREEZE REQUIRED**

Working submission name: `DERIVATIVE_SQUEEZE_VOLUME_CONTINUATION`

Recommended primary identity:
`ICT_DERIVATIVE_CROWDING_EXHAUSTION_REVERSAL`

This document records the user's Scalper Tolga/Visivero-inspired proposal as
the one user-nominated candidate slot allowed by the bounded mechanism-search
review. It does not create EXP-0046, open an outcome, modify the running HTF
baseline, add a production feature, or grant paper/live authority.

## Research decision

The proposal has material novelty. The prior HTF families began from Daily/4H
price structure, liquidity, value, or FVG location. This proposal asks whether
observable derivatives crowding and participation identify an ICT liquidity
event whose exhaustion or continuation can be entered causally on micro
structure. That is a distinct economic question and fits MI-13.

The submitted rules currently mix two incompatible theses:

1. **Squeeze continuation:** extreme one-sided funding/OI plus participation
   predicts continued movement against the crowded side.
2. **Post-squeeze exhaustion reversal:** after the squeeze has extended,
   divergence and an ICT reversal event identify exhaustion and a trade back
   toward known liquidity.

They cannot be joined as entry alternatives. Public descriptions of the recent
CVC and ARB examples emphasize waiting rather than fading extreme funding
immediately, then using OI/divergence and price confirmation to short an
extended move. The recommended primary branch is therefore the exhaustion
reversal. The continuation thesis is deferred as a separate future hypothesis,
not an automatic control or union arm. The user may override this branch choice
before formal registration; outcome data may not be used to choose between
them.

## Source reconstruction and its limits

The public channel and product material support only semantic reconstruction,
not an edge claim:

- [Funding Rate and 4H alignment](https://www.youtube.com/watch?v=3PuWZBQF7dc)
  states that the session demonstrates the relationship between funding and
  the four-hour timeframe.
- [4H and order-book tracking](https://www.youtube.com/watch?v=62gj5e_fxYY)
  describes buyer/seller balance and 1H/4H confirmation, but also cites
  Nadaraya-Watson and Stochastic RSI. Those indicators are prohibited from this
  project's core and are not imported.
- [Visivero real-time market data](https://www.youtube.com/watch?v=-PyK7n8z-Q0)
  advertises funding, OI, USD volume, futures/spot lists, and listing/delisting
  notifications.
- [Visivero V3](https://www.youtube.com/watch?v=6WPlEfsOin0) describes Binance
  and Bybit data, funding countdown, USD volume, and long/short analysis.
- [CVC negative-funding example](https://www.youtube.com/watch?v=OCM_vjYKu9s)
  says negative funding alone was not a short trigger; rising OI, divergence,
  and a later reversal confirmation were used.
- [ARB example](https://www.youtube.com/watch?v=mVUeliO2SX8) describes OI, USD
  volume, buyer imbalance, 4H timing, and price confirmation.
- [Visivero's public site](https://visivero.com/) currently gives a brief
  product description but no public field definitions, formulas, latency
  distribution, history/export contract, completeness SLA, or reproducible API.

Public descriptions and selected winning examples are educational sources,
not a representative sample. They expose outcomes and may contain selection,
survivorship, sponsorship, or presentation bias. No profitability, latency
superiority, or signal reliability is inferred from them.

Binance USD-M public endpoints were probed read-only at intake time. Current
mark/index/funding, current OI, 5m OI history, taker buy/sell volume, global
account ratio, and top-trader position ratio were accessible. This proves
current field availability only. It does not prove historical depth,
point-in-time universe coverage, cross-venue equivalence, or uninterrupted
future availability. The existing project captures funding with L1 snapshots
at HTF confirmations; it does not yet have the continuous OI/taker history
required for this candidate.

Academic evidence is supportive only at the information-family level. The
2026 working paper *Anatomy of Cryptocurrency Perpetual Futures Returns*
reports that basis and a price-volume factor explain many tested perpetual
futures return predictors. That does not validate this exact event sequence,
direction, threshold, timeframe, or execution policy and raises an explicit
multiple-testing warning.

## Corrected market semantics

- Funding is a transfer between long and short holders, not a directional
  oracle. Its sign, interval, cap/floor, settlement state, and venue must be
  explicit. `-0.10%`, `-2`, and a rolling z-score are not interchangeable.
- OI is aggregate outstanding exposure. Every contract has a long and short;
  rising OI alone cannot identify retail direction or smart-money direction.
- Global long/short account ratio, top-trader account ratio, and top-trader
  position ratio measure different populations and denominators. None may be
  renamed “retail versus smart money” without evidence.
- Candle volume, quote-notional volume, taker buy/sell volume, spot volume,
  perpetual volume, CVD, and displayed depth are distinct information families.
- A volume spike proves activity, not institutional intent. “Smart money” is
  not a machine-verifiable label in the proposed data.
- Funding extremes can precede continuation, liquidation, reversal, or no
  useful move. Direction is defined by the full causal event chain, never by
  the funding sign alone.
- A two-to-three-basis-point stop is not accepted as a universal rule. On many
  altcoins it can be smaller than spread, tick noise, or adverse execution.
  Structural invalidation remains primary; minimum executable room and cost
  share are feasibility checks.

## Proposed causal thesis graph

The candidate remains ICT-led:

1. **Eligible instrument:** point-in-time listed, liquid perpetual with valid
   mark/index/last, funding schedule, OI, volume, and trading-rule provenance.
2. **Crowding context:** interval-normalized funding/basis is extreme relative
   only to past information for that symbol/venue; OI change and account/position
   ratios are recorded as separate facts.
3. **Extension and participation:** price extends toward or through causally
   known liquidity while perp/spot notional volume and taker imbalance describe
   participation. No indicator vote makes the setup tradable.
4. **Exhaustion transition:** the research contract must define whether the
   required fact is OI deceleration/contraction, price-versus-flow divergence,
   liquidation activity, failed continuation, or a bounded combination. This
   is still unresolved and must be frozen before an experiment identifier.
5. **ICT trigger:** a causal liquidity sweep and closed 1m/5m MSS/CHoCH create
   the first eligible directional FVG. Only its frozen first retrace route may
   become an entry candidate.
6. **Invalidation:** stop is beyond the sweep/thesis extreme plus venue-valid
   tick rounding and a preregistered execution sanity floor; it is not widened
   because crowding looks strong.
7. **Destination:** TP is an already-known opposing liquidity/structure level.
   Fixed 1.5R/2R/3R are controls. If no target retains material net R after
   spread, fees, slippage, and funding, the result is `NO_TRADE`.
8. **Expiry:** the thesis expires by a frozen microstructure/session clock or
   when funding/OI/price invalidation occurs. It cannot wait indefinitely for
   a selected outcome.

## Required point-in-time data contract

Every persisted fact must include venue, instrument/contract, symbol, units,
source endpoint or stream, exchange event time, receive time, `available_at`,
quality status, and raw-message hash where practical.

Required families:

- last, bid/ask, mark, index, basis, tick/step/min-notional rules;
- settled funding, current indicative funding, next funding time, interval,
  cap/floor if available, and sign from the position's perspective;
- OI in contracts and quote value, plus causal changes from closed windows;
- base volume, quote/USD notional, trade count, and taker buy/sell volume for
  spot and perpetual feeds kept separate;
- global and top-trader ratios kept in their native definitions;
- liquidation events only when source completeness and known aggregation
  limitations are explicit;
- L1/L2 age, spread, depth, gaps, reconnects, and rate-limit state for later
  execution research.

All rolling percentiles, z-scores, baselines, and volume ratios use only prior
closed observations. Cross-sectional ranks use only symbols known and valid at
that timestamp. Missing derivatives data fail closed and remain observable;
they are never forward-filled across a funding or reconnect boundary.

Visivero may later be evaluated as an additional display/vendor source. It
cannot define the canonical feature until field semantics, timestamping,
history/export, completeness, revisions, and latency are reproducibly testable.
The correct latency comparison is source-event-to-receive distribution under
the same network/venue feed, not a visual comparison with TradingView.

## Bounded experiment design

The one candidate slot is reserved, but EXP-0046 is not assigned yet.

### Gate A — semantic freeze, no outcomes

- Choose exactly one primary branch: recommended exhaustion reversal.
- Define the exhaustion transition without outcome-guided threshold search.
- Select one primary timeframe/session policy and one universe policy.
- Freeze structural stop, causal destination, expiry, duplicate suppression,
  same-symbol episode clustering, and missing-data behavior.
- Record every degree of freedom and expected information-family overlap.

### Gate B — data feasibility, no strategy outcomes

- Audit continuous historical availability and retention for every field.
- Build a point-in-time universe with listing/delisting and contract changes.
- Compare Binance/Bybit semantics without selecting the better-performing
  venue.
- Measure timestamp lag, missingness, revisions, rate cost, and storage growth.
- If reproducible history is too short, start an observation-only sidecar and
  wait for genuine forward data rather than synthesizing OI/order flow.

### Gate C — causal implementation and prefix proof

- Implement pure, timestamp-aware crowding and participation measurements.
- Prove closed-window publication, funding-boundary behavior, reconnect
  behavior, and future-suffix invariance.
- Keep raw-price ICT trigger logic shared across replay and shadow.
- Do not place RSI, Stochastic RSI, Nadaraya-Watson, Bollinger/Keltner votes, or
  opaque V3/V3-A scores in the core.

### Gate D — write-once blind supply/payoff preflight

- Use the frozen 100-symbol point-in-time cohort or document why data coverage
  requires a smaller predeclared cohort.
- Read counts, breadth, concentration, interarrival, drought, simultaneous
  clusters, structural risk, target room, and 1x/2x/3x friction geometry only.
- Do not read returns, MFE, MAE, win rate, expectancy, or a best threshold.
- Require viable independent episode supply without duplicate 1m/5m spam.

### Gate E — at most two falsification controls

1. Remove derivative context while keeping the identical ICT event population
   and timing, testing whether FR/OI/volume adds information.
2. Use a preregistered time-shift or matched ordinary-period placebo, testing
   whether the apparent relationship is causal rather than ubiquitous activity.

No parameter grid, long/short cherry-pick, symbol rescue, continuation/reversal
union, or outcome-selected session is authorized.

### Later conditional gates

Only after blind feasibility passes: chronological cost-aware OOS, isolated
forward shadow, 30 genuine confirmations and operational quality, 50 closed
forward trades with 1x/2x/3x stress, demo reconciliation, and explicit user
review. These preserve the eight-gate path already frozen by the budget review.

## Disposition of the broader proposal list

### Retain in the existing ordered roadmap

- independent strategy sleeves and an interaction matrix: MI-06/MI-20;
- deterministic regime diagnostics before any veto: MI-07;
- correlation, concurrent exposure, and BTC/common-beta veto research:
  MI-06/MI-11 and PORT-01;
- decay warnings, minimum-sample pause policy, and no auto-retuning: MI-14;
- fixed-fractional/drawdown de-risking only after positive edge: MI-08 and
  CAPITAL-02;
- circuit breakers, daily aggregate loss limits, stale-data/API fail-closed,
  kill switch, and shadow/live reconciliation: MI-08/MI-15 and operational
  readiness gates;
- partial exits, break-even, volatility exits, and profit locking as separate
  exit-policy arms only after base edge: MI-04;
- queue/adverse-selection-aware maker/IOC/TWAP routing: MI-05/MI-15;
- cross-venue portability and later best-execution research: MI-12;
- block/bootstrap and adversarial path stress with probability-of-ruin
  uncertainty: MI-15;
- off-host redundancy and failover with split-brain prevention: operations
  hardening before unattended live use.

### Defer until adequate evidence

- machine-learning regime classification;
- Kelly sizing, volatility targeting, dynamic compounding, and risk step-up;
- macro DXY/VIX/gold context;
- L2/CVD/queue-position entry filters;
- maker-only and cross-exchange smart routing;
- adaptive volatility-normalized parameters;
- funding-harvest or cash-and-carry as a separately capitalized strategy.

### Reject or reframe

- no equity curve is expected to rise smoothly;
- no daily-dollar profit target drives entries or exits;
- no “70%+ win probability” is displayed without calibrated OOS evidence;
- partial TP cannot guarantee a non-losing day;
- funding harvest is not zero risk;
- maker orders do not guarantee zero fees or favorable fills;
- routing cannot reduce slippage to zero;
- DXY/VIX cannot prevent wrong-way trades with 100% certainty;
- two-second failover cannot promise zero data loss or position safety;
- shuffled-bar Monte Carlo cannot prove black-swan survival;
- the system never increases risk merely because volatility or recent
  performance is high;
- automatic recalibration on recent losses is prohibited;
- Bollinger/Keltner, RSI, Stochastic RSI, Nadaraya-Watson, and opaque vendor
  scores do not enter the ICT core.

## Next exact action

Write the single-branch semantic charter and derivatives data-availability
audit. Do not alter the active HTF shadow collector while doing so. If the
required OI/flow history cannot be reproduced, the next engineering action is
an isolated observation-only derivatives sidecar with its own rate budget,
heartbeat, storage policy, and no strategy authority.
