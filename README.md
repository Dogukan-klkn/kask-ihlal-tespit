<div align="center">

# Yapay Zekâ Destekli Motosiklet Kask İhlali Tespiti ve Kanıt Yönetim Platformu

**Trafik kamerasında kasksız motosikletliyi bulur, plakasını okur, doğrulanabilir bir kanıt paketi hazırlar ve görevlinin onayına sunar.**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![YOLO26](https://img.shields.io/badge/Ultralytics-YOLO26s-111F68)
![PaddleOCR](https://img.shields.io/badge/PaddleOCR-PP--OCRv6-0062B0)
![NestJS](https://img.shields.io/badge/NestJS-TypeScript-E0234E?logo=nestjs&logoColor=white)
![React](https://img.shields.io/badge/React-Vite-61DAFB?logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Prisma-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

![Canlı Monitör](docs/images/canli_monitor.jpg)

<sub>Canlı Monitör: CAM-01'de motosiklet, sürücü, kask, kasksız kafa ve plaka kutuları; sağ altta yeni ihlalin anlık bildirimi. Görüntü, eğitimde kullanılmayan RideSafe-400 videoseti 3'ten.</sub>

</div>

---

## İçindekiler

- [Proje ne yapıyor?](#proje-ne-yapıyor)
- [Öne çıkanlar](#öne-çıkanlar)
- [Ekran görüntüleri](#ekran-görüntüleri)
- [Mimari](#mimari)
- [İşleme hattı](#işleme-hattı)
- [Model ve sonuçlar](#model-ve-sonuçlar)
- [Teknolojiler](#teknolojiler)
- [Klasör yapısı](#klasör-yapısı)
- [Sistemi çalıştırma](#sistemi-çalıştırma)
- [Bilinen kısıtlar](#bilinen-kısıtlar)
- [Geliştirici kurulumu](#geliştirici-kurulumu)
- [Gizlilik ve lisans](#gizlilik-ve-lisans)

**Belgeler:**
- [docs/PROJE.md](docs/PROJE.md): tek doğru kaynak, kararlar ve karar günlüğü.
- [docs/PLAN.md](docs/PLAN.md): fazlar ve iş planı.
- [docs/reports/ML_SUMMARY.md](docs/reports/ML_SUMMARY.md): veri, modeller, OCR ve sistem sonuçları.
- [docs/DEMO.md](docs/DEMO.md): 5–7 dakikalık demo akışı ve yedek plan.
- [docs/reports/f9_performance.md](docs/reports/f9_performance.md): hız ve gecikme ölçümü.

## Proje ne yapıyor?

Bir kameranın görüntüsü **edge** servisine gelir. Edge, kameranın yanındaki bilgisayarda çalışan yapay zekâ servisidir. Sistem şu adımları izler:

1. Her karede motosikletleri, sürücüleri, kaskları, kasksız kafaları ve plakaları bulur.
2. Motosikletleri kareden kareye takip eder.
3. Bir motosiklette kasksız kişi **tek karede değil, birkaç kare boyunca** görülürse ihlal kararı verir.
4. İki satırlı plakayı birden çok karede okur. Okumalar uyuşursa plakayı önerir, uyuşmazsa plakayı görevliye bırakır.
5. Orijinal kare, analiz karesi, plaka kırpması ve kısa video ile bir kanıt paketi hazırlar. Her dosyanın **SHA-256** özetini çıkarır.
6. Paketi sunucuya gönderir. Panelde ihlal **anında** görünür.
7. Görevli ihlali inceler: **onaylar**, plakayı düzeltir veya **reddeder**. Hiçbir ihlal görevli onayı olmadan kesinleşmez.

## Öne çıkanlar

| | |
|---|---|
| 🎯 **Çoklu kare kararı** | 0,45 sn'lik kayan pencere. Tek kare kararına göre yanlış alarmı 5–10 kat azaltır. |
| 🔤 **Plaka uzlaşması** | Satır satır okuma, Türk plaka düzenine göre konuma bağlı düzeltme, en az 2 aynı okuma. Yanlış plaka önerisi %9,4'ten **%0,16**'ya indi. |
| 🔒 **Doğrulanabilir kanıt** | Her kanıt dosyasının SHA-256 özeti kayıt anında saklanır. Panelden tek tıkla yeniden hesaplanıp karşılaştırılır. |
| 👮 **İnsan onayı** | Görevli inceleme kuyruğu: onayla, plakayı düzelt, "plaka tespit edilemedi", reddet. |
| ⚡ **Anlık bildirim** | Socket.IO ile yeni ihlal saniyeler içinde panelde. Seyrek ihlalde karar → ekran ~6–11 sn. |
| 🧾 **Değiştirilemez audit log** | Uygulamanın veritabanı kullanıcısı audit tablosuna yalnızca ekleme ve okuma yapabilir. |
| 🛡️ **Gizlilik** | Sürekli kayıt yok. Kareler bellekte işlenir; diske yalnızca ihlal anının kanıtı yazılır. Kanıtlar saklama süresi dolunca silinir. |
| 🎬 **Tek komutla demo** | Bir PowerShell betiği her şeyi açar. Paneldeki **Canlı demoyu başlat** düğmesi 60 sn'lik bir tur çalıştırır. |

## Ekran görüntüleri

### İhlal listesi

Tarih, kamera, plaka durumu ve inceleme durumuna göre süzülebilir. **İnceleme kuyruğu** düğmesi yalnızca bekleyen ihlalleri gösterir.

![İhlal listesi](docs/images/ihlal_listesi.jpg)

### İhlal detayı ve görevli incelemesi

Görevli, plaka kırpmasına bakarak OCR önerisini onaylar veya düzeltir. Altta analiz görüntüsü, orijinal görüntü, ihlal videosu ve plaka kırpması yer alır. Örnek, yapay zekâyla üretilmiş sentetik CAM-02 videosundandır; görüntüdeki kişi ve plaka gerçek değildir.

![İhlal detayı](docs/images/ihlal_detay.jpg)

### Kanıt bütünlüğü (SHA-256)

**Doğrula** düğmesi dosyanın özetini sunucuda yeniden hesaplar ve kayıt anındaki değerle karşılaştırır. Dosya değiştirilmişse sonuç "Eşleşmiyor" olur. Her doğrulama audit log'a yazılır. Bu işlemi yalnızca Admin ve Auditor yapabilir.

![SHA-256 doğrulama](docs/images/kanit_sha256.png)

### Plaka arama ve audit log

Plaka arama yalnızca görevlinin onayladığı plakaları bulur. Onay bekleyen OCR önerileri aranmaz. Audit log; giriş, kanıt görüntüleme, doğrulama, inceleme ve silme işlemlerini kimin, ne zaman, hangi IP'den yaptığını tutar.

![Plaka arama](docs/images/plaka_arama.png)

![Audit log](docs/images/audit_log.png)

## Mimari

```mermaid
flowchart LR
    subgraph Kamera["Kamera (simülasyon)"]
        V["Video dosyası"] -->|FFmpeg| M["MediaMTX<br/>RTSP"]
    end

    subgraph Edge["Edge servisi · Python · kamera başına bir süreç"]
        C["Görüntü alma<br/>OpenCV"] --> D["Tespit<br/>YOLO26s · FP16 · GPU"]
        D --> T["Takip<br/>ByteTrack"]
        T --> K["Karar<br/>kayan pencere"]
        K --> O["Plaka okuma<br/>PaddleOCR · CPU"]
        O --> P["Kanıt paketi<br/>SHA-256 · klip"]
        P --> Q[("Outbox")]
        D --> S["MJPEG<br/>canlı yayın"]
    end

    subgraph Sunucu["Backend · NestJS"]
        I["Ingest API"] --> DB[("PostgreSQL<br/>Prisma")]
        I --> FS[("Kanıt<br/>depolama")]
        I --> WS["Socket.IO"]
        R["Saklama süresi<br/>cron"] --> FS
    end

    subgraph Panel["Web paneli · React"]
        UI["Canlı Monitör · İhlaller<br/>İnceleme · Plaka Arama<br/>İstatistik · Audit Log"]
    end

    M -->|RTSP| C
    Q -->|HTTP multipart<br/>X-Camera-Key| I
    WS -->|anlık bildirim| UI
    UI -->|REST + JWT| I
    S -->|MJPEG| UI
```

- **Edge** her kamera için ayrı bir Python süreci olarak çalışır. Sunucuya ulaşamazsa paketler `outbox` klasöründe bekler ve bağlantı gelince gönderilir; ihlal kaybolmaz.
- **Backend**, paketi `X-Camera-Key` ile doğrular, dosyaları kendi ürettiği adlarla saklar ve SHA-256 değerlerini veritabanına yazar. Kanıtlar statik olarak sunulmaz, yalnızca yetkili uçtan okunur ve her erişim audit log'a girer.
- **Roller:** Admin (her şey), Operator (izleme ve inceleme), Auditor (istatistik, audit log ve kanıt doğrulama; salt okuma).

## İşleme hattı

### 1. Tespit: YOLO26s

| | |
|---|---|
| Model | Ultralytics **YOLO26s** (small), COCO ön-eğitimli ağırlıktan ince ayar |
| Parametre | **~9,95 milyon** (9.952.508) |
| Sınıflar (sıra sabit) | `motorcycle, bicycle, rider, helmet, no_helmet, plate` |
| Giriş boyutu | 1280 px (küçük kafalar için; 960 px'e göre `no_helmet` mAP50 0,447 → 0,548) |
| Çıkarım | RTX 3050 Laptop (4 GB), FP16, güven eşiği 0,25, kare başına ~20–23 ms |
| Eğitim | Google Colab Tesla T4, 45 epoch, batch 4, AdamW (lr0 0,001, kosinüs), son 10 epoch mozaiksiz |

### 2. Takip ve eşleştirme

- **ByteTrack** yalnızca araçları (motosiklet, bisiklet) takip eder.
- Sürücü kutuları motosiklete, kafalar sürücüye bağlanır. Kafa, sürücü kutusunun **üst yarısına** düşmelidir.

### 3. Karar kuralı

Bir motosiklet şu koşulları birlikte sağlarsa ihlal olur:

| Koşul | Değer |
|---|---|
| Kayan pencere | 0,45 sn |
| Penceredeki kasksız kare oranı | ≥ 0,50 |
| En az kasksız kare | 3 |
| Ortalama `no_helmet` güveni | ≥ 0,70 |

- Her takip için tek ihlal üretilir. Tekrar önleme, aynı motosikletin kısa sürede yeniden kaydedilmesini engeller.
- Kişi ve kasksız sayısı pencere boyunca en sık görülen değerdir (mod).
- Eşikler kodda değil, `edge/config/*.yaml` dosyalarındadır.

### 4. Plaka okuma (OCR)

**Klasik görüntü işleme** (OpenCV) OCR'dan önce plakayı hazırlar ([edge/app/ocr/preprocess.py](edge/app/ocr/preprocess.py)):

| Adım | Amaç |
|---|---|
| Bikübik büyütme | 320 px'ten dar plakayı büyütür |
| Gri tonlama | Renk gürültüsünü kaldırır |
| **CLAHE** (clip 2,0, tile 4) | Yerel kontrastı artırır |
| **Unsharp mask** (Gauss σ 1,0, miktar 0,5) | Karakter kenarlarını keskinleştirir |
| **Laplace varyansı** | Bulanık kareleri eler. En iyi kırpmalar "genişlik × güven × log(1 + keskinlik)" ile seçilir ([edge/app/ocr/crops.py](edge/app/ocr/crops.py)) |

Ardından:
- **PaddleOCR PP-OCRv6 small** (CPU) iki satırlı plakayı satır satır okur.
- Türk plaka düzenine göre konuma bağlı düzeltme yapılır (ör. il kodu bölümünde `O` → `0`).
- **Uzlaşma:** en az 2 aynı okuma ve satır güveni ≥ 0,95 ise plaka önerilir. Aksi halde plaka görevliye bırakılır.
- Plaka ülkesi kamera ayarıdır: `TR` (varsayılan) veya `IN`.

### 5. Kanıt paketi

| Dosya | İçerik |
|---|---|
| `original.jpg` | İhlal anının ham karesi |
| `annotated.jpg` | Kutular ve etiketler çizilmiş kare |
| `plate.jpg` | En iyi plaka kırpması |
| `clip.mp4` | İhlal öncesi ve sonrasını içeren kısa video (FFmpeg) |
| `manifest.json` | Kişi sayıları, karar penceresi, OCR okumaları, model sürümü, dosyaların SHA-256 özetleri |

## Model ve sonuçlar

Üç eğitim yapıldı. Her sürüm bir sorunu çözdü:

| Sürüm | Değişiklik | Sonuç |
|---|---|---|
| v1 | RideSafe videoseti 1, 960 px | Hattı doğruladı. Kasksız kafaların %24'ü kasklı sanılıyordu. |
| v1.1 | Aynı veri, **1280 px** | Test mAP50 0,600 → 0,676 |
| **v2** (kullanılan) | Videoset 2 + COCO bisikletleri + **temiz bölme** (test videoları eğitimden ≥ 10 dk uzak) | 5 sınıf mAP50 **0,736**. Bisiklet tespiti %8 → %51 |

**v2, temiz test kümesi (16 video), mAP50:**

| motorcycle | rider | helmet | no_helmet | plate | **Ortalama** |
|---|---|---|---|---|---|
| 0,852 | 0,836 | 0,714 | 0,600 | 0,676 | **0,736** |

Colab'ın verdiği resmî değer (bisiklet dahil 6 sınıf): mAP50 0,685, mAP50-95 0,440, precision 0,781, recall 0,705.

**Plaka okuma (RodoSol, 1.880 motosiklet izi):**

| Kural | Doğru plaka önerisi | Yanlış plaka önerisi | Görevliye kalan |
|---|---|---|---|
| Eski kural | %87,5 | %9,4 | — |
| **Nihai kural** | %43,6 | **%0,16** | %56,3 |

Yanlış plaka masum birine ceza demek olduğu için az ama doğru öneri tercih edildi. Gerçek Türk otomobil plakalarında (TR250) tek kırpma doğruluğu %84,9.

**Sistem testi (video bazlı, ihlal yakalama):**

| | RideSafe test | HELMET (Myanmar), aynı bölge |
|---|---|---|
| Recall | %33,1 | %30,9 |
| Precision | %84,9 | %57,3 |
| İhlalsiz motosiklette yanlış alarm | %4,1 | %6,5 |

**Hız:** RTX 3050 Laptop'ta iki kamerayla kamera başına 10–13 FPS.

Sonuç: sistem görevliye **yardımcı** olur, tek başına ceza kesemez. Ayrıntılar: [ML_SUMMARY.md](docs/reports/ML_SUMMARY.md).

## Teknolojiler

| Katman | Teknolojiler |
|---|---|
| **Edge (yapay zekâ)** | Python 3.11, Ultralytics YOLO26 (PyTorch, CUDA FP16), ByteTrack, PaddleOCR, OpenCV, FFmpeg, pytest |
| **Backend** | NestJS (TypeScript, Node.js), PostgreSQL, Prisma, JWT, bcrypt, Socket.IO, `@nestjs/schedule` (cron), class-validator, Vitest, Supertest |
| **Frontend** | React, TypeScript, Vite, React Router, TanStack Query, Recharts, socket.io-client, Vitest, Testing Library |
| **Altyapı** | Docker Compose (PostgreSQL, MediaMTX RTSP sunucusu), PowerShell demo betikleri |
| **Eğitim** | Google Colab (Tesla T4), Jupyter notebook'ları |

**Veri setleri:** RideSafe-400 (eğitim ve test), COCO 2017 (bisiklet), HELMET (yalnızca sistem testi), RodoSol-ALPR ve Turkish License Plate 250 (plaka okuma testi), sentetik Türk motosiklet plakaları.

## Klasör yapısı

| Klasör | İçerik | Çalıştığı yer |
|---|---|---|
| `edge/` | Python 3.11 edge servisi: YOLO26 tespit + ByteTrack, karar, PaddleOCR (CPU), kanıt paketi + outbox, MJPEG | Dizüstü (host, GPU) |
| `backend/` | NestJS + Prisma + Socket.IO API | Dizüstü (Node.js) |
| `frontend/` | React + Vite + TypeScript paneli | Dizüstü (Vite dev sunucusu) |
| `ml/` | Veri hazırlama betikleri, Colab notebook'ları, değerlendirme | Dizüstü (hazırlama), Google Colab (eğitim) |
| `infra/` | Docker Compose (PostgreSQL, MediaMTX), RTSP yayın betikleri | Docker |
| `scripts/` | Demo betikleri: tek komutla başlatma, durdurma, yedek ve geri yükleme | Dizüstü (PowerShell) |
| `docs/` | Proje belgesi, plan, demo akışı, raporlar, README görselleri | — |
| `models/` | Drive'dan indirilen ağırlıklar (git dışı) | — |
| `datasets_raw/` | Ham veri setleri (git dışı) | — |

## Sistemi çalıştırma

> **Docker imajları güncel değil.** `infra/docker-compose.yml` içindeki backend ve frontend imajları görevli inceleme akışından (F6b) önce derlendi; bu akışı içermezler. Uygulama **yerelde** çalıştırılır: backend ve frontend Node.js ile, edge Python ile. PostgreSQL ve MediaMTX Docker'da kalır. Aşağıdaki betik bunu tek komutla yapar.

### 1. Ön koşullar (bir kez)

| Gereken | Kontrol |
|---|---|
| Windows 10/11, Docker Desktop (Compose v2+) | `docker info` |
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
- **Tekrar kayıt:** takip koptuğunda aynı araç tekrar kaydedilebiliyor; bu kayıtlar görevli incelemesinde reddedilir. Plaka bazlı tekrar birleştirme gelecek çalışmadır.
- **Plaka ülkesi:** kamera ayarıdır, varsayılan Türkiye (karar 96). CAM-01 demo videosundaki plakalar Hindistan'ın (`IN` ayarlı); CAM-02'deki Türk plakaları yapay zekâyla üretilmiş videodadır (`TR`). `ocr.plate_format` (veya `--plate-format`) ile paneldeki **Kameralar → Plaka ülkesi** aynı olmalı; farklıysa backend okunan plakayı kabul etmez ve paket `edge\outbox_rejected\` içine düşer.
- **Güç modu:** Performans gerekir. Silent modda iki kamerayla ~5–10 dakika sonra bekleyen ihlaller belleği doldurdu, hız 1–4 FPS'e düştü ve CAM-01 yayını koptu (yeniden başlatmak gerekir). Sistem diskinde en az ~10 GB boş yer bırakın.
- **Gerçek Türk motosiklet plakası verisi yok:** plaka sonuçları Brezilya, sentetik ve Türk otomobil plakalarından ([ML_SUMMARY.md](docs/reports/ML_SUMMARY.md) bölüm 6).
- **Sistem tek başına ceza kesemez:** testte ihlallerin yaklaşık üçte biri yakalanıyor; kalabalık sahnede yanlış oranı yüksek. Her ihlal görevli onayından geçer.
- **Docker imajları güncel değil:** backend ve frontend imajları F6b öncesidir; yeniden derlenmedi (ağ indirmesi gerekir). Sistem yerelde çalıştırılır.
- **Sentetik CAM-02 videosu (karar 102):** yukarıdan çekilmiş gibi üretildi; modelin eğitim videolarından farklı bir açı. TR ayarıyla bir geçişte 4 kasksız kişiden 2'si yakalandı: yukarıdan görünen yolcu ve şapkalı sürücü kaçtı. Bir geçişte aynı motosiklet takip koptuğu için iki ihlal oldu. Ayrıntı: [DEMO.md](docs/DEMO.md).
- **Canlı demo düğmesi (karar 100):** yalnızca `DEMO_MODE=true` ile açılır; demo betikleri bunu kendisi açar ve her başlatmada yeni bir paylaşılan anahtar üretir (yalnızca başlattığı süreçlerin ortamında; `backend\.env` değişmez, başka yolla başlatılan backend'de demo kapalıdır). Sıfırlama gerçek silme değildir: önceki turun ihlalleri soft delete edilir (`deleted_by` boş = SYSTEM, sebep `demo reset`), kanıt dosyaları ve audit log yerinde kalır. Tur numarası olmayan ihlallere (hazır demo verisi, `-AutoRun` ile gelenler) dokunulmaz. Önceki turdan sıfırlamadan sonra gelen paketler gizlenir ve `DEMO_LATE_DISCARD` olarak kaydedilir.
- **Kaynak:** iki edge süreci birlikte ~6 GB RAM kullanır. Bellek yetmezse Windows sayfa dosyasını büyütür ve sistem diskinde ~10 GB daha yer kaplar. Disk dolarsa görüntü alma iş parçacığı durabilir; disk ve RAM boşaltılıp demo yeniden başlatılır.

## Geliştirici kurulumu

<details>
<summary><b>Bileşenleri tek tek kurmak ve çalıştırmak için tıklayın</b></summary>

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

Kanıt dosyaları `STORAGE_PATH` altına (varsayılan `backend/storage/evidence/`, git dışı) sunucunun ürettiği adlarla yazılır ve yalnızca yetkili `GET /api/v1/evidence/:fileId` ucundan sunulur (statik sunum yoktur). Saklama süresi `RETENTION_DAYS` (varsayılan 30 gün) ile ayarlanır; süresi dolan kanıtları her gece çalışan zamanlanmış görev siler. Edge'in gönderdiği paket örneği (`X-Camera-Key` kamera oluşturulurken bir kez gösterilir):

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

</details>

## Gizlilik ve lisans

- Sistem sürekli kayıt yapmaz. Kareler yalnızca bellekte işlenir, diske yalnızca ihlal anının kanıtı yazılır.
- Ham veri, model ağırlıkları, kanıt dosyaları ve `.env` dosyaları depoya eklenmez.
- README görselleri demo panelinden alındı. CAM-01 karesi RideSafe-400 veri setinden; ihlal detayı ve plaka kırpması yapay zekâyla üretilmiş sentetik videodan.
- RideSafe-400 veri seti CC BY-NC-SA lisanslıdır ve yalnızca ticari olmayan amaçlarla, atıf yapılarak kullanılır.

## 📚 Veri Setleri

| Veri seti | Projede kullanımı | İçerik | Link |
|---|---|---|---|
| **RideSafe-400** | Dedektör eğitimi, doğrulama ve test; demo videosu (CAM-01) | Hindistan'da çekilmiş 400 dashcam videosu (~1 dk, 1920×1080, 25 FPS); motosiklet, sürücü, kask, kasksız kafa ve plaka etiketli | [Proje sayfası](https://dash-cop.github.io/) · [Makale (WACV 2025)](https://openaccess.thecvf.com/content/WACV2025/html/Rawat_DashCop_Automated_E-Ticket_Generation_for_Two-Wheeler_Traffic_Violations_using_Dashcam_WACV_2025_paper.html) |
| **COCO 2017** | `bicycle` sınıfı için ek eğitim görüntüleri | Genel nesne tespiti veri seti; projede üzerinde kimse olmayan bisiklet görüntüleri kullanıldı | [cocodataset.org](https://cocodataset.org/) |
| **HELMET (Myanmar)** | Yalnızca sistem testi (eğitime girmedi) | Myanmar'da 12 noktada çekilmiş 910 trafik klibi (10 sn, 10 FPS); motosiklet başına kişi sayısı ve kask kullanımı etiketli | [OSF](https://osf.io/4pwj8/) |
| **RodoSol-ALPR** | Plaka okuma (OCR) testi | Brezilya'da gişelerde çekilmiş 20.000 görüntü; 10.000'i iki satırlı motosiklet plakası | [GitHub](https://github.com/raysonlaroca/rodosol-alpr-dataset) |
| **Turkish License Plate 250** | Gerçek Türk plakasında OCR testi | 250 gerçek Türk otomobil plakası | [Link](LINK_EKLE) |
| **Sentetik Türk motosiklet plakası** | OCR ayarı ve uzlaşma denemeleri | Resmî düzene göre projede üretilmiş iki satırlı plakalar | Projede üretildi |

> **Lisans notu:** RideSafe-400 CC BY-NC-SA lisanslıdır. RodoSol-ALPR yalnızca akademik ve ticari olmayan amaçlarla kullanılabilir. Ham veri ve görüntüler bu depoya eklenmemiştir.


---

<div align="center">
<sub>Görüntü işleme ders projesi · Doğukan Kalkan · 2026</sub>
</div>
