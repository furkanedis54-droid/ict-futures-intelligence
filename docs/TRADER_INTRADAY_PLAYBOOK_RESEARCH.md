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

## What cannot yet be coded honestly

| Claim | Missing operational definition | Failure if guessed |
| --- | --- | --- |
| Daily supply/demand trend | zone construction, pivot confirmation, mitigation and invalidation | hindsight zones and repainting |
| London 11:00–12:00 DR/IDR | source timezone, DST, range body/wick formula, breakout rule | testing the wrong hour/range |
| Asia high/low sweep | session calendar and whether wick or close constitutes a raid | future session extrema leakage |
| Wick confirmation | wick/body ratio, close location and direction | arbitrary pattern mining |
| 1m/5m CHoCH | swing algorithm, close/wick break and timeframe precedence | inconsistent entries |
| Supply/demand or imbalance return | overlap rule and first/any retest | multiple unregistered choices |
| Structural stop | raid extreme, zone edge, confirming swing, and buffer | outcome-dependent stop selection |
| 2R–3R target | fixed 2R, fixed 3R, partials, or opposing liquidity | hidden exit optimization |
| Daily shutdown | timezone, two-loss definition, payout threshold and open-position handling | path-dependent ambiguity |
| 0.5%–1% risk | account-count claim conflicts with per-trade limits | leverage comparison disguised as alpha |

The trader's original link, channel/video identity, or verbatim rule sheet is
therefore required before the definitions contract can be frozen. The supplied
summary remains the registered hypothesis and will not be silently expanded.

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
- `EntryConfirmationObservation`: `WICK_REJECTION`, `CHOCH_1M`, `CHOCH_5M`,
  or a preregistered controlled combination;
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

1. closed wick rejection only;
2. 1m CHoCH only;
3. 5m CHoCH only;
4. a controlled confirmation rule frozen before results.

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
