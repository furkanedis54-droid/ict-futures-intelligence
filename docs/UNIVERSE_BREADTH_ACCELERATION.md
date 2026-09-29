# Universe Breadth and Evidence Acceleration

Status: **FROZEN DISCOVERY CONTRACT; NOT CONNECTED TO STRATEGY**

Policy: `reliable-altcoin-discovery-v1`

## Architectural decision

The immutable EXP-0022C Core-100 remains the primary forward cohort. Changing
its membership would invalidate panel continuity, concentration comparisons,
and the registered 30-confirmation/50-closed-trade evidence clocks. Opportunity
breadth therefore expands beside it, never by rewriting it.

The discovery census observes every currently trading Binance USD-M USDT
perpetual except stablecoin-base contracts. A single snapshot can only label a
non-core symbol `PROVISIONAL_EXTENSION`; it cannot call the symbol reliable.
Longitudinal admission requires listing age, repeated daily liquidity, H1
continuity, quote/L1/depth capture, spread, and $10k depth-slippage evidence.
Membership is then frozen for a minimum 30-day prospective epoch. Recovered
history never counts as LIVE.

## How this shortens research without lowering quality

1. Keep natural forward collection running while discovery, history validation,
   causal annotation, and capacity tests execute in parallel.
2. Reuse the frozen strategy and shared domain logic across symbols; do not run
   a new parameter search per coin.
3. Use cheap causal prefilters before expensive structure scans, cache immutable
   higher-timeframe features, and batch I/O without changing event order.
4. Count distinct opportunity timestamps and cluster-correlated exposure. More
   altcoins do not create independent evidence when the same BTC shock drives
   them all.
5. Maintain separate Core-100 and discovery-epoch reports. Discovery data can
   improve supply measurement immediately, but it cannot retroactively satisfy
   an existing confirmatory gate.
6. Fail weak symbols on data/execution quality before strategy evaluation. This
   reduces compute and prevents illiquid tails from manufacturing apparent R.

Historical replay, cached computation, and wider symbol coverage can accelerate
engineering and falsification. They cannot compress real elapsed-time gates such
as genuine LIVE continuity, funding settlements, or forward confirmations.

## Deployment sequence

1. Run the point-in-time census and record the full active population.
2. Accumulate 14 daily census/execution-quality snapshots prospectively.
3. Benchmark CPU, memory, startup REST weight, WebSocket length, database growth,
   and H1 panel completion for the provisional extension without touching the
   Core-100 collector.
4. Freeze the first eligible extension epoch and its exact membership.
5. Start a separate observation-only collector or safely partition streams only
   after the capacity and rate-budget proof passes.
6. Report Core-100, extension, combined raw count, and timestamp-clustered
   effective evidence separately. No profitability or live authority follows.

## Current non-authority

This contract does not change the active strategy, Core-100 membership,
portfolio limits, 30/50 forward gates, Telegram, paper orders, or real orders.
The census, resource projection, and longitudinal evaluator are implemented;
none of them authorizes immediate deployment of every listed token.

## First real census

The first snapshot at `2026-09-28T21:17:07Z` found 525 active non-stable USDT
perpetuals. The fixed Core-100 contributed 99 currently active contracts because
`STGUSDT` is no longer present in the active exchange inventory; it is recorded
as missing and is not silently replaced. Another 137 contracts passed the
single-snapshot 180-day and $5m quote-volume screen, while 289 remain observe-
only. None of the 137 is called reliable until the 14-snapshot and execution-
quality gates pass.

The resulting 236-symbol provisional scan is not safe as one untested stream.
Using the already proven 100-symbol boundary requires at least three stream
shards. Startup projects to 472 public GETs and 944 nominal request weight; a
large bridge case can reach 2,832 weight. The existing 600-weight/minute budget
therefore requires at least two nominal or five conservative windows. This is
why the extension must be sharded and staged instead of simply replacing
`100` with `236` in the running config.

The official Binance market-stream documentation currently states that one
connection may carry up to 1,024 streams and is expected to disconnect at the
24-hour boundary. That venue ceiling is not treated as our safe operating
capacity: the project keeps the already proven 100-symbol shard boundary until
its own load, reconnect, and completion evidence supports a larger one.

References checked 2026-09-29:

