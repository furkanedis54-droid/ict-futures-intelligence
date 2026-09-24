# Trader Intraday Playbook Research Protocol

Status: **EXP-0038 specification audit; no production authority**

Last updated: **2026-09-24**

## Architectural verdict

The supplied method is compatible with the project's ICT identity, but it is
not a small feature for the current Daily/4H/1H strong-reclaim model. It is a
separate intraday playbook whose proposed causal chain is:

`Daily bias -> session liquidity raid -> DR/IDR or PD-array return -> closed
wick/structure confirmation -> structural stop -> 2R/3R target`.

It must therefore receive its own candidate funnel, reason codes, replay,
outcomes, and promotion decision. Pooling it into the incumbent score would
hide whether any result came from HTF structure or session timing.

## What is promising

1. **ICT-consistent information families.** Daily bias answers direction;
   Asia liquidity answers where stops may have been raided; DR/IDR and
   supply/demand answer location; wick/CHoCH answers timing; structural
   invalidation answers risk. These roles can remain separate and explainable.
2. **Causal sequence is possible.** Every fact can be timestamped at the close
   that makes it available. No final session high/low or future swing may be
   used before the session or confirmation closes.
3. **The entry timeframe may improve precision.** A 1m/5m trigger can reduce
   entry distance relative to an H1 close, but it also makes fees, spread,
   latency, intrabar ordering, and false breaks much more important.
4. **Risk discipline is explicit.** A daily loss stop and profit lock can bound
   behavioral risk, but they are portfolio/risk overlays rather than proof of
   signal edge.

## Source audit: Yusuf Trades

