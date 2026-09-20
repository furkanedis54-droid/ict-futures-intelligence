# EXP-0001 — Exit Policy OOS Report

Status: **REJECT**
Generated: `2026-09-18T05:34:54.624564+03:00`
OOS window: `2026-08-30T03:30:00+00:00` to `2026-09-17T03:15:00+00:00`

## OOS results

| Policy | Trades | Net expectancy | Bootstrap 95% CI | Profit factor | Max drawdown | Fee drag | Win rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BASELINE | 32 | -3.2895R | [-4.9815, -1.9277] | 0.038 | 105.2652R | 88.7321R | 12.50% |
| VARIANT_A | 32 | -3.4873R | [-5.1135, -2.2188] | 0.000 | 111.5933R | 88.7329R | 0.00% |
| VARIANT_B | 32 | -3.5445R | [-5.1621, -2.2932] | 0.000 | 113.4225R | 88.7341R | 0.00% |

## Difference from baseline

Negative max-drawdown delta means a smaller drawdown.

| Policy | Expectancy delta | PF delta | Max-DD delta | Preregistered gate |
| --- | ---: | ---: | ---: | --- |
| VARIANT_A | -0.1978R | -0.038 | +6.3282R | FAIL |
| VARIANT_B | -0.2549R | -0.038 | +8.1573R | FAIL |

## Funnel and reproducibility

- Full-history generated signals: 109
- Full-history filled signals: 78
- OOS filled signals compared identically across policies: 32
- Git revision: `028b014ed11775a139a8e5a677f909abd92d40f1` (dirty: `True`)
- Implementation hash: `fc9c4f49944f256da920f8e6eb431a02a7a77b1ddd991dfc7e0c2223ee383d59`
- LTF dataset hash: `2aad659da25768e6a92cbc96b2d88d01d23ede47d3499ea18aa3f362e9153d8a`
- HTF dataset hash: `102b2b8cdf5faaa4d1d9602417bc68b81bffd6ea6d5134d79944bda446b69f3b`

## Interpretation

Neither variant improved both OOS expectancy R and max drawdown R.

## Limitations

- Single symbol and one short chronological holdout; no cross-market or regime replication.
- Spread, slippage, funding, partial fills, latency, and quantity/tick rounding beyond the stop guard are not modeled.
- OHLC bars do not reveal intrabar path; stop-first handling is deliberately conservative.
- Counterfactual exits reuse the production-filled signal population and do not alter subsequent entry selection or portfolio exposure.
- Bootstrap intervals resample trades independently and do not model serial dependence.
