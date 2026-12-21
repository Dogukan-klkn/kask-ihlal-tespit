# Planlama — Kask İhlali Tespiti ve Kanıt Yönetim Platformu

> Bu dosya `PROJE.md`'deki (tek doğru kaynak) kararları **değiştirmez**; yalnızca işi teslim edilebilir fazlara böler. Bir çelişki görülürse `PROJE.md` esas alınır ve konu "Açık sorular" bölümüne yazılır.
>
> **Durum:** Revizyon 3 — iki session düzeni · **Tarih:** 2026-12-11
> **Revizyon 3:** İş iki Claude Code session'ına bölündü (karar 54): **DEV** (backend, frontend, edge, infra, entegrasyon) ve **ML** (veri, Colab notebook'ları, eğitim, model analizi, ağırlıklar). Kurallar kök `CLAUDE.md`'de, anlık durum `docs/SHARED_STATE.md`'de. Her faz satırında sahip yazılıdır; bir session diğerinin faz bölümünü değiştirmez.
> **Revizyon 2 değişiklikleri:** Veri hazırlama ve Colab notebook'ları öne alındı (karar S5). Fazlar yeni yürütme sırasına göre numaralandı. S1–S7 kararları işlendi.

---

## 1. Planlama ilkeleri

1. **Kritik yol önce başlatılır, sonra paralel ilerlenir.** İskeletin ardından veri hazırlama yapılır ve `helmet6_v1` paketi ile Colab notebook'u üretilir. Kullanıcı v1 modelini Colab'da eğitirken backend, edge ve frontend fazları sürer. Bu fazlar model gerektirmez.
2. **Her faz bağımsız teslim edilebilir.** Her fazın sonunda testler geçer, rapor yazılır ve bir sonraki faz için onay beklenir.
3. **Her mantık modülü testleriyle birlikte yazılır:** Python için pytest, NestJS ve frontend için Vitest (karar 46). PROJE.md 20.2'deki senaryolar test vakası olarak kullanılır.
4. **Eşik değerleri ve süreler koda gömülmez.** Hepsi bölüm 18'deki konfigürasyondan (YAML / `.env`) okunur (NFR-09).
5. **Model ve veri yolları parametredir.** Dosya yoksa kod anlaşılır bir hata mesajıyla durur.
6. **Kapsam dışı hiçbir şey eklenmez** (PROJE.md 2.2).
7. **Python 3.11** ile bileşen başına ayrı venv kullanılır (`ml/.venv`, `edge/.venv`). Global ortama paket kurulmaz.
8. **`ultralytics==8.4.183`** sabittir: `ml` ve `edge` requirements, Colab notebook'ları ve `weights/final/*.json` aynı sürümü kullanır.
9. Kod yorumları ve commit mesajları İngilizce; dokümanlar Türkçe. Küçük, anlamlı commit'ler atılır.

---

## 2. Faz özeti (yürütme sırası)

| Faz | Sahip | Ad | Veri/model gerekir mi? | Ana çıktı |
|---|---|---|---|---|
| ✅ **F0** | DEV | Repo iskeleti ve altyapı | Hayır | Monorepo, `.gitignore`, Docker Compose (PostgreSQL + MediaMTX), yayın script'leri, `.env.example` |
| ✅ **F1** | ML | Veri hazırlama v1 + Colab notebook'ları | **Ham veri** | `helmet6_v1.zip`, `ridesafe_split.json`, `01_train_detector.ipynb`, `02_evaluate_detector.ipynb` |
| ✅ **K1** | ML *(kullanıcı, Colab)* | v1 eğitimi | İşlenmiş veri | `yolo26s-helmet6-v1.pt` + `.json` (F2–F6 ile **paralel**) |
| ✅ **F2** | DEV | Edge saf mantık modülleri | Hayır | `plate_format`, `consensus`, `association`, `track_state`, `rules/`, `ring_buffer`, config + pytest |
| ✅ **F3** | DEV | Backend çekirdek | Hayır | Prisma şeması, Auth/JWT, RBAC, Users, Cameras (API anahtarı), Audit |
| ✅ **F4** | DEV | Backend ihlal akışı | Hayır | Ingest, Violations, Evidence, Search, Stats, Realtime, Retention |
| ✅ **F5** | DEV | Frontend dashboard | Hayır | Tüm sayfalar, Socket.IO bildirimleri; backend + frontend Compose'a eklendi |
| **M1** | ML | v1 model analizi | v1 run çıktıları (Drive) | Boyuta göre recall, karışıklık matrisi, eğitim eğrisi özeti; v2 ayar önerileri; v1 ağırlığının laptop'a indirilmesi |
| ✅ **F6** (+ F6b) | DEV | Edge çalışma zamanı + uçtan uca entegrasyon; F6b: insan onaylı inceleme akışı | Sahte detektör; uçtan uca test için **onaylı model**¹ | Capture, detector, OCR worker, packager, uploader + outbox, MJPEG, heartbeat |
| **F7** | ML (veri, eğitim) + DEV (edge config) | Veri v2 + ana model (v2) | **v1 modeli (K1)** | RideSafe videoset1+2 (10 dk korumalı bölme), COCO bisikletleri, `helmet6_v2` (karar 59–63); kullanıcı v2'yi Colab'da eğitir; DEV `edge/config`'i v2'ye çevirir |
| **F8** | ML | Plaka / OCR verisi ve değerlendirmesi | Ham veri | RodoSol dönüşümü, sentetik TR plaka, `eval_ocr.py` |
| **F9** | ML (ölçüm, rapor) + DEV (çalıştırma, performans altyapısı) | Sistem seviyesi değerlendirme ve performans | **v2 modeli** + F6 | HELMET dönüşümü, `eval_system.py`, ablasyon, FPS/gecikme |
| **F10** | ikisi (iş bazında) | Opsiyonel işler | Değişken | Plaka detektörü, OCR ince ayarı (ML); hız, sürücü/yolcu tahmini (DEV); YOLO11, TensorRT |

