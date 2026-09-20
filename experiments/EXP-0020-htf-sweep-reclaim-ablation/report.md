# EXP-0020 - HTF Sweep Reclaim Quality Ablation

Status: **NOMINATED_FOR_PROSPECTIVE_REPLAY**

| Variant | Generated | Cost approved | Closed | Expectancy | Profit factor | Max DD | Second-half expectancy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BASELINE_ANY_RECLAIM | 63 | 60 | 50 | -0.2052R | 0.753 | 23.10R | -0.3076R |
| STRONG_RECLAIM_0_50 | 46 | 44 | 37 | -0.1940R | 0.758 | 15.96R | -0.1370R |

- Strong-reclaim sweep rejections: 2753
- Closed-trade retention: 74.0%

## Decision

STRONG_RECLAIM_0_50 is nominated for prospective portfolio replay only; it is not approved for production.

The 0.50 threshold was inherited from the registered EXP-0007 hypothesis; no
HTF threshold search was performed. This remains development evidence.
