# Parallel Forward and Offline Research Tracks

Status: **active**
Effective from: **2026-09-20**

The prospective validation program runs as two isolated lanes. Parallel work
reduces idle calendar time; it does not allow offline findings to bypass
forward evidence, operational quality, or explicit live approval.

## Lane A — Forward evidence and operations

Lane A owns the immutable EXP-0022B collector cohort, live closed-bar ingestion,
quote/L1/depth capture, paper execution facts, reconciliation, the Step 15
operational checkpoint, and the later 50-closed-trade edge checkpoint.

- The active strategy, thresholds, cost assumptions, universe, and lifecycle
  policy remain frozen.
- Changes are limited to attributable reliability, observability, data-quality,
  and reconciliation fixes that do not alter candidate decisions.
- The current gates remain at 30 genuine confirmations with at least 90% quote
  capture and, later, 50 closed forward trades for edge evaluation.
- Lane A facts are append-only and must never be relabeled by Lane B results.

## Lane B — Offline research laboratory

Lane B owns feature census, causal definitions, experiment registration,
ablation harnesses, and out-of-sample analysis on pinned historical datasets.

- It has no import path into the running collector configuration and no
  authority over Telegram, risk, portfolio, execution, or orders.
- Every candidate feature answers one declared information-family question.
  Correlated structure/location features cannot accumulate confidence merely
  because they have different ICT names.
- New features and entry routes remain challenger artifacts. They do not alter
  Lane A until their experiment is complete, their accept/reject decision is
  recorded, and a separate forward-shadow promotion protocol is registered.
- Offline results may reject a research idea immediately. They may nominate,
  but never prove, production readiness.

## One-way promotion bridge

```text
Lane B census -> registered ablation -> OOS decision -> challenger nomination
                                                          |
                                                          v
Lane A operational gate -> separate forward challenger -> evidence review
                                                          |
                                                          v
                                           explicit user approval only
```

There is no reverse path by which a live observation changes a preregistered
offline hypothesis mid-run. There is no direct path from an offline backtest to
the authoritative forward strategy.

## Shared boundaries

- Both lanes consume causal, timestamp-aware domain contracts and pinned data.
- Experiment IDs, policy versions, datasets, and outputs remain distinct.
- Baseline and challenger populations must be comparable and reported
  separately; no pooled metric may conceal a policy change.
- Step numbers describe evidence dependencies, not a requirement that all
  offline engineering stop while wall-clock forward data accumulates.