¹ F6 geliştirme ve entegrasyon testleri **sahte (fake) detektör** ile yapılır. Gerçek modelle uçtan uca test, ML'nin bıraktığı onaylı modeli ister (önce v1, `models/yolo26s-helmet6-v1.pt` + `.json`); v2 F7 sonunda aynı arayüz sözleşmesiyle takılır (`CLAUDE.md`).

**Revizyon 1 → 2 numara eşlemesi:** eski F6 (veri v1) + eski F7'nin notebook kısmı → **F1**; eski F1 → F2; F2 → F3; F3 → F4; F4 → F5; F5 → F6; F8 → F7; F9 → F8; F10 → F9; F11 → F10. Eski F7'deki eğitim → **K1** (kullanıcı).

---

## 3. Fazlar

### F0 — Repo iskeleti ve altyapı

**Hedef:** Tek komutla ayağa kalkan altyapı ve bölüm 19'a uygun boş monorepo.

**Yapılacaklar**
- `PROJE.md` → `docs/PROJE.md`. Bölüm 19 klasör yapısı (boş modüller için `__init__.py` / `.gitkeep`).
- Kök `README.md` (kısa tanım + çalıştırma), `.gitignore` (bölüm 19'daki liste + `.venv/`, `.env*` (`.env.example` hariç), `evidence_tmp/`, `outbox/`).
- `git init` ve ilk commit. `datasets_raw/` ve `models/` klasörlerine **dokunulmaz**.
- `infra/docker-compose.yml`: `postgres:16` ve `bluenviron/mediamtx`, healthcheck'ler, isimli volume'lar; `infra/mediamtx.yml`.
- `infra/scripts/publish_video.sh` ve `.ps1` (20.1'deki ffmpeg komutu; video yolu ve yayın adı parametre).
- `.env.example`: `backend/`, `frontend/`, `edge/` (kamera API anahtarları), `infra/` (Postgres).

**Kabul kriterleri**
- `docker compose -f infra/docker-compose.yml up -d` sonrasında iki servis `healthy`.
- `traffic` veritabanına bağlanılabiliyor; MediaMTX 8554 portu dinliyor.
- `git status` ham veri, model, venv ve `.env` dosyalarını göstermiyor.

**Karşılanan:** NFR-08 (kısmi), NFR-10 (kısmi)

---

### F1 — Veri hazırlama v1 (`helmet6_v1`) + Colab notebook'ları

**Hedef:** RideSafe-400 videoset1 tabanlı sürümlü ilk eğitim paketi ve onu Colab'da eğitecek notebook'lar.

**Yapılacaklar**
- `ml/.venv` (Python 3.11) + `ml/requirements.txt` (`ultralytics==8.4.183`, CUDA'lı torch, OpenCV tek paket, lxml, PyYAML, pytest).
- `ml/configs/prep.yaml` (18.2). İki ayrı sınıf eşlemesi konfigürasyonu:
  - `class_maps.coco_subset_export`: `{0: bicycle, 1: motorcycle}` → hedef `{bicycle: 1, motorcycle: 0}`
  - `class_maps.coco_pretrained_model`: `{1: bicycle, 3: motorcycle}` (`person`=0 kullanılmaz), yalnızca ön-etiketlemede
- **Önce kontrol (rapora girer):** RideSafe kutu geometrisi (`helmet`/`no-helmet` kafa düzeyinde mi?), baskın görüş açısı, karelerde bisiklet. Geometri kafa düzeyinde değilse durulur ve sorulur (13.5).
- `convert_ridesafe.py`: CVAT video XML → YOLO; `outside="1"` atlanır; poligonlar yok sayılır; `associations.json`. Videoset listesi parametredir (şimdilik `videoset1`); diğer videosetler videoları indirildiğinde aynı script ile eklenir.
- **Bölme:** `ml/scripts/make_split.py` → `ml/configs/ridesafe_split.json`. Video bazında %70/%15/%15, `seed=0`. Dosya bir kez üretilir ve repoya commit edilir. Yeni videoset eklenirse mevcut atamalar korunur, yalnızca yeni videolar bölünür.
- `extract_frames.py` (her `every_n_frames` karede bir kare, uzun kenar ≤ 1280, JPEG 85, karar 41), boş kare dengesi (≤ %10).
- `visualize_samples.py` (30 rastgele kare), `prelabel.py` (hazır COCO modeliyle `bicycle`; mevcut etiketlere dokunmaz; `motorcycle` ile IoU > 0.5 çakışan atılır; 50 örnek kontrol).
- `package_dataset.py` → `ml/datasets/helmet6_v1.zip` (`data.yaml` + `manifest.json`).
- `ml/configs/train_detector.yaml` (18.3, `ultralytics_version: "8.4.183"`; v1 için `dataset_zip: datasets/helmet6_v1.zip`, `run_name: yolo26s_helmet6_v1_e100`).
- `ml/notebooks/01_train_detector.ipynb`: 14.3 akışı (Drive mount → `nvidia-smi` → sabit yollar → `pip install ultralytics==8.4.183` → zip'i `/content`'e kopyala/aç → `data.yaml` yolunu yaz → eğitim çıktıları Drive'a → resume hücresi → test değerlendirmesi → `weights/final`'e `.pt` + `.json` (metrikler, veri sürümü, parametreler, Ultralytics sürümü)). Hızlı test modu: `fraction=0.05`, `epochs=1`.
- `ml/notebooks/02_evaluate_detector.ipynb`: sınıf bazlı mAP/P/R, karışıklık matrisi; `rear` alt kümesi ve tüm test ayrı → `reports/`.
- Test bölmesi videoları için açı etiketi şablonu (`rear`/`front`/`mixed`); doldurma kullanıcıdadır.
- `models/README.md` şablonu.
- Testler (pytest): `convert_ridesafe` (sentetik küçük XML fixture), `make_split` (tekrarlanabilirlik, video sızıntısı yok, yeni videoset eklenince eski atamaların korunması), `prelabel` (mevcut etiketlere dokunmama, IoU tekilleştirme, iki COCO eşlemesinin karışmaması).

**Rapor (S7 kararı gereği)**
- Bölme başına video sayısı (özellikle **test bölmesindeki video sayısı**).
- Sınıf başına kutu sayıları, bölme bazında; özellikle `no_helmet`, `rider` ve `plate`.
- `associations.json`'dan motor başına rider dağılımı (1 / 2 / 3+ kişi), yani yolcu örneği sayısı.
- Paket boyutu, ön-etiket kontrol sonucu.
- Bu rakamlara göre videoset2 indirme kararı kullanıcıdadır.

**Kabul kriterleri**
- Script'ler config ile uçtan uca çalışır ve `helmet6_v1.zip` üretir (≤ 2–3 GB).
- `manifest.json`'da kaynaklar, sınıf eşleme, sınıf dağılımı, ön-etiket kontrol sonucu, split dosyası özeti ve script sürümü bulunur.
- Aynı videodan kareler birden fazla bölmede yoktur (test ile doğrulanır).
- Notebook, Drive yolları 14.2'ye uygun olarak yazılmıştır. Hızlı test modunda Colab'da uçtan uca çalıştırılması ve resume'un denenmesi K1'de kullanıcı tarafından doğrulanır.

**Karşılanan:** FR-35, FR-36, FR-37, FR-38, NFR-10, NFR-11, NFR-12

---

### ⏸ K1 — v1 eğitimi (kullanıcı, Colab)

- Kullanıcı `helmet6_v1.zip`'i Drive'a `kask_ihlal/datasets/` altına yükler, `yolo26s.pt`'yi `weights/pretrained/` altına koyar, notebook'u önce hızlı test modunda sonra tam eğitimle çalıştırır.
- Çıktı: `weights/final/yolo26s-helmet6-v1.pt` + `.json`. Bu sırada F2–F6 sürer.
- K1 sonucu F7'nin (v2 verisi) ön koşuludur.

---

### F2 — Edge saf mantık modülleri

**Hedef:** Modelden bağımsız karar ve plaka mantığının birim testleriyle tamamlanması. Girdi olarak sentetik tespit listeleri kullanılır; görüntü ya da model kullanılmaz.

**Yapılacaklar**
- `edge/.venv` (Python 3.11), `edge/requirements.txt` (sürümler sabit; `ultralytics==8.4.183`).
- `edge/app/config.py`: YAML yükleyici, `${ENV}` genişletme, pydantic şema doğrulaması. 18.1'deki yeni parametreler `decision.head_count_conf` ve `decision.no_helmet_mean_conf_min` dahil.
- `ocr/plate_format.py`: normalizasyon, TR regex (7.5), konuma göre düzeltme, belirsiz harf/rakam sınırı için aday üretimi.
- `ocr/consensus.py`: iki satır birleştirme (7.4), **önce düzeltme, sonra** uzunluk grubu ve pozisyon bazlı güven ağırlıklı oylama, uzlaşma güveni (7.6 formülü), `plate_status`.
- `association.py` (6.3), `track_state.py`, `rules/base.py`, `rules/helmet_rule.py` (6.4–6.6), `evidence/ring_buffer.py` (8.1).
- `edge/tests/`: 20.2 senaryoları sentetik tespit dizileriyle: tek kişi kasklı, tek kişi kasksız, 2 kişi 1 kasksız, 3 kişi, bisikletli kasksız, `NO_PLATE`, `UNREADABLE`, yan yana iki motor. Ayrıca kare kaçırma toleransı, track başına tek ihlal, **7.6 örneği** (`34ABC12`/`34ARC12`/`34ABC12` → `34ABC12`, ≈ 0.963), iki eşiğin ayrı çalışması (0.25 ile sayılan ama ortalaması 0.60 altında kalan kafalar ihlal üretmez).

**Kabul kriterleri**
- `pytest edge/tests` tamamı geçer; mantık modüllerinde satır kapsamı ≥ %90.
- Modüllerde sabit eşik yoktur; hiçbir modül torch / ultralytics / paddle import etmez.

**Karşılanan:** FR-04, FR-05, FR-06, FR-07, FR-08, FR-09, FR-11, FR-12, FR-13, FR-14 (edge), FR-15 (bellek), NFR-03 (kısmi), NFR-07, NFR-09

---

### F3 — Backend çekirdek

**Hedef:** Kimlik doğrulama, yetkilendirme, kamera kaydı ve audit altyapısı.

**Yapılacaklar**
- NestJS projesi, Prisma + bölüm 10 tabloları (migration), seed (ilk Admin `.env`'den).
- `AuthModule` (login, JWT, bcrypt, `JwtAuthGuard`, `RolesGuard` + `@Roles()`), `UsersModule`, `CamerasModule` (API anahtarı üretimi, yalnızca hash saklanır), `CameraKeyGuard` (`X-Camera-Key`).
- `AuditModule`: yalnızca eklemeli; giriş/başarısız giriş kayıtları.
- Vitest: RBAC guard'ları (rol × uç nokta matrisi, 9.2), kamera anahtarı, parola hash'leme; supertest ile login → `/auth/me`.

**Kabul kriterleri**
- Testler geçer; yanlış rol 403, token yok 401; giriş audit'e yazılır.

**Karşılanan:** FR-20, FR-21, FR-22, FR-24 (kısmi), FR-34 (kamera kaydı), NFR-04

---

### F4 — Backend ihlal akışı

**Hedef:** Kanıt paketinin güvenle kabulü, saklanması, sunulması ve gerçek zamanlı bildirimi.

**Yapılacaklar**
- `IngestModule`: multipart `POST /ingest/violations`, SHA-256'nın yeniden hesaplanması ve uyuşmazlıkta red, `event_id` idempotency, `UNREADABLE`/`NO_PLATE` → `review_status=PENDING`; `POST /ingest/heartbeat` (durum + `traffic_counts`).
- `StorageService` (`local` gerçeklenir; `minio` yalnızca arayüz düzeyinde).
- `ViolationsModule` (filtre, sayfalama, detay, review, soft delete), `EvidenceModule` (yetkili sunum + audit, `verify`), `SearchModule`, `StatsModule`, `RealtimeModule` (JWT'li Socket.IO, kamera odaları), `RetentionModule` (`RETENTION_MODE`).
- Vitest: hash uyuşmazlığı, idempotency, soft delete, retention, plaka normalizasyonu.

**Kabul kriterleri**
- `curl` ile gönderilen örnek paket kayıt + dosya + audit oluşturur; tekrar gönderim yeni kayıt oluşturmaz; değiştirilmiş dosya reddedilir; Socket.IO test istemcisi `violation:new` alır.

**Karşılanan:** FR-14 (backend), FR-17, FR-19, FR-23, FR-24, FR-25, FR-26, FR-27, FR-29–FR-34 (sunucu tarafı), NFR-04, NFR-05

---

### F5 — Frontend dashboard

**Hedef:** Bölüm 11'deki tüm sayfalar ve gerçek zamanlı davranış.

**Yapılacaklar**
- React + Vite + TypeScript; React Router, TanStack Query, `socket.io-client`, Recharts.
- Sayfalar: Giriş, Canlı Monitör, İhlaller, İhlal Detayı, Plaka Arama, İstatistikler, Kameralar, Kullanıcılar, Audit Log; rol bazlı menü ve rota koruması.
- Toast, "Manuel inceleme gerekli" rozeti, plaka gösterimi (`34 ABC 12`); kanıt görselleri Authorization header ile yüklenir.
- `backend` ve `frontend` Dockerfile'ları ve Compose servisleri.
- Vitest: plaka biçimlendirme/normalizasyon yardımcıları.

**Kabul kriterleri**
- `docker compose up` ile dört servis birlikte ayağa kalkar.
- `curl` paketiyle panelde sayfa yenilenmeden toast görünür; Auditor yalnızca İstatistik ve Audit Log'u görür.

**Karşılanan:** FR-28 (arayüz), FR-29, FR-30, FR-31, FR-32, FR-33, FR-34, NFR-08

---

### M1 — v1 model analizi · Sahip: ML

**Önkoşul:** K1. **Ayrıntı:** `docs/SHARED_STATE.md` 3.4.

**Durum (2026-12-12):** analiz, val eşikleri, karar simülasyonu ve v1 teslimi bitti → [reports/v1_model_analysis.md](reports/v1_model_analysis.md). v1.1 (`imgsz` 1280, 60 epoch) eğitildi ve analiz edildi → [reports/v1_1_model_analysis.md](reports/v1_1_model_analysis.md). v2 seçenek raporu → [reports/v2_options.md](reports/v2_options.md), kullanıcı kararı bekliyor.

**Yapılacaklar**
- Analiz notebook'u: `helmet` / `no_helmet` / `plate` için kutu yüksekliğine göre recall (orijinal piksel < 16, 16–32, 32–64, > 64), karışıklık matrisi, `results.csv` eğitim eğrisi özeti.
- Yakın kafalarda kare başına recall ve bunun W/K kayan pencere kuralına etkisi (öneri; değer kararını kullanıcı verir).
- v1 ağırlığının laptop'a indirilmesi (`models/yolo26s-helmet6-v1.pt` + `.json`) ve `.json`'un arayüz sözleşmesine tamamlanması (önerilen güven eşikleri, `imgsz`).
- v2 eğitim seçenekleri (imgsz 960/1280, epoch, `yolo26m`, videoset2) ve T4 süre tahminleri.

**Kabul kriterleri:** Analiz raporu `docs/reports/` altında; v1 ağırlığı ve `.json` `models/` altında; `SHARED_STATE.md` arayüz durumu güncel.

**Karşılanan:** 15.1 (ek analiz), F7 hazırlığı

---

### F6 — Edge çalışma zamanı ve uçtan uca entegrasyon · Sahip: DEV

**Hedef:** F2 mantığını gerçek kare akışına bağlayan, backend'e kanıt gönderen edge servisi.

**Yapılacaklar**
- `capture.py` (ayrı thread, en son kare, yeniden bağlanma), `detector.py` (Ultralytics `track`; model yolu config'ten; sınıf adları modelin `names` alanından doğrulanır).
- `ocr/preprocess.py`, `ocr/worker.py` (kuyruk + ayrı worker, PP-OCRv6 CPU; `paddlepaddle` CPU sürümü venv'e).
- `evidence/packager.py` (dosyalar + `manifest.json` + SHA-256), `evidence/uploader.py` (multipart, `outbox/`, artan aralıklı tekrar).
- Post-event toplama (6.7), heartbeat + saatlik sayaçlar, `stream.py` (MJPEG), `main.py` (kamera başına süreç), `config/cam01.yaml`, `cam02.yaml`.
- Testler: packager (hash), uploader/outbox (sahte HTTP sunucusu), fake detektörle uçtan uca pipeline.
- Entegrasyon: MediaMTX + ffmpeg → edge → backend → Socket.IO → frontend; iki kamera.

**ML'den gelen ve F6'da uygulanacak kararlar (yürütme sırası, 2026-12-17):**
1. Edge modeli v2, `imgsz` 1280 (karar 64). ✅
2. Saniye cinsinden karar penceresi: `window_seconds`, `min_positive_ratio`, `min_frames` (karar 57). ✅
3. `merge_lines`: dikey örtüşme oranı ≥ `ocr.line_overlap_min` (karar 70); ardından satır satır okuma: iyileştirme, sabit bantlar, yalnızca tanıma modeli, konuma göre düzeltme (karar 72). Önce Paddle'sız saf mantık. ✅ (+ H, J: karar 73, 76)
4. Model gerektirmeyen runtime (capture, packager, uploader, heartbeat, stream, main, sahte detektörle E2E) + gerçek FPS ve pencereye sığan kare logu, FPS yetersizse uyarı (karar 58, 64, 66). ✅
5. OCR worker (`paddleocr` 3.7.0 + `paddlepaddle` 3.3.1 CPU; ASCII model önbelleği, `enable_mkldnn=False`). ✅
6. `detector.py` (v2). ✅
7. **F6b** (aşağıda) ✅, sonra iki kameralı uçtan uca entegrasyon ✅ (2026-12-19; karar 88 düzeltmesiyle). **F6 kullanıcı tarafından onaylandı (2026-12-19).** Performans koşuları (F9 B1, B2, B3) ✅ 2026-12-20: [reports/f9_performance.md](reports/f9_performance.md).

**Sonradan eklenen kararlar (73, 74, 76; günlükte):**
- **H — READ kuralı (karar 73):** en az 2 okuma aynı sonucu vermeli ve satır güveni ≥ 0,90; değilse `PENDING`. Eşikler ön değer, F9'da yeniden seçilir. → `consensus` + `ocr.*` config (adım 3'e eklenir).
- **J — Harf seti (karar 76):** `PLATE_RE` ve konuma göre düzeltme resmi Türk setine daraltılır (Q, W, X yok). → `plate_format` (adım 3'e eklenir).
- **I — İnsan onayı (karar 74):** hiçbir ihlal görevli onayı olmadan kesinleşmez; `READ` = OCR önerisi (görevli plaka kırpmasına bakıp onaylar/düzeltir), `PENDING` = görevli plakayı kendisi girer. → **F6b**.

**F6b — İnceleme akışı (insan onayı) · Sahip: DEV.** Backend (ihlal/plaka durumu, onay–düzeltme uç noktaları, audit, RBAC, istatistik ve arama yalnızca onaylı plakaya göre) ve frontend (inceleme kuyruğu, plaka kırpmasıyla onay/düzeltme ekranı). Edge tarafı değişmez; edge yalnızca öneri gönderir. **Yeri:** F6'nın 6. adımından sonra, iki kameralı entegrasyondan önce; böylece uçtan uca test ve F9 ölçümü bir kez, son akışla yapılır. ML'nin önerisi SHARED_STATE'te (2026-12-17); F6b başında kullanıcıya iki soru: görevli de plakayı okuyamazsa sonuç ne olur, Operator da inceleyebilir mi. ✅ Uygulandı (karar 79–81): `confirmed_plate` + `plate_source`, inceleme sonucu `PLATE_UNIDENTIFIED`, Admin + Operator, "OCR önerisi" gösterimi; arama ve resmî istatistik yalnızca onaylı ihlallerde. Karşılanan: FR-14, FR-26, FR-32, FR-33 (güncel tanım).

**Kabul kriterleri**
- Backend kapalıyken paket `outbox/`'ta bekler, açılınca gönderilir, kopya kayıt oluşmaz.
- İhlal yokken diske görüntü yazılmaz.
- CAM-01 ve CAM-02 eşzamanlı çalışır; FPS ve ihlal→bildirim gecikmesi loglanır.

**Karşılanan:** FR-01, FR-02 (hat), FR-03, FR-10, FR-15, FR-16, FR-17, FR-18, FR-28, FR-34, NFR-01 (ölçüm altyapısı), NFR-02, NFR-03, NFR-06

---

### F7 — Veri v2 ve ana model (v2) · Sahip: ML (`edge/config` güncellemesi: DEV)

**Önkoşul:** K1 (v1 modeli).

**Yapılacaklar**
- RideSafe videoset1 + videoset2, 10 dakika korumalı bölme (karar 59, 60; `ml/configs/prep_v2.yaml`).
- `convert_coco_subset.py`: yalnızca üzerinde kimse olmayan bisikletler (karar 62). Roboflow reddedildi (karar 61).
- `prelabel.py`: RideSafe'te eksik `bicycle` (COCO modeli), v1'deki gibi.
- `package_dataset.py` → `helmet6_v2.zip`.
- Kullanıcı v2'yi aynı notebook ile Colab'da eğitir; v1/v2 karşılaştırması; `edge/config` v2'ye işaret eder.

**Kabul kriterleri**
- Her kaynak için ≥ 50 örnek kontrolü manifest'te; v1.1 ve v2 temiz testte yan yana raporlanır.

**Karşılanan:** FR-02 (eğitilmiş model), FR-35, FR-36, FR-37, NFR-10, NFR-12

---

### F8 — Plaka / OCR verisi ve değerlendirmesi · Sahip: ML (OCR worker kodu F6'da DEV)

**Yapılacaklar**
- `convert_rodosol.py`, `synth_tr_plates.py`, `ocr_eval_v1.zip`, `ml/evaluate/eval_ocr.py` (tam eşleşme, karakter doğruluğu, tek kare vs. uzlaşma, `plate_status` dağılımı).
- Turkish License Plate 250 (karar 67, 68): yalnızca test; OCR'dan önce rastgele 50 görüntülük etiket kontrolü (yapıldı: 2/50 hata); OCR sonrası düzeltmeler varsa sonuç önceki ve düzeltilmiş etiketlerle ayrı raporlanır, düzeltme sayısı yazılır.
- Testler: sentetik plakaların regex'e uyması.

**Kabul kriterleri:** 15.3 metrikleri RodoSol ve sentetik TR için üretilir (RodoSol'de TR regex uygulanmaz).

**Karşılanan:** FR-10 – FR-14 (ölçüm), 15.3

---

### F9 — Sistem seviyesi değerlendirme ve performans · Sahip: ML (ölçüm, rapor) + DEV (çalıştırma, performans altyapısı)

**Önkoşul:** F6 + F7 (+ F8).

**Yapılacaklar**
- `convert_helmet_mm.py`: yalnızca `part_4.zip` (140 klip) + `annotation.zip`; motor düzeyi etiketlerin (`D…P1…` kodları) kişi sayısı ve kasksız sayısına çevrilmesi; klip açı etiketi şablonu.
- `ml/evaluate/eval_system.py`: ihlal P/R, yanlış alarm oranı, kişi/kasksız sayısı doğruluğu; RideSafe test videoları için `associations.json`.
- Ablasyon (tek kare vs. W/K), performans (FPS, tespit/OCR süreleri, gecikme, `imgsz` 640/960).
- **`rider_motor_overlap_min` seçimi:** gerçek dedektör çıktısıyla 0.05 / 0.15 / 0.30 karşılaştırılır (kafa → motor doğruluğu ve ihlal P/R), son değer kullanıcıyla birlikte seçilir. Etiket kutularıyla yapılan ilk ölçüm: [docs/reports/association_eval_ridesafe_val.md](reports/association_eval_ridesafe_val.md) (0.30'da %92,3, 0.05'te %93,7).
- **`decision.*` seçimi (karar 66):** seçenekler edge'in gerçek FPS'inde ölçülür ve **önce yanlış alarm, sonra recall** açısından sunulur (masum birine ceza kesilmesi kaçan ihlalden daha kötü); değeri kullanıcı seçer. F9 bir model eksiği gösterirse hedefli v3 o zaman değerlendirilir (karar 65).
- **Park halindeki motosikletler:** hareketsiz motosikletlerde sahte ihlal oranı ölçülür. Yanında duran yayaların kafaları veya kafa düzeyindeki yedek kuralla (karar 45) atanan kafalar ihlal üretiyor mu? Sorun çıkarsa çözüm seçenekleri (örn. "hareket eden track" şartı) kullanıcıya sunulur; kendiliğinden kural eklenmez.

**F9 bitince toplu temizlik (DEV, kullanıcı kararı 2026-12-19):** geliştirme veritabanındaki deneme ihlalleri ve kanıt dosyaları (`backend/storage/`), `edge/outbox_rejected/` içindeki deneme paketleri, `edge/outbox/` ve `edge/evidence_tmp/` içindeki yarım paketler. **F9 bitmeden silinmez**; temizlikten önce kullanıcıya listesi gösterilir. ✅ **Yapıldı (2026-12-21, kullanıcı onayıyla):** veritabanı sıfırlandı, kanıt klasörü ve edge deneme paketleri silindi; `edge/measure/` korundu. Ardından demo betikleri (`scripts/`), demo verisi ve yedeği hazırlandı ([DEMO.md](DEMO.md)). **Karar 96 (2026-12-21):** plaka formatı kamera ayarı oldu, CAM-01 demo videosu değişti, demo verisi ve yedek yenilendi.

**Kabul kriterleri:** 15.2 ve 15.4 tabloları `reports/`'a yazılır; NFR-01 ölçülür. → Nihai rapor: [reports/f9_final.md](reports/f9_final.md) (ML, 2026-12-21; kullanıcı onayı bekleniyor).

**Karşılanan:** FR-39, NFR-01, NFR-02 (ölçüm)

---

### F10 — Opsiyonel · Sahip: iş bazında

| İş | Koşul | Karşıladığı |
|---|---|---|
| `03_train_plate_detector.ipynb` + `plates_v1.zip` | RodoSol'de `plate` recall'u yetersizse | 14.5 |
| `04_ocr_finetune.ipynb` | Sentetik TR'de karakter doğruluğu yetersizse | 14.5 |
| `speed.py` (homografi) | Zaman kalırsa | FR-O1 |
| Sürücü/yolcu pozisyon tahmini | Zaman kalırsa | FR-O2 |
| YOLO11s karşılaştırması, ONNX/TensorRT | Zaman kalırsa | 14.4, 15.4 |

---

## 4. Bağımlılıklar

```mermaid
flowchart LR
    F0[F0 İskelet] --> F1[F1 Veri v1 + notebook]
    F1 --> K1[[K1 v1 eğitimi - kullanıcı, Colab]]
    F1 --> F2[F2 Edge mantık]
    F2 --> F3[F3 Backend çekirdek]
    F3 --> F4[F4 Backend ihlal akışı]
    F4 --> F5[F5 Frontend]
    F2 --> F6[F6 Edge runtime + E2E]
    F5 --> F6
    K1 --> M1[M1 v1 analizi - ML]
    M1 --> F7[F7 Veri v2 + model v2]
    M1 -. onaylı v1 .-> F6
    F2 --> F8[F8 OCR verisi/ölçüm]
    F6 --> F9[F9 Sistem değerlendirme]
    F7 --> F9
    F8 --> F9
    F9 --> F10[F10 Opsiyonel]
```

- **İki paralel hat (karar 54):** DEV: F6 → (F7 edge config) → F9 çalıştırma altyapısı. ML: M1 → F7 → F8 → F9 ölçümleri. İki hat yalnızca arayüz sözleşmesi (`CLAUDE.md`) ve `docs/SHARED_STATE.md` üzerinden bağlanır.
- **Session'lar arası bağımlılıklar:**
  - F6'nın sahte detektörle yapılan kısımları ML'yi beklemez; **gerçek modelle uçtan uca test onaylı model ister** (önce v1, M1'de indirilir).
  - F7 sonunda edge'in v2'ye geçmesi: ML modeli ve `.json`'u bırakır → DEV `edge/config`'i günceller.
  - Eşik değişiklikleri (`decision.*`, `association.*`, `ocr.*`): ML ölçer ve önerir → kullanıcı seçer → DEV `edge/config`'i günceller.
  - F9: ML'nin ölçüm script'leri (`eval_system.py`) DEV'in edge hattını (F6) çalıştırır; performans ölçümünün altyapısı (FPS, gecikme logları) DEV'indir.
  - GPU paylaşılır: uzun GPU işleri `SHARED_STATE.md` → "GPU" satırına yazılır.
- **Eski sıra (tek session):** F0 → F1 → (K1 paralelde) F2 → F3 → F4 → F5 → F6 → F7 → F8 → F9 → F10.
- F2–F6, K1'i beklemez. F7, K1 bitmeden başlayamaz; K1 F6'dan önce biterse F7 öne çekilebilir.
- F2 → F3 bağı teknik değil, sıralama tercihidir (tek geliştirici akışı).

---

## 5. Gereksinim izlenebilirliği

| Gereksinim | Faz(lar) |
|---|---|
| FR-01, FR-03 | F6 |
| FR-02 | F6 (hat), F7 (eğitilmiş model) |
| FR-04 – FR-09 | F2 (mantık), F6 (entegrasyon) |
| FR-10 | F6, F8 |
| FR-11 – FR-13 | F2, F8 (ölçüm) |
| FR-14 | F2 (edge), F4 (manuel inceleme işareti) |
| FR-15 | F2, F6 |
| FR-16, FR-18 | F6 |
| FR-17 | F6 (hash üretimi), F4 (doğrulama) |
| FR-19, FR-23, FR-25 – FR-27 | F4 |
| FR-20 – FR-22 | F3 |
| FR-24 | F3, F4 |
| FR-28 | F5, F6 |
| FR-29 – FR-33 | F4, F5 |
| FR-34 | F3, F4, F5, F6 |
| FR-35 – FR-37 | F1, F7 |
| FR-38 | F1 (notebook), K1 (doğrulama) |
| FR-39 | F9 |
| FR-O1, FR-O2 | F10 |
| NFR-01 | F6 (ölçüm altyapısı), F9 |
| NFR-02 | F6, F9 |
| NFR-03 | F2, F6 |
| NFR-04 | F3, F4 |
| NFR-05 | F4 |
| NFR-06 | F6 |
| NFR-07 | F2 |
| NFR-08 | F0, F5 |
| NFR-09 | F1 ve sonrası tüm fazlar |
| NFR-10 | F0, F1, F7 |
| NFR-11 | F1 (notebook), K1 |
| NFR-12 | F1, F7 |

---

## 6. Ortam durumu (güncelleme: 2026-12-07)

| Bileşen | Durum | Not |
|---|---|---|
| İşletim sistemi | Windows 11 Pro for Workstations (26200) | — |
| Python | **3.11.9 kurulu** (`py -3.11`), 3.13.9 da mevcut | Proje venv'leri 3.11 ile açılacak. 3.11 ortamı şu an temiz (paket yok) |
| Node.js / npm | v24.13.1 / 11.8.0 | ✓ |
| Git | 2.53.0 | ✓ |
| GPU | RTX 3050 Laptop 4 GB, sürücü 621.24 | `ml/.venv`'e CUDA'lı torch kurulacak (global değil) |
| Docker | 29.6.1, Compose v5.3.0 | ⚠ **Docker Desktop kapalı**. F0 doğrulaması öncesi başlatılmalı |
| ffmpeg | ⚠ **Kurulu değil** | F0 script testi, F6 RTSP simülasyonu ve `clip.mp4` için gerekli: `winget install Gyan.FFmpeg`. F1'de video okuma OpenCV ile yapılır, ffmpeg gerekmez |
| Disk | C: ~70 GB boş (HELMET parçaları silindikten sonra) | — |

## 7. Ham veri durumu

| Veri seti | Durum | Karar |
|---|---|---|
| RideSafe-400 | 4 XML zip sağlam; videoset1 videoları (50 + 50) sağlam | **Yalnızca videoset1 (100 video)**, kendi video bazlı bölmemiz (`ridesafe_split.json`) |
| Roboflow | 3 zip sağlam | F7'de |
| COCO alt kümesi | 3000 görüntü/etiket; ID 0=bicycle, 1=motorcycle | İki ayrı eşleme konfigürasyonu |
| HELMET (Myanmar) | **Yalnızca `part_4.zip`** (part1–3 silindi). 140 klip × 100 kare, kareler dışında dosya yok (bir `.DS_Store` hariç). Motor düzeyi etiketler ayrı `annotation.zip`'te ve 140 klibin **tamamını** kapsıyor | Sadece değerlendirme (F9) |
| RodoSol-ALPR | Zip sağlam, açılmamış | F8'de |
| `models/pretrained` | `yolo26n.pt`, `yolo26s.pt` | F1 bisiklet ön-etiketi |

---

## 8. Riskler

PROJE.md bölüm 21'e ek olarak plan düzeyindeki riskler:

| Risk | Etki | Önlem |
|---|---|---|
| Eğitim verisi yalnızca 100 RideSafe videosu | v1 zayıf olabilir; test bölmesi 15 videoyla küçük | v1'in amacı ön-etiketleme ve hattın doğrulanması; F1 raporundaki sayılara göre videoset2 kararı |
| Az `no_helmet` / yolcu örneği | Recall düşük | F1 raporunda ölçülür; gerekirse videoset2 indirilir |
| HELMET'te yalnızca 140 klip (2 lokasyon: Mandalay_2, Naypyitaw_1) | Sistem değerlendirmesinin çeşitliliği sınırlı | RideSafe test videoları ek değerlendirme; raporda kısıt olarak belirtilir |
| Ultralytics 8.4.183 Colab'da Python/torch sürümüyle uyumsuz çıkarsa | Notebook kurulumu başarısız | Notebook ilk hücrede sürümleri yazdırır; sorun olursa durulur ve sorulur |
| Kare çıkarma disk kullanımı | Yer biter | `every_n_frames`, JPEG kalitesi; video zip'leri açılmadan zip içinden okunabilir (varsayım, F1'de denenir) |
| Windows'ta yolda Türkçe karakter (`görüntü_isleme_proje`) | OpenCV `imread/imwrite` ve bazı araçlar Unicode yollarda sorun çıkarabilir | Görüntü okuma/yazma `np.fromfile` + `cv2.imdecode` / `imencode` ile; tüm yollar `pathlib` |
| Paddle (F6) Windows + Python 3.11 kurulumu | OCR çalışmayabilir | ✅ Çözüldü (F6): CPU sürümü torch CUDA ile aynı venv ve süreçte çalışıyor; ASCII kısa yol + `enable_mkldnn: false` |
| Dashcam ile sabit trafik kamerası farkı | Gerçek senaryoda başarı düşebilir | `rear` alt kümesi + HELMET değerlendirmesi |

---

## 9. Kararlar ve açık sorular

**Karara bağlananlar (2026-12-07):** S1 Python 3.11 · S2 `head_count_conf` + `no_helmet_mean_conf_min` · S3 HELMET yalnızca part 4 · S4 önce düzeltme sonra uzlaşma, 7.6 örneği yenilendi · S5 veri hazırlama öne alındı · S6 `ultralytics==8.4.183` · S7 v1 için videoset1 yeterli. Hepsi PROJE.md bölüm 22'de (35–40).

**Açık soru:** yok. S8 (8.3 manifest örneği) karar 39 ile kapandı: örnek `34ARC12` / 0.96'ya çekildi.

**Küçük teknik varsayımlar (sorulmadan uygulanacak, ilgili faz raporunda listelenecek):**
- Rider → motor örtüşmesi = kesişim alanı / motor kutusu alanı ≥ `rider_motor_overlap_min`.
- Kafa "rider üst bölgesi" = rider kutusunun üst %50'si (`head_rider_top_ratio` 0.50, karar 43).
- `no_helmet` güven ortalaması = pozitif karelerin her birindeki en yüksek `no_helmet` güveninin ortalaması.
- Araç sınıfı oyu, karar anındaki track geçmişinin tamamı üzerinden. Pencerenin dolması beklenmez; pozitif kare sayısı en az `min_frames` olmalı (karar 57).
- `${CAM01_API_KEY}` ortam değişkeninden (veya `edge/.env`) genişletilir.
- Compose'da Postgres kimlik bilgileri 18.4 varsayılanlarıyla (`app/app`, `traffic`), `infra/.env` üzerinden.
- MinIO yalnızca depolama arayüzü düzeyinde; Compose'a eklenmez.
- Bölmede %70/%15/%15 oranları 100 videoya tam karşılık gelir: 70 / 15 / 15 video.
