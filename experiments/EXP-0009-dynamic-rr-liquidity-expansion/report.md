# EXP-0009 - Dynamic RR & Liquidity Target Expansion

Status: **DIAGNOSTIC_ONLY**

| Policy | Trades | Expectancy R | Bootstrap 95% CI | Profit factor | Max DD R | External expansions | HTF runners |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| STATIC_TARGETS_BE | 11 | -0.1699 | [-0.8610, 0.5160] | 0.7232 | 4.7643 | 0 | 0 |
| EXTERNAL_EXPANSION_BE | 11 | -0.2985 | [-0.9199, 0.3412] | 0.5135 | 5.7021 | 11 | 0 |
| EXTERNAL_PLUS_HTF_RUNNER_BE | 11 | -0.4042 | [-0.9643, 0.1688] | 0.3557 | 5.8520 | 11 | 11 |

## Decision

Positive-expectancy sealed-forward nominees: none. The development OOS sample remains only 11 trades and cannot establish edge.

## Causality and scope

- `STRONG_RECLAIM` entries, structural invalidation and next-bar `BREAKEVEN_AFTER_1R` management are frozen.
- A target can only expand beyond the signal's structural target; nearer pools cannot shorten it.
- External pools must be active and HTF swings confirmed at signal creation time.
- Same-1m stop/target collisions remain stop-first. The sealed-forward suffix was not read into the experiment window.
- This is a fixed-entry counterfactual and does not model capital released by earlier exits.

## Data integrity

- Parent 15m exact reconstruction: 5759/5759
- Development 1m rows: 87822
- Reserved sealed-forward 1m rows: 1457 from 2026-09-17T03:30:00+00:00
- EXP-0008 breakeven benchmark reproduced: True

No result authorizes production use.
