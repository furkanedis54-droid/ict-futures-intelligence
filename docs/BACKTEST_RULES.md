# Backtest Rules

Backtesting is not implemented in Phase 0. These rules constrain Phase 6 and all earlier components that will feed it.

## Causality

- The engine advances an event clock; a decision sees only records with `available_at <= decision_time`.
- Closed-bar strategies act no earlier than the configured close availability plus latency.
- Swing, HTF, session, funding, OI, liquidation, and universe membership data use point-in-time availability, never final revised knowledge.
- Entry at the same candle's favorable price is forbidden unless a lower-level event path and order timing make it reachable.
- Feature code must pass prefix-invariance tests: outputs for the first `N` events are unchanged when later events are appended.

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
