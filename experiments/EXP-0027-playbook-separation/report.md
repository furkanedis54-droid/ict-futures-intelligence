# EXP-0027 — Playbook Separation

Status: **SEPARATED_FOR_INDEPENDENT_RESEARCH**

Baseline parity: **True**
Complete, mutually exclusive attribution: **True**

| Playbook | Closed | Second half | Expectancy | Profit factor | Max DD |
| --- | ---: | ---: | ---: | ---: | ---: |
| TREND_CONTINUATION | 6 | 2 | -1.0316R | 0.000 | 6.19R |
| HTF_LIQUIDITY_REVERSAL | 17 | 8 | 0.6295R | 2.302 | 4.04R |
| UNCLASSIFIED | 0 | 0 | 0.0000R | 0.000 | 0.00R |

## Lifecycle contracts

### TREND_CONTINUATION

- WATCHLIST: a causal Daily structure direction and relevant 4H opposing-side liquidity objective are observable.
- ARMED: strong 4H sweep/reclaim and displaced MSS close in the same direction as Daily structure.
- ACTIONABLE: the frozen 1H FVG plan receives a later closed H1 rejection confirmation and passes cost checks.
- MISSED, INVALIDATED, and EXPIRED remain terminal attributed outcomes under the existing lifecycle contract.

### HTF_LIQUIDITY_REVERSAL

- WATCHLIST: a causal Daily structure direction exists while a potential counter-Daily 4H liquidity raid develops.
- ARMED: strong 4H sweep/reclaim and displaced MSS close opposite the latest Daily structure direction.
- ACTIONABLE: the frozen 1H FVG plan receives a later closed H1 rejection confirmation and passes cost checks.
- MISSED, INVALIDATED, and EXPIRED remain terminal attributed outcomes under the existing lifecycle contract.

## Decision

The two causal identities are sufficiently populated for independent research reporting. Keep separate playbook statistics and lifecycles; do not pool them into a score or change production.

These are outcome-independent identity labels. No combined score, hard gate,
forward-baseline change, production promotion, or live-trading authority was
created.
