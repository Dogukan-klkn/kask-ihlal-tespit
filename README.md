# Yapay Zeka Destekli Motosiklet Kask İhlali Tespiti ve Kanıt Yönetim Platformu

Trafik kamerası görüntüsünde motosikletleri ve üzerindeki tüm kişileri takip eden, kasksız kişi bulunan motosikletler için **çoklu kare kararıyla** ihlal üreten, iki satırlı Türk motosiklet plakasını **karakter bazlı uzlaşma** ile okuyan ve SHA-256 ile doğrulanabilir bir **kanıt paketi** oluşturup web paneline anında ileten bir ders projesi.

- **Tek doğru kaynak:** [docs/PROJE.md](docs/PROJE.md)
- **Fazlar ve iş planı:** [docs/PLAN.md](docs/PLAN.md)
- **ML özeti (veri, modeller, test sonuçları, OCR, sistem sonuçları):** [docs/reports/ML_SUMMARY.md](docs/reports/ML_SUMMARY.md)
- **Demo akışı (5–7 dk) ve yedek plan:** [docs/DEMO.md](docs/DEMO.md)
- **Hız ve gecikme ölçümü:** [docs/reports/f9_performance.md](docs/reports/f9_performance.md)

## Bileşenler

| Klasör | İçerik | Çalıştığı yer |
|---|---|---|
| `edge/` | Python 3.11 edge servisi: YOLO26 tespit + ByteTrack, karar, PaddleOCR (CPU), kanıt paketi + outbox, MJPEG | Dizüstü (host, GPU) |
| `backend/` | NestJS + Prisma + Socket.IO API | Dizüstü (Node.js) |
| `frontend/` | React + Vite + TypeScript dashboard | Dizüstü (Vite dev sunucusu) |
| `ml/` | Veri hazırlama script'leri, Colab notebook'ları, değerlendirme | Dizüstü (hazırlama), Google Colab (eğitim) |
| `infra/` | Docker Compose (PostgreSQL, MediaMTX), RTSP yayın script'leri | Docker |
| `scripts/` | Demo betikleri: tek komutla başlatma, durdurma, yedek ve geri yükleme | Dizüstü (PowerShell) |
| `models/` | Drive'dan indirilen ağırlıklar (git dışı) | — |
| `datasets_raw/` | Ham veri setleri (git dışı) | — |

## Gereksinimler

- Windows 10/11, Docker Desktop (Compose v2+)
- Python 3.11 (`py -3.11`)
- Node.js 20+ (backend/frontend fazlarında)
- ffmpeg (kamera simülasyonu için): `winget install Gyan.FFmpeg`
- NVIDIA GPU + güncel sürücü (edge çıkarımı için)

## Sistemi nasıl çalıştırırım

> **Docker imajları güncel değil.** `infra/docker-compose.yml` içindeki backend ve frontend imajları görevli inceleme akışından (F6b) önce derlendi; bu akışı içermezler. Uygulama **yerelde** çalıştırılır: backend ve frontend Node.js ile, edge Python ile. PostgreSQL ve MediaMTX Docker'da kalır. Aşağıdaki betik bunu tek komutla yapar.

### 1. Ön koşullar (bir kez)

