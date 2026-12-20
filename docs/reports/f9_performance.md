# F9 B1/B2 — Edge hız ve gecikme ölçümü [DEV]

**Tarih:** 2026-12-19/20 · **Commit:** `c76505f` · **Plan:** [f9_measurement_plan.md](f9_measurement_plan.md) bölüm 6 · Geçerli koşular: `b2_*`

## Sonuç

- **NFR-01 (kamera başına ≥ ~10 FPS):** 1440p / 25 FPS kaynakta karşılandı (tek kamera 13,1; iki kamera 12,8 FPS). 10 FPS'lik HELMET kaynağında 9,7–9,8 FPS işlendi; sınırı kaynağın kendisi koyuyor, daha yüksek hız bu videoyla ölçülemez.
- **Kayıp yok:** 815 ihlalin 815'i paketlendi, backend'e kabul edildi ve Socket.IO ile bildirildi.
- **Gecikme:** seyrek ihlalde karar → bildirim medyanı 6–9 sn. Yoğun ihlalde paketleme yetişemiyor ve kuyruk dakikalarca uzuyor.

## Koşullar

RTX 3050 Laptop 4 GB, prizde, Performans modu; model v2, `imgsz` 1280, FP16, `target_fps` 15; OCR CPU'da 2 iş parçacığı; klip NVENC. Backend, PostgreSQL, MediaMTX ve video yayını aynı bilgisayarda. VS Code, Docker Desktop ve birkaç Chrome sekmesi açıktı; boş RAM en düşük 0,5–0,8 GB. Her koşu 10 dk; ilk 30 sn (model ısınması) FPS'e katılmadı.

Videolar: cam01 = RideSafe `20211109123408_0060` (v2 test, 2560×1440, 25 FPS, 60 sn); cam02 = HELMET `Mandalay_2_148/152/154/156/159/164` (resmî test, 1920×1080, **10 FPS**, 60 sn). İkisi de döngüde yayınlanır. Yoğun koşuda iki kamera da cam02 videosunu alır.

## Hız (B1)

"En düşük %5": 10 saniyelik dilimlerin FPS'inin 5. yüzdeliği.

| Koşu | Kamera (kaynak) | FPS ortalama | FPS medyan | FPS en düşük %5 | Dedektör + takip ms (medyan / %95) | 0,45 sn'de < 5 kare olan anlar |
|---|---|---|---|---|---|---|
| 1 kamera | CAM-01 (1440p, 25 FPS) | 13,1 | 13,1 | 12,5 | 34,6 / 40,9 | %3 |
| 2 kamera | CAM-01 (1440p, 25 FPS) | 12,8 | 12,9 | 12,0 | 42,0 / 73,7 | %3 |
| 2 kamera | CAM-02 (1080p, 10 FPS) | 9,8 | 9,7 | 9,4 | 47,1 / 72,6 | %10 |
| 2 kamera, yoğun | CAM-01 (1080p, 10 FPS) | 9,8 | 9,8 | 9,4 | 53,2 / 81,9 | %10 |
| 2 kamera, yoğun | CAM-02 (1080p, 10 FPS) | 9,7 | 9,8 | 9,3 | 53,1 / 82,5 | %10 |

- **Karar kuralına etkisi:** ara kural 0,45 sn'de en az 5 kare ister. Hız ortalamada ~8,9 FPS sınırının üstünde, ama 10 FPS'lik kaynakta anların %10'unda pencerede 5'ten az kare var; o anlarda kural tetiklenemez.
- 10 saniyelik hiçbir dilim 8,9 FPS'in altına inmedi.

| Koşu | CPU medyan / %95 | GPU kullanımı medyan | GPU belleği en yüksek | Boş RAM en düşük |
|---|---|---|---|---|
| 1 kamera | %40 / %68 | %31 | 0,5 GB | 0,8 GB |
| 2 kamera | %80 / %99 | %39 | 0,9 GB | 0,6 GB |
| 2 kamera, yoğun | %93 / %100 | %40 | 0,8 GB | 0,5 GB |

Darboğaz GPU değil, CPU ve RAM'dir. İki kamerada Windows'un disk takas alanı büyüdü; boş disk en düşük 11,5 GB ölçüldü.

## Gecikme (B2)

Saniye, medyan / %95. Karar → klip süresinin 2 sn'si bilerek beklenen `post_event_seconds`'tır.

| Koşu | Kamera | İhlal | Karar → klip | Klip → paket (OCR + kanıt) | Paket → kabul | **Karar → bildirim** | OCR, kırpma başına ms |
|---|---|---|---|---|---|---|---|
| 1 kamera | CAM-01 | 11 | 2,3 / 2,7 | 3,0 / 3,4 | 1,1 / 2,0 | **6,3 / 7,3** | 163 / 199 |
| 2 kamera | CAM-01 | 11 | 2,3 / 2,5 | 5,8 / 8,6 | 0,8 / 2,1 | **9,1 / 11,7** | 307 / 532 |
| 2 kamera | CAM-02 | 269 | 3,0 / 3,5 | 255 / 319 | 1,1 / 2,0 | **259 / 323** | 184 / 319 |
| 2 kamera, yoğun | CAM-01 | 265 | 3,0 / 3,4 | 375 / 476 | 1,2 / 2,0 | **378 / 480** | 206 / 451 |
| 2 kamera, yoğun | CAM-02 | 259 | 3,0 / 3,3 | 361 / 456 | 1,2 / 2,1 | **365 / 460** | 210 / 442 |

