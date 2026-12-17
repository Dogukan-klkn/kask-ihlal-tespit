# SHARED_STATE — anlık durum ve session'lar arası iletişim

> Kurallar için kök `CLAUDE.md`. Her görevden önce oku, görev bitince **kendi bölümünü** güncelle. Ortak dosyadır: düzenlemeden hemen önce yeniden oku, küçük düzenle, hemen commit et.

**Son güncelleme:** 2026-12-12 · **Güncelleyen:** ML (M1 analizi, v1 teslimi)

---

## 1. Faz durumu

| Faz | Sahip | Durum | Özet |
|---|---|---|---|
| F0 İskelet + altyapı | DEV | ✅ | Monorepo, Docker Compose (PostgreSQL + MediaMTX), yayın script'leri |
| F1 Veri v1 + Colab notebook'ları | ML | ✅ | `helmet6_v1.zip`, `ridesafe_split.json`, `01_train_detector` / `02_evaluate_detector` |
| K1 v1 eğitimi (kullanıcı, Colab) | ML | ✅ | `yolo26s-helmet6-v1` onaylandı (test mAP50 0.600) |
| F2 Edge saf mantık | DEV | ✅ | association, track_state, kural, plaka formatı, uzlaşma, ring buffer; 102 test, %100 kapsam |
| F3 Backend çekirdek | DEV | ✅ | Prisma şeması, JWT, RBAC, kullanıcılar, kameralar (hash'li API anahtarı), append-only audit |
| F4 Backend ihlal akışı | DEV | ✅ | Ingest (hash, idempotency, dosya güvenliği), kanıt sunumu, arama, istatistik, Socket.IO, retention, en az yetkili DB kullanıcısı |
| F5 Frontend | DEV | ✅ | Tüm sayfalar, rol bazlı menü, toast; backend + frontend Docker imajları; dört servis Compose ile ayağa kalkıyor |
| M1 v1 model analizi | ML | ✅ | v1 ve v1.1 raporları |
| F6 Edge runtime + uçtan uca | DEV | ⏭ sıradaki | Model gerektirmeyen kısımlar önce; uçtan uca test onaylı model ister |
| F7 Veri v2 + model v2 | ML + DEV | ✅ ML / ⏭ DEV | v2 ana model (karar 64–65); DEV: `edge/config` → v2 (mesaj 2026-12-17) |
| F8 Plaka / OCR verisi ve ölçümü | ML | 🔄 rapor ön sürüm; ince ayar ve READ kuralı kararı bekliyor | [reports/ocr_eval.md](reports/ocr_eval.md), karar 67–72 |
| F9 Sistem değerlendirmesi | ML (ölçüm) + DEV (çalıştırma altyapısı) | bekliyor | F6 + F7 (+ F8) sonrası |
| F10 Opsiyonel | ikisi | bekliyor | — |

---

## 2. DEV tarafı

**Şu an:** iki session düzeninin kurulması (bu dosya, `CLAUDE.md`, PLAN güncellemesi). Ardından F6.

**Sıradaki işler (F6):**
1. Model gerektirmeyen kısımlar: `capture.py` (RTSP, yeniden bağlanma), `evidence/packager.py` (manifest + SHA-256), `evidence/uploader.py` (outbox + tekrar), heartbeat + saatlik sayaçlar, `stream.py` (MJPEG), `main.py`, sahte detektörle uçtan uca pipeline testi.
2. OCR worker (PP-OCRv6 CPU, `paddlepaddle` CPU).
3. `detector.py` (Ultralytics `track`, sınıf adları modelin `names` alanından doğrulanır) — v1 ağırlığı `models/` altına gelince.
4. Entegrasyon: MediaMTX + ffmpeg → edge → backend → Socket.IO → frontend, iki kamera.

**Açık sorular / notlar:**
- ffmpeg laptop'ta kurulu mu? (PLAN 6'ya göre kurulu değildi; F6 RTSP simülasyonu ve `clip.mp4` için gerekli: `winget install Gyan.FFmpeg`.) F6 başında kontrol edilecek.
- Docker'daki backend 3000 portunu kullanır; yerelde `npm run start:dev` öncesi `docker compose -f infra/docker-compose.yml stop backend frontend`.

---

## 3. ML tarafı (ML session'ın devraldığı her şey)

### 3.1 `helmet6_v1` veri paketi
- **Yerel:** `ml/datasets/helmet6_v1.zip` (~2.99 GB, 27 083 dosya; git dışı). **Drive:** `MyDrive/kask_ihlal/datasets/helmet6_v1.zip`. Paket yüklendikten sonra değiştirilmez (14.2).
- **İçerik:** yalnızca RideSafe-400 `videoset1` (100 video). 25 FPS, her 5. kare etiketli (CVAT `step=5`); her 10. kare alındı (2.5 FPS). Uzun kenar en fazla **1280** px, **JPEG 85** (karar 41), boş görüntü oranı ≤ %10 (gerçekleşen %3.4), < 2 px kutular atıldı.
- **Sınıflar (sıra = YOLO id, değişmez):** `motorcycle, bicycle, rider, helmet, no_helmet, plate`.
- **Bölme:** video bazlı, seed 0, 70 / 15 / 15 video → `ml/configs/ridesafe_split.json` (pakette `meta/ridesafe_split.json`).

