# Discovery Shadow Lane

Status: **REGISTERED; CAPACITY SOAK COLLECTING; NOT DEPLOYED**

## Purpose

Discovery Shadow is the safe answer to “which reliable altcoin will offer the
next valid opportunity?” It is not a new strategy and it is not the existing
Core-100 Shadow Motor enlarged in place. It is a separate, observation-only
lane that may eventually run the same frozen causal strategy/domain logic over
a reviewed, fixed extension epoch.

## Ordered gates

1. **Daily discovery census — active.** Inventory all trading non-stable USDT
   perpetuals without changing Core-100.
2. **Fourteen-day longitudinal admission — collecting.** Require 12/14
   liquidity days plus H1, quote, L1, depth, spread, and $10k slippage quality.
   The missing execution-quality contract is now frozen in
   `RELIABLE_ALTCOIN_EXECUTION_QUALITY_CONTRACT.md`: four prospective UTC
   buckets per day, explicit missing-bucket penalties, and separate depth
   receipt versus full-$10k-fillability rates. The sampler and DST-safe UTC
   dispatcher are deployed observation-only; the first registered full-cohort
   bucket is still pending. No quality evidence is inferred from volume.
3. **Isolated shard soak — collecting.** Prove at least 24 hours of symbol
   continuity, reconnect behavior, resource stability, closed-H1 storage
   growth, and zero REST/order authority on a hash-frozen plan. A computer-off
   gap is retained historically; readiness uses a new clean contiguous suffix
   rather than fabricating the gap or making recovery impossible forever.
4. **Fixed-epoch review — future explicit review.** Freeze eligible membership
   for at least 30 prospective days. No same-day rank chasing or silent symbol
   replacement.
5. **Discovery Shadow canary — future.** Start 10, then 25, then the reviewed
   extension only if each stage preserves completeness and operational margins.
   Use a separate journal and report; send no actionable Telegram messages and
   create no paper or real orders.
6. **Evidence review — future.** Report funnel supply, near misses, execution
   quality, costs, symbol/session concentration, and timestamp-clustered
   effective opportunities separately from Core-100. Never use recovered or
   pre-epoch history as LIVE evidence.

## Additional architectural safeguards

- **Churn quarantine:** delisted, newly listed, or quality-failing symbols enter
  quarantine; they cannot be replaced mid-epoch merely to maintain a count.
- **Independence accounting:** twenty simultaneous altcoin signals driven by
  one BTC impulse are one clustered event for evidence and portfolio analysis,
  not twenty independent confirmations.
- **Canary rollback:** completeness, rate budget, resource growth, or execution
  capture regression pauses only Discovery Shadow. It cannot degrade or restart
  the Core-100 collector.
- **Compute budget:** breadth is valuable only while freshness and causal event
  order remain intact. Lower-priority observation may be shed explicitly, but
  missing symbols may never disappear silently.

Discovery Shadow has no authority to change strategy, portfolio decisions,
forward gates, Core-100 membership, or order state. A later promotion decision
requires its own preregistered evidence and explicit user review.
