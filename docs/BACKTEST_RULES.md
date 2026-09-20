# Backtest Rules

Backtesting is not implemented in Phase 0. These rules constrain Phase 6 and all earlier components that will feed it.

## Causality

- The engine advances an event clock; a decision sees only records with `available_at <= decision_time`.
- Closed-bar strategies act no earlier than the configured close availability plus latency.
- Swing, HTF, session, funding, OI, liquidation, and universe membership data use point-in-time availability, never final revised knowledge.
- Entry at the same candle's favorable price is forbidden unless a lower-level event path and order timing make it reachable.
- Feature code must pass prefix-invariance tests: outputs for the first `N` events are unchanged when later events are appended.
- If a limit entry and structural stop are both inside the same OHLC bar, the
  path is unknowable. The fill is retained and the stop is realized
  conservatively at the same availability timestamp with reason
  `ENTRY_BAR_STOP_AMBIGUITY`; a target on that bar is never credited.
- Lower-timeframe entry-path audits begin strictly after signal availability.
  They may refine a coarse fill timestamp, MFE/MAE, and path attribution, but
  do not retroactively change a production decision.
- A target observed before a retracement limit entry is recorded but is not by
  itself an invalidation: the target can equal the decision-time market. Order
  expiry requires an explicit causal time/structure policy and a separate
  ablation; the audit must not invent one after observing outcomes.
- Pending-order TTL is evaluated before fill eligibility on each new closed
  bar. The final TTL boundary is inclusive; an unfilled order becomes expired
  only on the first later bar, with stage `EXECUTION_PENDING_ORDER_LIFECYCLE`
  and reason `MAX_PENDING_AGE_EXCEEDED`.
- Structural freshness uses only facts confirmed after order creation. An
  opposing MSS confirmed by the current bar cannot retroactively cancel an
  intrabar fill on that same bar; it becomes actionable on the next bar.
- Same-side supersession may replace an older pending order only when a newer
  signal has independently passed strategy and risk checks. Signals sharing a
  decision timestamp do not supersede one another.
- Entry-price ablations preserve the same causal sweep, MSS, structural stop,
  and target. `PROXIMAL_EDGE` uses the direction-facing POI boundary;
  `CONSEQUENT_ENCROACHMENT` uses the known POI midpoint. A changed entry must
  rerun R:R, cost feasibility, fills, and portfolio sequencing.
- HTF key-zone alignment uses only closed HTF FVG/OB facts available at signal
  creation. A low-drawdown result caused by collapsing the sample is not an
  improvement and must fail the preregistered minimum-population rule.
- Alpha-quality gates run inside strategy before risk and execution. Sweep
  reclaim is measured as distance closed back inside the raided level divided
  by wick penetration. MSS displacement uses body/range and close extension
  beyond the broken swing/range, all known at the confirming close.
- Alpha rejections retain stage, reason, observed value, threshold, policy
  version, and candidate evidence. Rejected sweep facts remain available for
  near-miss analysis and are not silently discarded.
- If entry and stop both occur inside the same 1m candle, ordering remains
  unresolved and is reported as `UNRESOLVED_INTRAMINUTE`.

## One strategy implementation

Backtest invokes the same candidate lifecycle, trade-plan, and authority services as paper/live. It may substitute clocks, data streams, brokers, account state, and execution policies only through explicit ports.

## Execution realism

Every run declares fees, funding policy, spread model, slippage/latency assumptions, tick/quantity rules, order type semantics, and partial-fill policy. Unknown cost assumptions are reported, not silently treated as zero. Conservative ambiguity resolution is documented and sensitivity-tested.

## Dataset validity and provenance

Pin immutable dataset and universe versions. Report gaps, duplicates, corrections, delistings, and survivorship limitations. Store code revision/dirty state, dataset/config hashes, interval, universe, seed, runtime, and execution assumptions.

## Required analytics

- Candidate funnel by playbook, state, symbol, timeframe, regime, and authority.
- Expectancy, average R, profit factor, max drawdown, Sharpe/Sortino where appropriate, recovery factor, win/loss rate, MFE, MAE, loss streak, frequency, and exposure.
- Rejection attribution by gate/reason and shadow outcome.
- Near-miss distribution around thresholds.
- Costs and funding separated from gross results.
- Parameter sensitivity and sample sizes; no metric without its denominator.

## Research-only counterfactuals

Alternative exits may be simulated after a frozen entry. They are labeled counterfactual and cannot alter the historical production path. Each alternative uses only information that would have been available at each simulated decision.

## Validation progression

After a baseline is coherent: chronological partitions, walk-forward, purging/embargo where labels overlap, parameter sensitivity, Monte Carlo on appropriate uncertainties, and regime analysis. Random K-fold is prohibited for temporally dependent observations unless a documented method makes it valid.

No best-run cherry-picking, hidden failed experiments, optimization on the final test set, survivorship-only universe without disclosure, or in-sample performance presented as robust edge.
