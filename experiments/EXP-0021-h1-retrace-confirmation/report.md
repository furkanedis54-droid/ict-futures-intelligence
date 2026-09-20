# EXP-0021 - Causal 1H Retrace-Rejection Confirmation

Status: **NOMINATED_FOR_PROSPECTIVE_REPLAY**

| Variant | Cost approved | Closed | Expectancy | Profit factor | Max DD | Second-half expectancy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| PASSIVE_LIMIT_BASELINE | 44 | 37 | -0.1940R | 0.758 | 15.96R | -0.1370R |
| MARKET_AFTER_CLOSED_REJECTION | 23 | 23 | 0.1962R | 1.313 | 5.05R | 0.3081R |

- Closed-trade retention: 62.2%
- Confirmation cost vetoes: 0
- Median confirmation latency: 4.0 hours
- Mean entry degradation: 0.197R

## Confirmation attribution

- `CONFIRMATION_RR_BELOW_MINIMUM`: 7
- `CONFIRMED`: 23
- `EXPIRED_UNTOUCHED`: 7
- `STRUCTURALLY_INVALIDATED`: 7

## Decision

Nominate MARKET_AFTER_CLOSED_REJECTION for a separately registered prospective replay; do not change production yet.

The market variant is not a chase order. It may enter only at the close of a
later, causal 1H retrace-and-rejection candle and must pass RR and cost checks
again. This remains development evidence and does not alter live Telegram
behavior.
