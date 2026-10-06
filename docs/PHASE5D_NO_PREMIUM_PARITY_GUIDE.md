# Phase 5D.2: Premium olmadan gerçek Pine paritesi

Bu işlem TradingView CSV dışa aktarımı veya Bar Replay istemez. Sonuçlar kâr
kanıtı değildir. Pine kaynak kodunun **yeni sürümü TradingView'de yeniden
derlenene kadar** bu yöntem kullanılmamalıdır.

Phase 5D.3'te Premium CSV'ye özgü `P5D_SLOT_*` serileri kaldırıldı. LOG şeması
`1.3.0` olarak dört bar kaydı üretir: `P5D_CORE`, birleşik `P5D_STRUCT`,
`P5D_STATE`, `P5D_SETUPS`. Python aynı altı parite katmanını bu alanlardan
kurar; eski `1.2.0` logları yeni karşılaştırıcı bilinçli olarak reddeder.

1. TradingView'de Binance USDT perpetual sözleşmesini (ilk deneme için BTCUSDT
   perpetual) **5 dakika** grafikte açın. Depodaki tek yetkili `.pine` dosyasını
   kişisel Pine göstergesi olarak derleyip grafiğe ekleyin.
2. Gösterge ayarlarında `Parity Export Mode = LOG` seçin. `LOG window start
   (chart TZ)` ve `LOG window end (chart TZ)` alanlarında geçmişte kalmış, en fazla **200
   tamamlanmış 5m mum** içeren bir aralık seçin. Bitişten sonra en az **48 mum
   (4 saat)** kapanmış olmalı ki planların sonuç ufku da gözlenebilsin.
   Başlangıçtan önce grafiğin yüklediği en az 750 mum olmalı.
   Strateji bütün yüklenen tarihte normal hesaplanır; tarihler yalnızca logu
   sınırlar. Sonuç araştırması değil, tercihen plan ve sonuç içeren küçük bir
   teknik parite aralığı seçin.
   Bu tarih/saat alanlarını TradingView grafiğinin saat diliminde girersiniz;
   Pine bunları mutlak Unix milisaniyesi olarak karşılaştırır. Başlangıç
   değerleri kaynak kodunda açık `+0000` ofsetiyle tanımlıdır.
3. Pine Editor/indikatör menüsünden **Pine Logs** bölümünü açın. Bu kişisel
   scriptin loglarını seçin. Herhangi bir tarih veya metin filtresi açıksa
   kaldırın. `P5D_BEGIN` ile `P5D_END` dahil bütün `P5D_` satırlarını kopyalayın.
   TradingView'in satır başındaki tarih/metin öneki sorun değildir.
   Phase 5D.4 derlemesinde önce `P5D_HEARTBEAT` ve `P5D_GATE` kayıtlarını
   kontrol edin. `windowBars=0` ise seçilen aralıkta kapanmış ve yüklenmiş 5m
   bar yoktur; `windowBars>0` ama `logged=0` ise mode/timeframe/confirmation
   değerlerini bize iletin. Bu iki kayıt parite veri dosyasına alınabilir;
   karşılaştırıcı bunları otomatik olarak yok sayar.
4. Kopyaladığınız metni tek dosyaya, değişiklik yapmadan UTF-8 olarak kaydedin:
   `research_input/pine_golden/pine.log`. Diğer script loglarını araya
   karıştırmayın. CSV dosyası hazırlamayın.
5. Proje kökünde PowerShell'de **tek komut** çalıştırın:

   `& '.\.venv\Scripts\python.exe' scripts/build_and_compare_pine_log_golden.py --input '.\research_input\pine_golden'`

6. Sonucu `artifacts/pine_log_golden/parity_report.json` dosyasında okuyun veya
   bana gönderin. `REAL_PINE_PARITY_PASS` ancak aynı Binance feed'i doğrulanır,
   bütün dört snapshot serisi kesintisizdir, altı parite katmanı eşleşir ve
   pencere içinde en az bir planın terminal sonucu bulunursa mümkündür.

## Önemli sınırlar

- TradingView [Pine Logs kılavuzuna](https://www.tradingview.com/pine-script-docs/writing/debugging/)
  göre tarihsel loglardan en çok 10.000 mesaj görüntüler. Biz en fazla 200 bar
  × 4 snapshot = 800 snapshot mesajı artı seyrek plan/olay kayıtları üretiriz.
  Yine de panodan kopyalamanın tüm satırları içerdiği garanti değildir;
  `P5D_BEGIN`, `P5D_END` ve sıra denetimi eksik kopyayı reddeder.
- Binance public OHLCV indirmesi başarısız olursa komut gereken **tam sembol ve
  UTC tarih aralığını** söyler. Sonradan aynı Binance USD-M feed'inden alınmış
  canonical CSV ile `--ohlcv path.csv` kullanılabilir. Dosya boşlukları
  doldurulmaz. `--offline` önbellekten çalışır.
- Logdaki ilk `bar_index`, TradingView'in gerçekten yüklediği tarih başlangıcını
  belirler. Python bunu kullanarak başlangıçtan itibaren aynı sayıda bar indirir;
  rastgele 1.000 barla başlamak plan kimliklerini kaydırır.
- Binance ile TradingView OHLCV'nin **her karşılaştırma barındaki** açık/yüksek/
  düşük/kapanış/hacim değerleri önce karşılaştırılır. Fark varsa strateji
  uyuşmazlığı kararı verilmez: `DATA_FEED_MISMATCH`.
- Plan bulunmayan veya terminal sonucu eksik pencere `INCOMPLETE` olur; parametre
  gevşetilmez. Gerekirse başka bir küçük tarih penceresi seçilir.
- Bu bir fill/PnL simülasyonu değildir. Geniş tarih araştırması ancak gerçek
  Pine paritesi geçtikten sonra tartışılabilir.