The user identified [Yusuf Trades](https://www.youtube.com/@yusuftrades007) as
the source. Public metadata and Turkish automatic captions from the six-part
education series, risk lesson, strategy walkthroughs, and supply/demand
follow-up were audited on 2026-09-24. The machine-readable evidence matrix is
preserved in `experiments/EXP-0038-trader-intraday-playbook-specification/source_audit.json`.

The audit supports the broad process, not the performance claims:

- [Market structure](https://www.youtube.com/watch?v=847JO17DysE) defines trend
  through confirmed swings and separates CHoCH from continuation BOS.
- [Liquidity](https://www.youtube.com/watch?v=8KlLpq7J9e8) treats the Asia range
  as accumulation whose high or low can be raided before distribution.
- [Supply/demand](https://www.youtube.com/watch?v=1NjVgVziKag) repeatedly uses
  freshness, departure strength, preceding liquidity, and reaction location as
  quality context, while leaving several chart-drawing choices discretionary.
- [DR/IDR](https://www.youtube.com/watch?v=At6FY0z0aN4) is a London-session
  location context for supply/demand, not a stand-alone entry trigger.
- The dedicated [entry lesson](https://www.youtube.com/watch?v=PXZe_8bCi_M)
  favors 5m/15m reaction or wick evidence and warns that waiting for 1m can miss
  trades. This conflicts with an older [risk walkthrough](https://www.youtube.com/watch?v=uyyzhbElVmk)
  that demonstrates 1m/5m structure-flip entries.
- The risk lesson recommends 0.5% for ordinary setups, a stated ceiling of
  0.75%, stopping after two daily losses, and reducing risk after a multi-day
  losing run. A later [trade walkthrough](https://www.youtube.com/watch?v=mmbB9C6N2JQ)
  reports 1% risk, so sizing is not a single stable source rule.

Selected examples, payout evidence, and the video's unverified 70%-80% DR/IDR
claim are not treated as statistical evidence. Most examples are FX, gold, or
indices, creating a high external-validity risk for a crypto-perpetual system.

### Architectural interpretation

The first research identity is a strict trend-aligned intraday arm because that
matches the user-supplied thesis and the creator's repeated general guidance.
Countertrend examples remain visible but belong to a separately registered
playbook with closer opposing-zone targets. They will not be pooled.

The default entry hypothesis is now 5m/15m closed reaction or wick confirmation.
A causal CHoCH route is a separate ablation, and 1m is retained only as a legacy
challenger. Signal tests use constant 0.5% thesis risk. Subjective A+ sizing,
daily loss stops, drawdown de-risking, and profit locks are later risk overlays;
they cannot manufacture signal edge.

## What cannot yet be coded honestly

| Claim | Missing operational definition | Failure if guessed |
| --- | --- | --- |
| Higher-timeframe supply/demand trend | exact timeframe, zone construction, pivot confirmation, mitigation and invalidation | hindsight zones and repainting |
| London DR/IDR | internally ambiguous clock examples, DST, range body/wick formula, breakout rule | testing the wrong hour/range |
| Asia high/low sweep | session calendar and whether wick or close constitutes a raid | future session extrema leakage |
| Wick confirmation | wick/body ratio, close location and direction | arbitrary pattern mining |
| 5m/15m reaction and CHoCH | wick criteria, swing algorithm, close/wick break and route precedence | inconsistent entries |
| Supply/demand or imbalance return | overlap rule and first/any retest | multiple unregistered choices |
| Structural stop | raid extreme, zone edge, confirming swing, and buffer | outcome-dependent stop selection |
| 2R–3R target | fixed 2R, fixed 3R, partials, or opposing liquidity | hidden exit optimization |
| Daily shutdown | timezone, two-loss definition, payout threshold and open-position handling | path-dependent ambiguity |
| 0.5%–1% risk | subjective setup sizing conflicts with fixed-risk evidence and a 1% walkthrough | leverage comparison disguised as alpha |
| Market transfer | creator examples are mostly FX, gold, and indices | importing venue-specific behavior into crypto |

The source identity is now resolved, but a chart-level visual specification is
still required before the definitions contract can be frozen. Ambiguity will
be represented as preregistered variants rather than resolved by inspecting
which interpretation produced the best historical result.

### Causal definitions v1 checkpoint

`definitions_v1.json` registers six immutable observation contracts, fourteen
reason codes, and two outcome-blind DR/IDR clock interpretations. Neither clock
interpretation is active. The contract also makes ten remaining semantic gaps
machine-visible and keeps replay, ablation, forward shadow, and production
authority closed.

The validator uses IANA time zones and verifies both winter and summer dates.
For example, an 08:00 Europe/London session begins at 08:00 UTC in winter and
07:00 UTC in summer. This prevents a fixed UTC hour from silently impersonating
London local time. Every observation requires separate `event_time` and
`available_at`, provenance, and quality status.

The registered DR/IDR boundary formula, existing causal FVG, fixed 2R/3R
targets, and 0.5% thesis risk are project-owned research variants—not claims
that every discretionary source chart used the same formula. Supply/demand,
wick, CHoCH, Asia hours, order expiry, dual-raid precedence, and liquidity-target
priority remain explicitly blocked pending outcome-blind adjudication.

### Blind base-event annotation

The first measurement pass uses the project-owned 00:00-08:00 Europe/London
Asia hypothesis and observes first high/low raids only until 17:00 local time.
It produced 61 complete Asia ranges from the BTC minute dataset: 22 high-only,
21 low-only, 14 dual-raid, and 4 no-raid dates. Both candidate London clocks
produced 62 complete ranges. Neither was selected.

The annotation deliberately omits entries, stops, targets, outcomes, PnL,
future returns, MFE/MAE, and variant rankings. Tests prove that an incomplete
session fails closed, final extrema cannot publish before all source bars close,
and appending future bars cannot revise a published range or first raid fact.
The next extension must first freeze supply/demand, wick, and CHoCH semantics
without consulting subsequent returns.

### Entry semantics v1

That freeze is now complete as a project-owned operationalization. Causal FVG
and close-confirmed order block are separate location families; their overlap
does not create extra confidence. The order block is the full range of the last
opposing candle before a confirmed BOS/MSS and is explicitly only a deterministic
proxy for the creator's broader discretionary supply/demand concept.

The generic `REACTION` route was removed because it could not be falsified.
Wick rejection requires a non-zero candle body, a rejection wick at least as
large as the body, a close in the directional half, and an aligned location
known by the confirmation bar's open. CHoCH uses strict 2-left/2-right swings
and only a close-confirmed MSS; ordinary continuation BOS cannot masquerade as
CHoCH. Five-minute CHoCH is primary and one-minute CHoCH remains the legacy
challenger. No controlled union is enabled.

This is deliberately conservative. My architectural preference is to accept
fewer but reproducible facts before considering looser definitions. A future
ablation may test another frozen threshold, but the same historical outcomes
cannot be used to invent it.

### Blind entry-fact funnel result

The extended BTC annotation retained 43 single-sided raid opportunities. A
causal FVG first touch occurred in all 43 and an order-block first touch in 41.
Five-minute wick and MSS facts each appeared in 37, 15m wick in 20, and legacy
1m MSS in 41. Overall, 41/43 opportunities had at least one entry fact.

This 95.35% incidence is a saturation warning, not a success rate. It says the
base location and confirmation vocabulary is observable but insufficiently
selective as a standalone setup identity. My architectural decision is to keep
all thresholds frozen, continue withholding outcomes, and add the source-backed
zone-quality dimensions—freshness, displacement, prior liquidity, and DR/IDR
overlap—as labels first. Only a preregistered later analysis may decide whether
any label deserves an ablation.

### Blind quality-label result

The label contract is now frozen and executed on the same 43 single-sided raid
opportunities. It evaluates only the first causal touch per location family and
timeframe. No label changes eligibility and no composite score is calculated.

Freshness at four hours or less covered 37/43 5m FVG touches, 36/40 15m FVG
touches, 34/40 5m order-block touches, and 19/26 15m order-block touches. It is
therefore common context, not a useful standalone selector in this sample.
Displacement and prior-liquidity labels produced less concentrated partitions,
but their relationship to outcomes remains deliberately unknown.

DR/IDR overlap counts changed materially with the clock interpretation. The
literal Turkey window produced more overlaps than the London-open window, but
that fact is not evidence that its source interpretation is correct or that it
performs better. Both clocks remain unselected. With only 43 BTC opportunities,
subdividing routes and quality labels would yield fragile cells; multi-symbol
minute data must be versioned before any outcome-bearing ablation is credible.

## Proposed machine contract

The successor specification should produce immutable facts with both market
time and availability time:

- `DailyBiasObservation`: `BULLISH`, `BEARISH`, or `UNRESOLVED`, with the
  confirmed source zone/structure IDs;
- `SessionRangeObservation`: calendar `Europe/London`, UTC boundaries, Asia
  high/low, DR/IDR body and wick bounds, and close time;
- `LiquidityRaidObservation`: raided side, level, displacement, close-back
  status, and confirmation time;
- `IntradayLocationObservation`: registered zone/FVG ID, first-touch flag,
  mitigation state, and overlap distance;
- `EntryConfirmationObservation`: `REACTION_5M`, `WICK_REJECTION_5M`,
  `REACTION_15M`, `WICK_REJECTION_15M`, `CHOCH_5M`, or a preregistered legacy
  `CHOCH_1M` challenger;
- `IntradayTradePlan`: entry, structural invalidation, target rule, expiry,
  missed-entry rule, costs, and complete provenance.

All values must be computable from prefixes of the same dataset. Prefix tests
must prove that adding future candles never changes an already-published fact.

## Research sequence

### Phase A — source and semantic audit

Collect the original source and resolve every blocker in the EXP-0038 manifest.
Create chart examples for valid, invalid, and ambiguous setups without viewing
their subsequent outcomes. If two reasonable interpretations remain, register
them as distinct variants rather than choosing the better historical result.

### Phase B — causal data-feasibility audit

Before strategy replay, verify that the dataset provides continuous 1m bars,
exchange timestamps, quote/spread coverage, symbol-rule history, and a
session-aware calendar. Record gaps explicitly. Aggregated H1 data is not
sufficient to evaluate 1m/5m CHoCH or intrabar stop/target ordering.

Initial universe should be a frozen liquid subset, not all 100 symbols. A
candidate starting set is BTC, ETH, BNB, SOL, XRP, ADA, DOGE, LINK, AVAX, and
LTC perpetuals, subject to a preregistered liquidity/data-coverage screen. The
same selection rule must later be applied to held-out symbols.

Initial repository audit found one continuous BTCUSDT 1m file with 89,279
closed bars from `2026-07-18T03:33:00Z` through `2026-09-18T03:31:00Z`, zero
duplicate timestamps, and zero missing minutes. It can support a BTC-only
definitions prototype and causal 5m aggregation. It cannot support a robust
multi-symbol ablation: the other registered assets currently have 1H history,
and no matching historical quote/depth series exists for minute-level fill
reconstruction. Data acquisition must be separately versioned and hashed; 1H
bars must never stand in for missing intrabar order.

The registered data dependency is now materialized separately from that legacy
BTC prototype. The frozen Binance USD-M cohort contains BTC, ETH, BNB, SOL,
XRP, ADA, DOGE, LINK, AVAX, and LTC from `2025-09-18T03:32:00Z` through the
last open at `2026-09-18T03:31:00Z`. Every symbol has 525,600 closed 1m bars;
all 5,256,000 rows pass exact-window, gap, duplicate, order, OHLCV,
availability-time, and hash validation.

BTC, ETH, BNB, SOL, XRP, and ADA form the development-symbol set. DOGE, LINK,
AVAX, and LTC are held out before any outcomes are available. The data removes
the earlier multi-symbol minute-coverage blocker but does not solve historical
quote/depth reconstruction, survivorship bias, or the unresolved playbook
semantics.

The authorized cross-symbol blind operation is now complete. The cohort
generated 2,643 single-sided raid opportunities, of which 2,509 had at least
one registered location/confirmation fact. The resulting 94.93% incidence
closely matched between development (94.55%) and held-out symbols (95.49%).
This supports machine observability but confirms that the current entry
vocabulary remains too broad to define a selective setup on its own.

Five-minute FVG first touches were observed in 2,510 opportunities and 5m
order-block first touches in 2,329. At-most-four-hour freshness covered 81.31%
and 77.12% of those touches, respectively. Displacement and prior-liquidity
partitions were less concentrated. The London and Turkey DR/IDR interpretations
remain unselected because frequency cannot establish semantic correctness.

No held-out outcome was read and no threshold, route, symbol, score, or hard
gate was selected. Before entry-route ablation, a successor blind contract must
resolve and test the availability of Daily trend alignment, executable entry,
structural thesis invalidation, 2R/3R room, expiry, and missed-entry behavior.

### Trade-plan semantics v1

That successor contract is now frozen. Daily direction is derived only from
closed UTC Daily bars and strict 2-left/2-right confirmed swings: both the last
two highs and lows must rise for bullish structure or fall for bearish
structure. Anything else is `UNRESOLVED`; a low raid aligns only with bullish
structure and a high raid only with bearish structure.

The reference entry is the first contiguous 1m open at the registered route's
confirmation `available_at`. It is a causal research price, not a fill claim.
Bullish invalidation is the lower of the known raid extreme and touched
location lower boundary; bearish invalidation is the higher equivalent. The
2R and 3R exits are independent, unselected arms. Opposite-Asia-boundary room
is recorded as context and cannot exclude a plan in this pass.

The lifecycle fails closed. Missing data, prior invalidation, and expiry take
precedence; a reference entry whose minute has already opened becomes terminal
`MISSED` with `do_not_chase=true`. The contract authorizes only blind feasibility
annotation. It does not authorize fills, outcomes, route/target selection,
sizing, forward shadow, or production behavior.

### Blind trade-plan feasibility checkpoint

The frozen ten-symbol pass is complete and valid without outcome access. From
2,643 single-sided base opportunities, 721 were Daily-aligned and 142 distinct
opportunities retained at least one structurally valid plan: 83 development and
59 held-out. They span 131 distinct timestamps, with 24.93-hour median
interarrival and a 434.57-hour maximum system drought. Per-symbol counts range
from 7 to 20, so the model is not a one-or-two-trade-per-year design, although
each single-symbol sleeve remains thin.

There are 360 valid route/location/timeframe variants because routes remain
separate research arms. They must not be added together as independent trades
or confidence votes. Opposite-Asia room is below 2R for 95 variants, 2R-to-3R
for 80, and at least 3R for 185. These are geometry labels, not realized exits.
All otherwise reachable historical entries are terminal `MISSED` facts and the
reference 1m open remains explicitly non-executable. No performance or cost
claim is authorized. The roadmap-wide risk audit is mandatory before outcome
protocol preregistration.

### Phase C — blind event annotation

Measure funnel density before PnL:

- Daily bias available;
- Asia range closed;
- high/low raid observed;
- DR/IDR or registered zone reached;
- wick confirmation observed;
- 1m and 5m CHoCH observed;
- structurally valid stop and at least 2R room available.

This phase answers whether the playbook is machine-observable and whether
definitions produce a usable population. It cannot select a winner.

### Phase D — entry-route ablation

On the identical preregistered base opportunity population, compare:

1. closed 5m/15m reaction or wick rejection;
2. 5m CHoCH only;
3. legacy 1m CHoCH only;
4. a controlled combination frozen before results.

Every route uses the same Daily bias, session/raid identity, location,
structural invalidation, target rule, costs, and maximum one trade per base
opportunity. Report overlap and reason-coded non-entries. Do not optimize for
trade count or win rate.

### Phase E — chronological out-of-sample replay

Use a development period only to validate implementation, then freeze all
definitions. Evaluate later time blocks and held-out symbols with embargo where
trade horizons overlap. Report net expectancy R, profit factor, chronological
max drawdown, frequency, symbol concentration, long/short balance, first/second
half stability, and 1x/2x/3x cost stress.

Because this playbook has a different opportunity population from the HTF
baseline, it is not legitimate to call a simple trade-for-trade entry ablation
against that baseline. Compare each playbook to its own frozen null/baseline;
only later compare portfolio contribution over the same calendar windows.

### Phase F — forward shadow

Only a successful frozen OOS candidate may enter an isolated forward shadow
cohort. Minimum review gates:

- at least 30 genuine forward confirmations for operational quality;
- at least 90% quote and L1 capture and explicit depth coverage;
- at least 50 closed forward trades before an edge review;
- positive net expectancy and profit factor above 1 after registered costs;
- acceptable chronological drawdown and no single-symbol domination;
- survival at 2x/3x costs;
- zero unresolved lifecycle or reconciliation defects.

These gates permit review, not automatic promotion.

### Phase G — risk-overlay ablation

First test the signal at constant **0.5% thesis risk**. Only if the signal has
robust OOS and forward evidence should the risk layer compare:

- 0.5% versus 0.75% sizing as drawdown/capital-efficiency scenarios;
- two losing trades per exchange day versus no daily loss stop;
- a precisely defined profit-lock threshold versus no profit lock.

The stated 1% rule is retained as a claim to investigate, not a default. Number
of funded accounts must never justify higher aggregate correlated risk.

## Promotion boundary

Any future baseline change requires a new registered experiment and explicit
user review. Possible outcomes are: reject the playbook, retain it as a
separate shadow-only model, nominate one frozen challenger, or eventually add
it as a separate portfolio sleeve. It will not silently replace the running
HTF strategy, and no live-order authority is created by this protocol.
