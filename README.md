# ICT Futures Trading Intelligence System

Kişisel kullanıma yönelik, deterministik ve açıklanabilir bir crypto futures trading intelligence sistemi. Bu proje bir indikatör botu değildir. ICT; setup ve yön adayını üretir. Market structure, liquidity, auction/value, order flow, derivatives, regime, risk, portfolio ve execution katmanları bu adayı farklı sorularla değerlendirir.

## Mevcut durum

**Phase 0 — Project Constitution & Architecture tamamlandı.** Henüz trading logic, exchange bağlantısı, backtest sonucu veya canlı emir yürütme kodu yoktur. Sıradaki çalışma [Phase 1 — Market Data Foundation](docs/ROADMAP.md#phase-1--market-data-foundation) kapsamındadır.

## Değişmez kapsam

- Öncelik: güvenilir kişisel kullanım; SaaS kapsam dışıdır.
- Ana stratejik dil: ICT; diğer katmanlar bağımsız sinyal üreticisi değildir.
- `WAIT`, `NO_TRADE` değildir; fırsat yaşam döngüsü izlenir.
- Backtest, paper ve live aynı strategy/domain logic'i paylaşır.
- Lookahead, repainting ve future leakage kabul edilmez.
- Quality score, kazanma olasılığı değildir.
- Risk, portfolio ve execution katmanlarının bağımsız veto yetkisi vardır.
- Her ret gerekçeli ve ölçülebilir; reddedilen adaylar shadow book'ta izlenebilir olmalıdır.
- Yeni feature ancak hypothesis → experiment → ablation → OOS validation → accept/reject sürecinden geçer.

## Dokümantasyon

- [Trading Constitution](docs/TRADING_CONSTITUTION.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Data Contracts](docs/DATA_CONTRACTS.md)
- [Backtest Rules](docs/BACKTEST_RULES.md)
- [Risk Constitution](docs/RISK_CONSTITUTION.md)
- [ICT Specification](docs/ICT_SPECIFICATION.md)
- [Playbooks](docs/PLAYBOOKS.md)
- [Experimentation](docs/EXPERIMENTATION.md)
- [Configuration](docs/CONFIGURATION.md)
- [Testing Strategy](docs/TESTING.md)
- [Roadmap and Phase 1 Tasks](docs/ROADMAP.md)
- [Architecture Decisions](docs/ADR/)

## Repository yapısı

```text
configs/                 versioned strategy/risk/execution settings
data/                    local raw/normalized/curated data (git dışı)
docs/                    constitution, contracts, specs, ADRs
experiments/             experiment manifests and reports
src/ict_futures/         future production package boundaries
tests/                   unit, contract, integration, leakage tests
```

Hedef package sınırları `domain`, `data`, `features`, `strategy`, `risk`, `portfolio`, `execution`, `backtest` ve `journal` olarak [Architecture](docs/ARCHITECTURE.md) içinde tanımlıdır. İlgili faz gelmeden boş boilerplate paketleri üretilmeyecektir.

## Çalışma sırası

Her faz kendi kabul kriterleriyle tamamlanır. Phase 1'in ilk teslimi veri doğrulama ve deterministik replay temelidir; structure, liquidity veya playbook mantığı Phase 1'e taşınmaz. Ayrıntılı görev sırası [ROADMAP.md](docs/ROADMAP.md) içindedir.

## Uyarı

Bu yazılım finansal tavsiye değildir. Phase 15'e kadar paper trading, Phase 16 doğrulanana kadar gerçek para ile işlem kapsam dışıdır.