- <https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/websocket-market-streams/Connect>
- <https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/Live-Subscribing-Unsubscribing-to-streams>

## First isolated shard probe

At `2026-09-28T21:35:36Z`, both latest provisional shards connected concurrently
without touching the active Core-100 collector. The 100-symbol shard connected
in 0.92 seconds and received 820 messages from 97 distinct configured symbols;
the 36-symbol shard connected in 1.14 seconds and received 113 messages from 27
symbols. No unexpected symbol appeared. Over the approximately 30-second probe,
Python CPU time was 0.77 seconds and traced peak allocations were 2.36 MB. The
short sample cannot certify silent symbols or 24-hour stability, but it passes
the connection/identity/load smoke and authorizes the longer observation-only
capacity harness—not strategy deployment.

The daily census is now scheduled at 03:10 Europe/Istanbul under the limited
interactive user. `StartWhenAvailable` permits a missed trigger to run when the
computer returns, while immutable UTC-day filenames prevent repeated runs from
rewriting that day's first observation. The first scheduled execution completed
successfully in 2.39 seconds. A powered-off day is still missing longitudinal
evidence and is never fabricated or backfilled.

## Longitudinal admission evaluator

The scheduled census now runs the admission evaluator after each successful
daily observation. It accepts at most one immutable snapshot per UTC day and
uses only the latest 14 distinct observed days. It does not synthesize dates
when the computer was off. Liquidity admission requires at least 12 passing
days and the registered median-volume floor; execution-quality admission is a
separate all-or-nothing gate covering H1 completeness, quote/L1/depth capture,
spread, and $10k depth slippage. Every failed condition has a reason code.

The first real evaluation is correctly
`COLLECTING_LONGITUDINAL_CENSUS`: 1/14 distinct UTC days, 426 observed non-core
symbols, and zero admitted symbols. Even after all evidence passes, the highest
possible result is `READY_FOR_FIXED_EPOCH_REVIEW`; the evaluator cannot deploy
a collector, change Core-100 or strategy/forward gates, or submit real orders.

The next breadth gate is the extended isolated shard soak: per-symbol silence,
reconnect and 24-hour boundary behavior, full-process RSS/handles, storage
growth, and bounded rate-budget recovery. The active Core-100 collector remains
untouched while natural daily evidence accumulates.

That soak is now implemented under `reliable-altcoin-shard-soak-v1`. Its first
20-second real smoke froze 135 provisional symbols into two shards, connected
both without error, received 639 messages from 133/135 symbols, observed no
unexpected symbol, used zero REST calls, and retained order authority as false.
It correctly remains `COLLECTING`: a smoke cannot prove 24-hour continuity,
natural reconnect, a closed-H1 storage cycle, or stable long-run resources.

[`DISCOVERY_SHADOW.md`](DISCOVERY_SHADOW.md) now names the later lane explicitly.
It may begin only after longitudinal admission, soak review, and a fixed epoch;
it will be isolated, canary-staged, separately journaled, and non-actionable.
The soak is installed as the limited-user `ICT Reliable Altcoin Shard Soak`
task and is collecting prospectively across restarts/logons.

## Resume-after-sleep liveness correction

The first overnight computer interruption exposed a real ghost-socket case:
after resume, both WebSocket connections remained nominally open while symbol
coverage fell to zero and messages stopped progressing. The soak runner now
closes and reconnects a shard after 60 seconds without any received stream
message. This precedes the 900-second per-symbol staleness limit and is recorded
separately from connection errors.

Each process start also receives a persisted `run_id`. Evaluation uses the
latest run's uninterrupted suffix, so an old failed process cannot poison a new
24-hour proof, while the append-only file still retains every old sample,
attestation gap, and restart transition. The corrected task began a fresh run
at `2026-09-29T09:58:00Z`. It remains observation-only and cannot change
Core-100 membership, strategy decisions, alerts, or orders.

The first post-restart five-minute sample at `10:03:00Z` confirms live recovery:
all 135 symbols were current, 20,555 messages had arrived through two shard
connections, and the natural `10:00Z` close stored 135 H1 rows. Connection
errors, silence reconnects, REST requests, unexpected symbols, and real orders
were all zero. The soak therefore continues without another restart; this is a
healthy early sample, not yet the required 24-hour/reconnect proof.
