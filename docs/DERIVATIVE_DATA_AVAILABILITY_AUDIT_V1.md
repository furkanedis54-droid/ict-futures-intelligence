# Derivative Crowding Data-Availability Audit V1

Status: **HISTORICAL FULL-COHORT REPLAY BLOCKED — FORWARD SIDECAR REQUIRED**

Observed at: `2026-09-25T22:40:21Z`

This no-outcome audit tests whether the frozen derivative-crowding semantics can
be evaluated reproducibly from existing project data and public venue history.
It does not inspect returns, create EXP-0046, or change the active Shadow
collector.

## Decision

The semantic branch is sufficiently explicit for causal implementation, but
the required historical data are not available as one point-in-time,
same-venue, 100-symbol dataset. Do not register or replay EXP-0046. The next
engineering gate is an isolated, observation-only derivatives sidecar with a
weighted request budget, append-only storage, freshness monitoring, and no
strategy authority.

## Existing repository evidence

- EXP-0022C contains a fixed 100-symbol Binance USD-M cohort with 1H histories,
  not the required 5m FR/OI/participation history.
- The prior 100-symbol funding cohort contains 116,928 exact funding facts, but
  no matching historical OI sequence.
- EXP-0038 contains 5,256,000 validated 1m bars for ten symbols, not 100
  symbols, and has no matching continuous OI/taker history.
- The running HTF system records mark/index/funding with L1 only when an HTF
  confirmation occurs. Sparse confirmation-time snapshots cannot reconstruct
  a 5m lead/lag crowding episode.
- No current table provides continuous contract OI, funding percentiles, or the
  complete event-time/receive-time chain required by V1.

## Public endpoint probes

### Binance USD-M

Read-only probes established:

- BTC funding history and 5m klines returned the requested January 2025 data.
- Current mark/index/funding, current OI, recent 5m OI, taker volume, global
  account ratio, and top-trader position ratio were available.
- A bounded 5m OI window 29 days old returned the requested timestamps.
- The same OI query 31 and 40 days old returned code `-1130`, invalid
  `startTime`. A January 2025 OI query was likewise rejected.
- January 2025 taker/global/top-position ratio requests were rejected as an
  invalid old `startTime`. A later request burst returned Binance error HTML,
  demonstrating that the future collector needs a shared weighted scheduler,
  bounded concurrency, backoff, and response-type validation.
- Current exchange metadata matched 99 of the fixed 100 cohort members;
  `STGUSDT` was not a current trading USD-M perpetual. It remains in the frozen
  research cohort and becomes `DATA_INELIGIBLE`; it is not replaced.

Conclusion: Binance can provide long price/funding history but not the long 5m
OI/ratio history needed to reconstruct a two-year full-cohort experiment today.

### Bybit linear perpetuals

Read-only probes established:

- BTC 5m OI and funding returned the requested January 2023 window.
- BTC 5m kline and account-ratio history returned requested old windows.
- Current instrument metadata expose launch time, funding interval, funding
  bounds, tick, quantity step, and minimum notional.
- Only 92 of the fixed Binance 100-symbol cohort currently matched Bybit linear
  perpetual symbol identities. Missing direct matches were `ONEUSDT`, `GUSDT`,
  `CELRUSDT`, `SYNUSDT`, `1000SHIBUSDT`, `FETUSDT`, `CTSIUSDT`, and
  `NEIROUSDT`.

Conclusion: Bybit is promising for a later venue-native portability dataset,
but its OI cannot be joined silently to Binance price/funding facts. Different
venue populations, contract identities, trader composition, funding rules,
listing histories, and timestamp semantics require a separately versioned
dataset and result.

### Visivero

Public material advertises real-time FR, OI, USD volume, Binance/Bybit, and
listing/delisting monitoring. It still exposes no reproducible API, export,
field dictionary, history depth, correction policy, timestamp semantics,
completeness SLA, or measured source-to-display latency distribution. It
cannot close the historical-data gap. When access becomes testable, it may be
compared with venue-native facts as a secondary observation source.

## Why interpolation or venue mixing is forbidden

- OI is state, not a price bar; a missing 5m sequence cannot be recreated from
  funding, candles, or later snapshots.
- Account ratios and taker flow answer different questions and cannot proxy OI.
- Cross-venue OI is not interchangeable because participant sets and contract
  mechanics differ.
- Backfilling present-day survivors would introduce listing/survivorship bias.
- Forward-filled OI across gaps or reconnects would manufacture information.
- A ten-symbol minute cohort cannot support a 100-symbol frequency claim.

## Sidecar prerequisite

The next implementation must be separate from the active HTF process and fail
closed. Minimum scope:

1. The fixed EXP-0022C cohort, with current venue eligibility recorded and no
   replacement of unavailable symbols.
2. Closed 5m Binance perpetual klines including base/quote volume, trade count,
   and taker-buy fields.
3. Five-minute contract OI snapshots, quote-value OI as descriptive metadata,
   mark/index/basis, indicative funding, funding interval, and next settlement.
4. Settled funding facts and daily trading-rule/listing-state snapshots.
5. Optional native account/top-trader ratios as metadata only; no eligibility
   dependency in V1.
6. Exchange event time, receive time, `available_at`, raw hash, gap/recovery
   provenance, and response-content validation.
7. One shared weighted REST budget, staged symbol polling, bounded queues,
   jittered exponential backoff, `Retry-After`, 429/418 circuit breaking, and
   reconnect deduplication.
8. Atomic heartbeat, per-family freshness, observed symbol coverage, disk/DB
   growth, backup/restore probe, and an independent liveness report.
9. A distinct database or tables and process lock. It must not delay, restart,
   or mutate the existing HTF collector.
10. No strategy decisions, alerts, Telegram mutation, paper orders, or live
    orders.

At 100 symbols and 288 five-minute boundaries per day, one fact family creates
about 28,800 symbol-interval rows per day and 10.5 million per year. The design
must batch writes, index time/symbol deliberately, define retention before
launch, and monitor disk growth. L2 ticks are excluded from this first sidecar.

## Warm-up and later gate

- Funding percentiles need 91 raw settlements to define 90 adjacent-interval-
  normalized observations. Long venue funding history
  can seed this baseline with versioned raw facts.
- OI comparison needs 8,640 one-hour changes ending in the prior 30 days. The
  one-hour lag behind the earliest endpoint plus the current observation makes
  the exact causal source requirement 8,653 consecutive 5m observations
  (`t-30d-1h` through `t`). Binance's recent window may seed at most a carefully
  validated rolling warm-up; collection must continue append-only so the
  evidence does not disappear with the venue retention window.
- Each quote-volume candidate needs 2,016 strictly prior closed 5m bars plus
  the closed candidate itself, for 2,017 consecutive bars. The longer OI
  warm-up subsumes this count but does not waive its independent continuity
  and availability checks.
- No blind supply/payoff annotation starts until the sidecar has 8,653 complete
  consecutive panels for every hard-gate family and passes gaps, coverage,
  timestamp, duplicate, and prefix tests.
- Historical Bybit research, if later used, is a separate venue-native
  feasibility cohort and cannot select or repair the Binance rules.

The candidate remains alive but data-blocked. This is a valid gate outcome, not
permission to loosen thresholds or replace missing derivatives facts.
