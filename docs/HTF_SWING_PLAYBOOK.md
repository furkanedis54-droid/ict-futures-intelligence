# HTF Swing Playbook v0.1

Status: **research specification; not connected to production decisions**.

## Objective

Replace the 15m thesis engine with a slower ICT opportunity-development model
whose structural risk is large enough relative to explicit trading costs. The
old 15m branch remains reproducible research history and receives no further
alpha tuning while this track is evaluated.

## Timeframe authority

| Timeframe | Authority | Must not do |
| --- | --- | --- |
| Daily | Directional context, dealing range, premium/discount, external-liquidity objective | Create an entry by itself |
| 4H | Liquidity raid, thesis invalidation, displacement and structural confirmation | Delegate its stop to 15m noise |
| 1H | Retracement POI and executable limit-entry proposal after 4H confirmation | Reverse Daily/4H authority |
| 15m | Optional execution refinement after a complete HTF setup | Define bias, setup identity, stop or final target |

## Opportunity lifecycle

1. `WATCHLIST`: Daily location and a relevant 4H liquidity objective exist.
   This is preparation, not permission to trade.
2. `ARMED`: A closed 4H candle confirms the liquidity sweep and displacement
   or MSS. Structural invalidation is frozen beyond the raid.
3. `ACTIONABLE`: A causal 1H FVG/OB retracement plan exists, entry has not
   already traded, live price is within the declared distance and the plan has
   passed risk, portfolio and execution vetoes.
4. `MISSED`: The entry traded before notification/assessment. Chasing is
   forbidden.
5. `INVALIDATED`: Price touched structural invalidation before entry.
6. `EXPIRED`: The declared validity window elapsed without entry.

## Candidate invariants

- Daily and 4H inputs are closed and available at the decision timestamp.
- The 4H raid targets confirmed external liquidity; an FVG is location, not a
  liquidity pool.
- The stop remains beyond the 4H thesis invalidation. Volatility and venue
  precision may veto it but may not manufacture a replacement.
- Entry is proposed from a causal 1H POI created after the confirming event.
- Final target is confirmed 4H/Daily external liquidity available at entry
  creation.
- A candidate may return `WAIT` or `NO_TRADE`; trade count is not an objective.
- Costs, funding policy, notification latency and entry freshness are part of
  feasibility, not post-trade excuses.

## Relative-strength divergence

The user's former divergence process is retained as a research question, not
silently converted into an indicator. Core use of RSI/MACD divergence remains
forbidden. A price-based SMT/relative-strength definition requires a paired,
point-in-time instrument dataset, an explicit synchronization policy and a
separate ablation before it can affect eligibility.

## Risk and management baseline

- Risk is expressed as a fixed fraction of equity; leverage does not create
  edge or permission to increase account risk.
- Position size follows structural stop distance and venue quantity rules.
- The first management baseline is no discretionary stop movement before a
  declared structural milestone. Breakeven and partial exits require a new HTF
  experiment rather than inheritance from the 15m research track.

## Evidence gate

No profitability claim is permitted until venue-consistent Daily/4H/1H data
supports chronological development, validation and untouched OOS partitions,
with explicit fees, funding and notification/execution latency. The initial
foundation gate requires at least two years of closed hourly source data; this
is a minimum coverage gate, not proof that two years is sufficient.
