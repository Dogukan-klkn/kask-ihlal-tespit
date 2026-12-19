# Yapay Zeka Destekli Motosiklet Kask İhlali Tespiti ve Kanıt Yönetim Platformu

Trafik kamerası görüntüsünde motosikletleri ve üzerindeki tüm kişileri takip eden, kasksız kişi bulunan motosikletler için **çoklu kare kararıyla** ihlal üreten, iki satırlı Türk motosiklet plakasını **karakter bazlı uzlaşma** ile okuyan ve SHA-256 ile doğrulanabilir bir **kanıt paketi** oluşturup web paneline anında ileten bir ders projesi.

- **Tek doğru kaynak:** [docs/PROJE.md](docs/PROJE.md)
- **Fazlar ve iş planı:** [docs/PLAN.md](docs/PLAN.md)

## Bileşenler

| Klasör | İçerik | Çalıştığı yer |
|---|---|---|
| `edge/` | Python 3.11 edge servisi: YOLO26 tespit + ByteTrack, karar, PaddleOCR (CPU), kanıt paketi + outbox, MJPEG | Dizüstü (host, GPU) |
| `backend/` | NestJS + Prisma + Socket.IO API | Docker |
| `frontend/` | React + Vite + TypeScript dashboard | Docker / dev sunucusu |
| `ml/` | Veri hazırlama script'leri, Colab notebook'ları, değerlendirme | Dizüstü (hazırlama), Google Colab (eğitim) |
| `infra/` | Docker Compose (PostgreSQL, MediaMTX), RTSP yayın script'leri | Docker |
| `models/` | Drive'dan indirilen ağırlıklar (git dışı) | — |
| `datasets_raw/` | Ham veri setleri (git dışı) | — |

## Gereksinimler

- Windows 10/11, Docker Desktop (Compose v2+)
- Python 3.11 (`py -3.11`)
- Node.js 20+ (backend/frontend fazlarında)
- ffmpeg (kamera simülasyonu için): `winget install Gyan.FFmpeg`
- NVIDIA GPU + güncel sürücü (edge çıkarımı için)

## Hızlı başlangıç

### 1. Sunucu tarafı (PostgreSQL + backend + frontend + MediaMTX)

```powershell
copy infra\.env.example infra\.env      # APP_DB_PASSWORD değerini değiştirin
copy backend\.env.example backend\.env  # JWT_SECRET ve SEED_ADMIN_PASSWORD değerlerini değiştirin
docker compose -f infra/docker-compose.yml up -d --build
docker compose -f infra/docker-compose.yml ps
```

- Panel: http://localhost:5173 — ilk giriş `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` (backend açılışta migration, uygulama veritabanı kullanıcısı ve ilk Admin'i kendisi hazırlar)
- API: http://localhost:3000/api/v1
- Yalnızca altyapı gerekiyorsa (backend'i yerelde geliştirirken): `docker compose -f infra/docker-compose.yml up -d postgres mediamtx`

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

### 7. ML

Colab notebook'ları (`ml/notebooks/*.ipynb`) elle düzenlenmez: hücreleri `ml/notebooks/build_notebooks.py` içinde değiştirip `python ml/notebooks/build_notebooks.py` ile yeniden üretin.

## Gizlilik

Sistem sürekli kayıt yapmaz. Kareler yalnızca bellekte işlenir, diske yalnızca ihlal anının kanıtı yazılır. Ham veri, model ağırlıkları, kanıt dosyaları ve `.env` dosyaları depoya eklenmez.

## Lisans notu

RideSafe-400 veri seti CC BY-NC-SA lisanslıdır ve yalnızca ticari olmayan amaçlarla, atıf yapılarak kullanılır.