| Gereken | Kontrol |
|---|---|
| Windows 10/11, Docker Desktop | `docker info` |
| Node.js 20+ ve npm | `node -v` |
| Python 3.11 + edge ortamı | `edge\.venv\Scripts\python -V` (kurulum: aşağıda "Geliştirici kurulumu" 6) |
| ffmpeg (PATH'te) | `ffmpeg -version` (`winget install Gyan.FFmpeg`) |
| NVIDIA GPU + güncel sürücü | `nvidia-smi` |
| Model | `models\yolo26s-helmet6-v2.pt` + `.json` |
| Örnek videolar | `samples\cam01_vs3_20220809135333.mp4` (CAM-01, eğitimde kullanılmayan RideSafe videoseti 3'ten, 60 sn; karar 103; önceki birleşik video `samples\cam01.mp4`), `samples\sentetik_birlesik.mp4` (CAM-02, yapay zekâyla üretilmiş; karar 102) (git dışı; seçim: [docs/DEMO.md](docs/DEMO.md)) |
| Ortam dosyaları | `infra\.env`, `backend\.env`, `frontend\.env` (`.env.example`'dan kopyalanır; "Geliştirici kurulumu" 1, 4, 5) |
| Bağımlılıklar | `backend` ve `frontend` içinde `npm ci` |
| Boş kaynak | ~6 GB boş RAM, sistem diskinde ~15 GB boş yer |

Demo için bilgisayar prizde ve Performans güç modunda olmalı. Ağır programları kapatın.

### 2. Başlatma

```powershell
powershell -ExecutionPolicy Bypass -File scripts\demo_start.ps1
```

Betik sırayla şunları yapar (~1–2 dk):
1. PostgreSQL ve MediaMTX'i Docker'da başlatır; gerekirse Docker Desktop'ı açar.
2. Veritabanını hazırlar: migration, uygulamanın veritabanı kullanıcısı, ilk Admin.
3. Backend'i derleyip başlatır.
4. Demo kullanıcılarını oluşturur. Kameraları kaydeder; yeni API anahtarlarını `edge\.env`'e yazar.
5. Frontend'i, demo denetim servisini ve iki edge sürecini başlatır.

**Sistem "Durdu" durumunda açılır** (karar 100): video ve ihlal tespiti kapalıdır, hazır demo verisi listededir. Admin, **Canlı Monitör**'deki **Canlı demoyu başlat** düğmesine basınca önceki demo turunun ihlalleri sıfırlanır, videolar baştan başlar ve 60 sn sonra demo kendiliğinden durur. CAM-02'nin 32 sn'lik sentetik videosu turda bir kez oynar ve son karede kalır (karar 102). Ayrıntı: [DEMO.md](docs/DEMO.md) "Canlı demo düğmesi".

Seçenekler (`demo_start.ps1` ve `demo_restore.ps1 -Start` ile):
- `-SkipBuild`: backend derlemesini atlar (hızlı yeniden başlatma).
- `-SingleCamera`: yalnızca CAM-01'i çalıştırır (bilgisayar zorlanırsa); düğme de yalnızca CAM-01'i yönetir.
- `-AutoRun`: düğmeyi beklemeden video ve tespitle hemen başlar, eskisi gibi (düğme sorun çıkarırsa yedek). Düğme yine çalışır; basılırsa 60 sn'lik tur başlar ve sonunda sistem durur.

Loglar ve süreç kimlikleri `.demo\` altındadır (git dışı).

### 3. Tarayıcı

- Panel: **http://localhost:5173**
- Canlı görüntü (doğrudan): http://localhost:8001/stream/CAM-01.mjpg, http://localhost:8002/stream/CAM-02.mjpg
- API: http://localhost:3000/api/v1

### 4. Demo kullanıcıları (yalnızca yerel demo)

| Rol | E-posta | Parola | Yetki |
|---|---|---|---|
| Admin | `admin@demo.local` | `Demo-Admin-2026` | Her sayfa: kullanıcı ve kamera yönetimi, inceleme, kanıt bütünlüğü doğrulama, audit log |
| Operator | `operator@demo.local` | `Demo-Operator-2026` | Canlı monitör, ihlaller ve görevli incelemesi (onay / düzeltme / ret), plaka arama, istatistikler |
| Auditor | `auditor@demo.local` | `Demo-Auditor-2026` | İstatistikler ve audit log (salt okuma) |

`backend\.env` içindeki `SEED_ADMIN_*` hesabı da Admin'dir.

### 5. Durdurma

```powershell
powershell -ExecutionPolicy Bypass -File scripts\demo_stop.ps1
```

Edge süreçleri önce bekleyen ihlalleri paketleyip gönderir; bu en fazla `-EdgeWaitSeconds` (varsayılan 180 sn) sürer. Ardından yayınlar, frontend ve backend kapanır, PostgreSQL ve MediaMTX durdurulur. Veriler korunur. Kapsayıcıları açık bırakmak için `-KeepDocker` kullanılır.

### 6. Demo verisi, yedek ve geri yükleme

`demo_backup\` klasöründe sunum için hazırlanmış bir demo durumu var (git dışı; kanıt görüntülerinde gerçek kişiler var):
- 100 ihlal (CAM-01 98, CAM-02 2); her video bir kez oynatıldı, aynı geçiş iki kez kaydedilmedi. CAM-01'in 16 ihlali yeni videodan (karar 103; 5 okunmuş plaka, ikisi yanlış motora yazılmış `AP 28 CE 5133`), 82'si önceki birleşik videodan. CAM-02 yapay zekâyla üretilmiş sentetik videodur (karar 102): iki ihlalinde Türk plakası okundu (`34 KZ 4821`, `41 HS 6245`), ikisi de inceleme bekliyor. Eski Myanmar videosunun 19 CAM-02 ihlali soft delete edildi. Önceki videoda CAM-01'de 6 farklı motosikletin plakasını OCR okudu; yeni ve eski okumaların hepsi gözle kontrol edildi (liste: [DEMO.md](docs/DEMO.md)). 3 ihlali Operator inceledi: 1 onaylı (`TS 17 C 3932`), 1 reddedildi (`AP 28 DV 7786`: sürücü kasklı), 1 "plaka tespit edilemedi". Kalanlar inceleme kuyruğunda.
- Ayrıca kanıt dosyaları ve saatlik araç sayaçları.

Sunumdan önce bir şey bozulursa, tek komutla bu duruma dönüp sistemi başlatın (~1–2 dk):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\demo_restore.ps1 -Start
```

Betik:
1. Çalışan demoyu durdurur.
2. Veritabanını `demo_backup\traffic.dump`'tan yeniden kurar. Docker birimi silinmiş olsa da çalışır; veritabanı rolleri yeniden oluşturulur.
3. Kanıt klasörünü (`backend\storage\evidence`) ve saatlik sayaçları yedekten geri koyar.
4. Edge'in gönderilmemiş paketlerini siler; bunlar yedekten sonra oluşmuştur.
5. `-Start` verildiyse demoyu başlatır.

Yeni bir yedek almak için (demo kapalı, PostgreSQL açık; eski yedeğin yerine geçer):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\demo_stop.ps1 -KeepDocker
powershell -ExecutionPolicy Bypass -File scripts\demo_backup.ps1
```

Yedek, PostgreSQL'in özel biçiminde bir `pg_dump` dosyası ile kanıt klasörünün kopyasından oluşur.

## Bilinen kısıtlar

- **Hız:** RTX 3050 Laptop'ta iki kamerayla kamera başına 10–13 FPS (1440p kaynakta 12,7, 10 FPS'lik HELMET kaynağında 10,0). Karar kuralı ~4,4 FPS'e kadar çalışır ([f9_performance.md](docs/reports/f9_performance.md)).
- **Paketleme kapasitesi:** OCR ve kanıt paketi kamera başına dakikada ~11 ihlal yetiştirir. Daha yoğun ihlalde kuyruk birikir. İhlal kaybolmaz ama bildirim dakikalarca gecikir; eski döngüdeki HELMET videosunda bu oluşuyordu. Seyrek ihlalde karar → bildirim ~6–11 sn.
- **Plaka genişliği:** OCR için plaka ≥ ~90 px olmalı. Bu, 1080p ve 30° yatay görüş açısında kameraya ~9,6 m'den yakın geçiş demek. Trafik videolarında plakaların çoğu daha küçük veya görünmüyor, bu yüzden `READ` azdır; CAM-01 demo videosu, plakaların okunabilir göründüğü sahnelerden seçildi.
- **Yan yana motorlar:** plaka iki motosikletin kutusuna birden düşüyorsa okunmaz (masum sürücüye plaka atanmasını önleme, karar 98). Kafa eşleştirmesinde böyle bir koruma yok: yandaki motorun kasksız kafası kasklı bir sürücüye yazılabilir. Bu yüzden her ihlal görevli onayından geçer.
- **Plaka ülkesi:** kamera ayarıdır, varsayılan Türkiye (karar 96). CAM-01 demo videosundaki plakalar Hindistan'ın (`IN` ayarlı); CAM-02'deki Türk plakaları yapay zekâyla üretilmiş videodadır (`TR`). `ocr.plate_format` (veya `--plate-format`) ile paneldeki **Kameralar → Plaka ülkesi** aynı olmalı; farklıysa backend okunan plakayı kabul etmez ve paket `edge\outbox_rejected\` içine düşer.
- **Güç modu:** Performans gerekir. Silent modda iki kamerayla ~5–10 dakika sonra bekleyen ihlaller belleği doldurdu, hız 1–4 FPS'e düştü ve CAM-01 yayını koptu (yeniden başlatmak gerekir). Sistem diskinde en az ~10 GB boş yer bırakın.
- **Gerçek Türk motosiklet plakası verisi yok:** plaka sonuçları Brezilya, sentetik ve Türk otomobil plakalarından ([ML_SUMMARY.md](docs/reports/ML_SUMMARY.md) bölüm 6).
- **Sistem tek başına ceza kesemez:** testte ihlallerin yaklaşık üçte biri yakalanıyor; kalabalık sahnede yanlış oranı yüksek. Her ihlal görevli onayından geçer.
- **Docker imajları güncel değil:** backend ve frontend imajları F6b öncesidir; yeniden derlenmedi (ağ indirmesi gerekir). Sistem yerelde çalıştırılır.
- **Sentetik CAM-02 videosu (karar 102):** yukarıdan çekilmiş gibi üretildi; modelin eğitim videolarından farklı bir açı. TR ayarıyla bir geçişte 4 kasksız kişiden 2'si yakalandı: yukarıdan görünen yolcu ve şapkalı sürücü kaçtı. Bir geçişte aynı motosiklet takip koptuğu için iki ihlal oldu. Ayrıntı: [DEMO.md](docs/DEMO.md).
- **Canlı demo düğmesi (karar 100):** yalnızca `DEMO_MODE=true` ile açılır; demo betikleri bunu kendisi açar ve her başlatmada yeni bir paylaşılan anahtar üretir (yalnızca başlattığı süreçlerin ortamında; `backend\.env` değişmez, başka yolla başlatılan backend'de demo kapalıdır). Sıfırlama gerçek silme değildir: önceki turun ihlalleri soft delete edilir (`deleted_by` boş = SYSTEM, sebep `demo reset`), kanıt dosyaları ve audit log yerinde kalır. Tur numarası olmayan ihlallere (hazır demo verisi, `-AutoRun` ile gelenler) dokunulmaz. Önceki turdan sıfırlamadan sonra gelen paketler gizlenir ve `DEMO_LATE_DISCARD` olarak kaydedilir.
- **Kaynak:** iki edge süreci birlikte ~6 GB RAM kullanır. Bellek yetmezse Windows sayfa dosyasını büyütür ve sistem diskinde ~10 GB daha yer kaplar.

## Geliştirici kurulumu

### 1. Sunucu tarafı (PostgreSQL + MediaMTX)

> Docker'daki backend ve frontend imajları F6b öncesidir (yukarıdaki not); `--build` ile yeniden derlemek ağdan indirme ister. Geliştirmede yalnızca altyapıyı Docker'da çalıştırın.

```powershell
copy infra\.env.example infra\.env      # APP_DB_PASSWORD değerini değiştirin
copy backend\.env.example backend\.env  # JWT_SECRET ve SEED_ADMIN_PASSWORD değerlerini değiştirin
docker compose -f infra/docker-compose.yml up -d postgres mediamtx
docker compose -f infra/docker-compose.yml ps
```

- Tam Compose (`up -d --build`, backend + frontend kapsayıcıları) F5'te çalışıyordu; imajlar yeniden derlenmeden F6b'yi içermez.

- PostgreSQL: `localhost:5432`, kullanıcı/parola `app/app`, veritabanı `traffic`
- MediaMTX RTSP: `rtsp://localhost:8554/<yayın_adı>` (yayın ve okuma TCP ile yapılır)

### 2. Kamera simülasyonu (video → RTSP)

Örnek videolar `samples/` klasörüne konur (git dışı).

```powershell
.\infra\scripts\publish_video.ps1 -Video samples\cam01.mp4 -Stream cam01
.\infra\scripts\publish_video.ps1 -Video samples\cam02.mp4 -Stream cam02
```

```bash
infra/scripts/publish_video.sh samples/cam01.mp4 cam01
```

### 3. Ortam dosyaları

Her bileşendeki `.env.example` dosyası `.env` olarak kopyalanıp düzenlenir (`backend/`, `frontend/`, `edge/`, `infra/`). `.env` dosyaları git dışındadır.

### 4. Backend (NestJS + Prisma)

```powershell
cd backend
copy .env.example .env          # JWT_SECRET ve SEED_ADMIN_PASSWORD değerlerini değiştirin
npm ci
npx prisma generate             # Prisma istemcisini src/generated/ altına üretir
npm run db:migrate              # tabloları oluşturur (PROJE.md bölüm 10) ve uygulamanın en az yetkili veritabanı kullanıcısını hazırlar
npm run db:seed                 # ilk Admin hesabı (SEED_ADMIN_*)
npm run start:dev               # http://localhost:3000/api/v1
npm test                        # birim testleri (Vitest)
npm run test:e2e                # uçtan uca testler; traffic_test veritabanını her çalıştırmada yeniden oluşturur
```

Kanıt dosyaları `STORAGE_PATH` altına (varsayılan `backend/storage/evidence/`, git dışı) sunucunun ürettiği adlarla yazılır ve yalnızca yetkili `GET /api/v1/evidence/:fileId` ucundan sunulur (statik sunum yoktur). Edge'in gönderdiği paket örneği (`X-Camera-Key` kamera oluşturulurken bir kez gösterilir):

```bash
curl -X POST http://localhost:3000/api/v1/ingest/violations -H "X-Camera-Key: ck_..." \
  -F "manifest=<manifest.json" -F "original=@original.jpg" -F "annotated=@annotated.jpg" \
  -F "plate=@plate.jpg" -F "clip=@clip.mp4"
```

Uygulama `DATABASE_URL` içindeki ayrı kullanıcıyla bağlanır (audit log'da yalnızca ekleme/okuma yetkisi); migration'lar tabloların sahibi olan `MIGRATION_DATABASE_URL` ile çalışır.

Makinede 5432 portunu kullanan yerel bir PostgreSQL varsa: `infra/.env` içinde `POSTGRES_PORT=5433` yapın ve `backend/.env` içindeki `DATABASE_URL` ile `MIGRATION_DATABASE_URL` adreslerini `localhost:5433` olarak değiştirin.

### 5. Frontend (React + Vite)

```powershell
cd frontend
copy .env.example .env          # VITE_API_URL, VITE_WS_URL (PROJE.md 18.5)
npm ci
npm run dev                     # http://localhost:5173
npm test                        # birim testleri (Vitest)
npm run build                   # dist/ (Docker imajı nginx ile sunar)
```

### 6. Edge (kamera başına bir süreç)

```powershell
py -3.11 -m venv edge\.venv
edge\.venv\Scripts\python -m pip install -r edge\requirements-dev.txt   # torch (CUDA), ultralytics, PaddleOCR (CPU), OpenCV
copy edge\.env.example edge\.env      # CAM01_API_KEY / CAM02_API_KEY: panelde kamera oluşturulurken bir kez gösterilir
cd edge
.venv\Scripts\python -m app.main --config config/cam01.yaml
.venv\Scripts\python -m pytest       # birim + sahte detektörle uçtan uca testler
```

- Model: `models/yolo26s-helmet6-v2.pt` + `.json` (config `model.detector`; sınıf sırası ve `imgsz` açılışta `.json`'a göre doğrulanır).
- Canlı görüntü: `http://localhost:8001/stream/CAM-01.mjpg` (CAM-02: 8002). Panelde kameranın `streamUrl` alanına bu adres yazılır.
- Kanıt paketleri `edge/evidence_tmp/` altında hazırlanır, `edge/outbox/` üzerinden backend'e gönderilir; backend erişilemezse outbox'ta bekler. Reddedilen paketler `edge/outbox_rejected/`'a taşınır. Her kamera kendi alt klasörünü kullanır (`outbox/CAM-01`). İhlal yokken diske görüntü yazılmaz.
- `clip.mp4` için `ffmpeg` PATH'te olmalı (veya `evidence.ffmpeg` tam yol). OCR modelleri ilk açılışta `edge/ocr_cache/`'e iner.
- **Bellek:** süreç başına ~3 GB ayrılır; iki kamera için en az ~6 GB boş RAM ve sistem diskinde ~15 GB boş yer bırakın (bellek sınırı aşılınca Windows sayfa dosyasını büyütüp diski doldurur).
- **Ölçüm logu (F9):** `--measure-dir measure/ --run-note "video adı"` ile `edge/measure/` altına kamera başına JSON Lines yazılır (kare süreleri, OCR süreleri, ihlal zaman damgaları; görüntü ve plaka yok). Bildirim anı için `node infra/scripts/listen_violations.mjs <token dosyası> <çıktı.jsonl>`.
- Pytest geçici dosyaları `edge/.test-tmp/` altına yazılır; gerçek PaddleOCR testi için `EDGE_PADDLE_TEST=1`.
- **Demo kontrolü (karar 100):** `--control-port 8101` ile edge yalnızca 127.0.0.1'de `POST /control/detection {"enabled": true|false}` kabul eder; `X-Demo-Secret` başlığı `EDGE_CONTROL_SECRET` ile aynı olmalı. `--detection-off` tespit kapalı başlatır. Bu seçenekler verilmezse edge eskisi gibi hep tespit yapar. Karar mantığı, OCR ve eşikler değişmez.

### 7. ML

Colab notebook'ları (`ml/notebooks/*.ipynb`) elle düzenlenmez: hücreleri `ml/notebooks/build_notebooks.py` içinde değiştirip `python ml/notebooks/build_notebooks.py` ile yeniden üretin.

## Gizlilik

Sistem sürekli kayıt yapmaz. Kareler yalnızca bellekte işlenir, diske yalnızca ihlal anının kanıtı yazılır. Ham veri, model ağırlıkları, kanıt dosyaları ve `.env` dosyaları depoya eklenmez.

## Lisans notu

RideSafe-400 veri seti CC BY-NC-SA lisanslıdır ve yalnızca ticari olmayan amaçlarla, atıf yapılarak kullanılır.
