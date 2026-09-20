# HTF Improvement Backlog

This backlog ranks research questions after EXP-0016. It is not a list of
production filters. Every item requires a registered, one-factor experiment
and chronological or prospective validation.

## Current evidence

- 63 unique candidates, 60 cost-approved, 50 filled and closed.
- Net expectancy: -0.2052R; profit factor: 0.753; max signal-level drawdown:
  23.10R.
- Average fee drag is about 0.056R per closed trade. Gross expectancy is also
  negative, so cost reduction alone cannot create edge.
- BUY is close to flat (-0.0246R); SELL is materially weaker (-0.3857R).
- All 13 trades labelled Daily-trend aligned lost. Treat this as a semantic
  audit trigger, not as evidence to invert the filter.
- Daily-location-misaligned trades are weaker, but the sample is small.
- Maximum concurrent filled exposure is three trades.

## Priority 0 - correctness before optimization

1. **Daily trend semantic audit - completed in EXP-0017.** Verified, trade by trade, the exact Daily
   swing, break direction, availability timestamp, and mapping to the 4H thesis.
   There were zero label or prefix failures, median break age was 4.67 days,
   and no context exceeded 30 days. Do not invert the label based on the
   observed losing subset; keep it descriptive while the entry path is audited.
2. **Entry-path MFE/MAE audit - completed in EXP-0018.** Eleven of 39 stopped
   trades reached +1R and four reached +1.5R before stopping. EXP-0019 then
   rejected breakeven-after-1R because it protected 11 losses but cut four
   target winners and worsened profit factor and second-half expectancy.
3. **Intrabar audit.** Obtain lower-timeframe windows around fills, especially
   the two entry-bar ambiguities, before changing stop or entry rules.

## Priority 1 - improve expectancy

1. **4H sweep reclaim quality - completed in EXP-0020.** The registered 0.50
   ratio retained 74% of closed trades and reduced max drawdown from 23.10R to
   15.96R, but expectancy remained negative at -0.1940R. Keep it as a research
   base, not production authority.
2. **1H entry confirmation - nominated by EXP-0021.** A later closed 1H
   retrace-and-rejection followed by a modeled market entry improved the
   development result to +0.1962R expectancy, 1.313 profit factor, and 5.05R
   max drawdown across 23 closed trades. The lifecycle should send
   WATCHLIST/ARMED before confirmation and ACTIONABLE only after a fresh quote
   check. This result is too small and too observed for production; validate
   latency/slippage and a sealed prospective window next.
3. **Directional regime context.** Audit SELL weakness using causal BTC/Daily
   market regime and broad-market participation. Treat it as context/ranking,
   not an automatic permanent long-only rule.
4. **Target realism.** Compare the nearest Daily swing with nearer 4H external
   liquidity only after MFE shows that Daily targets routinely leave attainable
   profit unrealized.

## Priority 2 - reduce drawdown without pretending it is alpha

1. **Correlated-exposure cap.** Cluster simultaneous crypto signals and allow a
   fixed total risk budget per direction/thesis. This can reduce drawdown but
   does not improve the underlying signal expectancy.
2. **One active thesis per symbol.** A newer same-symbol setup supersedes an
   older pending setup; duplicate 1H entries are already rejected explicitly.
3. **Regime-aware risk sizing.** Keep structural stops, but reduce position risk
   under broad volatility/correlation stress. Validate drawdown and recovery,
   not win rate.

## Evidence expansion

- Register an EXP-0022 prospective/forward protocol for the nominated
  strong-reclaim plus 1H confirmation variant. Freeze all thresholds and record
  actual detection, quote, dispatch, and hypothetical market-fill latency;
  never backfill a missed alert as a fill.
- Extend the causal dataset backward and include delisted contracts where
  obtainable to reduce recency and survivorship bias.
- Freeze changes on development history, then use walk-forward years and a
  genuinely untouched prospective window.
- Do not remove BTC, DOGE, or XRP merely because their current small samples
  are weak; symbol exclusion requires independent evidence.
