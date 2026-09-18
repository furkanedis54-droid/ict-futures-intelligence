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
python -m pip install -e ".[dev]"
python -m pytest tests -p no:cacheprovider
```

## Canlı terminal

Yerel dashboard ve kapalı-mum tarayıcısı şu komutla başlatılır:

```powershell
python -m src.cli.web_runner --top-volume 50 --interval 15m --htf-interval 1h
```

Varsayılan canlı evren 24 saatlik quote volume'a göre ilk 50 aktif USD-M
sembolüdür. Tüm aktif USDT kontratlarını özellikle taramak için
`--top-volume 0` kullanılabilir; bu mod belirgin biçimde daha fazla ağ ve CPU
kaynağı tüketir.

Telegram bildirimi için repository kökündeki Git tarafından yok sayılan
`.env` dosyasında `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` tanımlanmalıdır.
Kimlik bilgileri kod, `start.bat` veya commit içine yazılmamalıdır.

Canlı sinyal güvenlik tabanı `R:R >= 1.5` ve en az `3 Binance tick` yapısal
stop mesafesidir. Bu değerler `--min-rr` ve `--min-stop-ticks` ile yalnızca
daha korumacı yönde yükseltilebilir. Stop guard yapısal stopu yeniden üretmez;
yalnızca venue fiyat adımına göre aşırı dar kalan planı reason code ile veto eder.

Telegram mesajındaki Entry bir `LIMIT` retracement seviyesidir; kapalı mumun
mevcut fiyatından market emri çağrısı değildir. TP1 1.5R kısmi realize
seviyesi, TP2 ise stratejinin yapısal hedefidir. Binance `PRICE_FILTER`
hassasiyeti başlangıçta alınır ve yalnızca bildirim formatlamasında kullanılır.

Telegram teslimatı duplicate mesajları önlemek için **at-most-once** çalışır:
her journal claim'i için yalnızca tek HTTP isteği yapılır. İstekten sonra cevap
alınamazsa sistem otomatik tekrar göndermez; sonucu `UNCERTAIN` olarak journal,
dashboard ve loglarda görünür kılar. Venue sembolü veri ve execution katmanında
aynen korunur; kullanıcı arayüzünde gerekirse açık bir gösterim alias'ı kullanılır
(ör. Binance `龙虾USDT` kontratı kullanıcıya `LOBSTERUSDT` olarak gösterilir).

Canlı başlangıçta her sembol için son 100 tamamen kapanmış mum REST
üzerinden belleğe alınır. WebSocket sadece kapanmış yeni mumları yayınlar;
warm-up sırasında bulunan eski adaylar Telegram'a yeniden gönderilmez.
`/api/status` endpoint'i warm-up, ham mesaj, Telegram teslimatı ve strateji
funnel sayaçlarını sunar.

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
