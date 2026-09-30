# Derivative Crowding Descriptive Context V1

Status: **frozen synthetic contract; not wired to annotation or decisions**

Frozen: **2026-10-01**

## Purpose and authority

This contract turns the accepted parts of the external V2 proposal into causal
diagnostics before real candidate outcomes can influence their definitions.
Every output is observation-only. Nothing here can qualify, reject, rank,
score, size, promote, or submit a trade. The frozen derivative-crowding V1
eligibility chain remains unchanged.

## Measurements

### Robust normalized-funding z-score

- Input values are already interval-normalized funding rates with explicit
  event and availability timestamps.
- The comparison population is the latest 90 strictly earlier facts available
  at the declared decision time, matching V1's existing funding-history budget.
- Report median, median absolute deviation, and
  `0.6744897501960817 * (current - median) / MAD`.
- Fewer than 90 past facts, an unavailable current fact, or zero MAD is an
  explicit non-ready diagnostic. There is no `|Z| >= 2` eligibility rule.

### Volume/SMA ratio

- The current value is a closed, available quote-notional volume fact.
- The denominator is the arithmetic mean of the exact 20 preceding contiguous
  5m facts. The current bar is excluded from its own baseline.
- Missing bars and a zero baseline are explicit. The ratio is not a substitute
  for V1's past-only seven-day 90th-percentile participation gate, and `2.5x`
  has no decision authority.

### Price/OI quadrant

- Price and contract-OI facts must share the same current timestamp and exact
  one-hour prior timestamp, and all four facts must be available.
- Log changes are classified into up/down/flat quadrants.
- Rising OI never identifies which side opened exposure. The quadrant is a
  descriptive crowding context, not proof of trapped retail or smart money.

### BTC regime context

- Attach the latest causally available BTCUSDT 4H and D1 structure labels.
- A later or late-arriving label cannot rewrite an earlier candidate.
- Alignment/conflict is reported only. There is no BTC trend veto in V1.

### Candidate clustering

- Count unique candidates and symbols in the causal trailing five-minute
  window ending at the subject candidate event.
- Separate same-direction and opposite-direction symbol counts.
- Later candidates and facts unavailable at the subject decision are excluded.
- The output measures possible common-market crowding; it does not impose a
  one/two-position cap or modify the underlying strategy population.
- A symbol can appear in both directional symbol counts if separate candidates
  in the same window disagree. These diagnostic sets therefore need not sum to
  the unique-symbol count; candidate IDs remain unique and attributable.

## Missingness and invariants

- All timestamps are UTC and represent both market-event and availability
  time.
- Future suffixes, late facts, and incomplete exact windows cannot improve an
  earlier diagnostic.
- Values use `Decimal`; non-finite inputs fail validation.
- The implementation is pure and has no exchange, storage, journal, alert,
  portfolio, execution, or order dependency.

## Next conditional use

After the natural OI/funding/volume/LIVE gates close, an outcome-blind adapter
may attach these fields to blind candidate records. The write-once preflight may
report distributions, missingness, concentration, BTC contexts, and cluster
sizes without selecting favorable subgroups. Any later BTC/beta veto requires
a separately registered portfolio ablation after adequate OOS edge.
