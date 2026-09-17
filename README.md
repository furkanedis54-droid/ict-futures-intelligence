# ICT Futures Trading Intelligence

Kişisel kullanım için geliştirilen, ICT merkezli ve nedensel crypto-futures trading intelligence sistemidir. Bu proje bir indikatör botu veya fırsat zorlayan bir sinyal üreticisi değildir. Structure, liquidity, imbalance, strategy, execution, portfolio ve backtest katmanları ölçülebilir sözleşmelerle ayrılmıştır.

## Mimari ilkeler

- Pure Python domain ve engine kodu; exchange, GUI ve web bağımlılığı yoktur.
- Deterministic replay ve one-candle-at-a-time backtest.
- `event_time` olayın piyasada gerçekleştiği zaman, `available_at` sistemin olayı öğrenebildiği zamandır.
- Kapalı mum teyidi olmadan swing, liquidity, FVG, order, signal veya HTF confluence kullanılmaz.
- Backtest, paper ve live modları aynı domain/strategy mantığını paylaşır.
- Future leakage, repainting ve wall-clock bağımlılığı kabul edilmez.
- Risk, portfolio ve execution katmanları stratejiyi veto edebilir.
- SaaS, multi-user, billing ve public API bu kişisel sistem kapsamının dışındadır.

## Kurulum ve test

Python 3.12+ ve proje sanal ortamı ile:

```powershell
python -m pip install -e .
python -m pytest tests -p no:cacheprovider
```

Test suite; domain immutability, timestamp safety, prefix invariance, fill simulation, portfolio state, metrics ve CLI entegrasyonunu kapsar.

## CLI kullanımı

CSV veya JSON candle kayıtları `symbol`, `timeframe`, `event_time`, `available_at`, `open`, `high`, `low`, `close`, `volume` alanlarını taşımalıdır. `available_at` zorunludur; eksikse otomatik olarak tahmin edilmez.

```powershell
python -m cli.main `
  --data-path .\data\candles\BTCUSDT-1h.csv `
  --symbol BTCUSDT `
  --timeframe 1h `
  --initial-balance 10000 `
  --risk-pct 0.01 `
  --output-json .\artifacts\backtest.json
```

HTF verisi eklemek için `--htf-data-path` kullanılır:

```powershell
python -m cli.main --data-path .\data\base.csv --htf-data-path .\data\4h.csv
```

Feature koleksiyonu CLI tarafından ayrıca yüklenmediğinde backtest, geçerli baseline pipeline olarak çalışır ve zorla sinyal üretmez.

## Repository haritası

```text
src/core/domain/       Immutable contracts and enums
src/data/               Validation, providers, replay, aggregation
src/engine/structure/   Swings, breaks, hierarchy
src/engine/liquidity/   Pools, sweeps, lifecycle
src/engine/imbalance/   FVG, Order Block, Breaker Block
src/engine/strategy/    PO3, MTF confluence, signal repository
src/engine/backtest/    Execution, portfolio, replay orchestration, metrics
src/cli/                Standard-library command line and reporting
tests/unit/              Contract and engine tests
tests/system/            Future-leak regression tests
tests/integration/       End-to-end pipeline tests
docs/                   Constitution, contracts, ADRs, roadmap
```

Detaylı boundary ve temporal model için [ARCHITECTURE.md](ARCHITECTURE.md) ve [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) dosyalarına bakın. Trading constitution, risk kuralları ve validation ilkeleri `docs/` altında tutulur.

## Kapsam uyarısı

Bu yazılım finansal tavsiye değildir. Production kullanımdan önce out-of-sample, walk-forward, execution assumptions ve paper-trading doğrulaması gerekir.
