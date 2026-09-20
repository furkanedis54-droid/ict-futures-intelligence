# Local data

Raw, normalized, and curated datasets are local and ignored by Git. Small licensed/synthetic deterministic fixtures belong under `tests/fixtures/` in Phase 1. Manifests never contain credentials.

The HTF swing research track pins `btc_usdm_1h.csv` as its canonical Binance
USD-M Futures source. Four-hour and Daily bars are reconstructed from complete
UTC-aligned 1H buckets. `btc_usdm_4h.csv` is retained only for the EXP-0011
quality comparison and must not feed strategy decisions because one native bar
contradicts its constituent 1H records. See `docs/HTF_DATA_SOURCE_DECISION.md`.

EXP-0014/0015 additionally pin two years of Binance USD-M 1H data for
ETHUSDT, BNBUSDT, SOLUSDT, XRPUSDT, DOGEUSDT, and ADAUSDT. Their exact paths
and SHA-256 hashes are recorded in the EXP-0014 manifest; 4H and Daily candles
are derived causally from each symbol's 1H stream.