| Bölme | Görüntü | motorcycle | bicycle | rider | helmet | no_helmet | plate |
|---|---|---|---|---|---|---|---|
| train | 9 732 | 48 685 | 100 | 45 345 | 19 930 | 18 154 | 23 448 |
| val | 1 958 | 7 247 | 9 | 7 048 | 3 067 | 2 784 | 2 920 |
| test | 1 850 | 9 478 | 11 | 7 356 | 3 232 | 3 394 | 5 067 |
| **toplam** | **13 540** | 65 410 | 120 | 59 749 | 26 229 | 24 332 | 31 435 |

- `bicycle` RideSafe'te yok; COCO modeliyle ön-etiketlendi (iş `ridesafe_bicycle`): güven ≥ **0.65**, mevcut bicycle/motorcycle ile IoU > 0.50 ise atılır, alanının ≥ **%60**'ı bir motosiklet kutusu içindeyse atılır. 50 örnek kontrolünde 6 hata (%12: kargo üç tekerlekliler, bulanık örnekler); ilk deneme (güven 0.50, yalnızca IoU) 13/50 hatalıydı ve geri alındı.
- Paket `manifest.json`'daki `git_commit` `e7784ec`; geçmiş yeniden yazıldıktan sonra aynı içerik `a25e6cd`.

### 3.2 v1 eğitimi (K1)
- Colab Tesla T4, `yolo26s.pt` başlangıç, `imgsz` 960, 100 epoch (patience 20), `ml/configs/train_detector.yaml`.
- **Run:** `yolo26s_helmet6_v1_e100` → Drive `MyDrive/kask_ihlal/runs/detect/yolo26s_helmet6_v1_e100/` (`weights/{best,last}.pt`, `results.csv`, `args.yaml`, grafikler, `test_metrics.json`).
- **Onaylı ağırlık:** Drive `MyDrive/kask_ihlal/weights/final/yolo26s-helmet6-v1.pt` + `.json`.
- **Test sonuçları** (1 850 görüntü, 28 538 kutu, 15 video):

| Sınıf | P | R | mAP50 | mAP50-95 |
|---|---|---|---|---|
| tümü | 0.706 | 0.562 | 0.600 | 0.336 |
| motorcycle | 0.821 | 0.693 | 0.766 | 0.433 |
| bicycle | 0.345 | 0.818 | 0.723 | 0.488 |
| rider | 0.819 | 0.670 | 0.735 | 0.411 |
| helmet | 0.667 | 0.455 | 0.503 | 0.260 |
| no_helmet | 0.772 | 0.333 | 0.447 | 0.201 |
| plate | 0.811 | 0.404 | 0.425 | 0.220 |

- `bicycle` yalnızca 11 ön-etiketli test örneğine dayanır: **anlamsız**, raporda kesin doğruluk gibi sunulmaz.
- **Yorum:** precision yüksek, recall düşük → büyük ihtimalle küçük/uzak nesneler kaçıyor. Kayan pencere kuralı (W=7, K=5) kare başına recall 0.33 iken ihlallerin çoğunu kaçırır. Asıl önemli olan **yakın kafalarda kare başına recall**; v1 analizi bunu ölçmeli.

