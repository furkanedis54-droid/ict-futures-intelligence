# Open Decisions and Research Register

Phase 0 intentionally leaves these unresolved; they must not become hidden defaults.

## Decide at Phase 1 start

- Initial exchange/data source, legal/retention constraints, and point-in-time availability behavior.
- Base granularity and whether HTF candles are aggregated, source-native, or cross-validated.
- Python/dependency policy and concrete typed/config/schema libraries.
- Decimal versus integer-tick representation.
- Local storage format after a bounded spike; partition/version/checksum approach.
- Late, out-of-order, correction, and missing-interval policies.
- 24/7 daily/weekly boundary and named session timezone/DST specification.
- Initial liquid symbols for data engineering tests, not a production universe filter.

## Research in later phases

Causal swing and structure definitions; liquidity tolerance/sweep/reclaim; FVG/OB/breaker/dealing range/displacement and decay; playbook identities/states/quality; regime; AVWAP/profile; order-flow/derivatives features one at a time; market context/relative strength/breadth; risk/correlation/execution/exit models; validation windows; and calibrated meta-labeling.

## Explicitly rejected for now

- SaaS/multi-user/auth/billing/tenant/public monetization architecture.
- Autonomous LLM trade direction or invented measurements.
- RSI, Stochastic RSI, Nadaraya-Watson, MACD, SuperTrend, Ichimoku, OBV, and arbitrary indicator stacking in core.
- A monolithic mega-setup, universal confirmation checklist, or all-context hard gating.
- ML before a reliable labeled setup dataset and baseline exists.
- Exact performance, frequency, win-rate, or probability targets without evidence.
