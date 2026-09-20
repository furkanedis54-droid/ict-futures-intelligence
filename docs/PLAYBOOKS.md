# Playbooks — Architecture and Research Backlog

No playbook is production-approved in Phase 0. Research families are Liquidity Sweep Reversal, Trend Continuation, Breaker Continuation, HTF Mitigation, and Session Liquidity Reversal.

EXP-0027 now gives two HTF families outcome-independent research identities.
`TREND_CONTINUATION` means the proposed side matches the latest Daily structure
direction available when the 4H sweep closes. `HTF_LIQUIDITY_REVERSAL` means it
opposes that Daily direction and is armed only after the frozen strong 4H
sweep/reclaim plus displaced MSS. Missing Daily structure stays
`UNCLASSIFIED`. These labels require separate lifecycle and performance
reporting; neither is a production gate or an edge claim.

## Playbook contract

Each versioned playbook defines its hypothesis; eligible regimes/timeframes/HTF context; minimal must-have identity conditions; supportive and contradictory evidence by family; state transitions; trigger/entry; structural invalidation/targets; expiration and decay; POI freshness/consumption; veto handoffs; explanations/reason codes; and baseline/OOS acceptance criteria.

## Gate discipline

Must-have conditions are the smallest set without which the hypothesis is no longer that playbook. CVD, funding, VWAP, regime, or BTC context are not silently made hard requirements. Their roles are supportive unless safety or identity logically requires otherwise and evidence supports it.

Every stage emits candidate counts. Gate reports show how many candidates were removed, from which playbook/regime, and their shadow outcomes. Near misses store threshold distance but are never retrospectively admitted.

## Quality contract

Quality is computed within a playbook, not by pooling arbitrary confirmations. Family caps/dependencies prevent double counting. Grades express conformance and contextual quality, never win probability. The exact aggregation remains a Phase 5 research decision.
