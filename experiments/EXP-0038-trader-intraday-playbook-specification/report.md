# EXP-0038 — Trader Intraday Playbook Specification Audit

Status: **CAUSAL_DEFINITIONS_V1_REGISTERED_VISUAL_FIELDS_BLOCKED**

- Source identity/link available: **Yes - Yusuf Trades**
- Audited public videos: **12 catalogued; 11 caption-supported, 1 visual follow-up pending**
- Research identity: separate ICT-aligned intraday liquidity playbook
- Semantic blockers: **11**
- Causal observation contracts: **6**
- Registered reason codes: **14**
- Outcome-blind clock interpretations: **2; neither selected**
- BTC 1m data: **89,279 continuous rows; 0 gaps; 0 duplicates**
- Coverage: **2026-07-18T03:33:00Z to 2026-09-18T03:31:00Z**
- Causal 5m aggregation: **FEASIBLE**
- Multi-symbol 1m and historical quote/depth: **NOT AVAILABLE**
- Entry/risk ablation: **NOT YET AUTHORIZED**
- Forward shadow or production change: **NOT AUTHORIZED**

The channel audit confirms the broad sequence of higher-timeframe structure,
liquidity, supply/demand or imbalance location, and lower-timeframe reaction.
It also reveals material conflicts: 1m is used in older examples but discouraged
in the dedicated entry lesson; trend alignment is emphasized but countertrend
examples exist; risk varies from 0.5%-0.75% guidance to a 1% walkthrough. Exact
DR/IDR, Asia-session, zone, wick, and CHoCH algorithms remain incomplete.

The demonstrations are primarily FX, gold, and index examples. Their reported
results are not evidence for crypto perpetuals. `source_audit.json` therefore
preserves claims, conflicts, and research treatment without silently choosing
the historically best-looking interpretation.

`definitions_v1.json` now freezes the vocabulary, required timestamps,
provenance, quality fields, reason codes, candidate interpretations, and
fail-closed research gates. The validator proves that London calendar windows
change UTC offset across DST and that no active strategy variant or outcome
replay can be enabled while the ten identity-defining fields remain unresolved.
This is a definitions artifact, not a signal implementation.

A BTC-only definitions prototype is feasible with the current local dataset.
A cost-aware multi-symbol ablation is not yet feasible and must not be inferred
from 1H bars or current forward-only quote/depth snapshots.