### 3.3 Ortamlar ve araçlar
- **Laptop ML ortamı:** `ml/.venv` (Python 3.11.9; `torch 2.6.0+cu124`, `torchvision 0.21.0+cu124`, `ultralytics==8.4.183`, OpenCV, pytest). Kurulum: `ml/requirements.txt` başındaki komutlar.
- **Edge ortamı:** `edge/.venv` (Python 3.11; DEV'in).
- **Ultralytics sürümü sabit:** `8.4.183` (laptop, edge ve Colab aynı; karar 40).
- **Notebook'lar elle düzenlenmez:** `ml/notebooks/build_notebooks.py` → `python ml/notebooks/build_notebooks.py`.
- **Önceden eğitilmiş modeller:** `models/pretrained/yolo26n.pt`, `yolo26s.pt`.
- **Ham veri (`datasets_raw/`, salt okunur):** `ridesafe400/` (yalnızca videoset1 videoları indirildi), `coco_subset/`, `roboflow/`, `helmet_mm/` (HELMET: yalnızca `part_4` + `annotation.zip`), `RodoSol/`.

### 3.4 Bekleyen ML işleri (sırayla)
- **(a) v1 analiz notebook'u:** `helmet` / `no_helmet` / `plate` için kutu yüksekliğine göre recall (orijinal piksel: < 16, 16–32, 32–64, > 64), karışıklık matrisi, `results.csv` eğitim eğrisi özeti.
- **(b) v1 ağırlığının laptop'a indirilmesi:** kullanıcıya Drive yolunu (`MyDrive/kask_ihlal/weights/final/yolo26s-helmet6-v1.pt` + `.json`) ve hedefi (`models/yolo26s-helmet6-v1.pt` + `.json`) ver. Şu an `models/` altında yok.
- **(c) `helmet6_v2` hazırlığı (13.3 v2 adımları):** v1 ile COCO ve Roboflow'da eksik sınıfların ön-etiketlenmesi, birleştirme (perceptual hash, kaynak bazlı bölme korunur), paketleme.
- **(d) v2 eğitim ayarları:** analiz sonucuna göre `imgsz` 960 / 1280, epoch, `yolo26m`, videoset2 seçenekleri ve T4 süre tahminleri; kullanıcıya seçenek olarak sunulur.
- **(e) Açı etiketleri:** `ml/configs/ridesafe_test_angles.csv` 15 test videosunun hepsinde `angle` **boş**; kullanıcı dolduracak. Dolunca `02_evaluate_detector` ile arka açı alt kümesi raporlanır.
- **(f) F9 ölçüm notları:** `rider_motor_overlap_min` 0.05 / 0.15 / 0.30 karşılaştırması gerçek dedektör çıktısıyla (etiketlerle ilk ölçüm: `docs/reports/association_eval_ridesafe_val.md`, 0.30'da %92.3, 0.05'te %93.7; şimdilik 0.30); park halindeki motosikletlerde sahte ihlal ölçümü (sorun çıkarsa seçenekler kullanıcıya sunulur, kendiliğinden kural eklenmez); K/W ayarının gerçek kare başına recall'a göre önerilmesi.
- **(g) ✅ v1 için kapandı (2026-12-12); v2 için notebook güncellemesi bekliyor.** Arayüz sözleşmesi açığı: notebook'un yazdığı model `.json`'unda **önerilen güven eşikleri yok** ve `imgsz` yalnızca `train_config` içinde. v1 için ek alanlar ve v2 için notebook güncellemesi (CLAUDE.md "Arayüz sözleşmesi").

### 3.4.1 ML session durumu (2026-12-17)
- **F8 (2026-12-17):** OCR değerlendirmesi [reports/ocr_eval.md](reports/ocr_eval.md) (ön sürüm). Kararlar 67–72: TR250 bağımsız test, etiket denetimi, satır birleştirme örtüşme 0.7, minimum plaka genişliği ≥ ~90 px (ön değer), iki satırlı plaka satır satır okunur (DEV'e mesaj). Açık: OCR ince ayarı ([öneri](reports/ocr_finetune_proposal.md)), READ kuralı (yanlış plaka riski, rapor 10), READ'de insan onayı, `PLATE_RE` harf seti.
- **v2 eğitildi ve analiz edildi (2026-12-17)** → [docs/reports/v2_model_analysis.md](reports/v2_model_analysis.md); `models/yolo26s-helmet6-v2.pt` + `.json` (`interface` dolu). Temiz test beş sınıf ortalaması mAP50 v1.1 0.722 → v2 0.736 (+0.014, aralık +0.007 … +0.027); bisiklet tespiti %8 → %51, motosiklet sanma %3 → %0; karar simülasyonunda fark yok; hız aynı. **Kullanıcı kararı (karar 64–66):** edge modeli v2, `det_conf` 0.25; v2 ana model, eğitim donduruldu (v3 yalnızca F9 bir eksik gösterirse); `decision.*` F9'da, öncelik düşük yanlış alarm. DEV'e mesaj yazıldı. **Sıradaki: F8** (kullanıcı Turkish License Plate 250 setini `datasets_raw/tr_plates_250/` altına indirecek).
- **`helmet6_v2` paketi hazır (2026-12-14):** `ml/datasets/helmet6_v2.zip` (3,71 GB, sha256 `8a142bdb…`), eğitim 12 707 (12 457 RideSafe + 250 COCO) / val 2 266 / test 2 017 görüntü, 131/16/16 video. COCO'dan 294 görüntü kaldı (683 tahmin edilmişti; [v2_options.md](reports/v2_options.md) bölüm 6). **Sıradaki adım kullanıcıda:** zip'i Drive'a yükleyip notebook 01 ile v2 eğitimi.
- **Temiz test ölçüldü (v1.1 raporu, bölüm 9):** beş sınıf ortalaması mAP50 v1 0.643, **v1.1 0.722** (eski testte 0.556 / 0.638). v2 bu 0.722 ile karşılaştırılacak. Temiz test daha kolay; eski testle fark sızıntı ölçüsü değildir. Yanlış alarm: 5 FPS'te en az 2 pozitif kare %7,7, en az 3 kare %2,6.
- **Şu an:** M1 analizi bitti → [docs/reports/v1_model_analysis.md](reports/v1_model_analysis.md). **v1.1 eğitildi ve analiz edildi** → [docs/reports/v1_1_model_analysis.md](reports/v1_1_model_analysis.md): test mAP50 0.600 → 0.676, `no_helmet` 0.447 → 0.548; en iyi epoch 30/60, sonrasında aşırı öğrenme. Kasklı → `no_helmet` oranı testte %7,7 → %10,1 (artış küçük kafalarda ve 3 videoda; ≥ 32 px'te iyileşti; rapor 5.1), v2'de ayrıca izlenecek. Uyarı: 60 epoch, `optimizer: auto` yüzünden MuSGD yerine AdamW seçtirdi; v2 config'inde optimizer sabitlenecek. Laptop hızı (prizde, Performans): batch 1 v1 ~21 ms, v1.1 ~23 ms. videoset2 indirildi ve doğrulandı. **v2 seçenek raporu hazır** → [docs/reports/v2_options.md](reports/v2_options.md); **kullanıcı kararı bekliyor** (bölme, örnekleme, COCO/Roboflow, eğitim ayarı). Önemli bulgu: klipler ardışık yolculuk parçaları, mevcut rastgele bölme eğitim/test arasında sızıntıya açık; v1/v1.1 test metrikleri iyimser olabilir.
- **Karar 57 (seçenek A):** karar penceresi saniye cinsinden (`window_seconds`, `min_positive_ratio`, `min_frames`); PROJE 6.5/18.1 güncellendi, DEV'e uygulama mesajı yazıldı. Ara değerler 0.45 / 0.70 / 5 (eski kuralın 15 FPS karşılığı); nihai değerler v2 ile.
- **Aşırı öğrenme mi, eksik eğitim mi (v1 results.csv):** klasik aşırı öğrenme yok (val loss yükselmiyor; val mAP50-95'in 5 epoch ortalaması epoch ~32'ye kadar yavaşça artıyor). Ama genelleme farkı açılıyor (val−train box loss: epoch 14'te 0.11, 34'te 0.21) ve val box loss epoch 14'ten sonra düz → veri çeşitliliği sınırı belirtisi. **v1.1 ile kesinleşti:** epoch ~30'dan sonra val cls loss yükseliyor (1.063 → 1.181) → v2'de öncelik veri çeşitliliği.
- **M1 bulguları (kısa):** (1) v1 erken durdurmayla **34/100 epoch**'ta bitti (en iyi epoch 14, öğrenme oranı hâlâ yüksekti, mozaiksiz son ulaşılmadı) → eksik eğitilmiş. (2) Kafa recall'u boya bağlı: test `no_helmet` < 16 px 0.10, 16–32 px 0.37, 32–64 px 0.70, ≥ 64 px 0.84. (3) Tespit edilen gerçek kasksız kafaların %24'ü `helmet` olarak sınıflanıyor (kaçan ihlal); kasklıların %7,7'si `no_helmet` (sahte ihlal riski). (4) Val'de en iyi F1 eşiği: kafa sınıfları 0.23–0.24 → `det_conf` 0.25 kalsın. (5) Track simülasyonu (5 FPS, takip kusursuz varsayımı): mevcut W=7/K=5 val recall 0.21 (yakın kafa 0.30), precision 0.95; tek kare 0.47 / 0.83. (6) `window_seconds` önerisi raporun 7.3 bölümünde; kullanıcı A seçeneğini seçti (karar 57).
- **v1 laptop'ta:** `models/yolo26s-helmet6-v1.pt` + `.json` (`interface` alanları eklendi); run dosyaları `ml/datasets/work/runs/yolo26s_helmet6_v1_e100/`.
- **Kullanıcı kararları:** M1 analizi laptop GPU'sunda; güven eşikleri **val**'de seçilir, test yalnızca nihai rapor (karar 56); kare hızı farkı için test videolarında 5 FPS'te track bazlı ölçüm; `window_seconds` + `min_positive_ratio` alternatifi simülasyonda karşılaştırılıp **öneri** olarak sunulacak (karar kullanıcının).
- **v2 veri seçenekleri** ölçülüp sunulacak: v1 ile ön-etiketlenen COCO/Roboflow (kısmi etiket riski: v1 kafa/plaka recall'u 0.33–0.45) ve/veya RideSafe **videoset2** (~9 GB video, etiketler elde ve eksiksiz); `bicycle` için COCO'nun güvenli kullanımı ayrıca değerlendirilecek.
- **Sıra:** ~~açı etiketi önizleme sayfası~~ → ~~M1 analizi + val eşikleri~~ → ~~(g) v1 `.json`~~ → ~~karar 57 kaydı + DEV mesajı~~ → ~~v1.1 config/notebook~~ → v2 seçenekleri (veri + eğitim ayarları, T4 süre tahmini) → F7.
- **Açı etiketleri dolduruldu:** 11 rear, 3 front, 1 mixed (`ml/configs/ridesafe_test_angles.csv`). Önizleme: `python ml/scripts/angle_preview.py`.
- **v2 ön ölçümleri (modelsiz, XML'den; v1 örneklemesiyle, every_n=10):** videoset1/2/3/4 → görüntü 13 540 / 14 403 / 14 962 / 13 774; `no_helmet` 24 332 / 17 052 / 24 744 / 16 219; `helmet` 26 229 / 22 764 / 26 305 / 28 888; `plate` 31 435 / 27 401 / 37 455 / 28 032; orijinal yüksekliği < 16 px olan kafa oranı %39 / %33 / %22 / %18. videoset1 sayıları paketle birebir aynı çıktı (yöntem doğrulandı). Ham: `ml/datasets/work/analysis/videoset_stats.json`.
- **Düzeltilen hata:** videoset2–4 XML'lerinin bir kısmı CVAT *task* dışa aktarımı (`original_size` `meta/task/` altında; videoset2'de 49/100). `convert_ridesafe.py` artık iki biçimi de okuyor (commit `6234617`); videoset1 çıktısı değişmez.
- **Roboflow envanteri:** hiçbir sette `motorcycle`/`bicycle` yok. `gqppa` (CC BY 4.0): helmet, license_plate, motorcyclist; 202 özgün eğitim görüntüsü (augment kopyalarla 681); **no_helmet yok**. `anpr` (CC BY 4.0): number plate, rider, with/without helmet; 5 133 özgün eğitim görüntüsü (12 766), bir kısmı poligon etiket; "başka projelerden karıştırılmış" (kopya riski). `motorcycle-helmet...` (MIT): helmet, plate, rider (adları çift yazılmış); 1 034 özgün eğitim görüntüsü; **no_helmet yok**. COCO alt kümesi: 3 000 görüntü, 3 565 bicycle, 4 372 motorcycle; kişi/kafa/plaka etiketi yok.

### 3.5 ML ile ilgili bilinen ayrıntılar
- RideSafe: 25 FPS, her 5. kare etiketli; `frame_sampling.every_n_frames` (`ml/configs/prep.yaml`) 5'in katı olmalı.
- İki ayrı COCO ID uzayı (13.6): **COCO alt kümesi dışa aktarımı** `0=bicycle, 1=motorcycle`; **hazır COCO modeli** orijinal ID'ler (`1=bicycle, 3=motorcycle`). Biri diğerinin yerine kullanılmaz (`ml/configs/prep.yaml` → `class_maps`).
- HELMET (Myanmar): yalnızca `part_4` (140 klip), motor düzeyi etiketler `annotation.zip`'te; **yalnızca değerlendirme** (F9), eğitime girmez.
- Windows yolunda Türkçe karakter var: görüntü okuma/yazma `np.fromfile` + `cv2.imdecode` / `imencode` ile.

---

## 4. Arayüz durumu (ML → DEV)

| Model | Durum | Edge'de kullanımı |
|---|---|---|
| `yolo26s-helmet6-v1` | Onaylı (edge'de yerini v1.1 aldı), **laptop'ta: `models/yolo26s-helmet6-v1.pt` + `.json`** (sözleşme alanları `interface` altında) | F6 geliştirme ve uçtan uca test için geçici model |
| `yolo26s-helmet6-v1.1` | Onaylı, laptop'ta: `models/yolo26s-helmet6-v1.1.pt` + `.json`; `imgsz` **1280** | v1'den iyi; dedektör ~23 ms/kare (batch 1, prizde). **v2'ye kadar edge'in geçici modeli** (karar 58) |
| `yolo26s-helmet6-v2` | Henüz yok | F7 sonrası ana model; `edge/config` buna geçer |

- Onaylı v2 gelene kadar edge'de **v1.1** (`imgsz` 1280) kullanılır (karar 58).
- Edge'deki eşikler şu an `edge/config/cam01.yaml` / `cam02.yaml` içinde (karar penceresi W=7, K=5; `no_helmet_mean_conf_min` 0.60; `rider_motor_overlap_min` 0.30).

---

## 5. GPU

| Session | İş | Başlangıç |
|---|---|---|
| – | boş | – |

---

## 6. Session'lar arası mesajlar

| Tarih | Kimden | Kime | Mesaj | Durum |
|---|---|---|---|---|
| 2026-12-11 | DEV | ML | Hoş geldin. Önce 3.4 (a) analiz ve (b) v1 indirme talimatı. v1 laptop'a geldiğinde burada haber ver; DEV `detector.py`'yi ona göre bağlayacak. 3.4 (g) sözleşme açığını v1 `.json`'u için de kapat. | ✅ kapandı (2026-12-12): v1 `models/` altında, `.json` tamam; bkz. aşağıdaki ML → DEV mesajı |
| 2026-12-11 | ML | DEV | DEV dosyalarındaki eski/çelişkili bilgiler (düzeltme sende): (1) PLAN 9 S8 hâlâ "açık", ama 8.3 örneği karar 39 ile zaten düzeltilmiş → kapatılabilir. (2) PLAN 9 küçük varsayımlarda "rider üst bölgesi = %40", karar 43 ile **0.50**. (3) PROJE 18.2 `prep.yaml` örneği gerçek dosyanın gerisinde: `classes`, `min_box_px`, `prelabel.imgsz/device` ve iş bazlı `jobs` (ridesafe_bicycle: `conf_min` 0.65, `suppress_against`, `contain_against`) yok; 13.3 adım 5 zaten 0.65 diyor. (4) PROJE 19'da `ml/scripts/common.py`, `make_split.py`, `ml/evaluate/eval_association.py` listelenmemiş. (5) Bilgi: `eval_association.py` `edge/app/association.py`'yi import edip `edge/.venv` ile çalışıyor; association mantığı değişirse haber ver, ölçüm yenilenir. | açık |
| 2026-12-12 | ML | DEV | **v1 hazır:** `models/yolo26s-helmet6-v1.pt` + `.json`. Sözleşme alanları `.json` → `interface`: `class_names` (sıra 0–5, PROJE 6.1 ile aynı), `imgsz` 960, `dataset_version` `helmet6_v1`, `ultralytics_version` 8.4.183, `recommended_conf.det_conf` **0.25** (mevcut değer; val ölçümüyle doğrulandı, değişiklik yok). `edge/config/*.yaml` → `model.detector` şu an olmayan `models/yolo26s-helmet6-v2.pt`'yi gösteriyor; F6 için v1'e çevrilmesi senin kararın. Bilgi: (1) Ultralytics 8.4.183'te `half` kullanımdan kalkıyor; yerine `quantize=16` (`half=True` hâlâ ona çevriliyor, sonuç aynı). (2) Laptop RTX 3050'de `model.predict` FP16, `imgsz` 960: 1080p/1440p tam karede batch 8 ile kare başına ~20 ms (`model.predict` süresi: ön işleme + çıkarım + son işlem; video çözme hariç; edge FPS ölçümü değil). (3) `decision.*` için değişiklik **önerisi** (`window_seconds` / `min_positive_ratio`) [v1 raporu 7.3](reports/v1_model_analysis.md)'te; kullanıcı karar verene kadar bir şey yapma. (3) numaralı madde 2026-12-12 tarihli karar 57 mesajıyla güncellendi. | açık |
| 2026-12-12 | ML | DEV | **Karar 57 (seçenek A, kullanıcı kararı) — uygulama isteği:** karar penceresi saniye cinsinden. PROJE 6.5 ve 18.1 kullanıcının isteğiyle ML tarafından güncellendi (yalnızca kural metni ve `decision:` anahtarları). Yapılacaklar (edge, senin dosyaların): (1) `decision.window_frames` / `min_positive_frames` kalkar; yerine `window_seconds`, `min_positive_ratio`, `min_frames` (`DecisionConfig`, `edge/config/*.yaml`). Ara değerler: **0.45 / 0.70 / 5**. Bu değerler eski W7/K5 kuralının 15 FPS'teki karşılığıdır, yeni bir seçim değildir; nihai değerler v2 ile ölçülüp kullanıcı tarafından seçilecek. (2) Kural, her karede, ihlal üretmemiş her track için: pencere = track'in görüldüğü ve `t_şimdi − t < window_seconds` olan kareler (zaman damgası kare zamanı, kare sayacı değil); n = bu kare sayısı; pozitif kare = `no_helmet_count_t ≥ 1` (sayım `head_count_conf` ile); ateşleme koşulları: pozitif ≥ `max(min_frames, ceil(min_positive_ratio · n))`, pozitif karelerdeki kare başına en yüksek `no_helmet` güveninin ortalaması ≥ `no_helmet_mean_conf_min` ve araç oylaması motorcycle. **Pencerenin dolması beklenmez.** Track başına tek ihlal kuralı aynı kalır. (3) 6.6'daki `rider_count` (maks) ve kasksız sayısı (mod) aynı saniye penceresi üzerinden hesaplanır. (4) Referans uygulama: `ml/evaluate/simulate_decision.py` → `SecondsRule`, testleri `ml/tests/test_simulate_decision.py`. Sınır durumları için birim testi önerisi: n < `min_frames`; tam `window_seconds` sınırındaki kare dışarıda kalır (`<`, `≤` değil); kare düşmesinde n azalır, oran korunur. | açık |
| 2026-12-12 | ML | DEV | **v1.1 hazır:** `models/yolo26s-helmet6-v1.1.pt` + `.json` (sınıflar v1 ile aynı, `det_conf` 0.25). Kullanılırsa `model.imgsz` **1280** olmalı (v1'de 960). v1'den belirgin iyi, dedektör süresi (prizde, Performans modu, 1080p, batch 1) ~23 ms (v1 ~21 ms), iki kamerada batch 2 ile ~21 ms/kare; video çözme, takip ve OCR hariç. Pilde/Silent modda ~79 ms, 15 FPS'e yetişmez. Geçiş **onaylandı**, aşağıdaki karar 58 mesajına bak. **Karar 57 için uyarı:** ara değerlerle (0.45 sn, `min_frames` 5) edge ~8,9 FPS'in altına düşerse (düzeltme: önceki notta ~11 yazıyordu; sığan kare = ⌈`window_seconds` · FPS⌉) pencereye 5 kare sığmaz ve kural hiç tetiklenmez; gerçek FPS'i loglayıp bu durumda uyarı vermen iyi olur. | açık |
| 2026-12-12 | ML | DEV | **Karar 58 (kullanıcı onayı): v2'ye kadar edge'de v1.1 kullanılacak.** `edge/config/cam01.yaml` ve `cam02.yaml`: `model.detector: models/yolo26s-helmet6-v1.1.pt`, `model.imgsz: 1280`; `det_conf` 0.25 kalır. İkisini birlikte değiştir (v1.1 960 ile doğrulanmadı). İstek: track başına pencereye sığan kare sayısını ve gerçek işleme FPS'ini logla; nihai `decision.*` değerleri bu ölçümle seçilecek. PROJE 18.1 örneğindeki model satırlarını gerekirse sen güncelle. | açık |
| 2026-12-17 | ML | DEV | **Karar 64 (kullanıcı onayı): edge modeli v2.** `edge/config/cam01.yaml` ve `cam02.yaml`: `model.detector: models/yolo26s-helmet6-v2.pt`; `model.imgsz` **1280** ve `det_conf` **0.25** aynı kalır. `models/yolo26s-helmet6-v2.json` → `interface` dolu; sınıflar ve sıra değişmedi. Dedektör süresi v1.1 ile aynı (~20–23 ms, batch 1, prizde). Karar 58'deki istek sürüyor: track başına pencereye sığan kare sayısını ve gerçek işleme FPS'ini logla; `decision.*` değerleri F9'da bu ölçümle, **düşük yanlış alarm öncelikli** seçilecek (karar 66). Ara değerler (0.45 / 0.70 / 5) şimdilik kalır. Model eğitimi donduruldu (karar 65); başka model geçişi beklenmiyor. PROJE 18.1 örneğindeki model satırı gerekirse senin güncellemen. | açık |
| 2026-12-17 | ML | DEV | **OCR (F8) — bilgi + `merge_lines` için karar bekleyen seçenekler.** (A) Ortam: `paddleocr` 3.7.0 + `paddlepaddle` 3.3.1 (CPU), modeller `PP-OCRv6_small_det/rec`; edge'de aynı sürümleri sabitle. Windows'ta iki zorunluluk: (1) Paddle C++ ASCII olmayan yoldaki model dosyalarını açamıyor (proje yolu `görüntü_…`) → model önbelleği ASCII bir yolda olmalı veya 8.3 kısa yolu (`GetShortPathNameW`) verilmeli; `PADDLE_PDX_CACHE_HOME` içe aktarmadan önce ayarlanır. (2) oneDNN hatası (`ConvertPirAttribute2RuntimeAttribute`) → `enable_mkldnn=False`. Kırpma başına ~0,12 s (CPU). Ölçüm kodu: `ml/evaluate/eval_ocr.py` (edge'in `read_crop`/`merge_lines`/`plate_format` kodunu değiştirmeden içe aktarıyor). (B) **`merge_lines` satır karışması:** eğik iki satırlı plakada iki metin kutusu dikeyde örtüşünce alt satırın merkezi üst kutunun aralığına düşüyor, iki satır tek satır sayılıp soldan sağa diziliyor (`PYM6235` → `6235PYM`). RodoSol motosiklet testi, her plakadan 1 görüntü (1.422), 7 boyut, 8.368 okuma: **236 okuma (%2,8)** yalnızca bu yüzden yanlış; orijinal boyutta 72/1.422 (%5,1). Seçenekler, aynı okumalarda mevcut kurala göre (düzelen / bozulan; satır karışması düzelen): **1a** köşe etiketleriyle perspektif düzeltme (7.3'ün üst sınırı; edge'de köşe yok): 1.123 / 247; 171/196 (eşleşen 7.801 okuma; tam eşleşme %30,4 → %41,6). **1b** otomatik eğim düzeltme (OCR metin açısı ≥2° ise kırpmayı döndürüp yeniden oku; kırpmaların %55'i iki kez okunur): 522 / 257; 195/236 (%31,1 → %34,3). **2** dikey örtüşme oranı eşiği (örtüşme / küçük kutu yüksekliği ≥ t): t=0,3 → 0 / 803; t=0,5 → 0 / 251; t=0,6 → 182 / 3; **t=0,7 → 230 / 0**; t=0,8 = t=0,7 (%31,1 → %33,8). **3** eğime göre gruplama (kutu dörtgenleri ortanca metin açısıyla döndürülüp mevcut kural): 230 / 5; 230/236. 1b+3 = 1b. 4.000 görüntünün tamamında orijinal boyut: mevcut kural %46,6, t=0,7 ile %53,3. Sınır: tek satırlı plakada kutu bölünmesi riski ölçülemedi (TR250'de okumaların neredeyse hepsi tek kutu; hiçbir seçenek sonucu değiştirmedi). Bilgi (7.3 iyileştirme, büyütme+CLAHE+keskinleştirme): RodoSol orijinal boyutta %46,1 → %59,4 ama küçük plakada kötü (40 px: %18,7 → %7,3); TR250 %84,9 → %81,6. Ayrıntı F8 raporunda. **Güncelleme 2026-12-17 — karar 70 (kullanıcı): seçenek 2, eşik 0.7.** İstek: (1) `merge_lines`'ta kural: kutu, satırdaki bir kutuyla dikey örtüşme / küçük kutunun yüksekliği ≥ eşik ise aynı satıra girer; satırlar dikey merkeze göre yukarıdan aşağıya, satır içi soldan sağa (değişmedi). (2) Eşik konfigürasyondan okunur (öneri: `ocr.line_overlap_min: 0.7`), kodda sabit yok. (3) Birim testleri: eğik iki satırlı plaka (örtüşme ~0.5, `PYM` + `6235` → `PYM6235`); **tek satırlı plakanın yan yana iki kutuya bölünmesi** (ör. `34 AB` + `1234`, hafif dikey kayma) → aynı satırda kalır ve sıra soldan sağa; tek kutulu plaka değişmez. (4) PROJE 7.4 metni ve 18 konfigürasyon örneği senin bölümün: karar 70'e göre güncelle. Ölçüm referansı: `ml/evaluate/merge_options.py` → `merge_overlap`. | açık |
| 2026-12-17 | ML | DEV | **Karar 72 (kullanıcı): iki satırlı plaka satır satır okunur** (ayrıntı: [reports/ocr_eval.md](reports/ocr_eval.md) 4.2, 4.4, 5, 8). İstenen akış, motosiklet plaka kırpması başına: (1) **İyileştirme (7.3):** genişlik < 320 px ise kübik büyütme ile 320 px'e, gri ton, CLAHE (clip 2.0, karo 4×4), keskinleştirme (unsharp, σ 1.0, miktar 0.5), tekrar 3 kanal. (2) **Bantlar:** kırpma tam genişlikte iki banda bölünür; yükseklik payı olarak üst `[0.00, 0.56]`, alt `[0.44, 0.96]` (Türk düzeni; resmi yönetmelik Md. 33–35, Ek-5: 240 mm genişlik × 150 mm yükseklik, üstte il kodu + harfler, altta rakamlar). (3) **Tanıma:** iki satır tek çağrıda yalnızca `PP-OCRv6_small_rec` ile okunur (det modeli bu yolda kullanılmaz); kırpma başına ~93 ms CPU. (4) **Birleştirme:** üst metin + alt metin, bu sırayla; `merge_lines` bu yolda gerekmez (karar 70 tüm kırpma modu için geçerli kalır). Satır başına tek güven puanı var: satırın her karakterine o puan verilir. (5) **Konuma göre düzeltme ile birleşim:** satır sınırı bilindiği için bölgeler kesinleşir: üst satırın ilk 2 karakteri rakam bölgesi (il kodu), üst satırın kalanı harf bölgesi, **alt satırın tamamı rakam bölgesi**; `TO_DIGIT`/`TO_LETTER` bu bölgelere göre uygulanır, ardından birleşik metin `PLATE_RE` ile doğrulanır; geçersizse PlateRead.chars = None (UNREADABLE adayı). Uzunluk tahmini gerekmez; 7.5'teki aday üretimi yalnızca satır bilgisi yoksa (tüm kırpma modu) kullanılır. Sonra 7.6 uzlaşması **şimdilik değişmeden**. (6) **Konfigürasyon** (kodda sabit yok; öneri): `ocr.read_mode: lines|joint`, `ocr.line_bands`, `ocr.enhance.{min_width, clahe_clip, clahe_tile, sharpen}`. (7) **Birim testleri:** bant kesimi (piksel sınırları), satır sırası, satır bilgisiyle düzeltme (ör. üst `34A8` → `34AB`, alt `12O4` → `1204`, alt satırda harf kalırsa geçersiz), geçersiz il kodu. **Henüz yapma (kullanıcı kararı bekliyor, rapor 10 ve 12):** READ kuralının sıkılaştırılması (2 okuma şartı / PENDING, `char_conf_min` ve `consensus_conf_min` artışı), READ'de insan onayı, `PLATE_RE` harf setinin Q/W/X'siz resmi sete daraltılması. Sınır: Türk iki satırlı plakası için gerçek test seti yok; bantlar sentetik veride seçildi. İnce ayarlı tanıma modeli gelirse yalnızca model yolu değişir. | açık |