- **Kuyruk:** HELMET videosu kamera başına dakikada ~26 ihlal üretiyor; bir ihlalin OCR ve paketlemesi 3–4 sn sürüyor, yani dakikada ~15–18 ihlal yetişiyor. Aradaki fark koşu boyunca birikti, bu yüzden bu gecikmeler sabit değildir: koşu uzadıkça büyür.
- HELMET sayısı aynı 60 saniyenin döngüsünden gelir ve tekrar ihlalleri içerir; gerçek trafik hızı olarak okunmamalı. Tekrar önleme kararı (f9_system_eval 8.3) kuyruğu da kısaltabilir; etkisi ölçülmedi.
- Plakaların hiçbiri READ olmadı (yabancı plakalar; beklenen).

## Ölçüm sırasında bulunan ve düzeltilen hata

İlk koşu takımında (`b1_*`, commit `42a985b`) her ihlalin OCR'ı algılamayı OCR süresi kadar (~1,3 sn) donduruyordu: PaddleOCR ayrı iş parçacığında çalışsa da Python kilidini (GIL) tutuyor. PROJE.md "OCR ana döngüyü bloklamaz" der. OCR ayrı bir alt sürece alındı ve üç koşu tekrarlandı.

| | FPS en düşük %5, önce | sonra | 0,8 sn'den uzun donma, önce | sonra |
|---|---|---|---|---|
| 1 kamera, CAM-01 | 11,1 | 12,5 | 10 | 0 |
| 2 kamera, CAM-01 | 9,8 | 12,0 | 9 | 0 |
| 2 kamera, CAM-02 | 6,5 | 9,4 | 55 | 0 |
| yoğun, CAM-01 | 6,4 | 9,4 | 53 | 0 |
| yoğun, CAM-02 | 6,3 | 9,3 | 54 | 0 |

Bedeli: kamera başına ~0,9 GB ayrılmış bellek kullanan bir süreç daha.

## Sınırlar

- Her koşu bir kez yapıldı; koşular arası değişkenlik ölçülmedi.
- Karar kuralı ara değerlerle çalıştı. Kural değişirse ihlal sayısı ve kuyruk değişir, FPS'in az etkilenmesi beklenir (ölçülmedi).
- Ham kayıtlar (git dışı): `edge/measure/b1_*`, `edge/measure/b2_*` (kare, ihlal ve bildirim zamanları).

## B3 — nihai kuralla iki kamera (2026-12-20)

**Commit:** `c662733` (karar 91–95: kural 0,45 / 0,50 / 3 / 0,70, tekrar önleme, kişi sayısı modu, `char_conf_min` 0,95). Videolar ve ayarlar B2 "2 kamera" koşusuyla aynı. Ham kayıt: `edge/measure/b3_2cam/`; `pub1.start` / `pub2.start` yayın başlangıcı (epoch), kayıtlardaki `stream_ms` okuyucunun bağlandığı andan itibaren yayın zamanı. VS Code kapanınca ilk deneme 3. dakikada kesildi (`b3_aborted`, kullanılmaz); koşu baştan yapıldı.

**Koşul farkı:** Chrome ve Docker Desktop açıktı. CPU medyanı B2'deki %80 yerine %97'ydi. Windows takas dosyası büyüdüğü için boş disk 21 GB'tan 6,5 GB'a indi. OCR kırpma başına CAM-01'de 307 ms yerine 464 ms sürdü. Bu yüzden paketleme süreleri B2'den biraz kötüdür; bu fark kural değişikliğinden gelmiyor.

| | B2 CAM-01 | **B3 CAM-01** | B2 CAM-02 | **B3 CAM-02** |
|---|---|---|---|---|
| FPS ortalama / en düşük %5 | 12,8 / 12,0 | **12,7 / 11,8** | 9,8 / 9,4 | **10,0 / 9,8** |
| 0,45 sn'de < 3 kare olan anlar | — | **%0** | — | **%0** |
| İhlal (kabul / bildirim) | 11 (11 / 11) | **11 (11 / 11)** | 269 (269 / 269) | **220 (220 / 220)** |
| Tekrar önlemeyle düşen | — | **0** | — | **0** |
| OCR + paket, ihlal başına sn (medyan) | 5,8 | 7,2 | 3,3 | 3,9 |
| **Karar → bildirim, sn (medyan / %95)** | 9,1 / 11,7 | **11,0 / 15,3** | 259 / 323 | **279 / 299** |

CAM-02'de 10. dakikada bekleyen ihlal sayısı:

| | Gelen | Paketlenen | Bekleyen |
|---|---|---|---|
| B2 | 252 | 138 | 114 |
| B3 | 207 | 112 | 95 |

- **Kural:** 10 FPS kaynakta bile pencereye her an en az 3 kare sığdı; ara kuraldaki tetiklenemeyen anlar (%10) kalmadı.
- **Tekrar önleme:** bu koşuda hiç ihlal düşürmedi. Takip 10 FPS'te kimlikleri korudu. Kesilen denemede, başlangıçtaki düşük FPS sırasında 2 tekrar düşürülmüştü.
- **Kuyruk:** HELMET videosu dakikada ~21 ihlal üretti (B2: ~26). Fark kuraldan geliyor, tekrar önlemeden değil. Paketleme dakikada ~11 ihlal yetiştirdi, kuyruk yine birikti. Bekleyen sayısı %17 azaldı, ama makine daha yüklü olduğu için gecikme kısalmadı.
- **Kişi sayısı:** CAM-01'de 11 ihlalin hepsi 2 kişi / 1 kasksız. CAM-02'de 1–4 kişi, 1–4 kasksız.
