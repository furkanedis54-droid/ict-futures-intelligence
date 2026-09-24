# EXP-0038 — Trader Intraday Playbook Specification Audit

Status: **DATA_FEASIBILITY_PARTIAL_SOURCE_REVIEW_REQUIRED**

- Source identity/link available: **No**
- Research identity: separate ICT-aligned intraday liquidity playbook
- Semantic blockers: **10**
- BTC 1m data: **89,279 continuous rows; 0 gaps; 0 duplicates**
- Coverage: **2026-07-18T03:33:00Z to 2026-09-18T03:31:00Z**
- Causal 5m aggregation: **FEASIBLE**
- Multi-symbol 1m and historical quote/depth: **NOT AVAILABLE**
- Entry/risk ablation: **NOT YET AUTHORIZED**
- Forward shadow or production change: **NOT AUTHORIZED**

The supplied description is sufficiently coherent to register a research
program, but not sufficiently precise to code without inventing discretionary
rules. The next output is a versioned, causal definitions contract. The frozen
HTF strategy and its running forward sample remain unchanged.

A BTC-only definitions prototype is feasible with the current local dataset.
A cost-aware multi-symbol ablation is not yet feasible and must not be inferred
from 1H bars or current forward-only quote/depth snapshots.
