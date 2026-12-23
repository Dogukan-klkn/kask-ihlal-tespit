# Yapay Zeka Destekli Motosiklet Kask İhlali Tespiti ve Kanıt Yönetim Platformu

**AI-Based Motorcycle Helmet Violation Detection and Evidence Management System**

> Bu doküman projenin **tek doğru kaynağıdır**: ne yapılacağını, nasıl yapılacağını, hangi teknolojilerin ve veri setlerinin nasıl kullanılacağını, eğitimin nerede ve nasıl yürütüleceğini ve alınan tüm kararları içerir. Zaman planı ve fazlara bölünmüş iş listesi ayrı bir dosyada (`docs/PLAN.md`) tutulur.
>
> **Sürüm:** 2.0 — Aralık 2026 (eğitim Google Colab + Drive'a taşındı, veri setleri güncel duruma göre yeniden düzenlendi)

---

## İçindekiler

1. [Proje Özeti](#1-proje-özeti)
2. [Kapsam](#2-kapsam)
3. [Temel Varsayımlar](#3-temel-varsayımlar)
4. [Teknoloji Yığını](#4-teknoloji-yığını)
5. [Sistem Mimarisi](#5-sistem-mimarisi)
6. [Yapay Zeka Modülü (Edge AI)](#6-yapay-zeka-modülü-edge-ai)
7. [Plaka Tanıma Hattı (OCR Pipeline)](#7-plaka-tanıma-hattı-ocr-pipeline)
8. [Olay ve Kanıt Yönetimi](#8-olay-ve-kanıt-yönetimi)
9. [Backend (NestJS)](#9-backend-nestjs)
10. [Veritabanı Şeması (PostgreSQL)](#10-veritabanı-şeması-postgresql)
11. [Frontend (Dashboard)](#11-frontend-dashboard)
12. [Gizlilik ve Kanıt Bütünlüğü](#12-gizlilik-ve-kanıt-bütünlüğü)
13. [Veri Setleri ve Veri Hazırlama](#13-veri-setleri-ve-veri-hazırlama)
14. [Model Eğitimi (Google Colab + Drive)](#14-model-eğitimi-google-colab--drive)
15. [Değerlendirme ve Metrikler](#15-değerlendirme-ve-metrikler)
16. [Fonksiyonel Gereksinimler](#16-fonksiyonel-gereksinimler)
17. [Fonksiyonel Olmayan Gereksinimler](#17-fonksiyonel-olmayan-gereksinimler)
18. [Konfigürasyon Parametreleri](#18-konfigürasyon-parametreleri)
19. [Repo ve Klasör Yapısı](#19-repo-ve-klasör-yapısı)
20. [Geliştirme ve Test Ortamı](#20-geliştirme-ve-test-ortamı)
21. [Bilinen Kısıtlar ve Riskler](#21-bilinen-kısıtlar-ve-riskler)
22. [Karar Günlüğü](#22-karar-günlüğü)
23. [Kaynaklar](#23-kaynaklar)

---

## 1. Proje Özeti

Sistem, trafik kamerası görüntüsünde motosikletleri ve üzerindeki **tüm kişileri** (sürücü ve yolcular) gerçek zamanlı olarak takip eder. Kasksız kişi bulunan motosikletler için:

1. Kararı tek bir kareye göre değil, **birden fazla karenin ortak kararıyla** verir (temporal decision).
2. Motosikletin **iki satırlı plakasını** farklı karelerden okuyup **karakter bazlı uzlaşma** ile tek bir sonuca bağlar.
3. Denetlenebilir bir **dijital kanıt paketi** oluşturur (fotoğraflar, kısa video, plaka kırpması, güven skorları, dosya hash'leri).
4. Kanıtı backend'e iletir; yeni ihlal web panelinde sayfa yenilenmeden **anında** görünür.

**Projenin ayırt edici yönleri:**
- Çoklu kare (temporal) karar mekanizması ile yanlış alarmın azaltılması
- Çok kişili motosiklet desteği (sürücü + yolcular)
- Bisiklet / motosiklet ayrımı
- İki satırlı Türk motosiklet plakası için format kurallı OCR ve karakter bazlı uzlaşma
- Gizlilik odaklı tasarım: sürekli kayıt yok, sadece ihlal anı saklanır
- Hash ile doğrulanabilen kanıt bütünlüğü ve audit log
- Model düzeyinin yanında **sistem düzeyinde** ölçülen doğruluk (karar mantığının etkisi sayısal olarak gösterilir)

---

## 2. Kapsam

### 2.1 Kapsam içi

| Alan | Açıklama |
|---|---|
| Araç tipi | Sadece **motosiklet** (scooter ve moped dahil) |
| İhlal tipi | Kask ihlali: motosikletteki herhangi bir kişinin (sürücü veya yolcu) kasksız olması |
| Plaka | Türk motosiklet plakası (iki satırlı, 15x24 cm) |
| Kamera | RTSP kaynağı (gerçek kamera veya video dosyasından simüle edilmiş yayın) |
| Çoklu kamera | Birden fazla kamera aynı merkezi backend'e bağlanır (CAM-01, CAM-02...) |
| Arayüz | Canlı izleme, ihlal listesi/detayı, plaka arama, istatistikler, audit log |

### 2.2 Kapsam dışı

| Konu | Gerekçe |
|---|---|
| Otomobil ve diğer araçlar | Proje yalnızca motosiklete odaklıdır |
| Bisiklet ihlalleri | Bisiklette de kask zorunludur ancak plaka olmadığı için cezalandırılamaz. Bisiklet **tespit edilir ama ihlal üretilmez** |
| Elektrikli scooter (ayakta sürülen) | Etiketlenmez, işlenmez |
| Yüz bulanıklaştırma | Bu aşamada istenmiyor (ileride eklenebilir) |
| Ters yön, kırmızı ışık, dur çizgisi | Mimari bunlara **genişletilebilir** tasarlanır (bkz. 8.5) ancak gerçeklenmez |
| Hız tahmini | **Opsiyonel Ar-Ge** özelliğidir; ana teslim buna bağlı değildir (bkz. 6.9) |
| Kendi video çekimi | Yapılmaz; tüm veri hazır setlerden gelir |

---

## 3. Temel Varsayımlar

1. **Kamera motosikletleri arkadan görür.** Türkiye'de motosiklette plaka yalnızca arkadadır. Kask arkadan da net görünür. Kamera, uzaklaşan motosikletleri görecek şekilde konumlandırılır (ışıklar, yol kenarı direği vb.).
2. Plakanın okunabilmesi için motosiklet kameraya **yeterince yakın** geçmelidir: plaka kırpması en az **~90 px** genişlikte olmalıdır (**ön değer**, F8 ölçümü; OCR hazır modelle kalıyor, karar 84). Tek kırpmada tek satırlı Türk plakası ~90 px'te %80 tam eşleşmeye ulaşır; iki satırlı motosiklet plakasında başarı 90 px'te tam boyuttaki düzeyine çıkar, 70 px'te belirgin düşer. Kaba karşılığı (24 cm genişlikte motosiklet plakası, kameraya dik): 1080p'de yatay görüş açısı 30° ise ~9,6 m, 60° ise ~4,4 m; 1440p'de ~12,7 / ~5,9 m; 4K'da ~19,1 / ~8,9 m (`docs/reports/ocr_eval.md`). Bu bir kurulum varsayımıdır.
3. **Kendi video çekimi yapılmaz.** Eğitim ve test tamamen hazır veri setleri ile yapılır.
4. Gerçek RTSP kamera olmadığında kayıtlı videolar MediaMTX + ffmpeg ile RTSP yayını olarak simüle edilir.
5. **Model eğitimi Google Colab üzerinde yapılır.** Veri, eğitim çıktıları ve ağırlıklar Google Drive'da saklanır. Dizüstü bilgisayar (NVIDIA RTX 3050, 4 GB VRAM) **eğitim için kullanılmaz**; yalnızca veri hazırlama, ön-etiketleme (çıkarım) ve sistemin çalıştırılması (edge servis) için kullanılır.
6. Bir motosikletteki tüm kişiler (sürücü + yolcular) için kask yasal zorunluluktur (Karayolları Trafik Kanunu m.78, Karayolları Trafik Yönetmeliği m.150).

---

## 4. Teknoloji Yığını

| Katman | Teknoloji | Not |
|---|---|---|
| Nesne tespiti | **Ultralytics YOLO26** (`yolo26s` varsayılan, `yolo26n` hafif alternatif) | NMS-free, küçük nesne iyileştirmeleri. Karşılaştırma için YOLO11 opsiyonel |
| Takip | **ByteTrack** (Ultralytics içinde gömülü) | `model.track(tracker="bytetrack.yaml", persist=True)` |
| OCR | **PaddleOCR 3.7 / PP-OCRv6** | `PP-OCRv6_small` (det + rec). Edge'de varsayılan olarak **CPU** üzerinde çalışır |
| Görüntü işleme | OpenCV, NumPy | Kırpma, perspektif düzeltme, iyileştirme |
| **Eğitim ortamı** | **Google Colab** (GPU çalışma zamanı) | Ücretsiz sürümde genellikle T4; oturum süresi sınırlıdır |
| **Eğitim depolama** | **Google Drive** | Veri zip'leri, eğitim çıktıları (`runs`), ağırlıklar (`weights`) |
| Edge servis | **Python 3.11**, **FastAPI** (MJPEG endpoint), `httpx` | Dizüstü bilgisayarda, kamera başına bir süreç |
| Backend | **NestJS** (TypeScript) | REST API + Socket.IO gateway |
| Gerçek zamanlı iletişim | **Socket.IO** | Sadece olay bildirimleri ve metadata |
| ORM | **Prisma** | |
| Veritabanı | **PostgreSQL 16** | |
| Kimlik doğrulama | JWT (access token) + bcrypt | RBAC: Admin / Operator / Auditor |
| Zamanlanmış işler | `@nestjs/schedule` | Saklama süresi (retention) temizliği |
| Dosya depolama | Yerel disk (varsayılan), **MinIO** (opsiyonel) | Kanıt dosyaları |
| Frontend | **React + Vite + TypeScript** | |
| Frontend kütüphaneleri | `socket.io-client`, TanStack Query, Recharts, React Router | |
| Canlı görüntü | **MJPEG over HTTP** | Frontend `<img src="...">` ile gösterir |
| RTSP simülasyonu | **MediaMTX** + **ffmpeg** | |
| Konteyner | **Docker Compose** | PostgreSQL + backend + frontend (+ MinIO, MediaMTX) |
| Etiket kontrolü | CVAT veya Roboflow (opsiyonel) | Ön-etiket örnek kontrolü |

---

## 5. Sistem Mimarisi

### 5.1 Çalışma zamanı akışı

```mermaid
flowchart TD
    CAM[Kamera / RTSP<br/>CAM-01, CAM-02...] --> EDGE

    subgraph EDGE[Edge AI Servisi - Python, dizüstü, kamera başına 1 süreç]
        CAP[Kare okuma thread'i] --> RB[(RAM ring buffer<br/>son 3-5 sn)]
        CAP --> DET[YOLO26 tespit + ByteTrack]
        DET --> ASSOC[İlişkilendirme<br/>motor - rider - kafa - plaka]
        ASSOC --> TEMP[Temporal karar<br/>kayan pencere]
        TEMP -->|İhlal| OCRW[OCR worker<br/>PP-OCRv6 + uzlaşma]
        OCRW --> PKG[Kanıt paketi<br/>dosyalar + SHA-256]
        DET --> MJPEG[MJPEG endpoint<br/>işlenmiş görüntü]
    end

    PKG -->|HTTP POST multipart<br/>metadata + dosyalar| API

    subgraph BACKEND[Backend - NestJS]
        API[Ingest API] --> DB[(PostgreSQL)]
        API --> FS[(Kanıt deposu<br/>disk / MinIO)]
        API --> WS[Socket.IO Gateway]
        CRON[Retention job] --> DB
        CRON --> FS
    end

    WS -->|violation:new| FE
    MJPEG -->|img src| FE
    FE[Frontend Dashboard - React] -->|REST + JWT| API
```

### 5.2 Model geliştirme akışı (çalışma zamanından ayrı)

```mermaid
flowchart LR
    RAW[(Ham veri setleri<br/>dizüstü: datasets_raw/)] --> PREP[Veri hazırlama<br/>dizüstü: dönüştürme, kare örnekleme,<br/>ön-etiketleme, birleştirme]
    PREP --> ZIP[İşlenmiş YOLO veri seti<br/>helmet6_vN.zip]
    ZIP -->|yükleme| DRIVE[(Google Drive<br/>kask_ihlal/datasets)]
    DRIVE --> COLAB[Colab eğitim<br/>zip /content'e kopyalanır]
    COLAB -->|runs + ağırlıklar| DRIVE2[(Drive<br/>kask_ihlal/runs, weights)]
    DRIVE2 -->|best.pt indirilir| EDGEM[Dizüstü: models/<br/>edge servis kullanır]
```

### 5.3 Bileşenlerin sorumlulukları

| Bileşen | Nerede çalışır | Sorumluluk |
|---|---|---|
| **Edge AI servisi** | Dizüstü (RTX 3050) | Kamera okuma, tespit, takip, ilişkilendirme, karar, OCR, kanıt üretimi, MJPEG yayını. Görüntüyü kalıcı saklamaz |
| **Backend** | Docker (dizüstü) | Kanıt kabulü, veritabanı, yetkili dosya sunumu, kimlik doğrulama, RBAC, audit log, retention, gerçek zamanlı bildirim |
| **Frontend** | Docker / geliştirme sunucusu | Canlı izleme, bildirim, ihlal listesi/detayı, plaka arama, istatistik, yönetim ekranları |
| **PostgreSQL** | Docker | Kalıcı metadata |
| **Kanıt deposu** | Disk / MinIO | Fotoğraf, video, plaka kırpması dosyaları |
| **Veri hazırlama** | Dizüstü | Ham veriyi YOLO formatına dönüştürme, ön-etiketleme, paketleme |
| **Model eğitimi ve değerlendirme** | Google Colab | Eğitim, doğrulama, test metrikleri |
| **Eğitim depolama** | Google Drive | Veri zip'leri, eğitim çıktıları, ağırlıklar, raporlar |

### 5.4 Önemli mimari kurallar

- **Socket.IO ile görüntü gönderilmez.** Canlı görüntü MJPEG ile, olaylar Socket.IO ile taşınır.
- **Kanıt dosyaları JSON içinde base64 olarak gönderilmez.** Edge, dosyaları ve metadata'yı **multipart** olarak gönderir; backend dosyaları depoya yazar, veritabanına sadece yolları kaydeder.
- **Kare okuma ve inference ayrı thread'lerde** çalışır. İnference yetişemezse eski kareler atlanır.
- **OCR ana döngüyü bloklamaz**, ayrı bir worker'da (thread/process + kuyruk) çalışır.
- Edge backend'e ulaşamazsa paket yerel bir **outbox** klasörüne yazılır ve tekrar denenir.
- **Drive'a ham veri yüklenmez**; yalnızca işlenmiş, sıkıştırılmış veri paketleri yüklenir (bkz. 14.2).

---

## 6. Yapay Zeka Modülü (Edge AI)

### 6.1 Sınıflar

Tek bir YOLO modeli **6 sınıf** ile eğitilir:

| ID | Sınıf | Tanım | Kutu neyi kapsar |
|---|---|---|---|
| 0 | `motorcycle` | Motosiklet, scooter, moped | Aracın tamamı |
| 1 | `bicycle` | Bisiklet, elektrikli bisiklet | Aracın tamamı |
| 2 | `rider` | Motosiklet/bisiklet üzerindeki kişi | Kişinin tamamı |
| 3 | `helmet` | Kasklı kafa | **Sadece kafa + kask** |
| 4 | `no_helmet` | Kasksız kafa | **Sadece kafa** |
| 5 | `plate` | Plaka | Plakanın tamamı (iki satır birlikte) |

**Kaldırılan sınıflar:** Genel `person` (yayaları da yakalar) ve `head` (`no_helmet` ile çakışır).

> **Kural:** `helmet` ve `no_helmet` her zaman **kafa düzeyinde** kutudur. Farklı kaynaklardan gelen veride kutunun kafayı mı yoksa tüm kişiyi mi kapsadığı birleştirmeden önce kontrol edilir (bkz. 13.5).

### 6.2 Tespit ve takip

```python
boxes = model.predict(frame, conf=0.25, imgsz=1280, quantize=16)[0].boxes  # FP16
ids = tracker.update(boxes[motorcycle | bicycle])                          # ByteTrack, yalnızca araçlar
```

- Yalnızca `motorcycle` ve `bicycle` ByteTrack'e verilir ve track ID alır (karar 88). Karar birimi **araç track'idir**; araç kutusu takipçinin tahmini değil, dedektörün kutusudur. Takibi henüz kurulmamış araç o karede ilişkilendirmeye girmez.
- `rider`, `helmet`, `no_helmet` ve `plate` her karede dedektörden olduğu gibi (track ID'siz) alınır ve kare kare araca bağlanır (kafalar sık sık birbirini kapattığı için kişi bazlı takip güvenilir değildir; takipten geçirmek küçük ve hızlı kafaların çoğunu eliyordu).
- Dizüstü GPU'da (4 GB) `imgsz=1280` ile FPS yetersiz kalırsa `imgsz=640` veya ONNX/TensorRT FP16 dışa aktarımı kullanılır.

### 6.3 Hiyerarşik ilişkilendirme

Her karede şu bağlar kurulur:

```
Motorcycle #5
 ├── Rider, Rider                   (rider kutusu motor kutusuyla örtüşür)
 ├── Kafalar: [helmet 0.91], [no_helmet 0.88]
 └── Plate kutusu                    (motor kutusunun içinde)
```

**Kurallar:**

1. **Rider → araç:** Rider kutusunun motor kutusuyla örtüşmesi (IoU veya "motor kutusunun rider kutusu tarafından kapsanma oranı") eşiğin üstündeyse rider o araca bağlanır.
2. **Kafa → araç:** Kafa kutusunun merkezi, araca bağlı bir rider kutusunun içinde ve onun üst bölgesinde (rider yüksekliğinin üstten `head_rider_top_ratio` kadarlık kısmı, varsayılan 0.50) olmalıdır. Yedek kural **kafa düzeyinde** çalışır: araca bağlı hiçbir rider üzerinden atanamayan bir kafa (rider'ı tespit edilemeyen ya da rider'ı araca bağlanamayan yolcu dahil), merkezi bir motorun yukarı doğru genişletilmiş bölgesindeyse (`head_up_expand_ratio`, motor yüksekliğinin 1.5 katı) o motora atanır; motorun başka rider'ları olması bunu engellemez.
3. **Tekil atama:** Her kafa **yalnızca bir araca** atanır (en yüksek örtüşen / en yakın). Yan yana giden iki motorda aynı kafa iki kez sayılmaz.
4. **Plaka → araç:** Plaka kutusunun merkezi **tek bir** araç kutusunun içindeyse o araca atanır. Plaka kırpmaları track geçmişinde saklanır (OCR için en iyi kareler seçilir).
5. **Masum sürücüye plaka atanmasını önleme (karar 98):** Plaka merkezi aynı karede iki veya daha çok araç kutusunun içindeyse plakanın sahibi belirsizdir; o karede **hiçbir araca atanmaz**, kırpılmaz ve okunmaz. En yakın araç tahmin edilmez: yanlış kişiye ihlal yazmak, plakayı okuyamamaktan ağırdır. Plaka "görüldü" sayılır; başka karede okunamazsa durum `NO_PLATE` değil `UNREADABLE` olur ve plakayı görevli girer. Kural ülkeden bağımsızdır, eşiği yoktur.

### 6.4 Araç sınıfı oylaması (bisiklet / motosiklet ayrımı)

- Ayrım **plakaya göre değil, görüntüye göre** yapılır. Plaka yokluğu ayrı bir durumdur (bkz. 7.6).
- Aracın sınıfı **track boyunca çoğunluk oyu** ile belirlenir: karelerin `vehicle_class_ratio` (varsayılan %70) veya fazlası `motorcycle` ise araç motosiklettir.
- `bicycle` çoğunluktaysa araç bisiklettir: tespit edilir, gösterilir, **ihlal üretilmez**.
- Oylar belirsizse **ihlal üretilmez**. Emin olunmayan durumda sessiz kalmak, yanlış ihlal üretmekten iyidir.

### 6.5 Temporal karar mekanizması (kayan pencere)

Karar **motosiklet track'i** üzerinden verilir. Her kare için:

- `rider_count_t`: araca bağlı, güveni `head_count_conf` (varsayılan = `det_conf`, 0.25) veya üstü olan kafa sayısı (`helmet` + `no_helmet`)
- `no_helmet_count_t`: araca bağlı, güveni `head_count_conf` veya üstü olan `no_helmet` sayısı

**İhlal kuralı (varsayılan):**

```
Pencere = track'in son window_seconds saniyede görüldüğü kareler (t_şimdi − t < window_seconds)
n = penceredeki kare sayısı
Eğer:
  - pencerede no_helmet_count_t >= 1 olan kare sayısı >= max(min_frames, ⌈min_positive_ratio · n⌉)   VE
  - bu karelerdeki no_helmet güven ortalaması >= no_helmet_mean_conf_min (0.70)   VE
  - aracın sınıf oylaması = motorcycle
ise → HELMET_VIOLATION (bu track için bir kez)
```

- Pencere **saniye** cinsindendir (karar 57): kural kare hızından (`target_fps`, işleme hızı, düşen kareler) bağımsızdır. Pencerenin dolması beklenmez; `min_frames` tek kareden karar verilmesini önler.
- **Nihai değerler (karar 91):** `window_seconds` 0.45, `min_positive_ratio` 0.50, `min_frames` 3, `no_helmet_mean_conf_min` 0.70. 15 FPS'te pencereye 7 kare sığar ve ⌈0.50 · 7⌉ = 4 pozitif kare gerekir; kural ~4,4 FPS'e kadar tetiklenebilir. (Ara değerler 0.70 / 5 / 0.60 idi; ~8,9 FPS'in altında hiç tetiklenmiyordu.)
- Ortalama, her pozitif karedeki en yüksek `no_helmet` güveni üzerinden alınır.

- Sayım eşiği (`head_count_conf`) ile ortalama eşiği (`no_helmet_mean_conf_min`) **ayrı parametrelerdir**. Sayım da 0.60 ile yapılsaydı ortalama koşulu her zaman sağlanır ve anlamsızlaşırdı.

- **Tek ihlal kuralı:** Her track ID için ihlal **yalnızca bir kez** üretilir.
- **Tekrar önleme (karar 92):** Takip bir motosiklete kısa bir kopmadan sonra yeni ID verebilir. Yeni ihlalin izi, ihlali kaydedilmiş bir izin devamıysa kayıt açılmaz (olay, klip, OCR yok) ve o iz bir daha ihlal üretmez. Devam sayılması için, sonra başlayan izin ilk kutusu ile önce başlayanın o ana kadarki son kutusu arasında: süre ≤ `repeat_gap_seconds` (1.0), merkez uzaklığı / ortalama kutu yüksekliği ≤ `repeat_distance` (1.0), küçük / büyük kutu yüksekliği ≥ `repeat_size_ratio` (0.7); ayrıca iki iz hiçbir karede IoU < `repeat_same_iou` (0.5) olan ayrı kutular olarak görünmemiş olmalı (görünmüşse yan yana iki araçtır). Yalnızca karar anına kadarki kareler kullanılır.
- Kare kaçırma (araya araç girmesi, bulanıklık) tolerans dahilindedir.
- Dokümanlarda ve sunumda "yanlış alarmı sıfıra indirmek" değil, **"yanlış alarmı en aza indirmek"** ifadesi kullanılır ve bu ölçülerek raporlanır (bkz. 15).

### 6.6 Çok kişili motosiklet (sürücü + yolcular)

- Yeni sınıf gerekmez; kafa düzeyinde sınıflar bunu doğal olarak destekler.
- Soru "sürücü kasksız mı?" değil, **"bu motora ait kafalardan herhangi biri kasksız mı, kaç tanesi?"** sorusudur.
- **Kafa birleştirme (karar 93):** sayımdan önce her karede IoU ≥ `head_merge_iou` (0.5) olan kafa kutuları tek kafa sayılır; güveni yüksek kutu ve etiketi kalır. Birleştirme **yalnızca sayımda** kullanılır; ihlal kararı (pozitif kare, güven ortalaması) birleştirilmemiş kutularla verilir.
- **Kişi sayısı** = penceredeki birleştirilmiş kafa sayılarının **modu** (karar 93; eşitlikte büyük olan). Eskiden maksimumdu; fazla sayımın çoğu aynı kafanın iki kutusu ve yan motorun kafasıydı.
- **Kasksız sayısı** = pozitif karelerdeki birleştirilmiş `no_helmet` sayısının **modu**, en az 1. Kişi sayısı kasksız sayısından küçük olamaz.
- Sürücü görünmese bile, net görünen kasksız bir yolcu ihlal için yeterlidir.
- **Pozisyon tahmini (opsiyonel):** Kafaların konumuna göre "sürücü / yolcu" etiketi tahmin edilebilir; ihlal kararını etkilemez.

### 6.7 İhlal sonrası toplama (post-event)

İhlal kararı verildiğinde track hemen kapatılmaz: motor görüş alanında kaldıkça (veya `post_event_seconds` boyunca) plaka kırpmaları toplanmaya devam eder. Track kaybolunca veya süre dolunca OCR uzlaşması yapılır ve kanıt paketi tamamlanır.

### 6.8 MJPEG canlı yayın

- Edge servis işlenmiş kareleri `GET /stream/{camera_id}.mjpg` adresinden yayınlar.
- Gösterim örneği: `Rider - NO HELMET 94%` → `34 ABC 12`
- Yayın çözünürlüğü ve FPS düşürülebilir (örn. 960 px genişlik, 10 FPS).

### 6.9 Hız tahmini (opsiyonel Ar-Ge)

- Yol düzleminde gerçek mesafesi bilinen **4 referans nokta** ile homografi kurulur (`cv2.getPerspectiveTransform`).
- Motor kutusunun alt-orta noktası kuş bakışı düzleme dönüştürülür.
- Hız = gerçek dünyadaki yer değiştirme / zaman farkı (t1, t2, t3), birkaç ölçümün medyanı.
- Sonuç **"tahmini hız"** olarak gösterilir, ihlal kararına girmez.

---

## 7. Plaka Tanıma Hattı (OCR Pipeline)

### 7.1 Adımlar

```
Tam kare → Motosiklet kırpma → Plaka tespiti (YOLO 'plate')
→ Perspektif düzeltme → Görüntü iyileştirme
→ Satır satır okuma: iki sabit bant, PP-OCRv6 tanıma modeli   (ocr.read_mode: lines, karar 72)
   veya tüm kırpma: PP-OCRv6 tespit + tanıma → satır birleştirme   (ocr.read_mode: joint)
→ Format doğrulama + konuma göre düzeltme
→ Çoklu kare uzlaşması → Sonuç + plate_status
```

### 7.2 Kare seçimi

Track geçmişindeki en iyi **N** plaka kırpması (varsayılan 8) OCR'a gönderilir. Ölçütler: kutu büyüklüğü, tespit güveni, netlik (Laplacian varyansı). Sıralama puanı: plaka genişliği (px) × tespit güveni × log(1 + Laplacian varyansı) (karar 78).

### 7.3 Perspektif düzeltme ve iyileştirme

- Plaka kırpması dikdörtgene dönüştürülür (köşe tespiti + `warpPerspective`; köşe bulunamazsa kırpma olduğu gibi kullanılır).
- İyileştirme (karar 72; değerler `ocr.enhance`): genişlik `min_width`'ten (320 px) küçükse kübik büyütme, gri tonlama, CLAHE (clip 2.0, karo 4×4), keskinleştirme (unsharp, σ 1.0, miktar 0.5), sonra tekrar 3 kanal.

### 7.3a Satır satır okuma (varsayılan, karar 72)

- Türk motosiklet plakası iki satırlıdır: üstte il kodu + harfler, altta rakamlar (yönetmelik Md. 33–35, Ek-5; 240 × 150 mm).
- İyileştirilmiş kırpma tam genişlikte iki banda bölünür (`ocr.line_bands`, yükseklik payı): üst `[0.00, 0.56]`, alt `[0.44, 0.96]`.
- İki satır tek çağrıda yalnızca tanıma modeliyle (`PP-OCRv6_small_rec`) okunur; tespit modeli bu yolda kullanılmaz. Satır başına tek güven puanı vardır; satırın her karakterine bu puan verilir.
- Metin = üst satır + alt satır. Satır sınırı bilindiği için 7.5 düzeltmesinde bölgeler kesindir (üst satırın ilk 2 karakteri il kodu, kalanı harf; alt satırın tamamı rakam); uzunluk tahmini yapılmaz.
- `ocr.country_strip`: ülke şeridi için üst satırdan atılan sol pay (karar 97): `TR` 0, `IN` 0.14. Alt satır kesilmez; orada kaybolan ilk harf geçerli ama yanlış plaka üretir.
- Tüm kırpma modu (`joint`) karşılaştırma ve tek satırlı plakalar için kalır; o modda 7.4 ve 7.5'teki aday üretimi kullanılır.

### 7.4 İki satırlı plaka: satır birleştirme (tüm kırpma modu)

1. OCR'ın döndürdüğü metin kutuları dikey merkeze göre **yukarıdan aşağıya** sıralanır. Bir kutu, o satırdaki bir kutuyla **dikey örtüşmesi / küçük kutunun yüksekliği ≥ `ocr.line_overlap_min` (0.7)** ise aynı satıra girer (karar 70); eğik plakada iki satırın birleşmesi böylece önlenir.
2. Aynı satırdaki parçalar soldan sağa sıralanır.
3. Metinler birleştirilir, boşluk ve geçersiz karakterler temizlenir, büyük harfe çevrilir.

### 7.5 Format doğrulama ve konuma göre düzeltme

**Türk plaka formatı:** iki haneli il kodu (01–81), ardından:

| Harf sayısı | Rakam sayısı | Örnek |
|---|---|---|
| 1 | 4 veya 5 | 34 A 1234 |
| 2 | 3 veya 4 | 34 AB 123 |
| 3 | 2 veya 3 | 34 ABC 12 |

```regex
^(0[1-9]|[1-7][0-9]|80|81)([A-PR-VYZ]\d{4,5}|[A-PR-VYZ]{2}\d{3,4}|[A-PR-VYZ]{3}\d{2,3})$
```

(Türk harfleri resmi settir: A B C D E F G H I J K L M N O P R S T U V Y Z; **Q, W, X yoktur** (karar 76). Türkçe karakterler Ç, Ğ, İ, Ö, Ş, Ü de kullanılmaz.)

**Konuma göre karakter düzeltme:**

| Rakam bölgesinde görülürse | → | Harf bölgesinde görülürse | → |
|---|---|---|---|
| O, D, Q | 0 | 0, Q | O |
| I, L | 1 | 1 | I |
| Z | 2 | 2 | Z |
| S | 5 | 5 | S |
| G | 6 | 6 | G |
| B | 8 | 8 | B |

Harf bölgesinde W veya X kalırsa aday geçersizdir.

**Hindistan plaka formatı (`ocr.plate_format: IN`, karar 96):** format kamera ayarıdır; varsayılan `TR`'dir ve yukarıdaki kurallar geçerlidir. `IN` için: eyalet kodu (bilinen 2 harfli kodlar), 2 haneli bölge kodu (01–99), 1–2 seri harfi (I ve O yok), 4 rakam; örnek `TS 17 C 3932`. Üç harfli seri otomatik okunmaz (karar 98): fazladan okunan bir işaret geçerli görünen yanlış plaka üretiyordu (`TS15FH2422` → `TS15FTH2422`). Görevli üç harfli plakayı elle girebilir.

```regex
^(AP|TS|KA|…)(0[1-9]|[1-9][0-9])[A-HJ-NP-Z]{1,3}[0-9]{4}$
```

- İki satırlı plakada üst satır en az eyalet + bölge kodunu, alt satır en az 4 rakamı içerir; seri harfleri iki satırdan birinde veya ikisinde olabilir (`TS17` / `C3932`, `TS07G` / `Z0195`).
- Benzer karakter tablosu aynıdır. Seri bölgesinde 0 veya 1 görülürse O/I geçersiz olduğu için aday üretilmez; başka harf tahmin edilmez.
- Kapsam dışı: BH serisi, tek haneli Delhi bölge kodu, 4 haneden kısa yazılan numara.
- Uzlaşma (7.6) ve eşikler iki formatta aynıdır.

Satır satır okumada (7.3a) bölgeler satırlardan bilinir. Tüm kırpma modunda harf/rakam sınırı belirsizse olası düzeltmeler üretilir; **regex'e uyan ve toplam güveni en yüksek** aday seçilir (eşitlikte daha az düzeltme, sonra alfabetik sıra).

### 7.6 Çoklu kare uzlaşması (karakter bazlı) ve plaka durumu

1. Her karenin düzeltilmiş okuması ve karakter güvenleri alınır. Sıra 7.1'deki gibidir: **önce konuma göre düzeltme (7.5), sonra uzlaşma**.
2. Okumalar uzunluğa göre gruplanır; **en çok desteklenen uzunluk** seçilir.
3. Her pozisyon için aday karakterlerin güvenleri toplanır; en yüksek toplamlı karakter kazanır.
4. Sonuç regex ile tekrar doğrulanır.
5. Uzlaşma güveni = pozisyonlardaki kazanan oy oranlarının ortalaması (oy oranı = kazanan karakterin güven toplamı / o pozisyondaki tüm güvenlerin toplamı).
6. Uzlaşma güveni yalnızca okumaların birbirine uyumunu ölçer. Bu yüzden ayrıca her pozisyonda kazanan karakterin OCR güveni (onu okuyan karelerdeki güvenlerinin ortalaması) `char_conf_min` (**0.95**, karar 94; PaddleOCR satır başına güven verdiği için pratikte satır güveni) veya üstü olmalıdır.
7. Uzlaşma sonucunu **kendi düzeltilmiş okumasıyla aynen veren** okuma sayısı en az `min_agreeing_reads` (**2**, karar 73, 94) olmalıdır; her kareden tek okuma sayılır. Tek kareden okunan veya farklı okumaların parçalarından oluşan bir plaka böylece `READ` sayılmaz. Gerçek Türk motosiklet plakasında ölçüm yapılamadığı için temkinli eşik seçildi (karar 94).

```
Kare 1: 34ABC12  (0.91)
Kare 2: 34ARC12  (0.62)   → harf bölgesinde gerçek karışma (B/R); 7.5 düzeltmesi bunu değiştirmez
Kare 3: 34ABC12  (0.88)
4. karakter: B = 0.91 + 0.88 = 1.79, R = 0.62 → oy oranı 1.79 / 2.41 ≈ 0.74
Diğer 6 karakter: oy oranı 1.00
Sonuç : 34ABC12  (uzlaşma güveni: (6 × 1.00 + 0.74) / 7 ≈ 0.96)
```

(Örnekte basitlik için her karakterin güveni okumanın güvenine eşit alınmıştır; gerçekte OCR'ın karakter bazlı güvenleri kullanılır.) Örnek yalnızca uzlaşma güvenini gösterir: karar 94 eşikleriyle bu plaka `READ` olmaz, çünkü örneğin ilk karakterin kazanan güveni (0.91 + 0.62 + 0.88) / 3 ≈ 0.80 < 0.95 (aynı karakteri okuyan zayıf bir kare ortalamayı düşürür).

| `plate_status` | Anlamı | Davranış |
|---|---|---|
| `READ` | Plaka bulundu, uzlaşma başarılı, uzlaşma güveni ≥ `consensus_conf_min`, kazanan karakterlerin **her biri** ≥ `char_conf_min` ve en az `min_agreeing_reads` okuma sonucu aynen veriyor | İhlal kaydedilir, plaka **OCR önerisi** olarak gelir; görevli kırpmaya bakıp onaylar veya düzeltir |
| `UNREADABLE` | Plaka kutusu bulundu ama OCR güvenli sonuca ulaşamadı | İhlal kaydedilir, öneri yok; görevli plakayı kanıttan **kendisi girer** veya "plaka tespit edilemedi" der |
| `NO_PLATE` | Penceredeki hiçbir karede plaka kutusu bulunamadı | `UNREADABLE` ile aynı |

Sistem hiçbir zaman olmayan veya okunamayan bir plakayı tahminle doldurmaz. `plate_status` edge'in (OCR'ın) sonucudur; ihlalin kesinleşmesi ise ayrı bir alan olan görevli incelemesine (`review_status`) bağlıdır: **hiçbir ihlal görevli onayı olmadan kesinleşmez** (karar 74). Her ihlal `PENDING` gelir; görevli `CONFIRMED` (kesin plakayla), `PLATE_UNIDENTIFIED` (ihlal var, plaka okunamıyor; karar 79) veya `REJECTED` (ihlal değil) der. OCR önerisi (`plate_text`) inceleme sırasında değişmez; görevlinin onayladığı plaka ayrı tutulur (`confirmed_plate`, kaynağı `plate_source`; 10).

### 7.7 OCR çalışma yeri

- Edge'de PP-OCRv6 varsayılan olarak **CPU** üzerinde çalışır. OCR yalnızca ihlal üreten track'ler için ve az sayıda kırpma üzerinde çalıştığından CPU yeterlidir; 4 GB VRAM YOLO'ya bırakılır ve PaddlePaddle–CUDA uyumluluk sorunları önlenir.
- OCR tanıma modelinin ince ayarı (opsiyonel) Colab'da yapılır.

---

## 8. Olay ve Kanıt Yönetimi

### 8.1 RAM ring buffer (kısa video)

- Edge servis son `buffer_seconds` (varsayılan 4 sn) karelerini **yalnızca bellekte** tutar (`collections.deque(maxlen=fps*buffer_seconds)`). **Diske hiçbir şey yazılmaz.**
- İhlal olduğunda tampondaki kareler + ihlal sonrası `post_event_seconds` (varsayılan 2 sn) kare birleştirilerek kısa video (`.mp4`, H.264) oluşturulur.
- Paketleme sırası bekleyen ihlallerin kareleri yine **yalnızca RAM'de**, JPEG olarak sıkıştırılmış tutulur (1440p ham kare 11 MB, JPEG ~0,7 MB); art arda ihlallerde bellek taşmaz (karar 90).

### 8.2 Kanıt paketi içeriği

| Dosya | Açıklama |
|---|---|
| `original.jpg` | İhlal anının ham karesi |
| `annotated.jpg` | Kutular ve etiketler çizili analiz görüntüsü (her kasksız kafa ayrı işaretli) |
| `plate.jpg` | En iyi plaka kırpması (varsa) |
| `clip.mp4` | Olay öncesi + sonrası kısa video |
| `manifest.json` | Paket metadata'sı + her dosyanın SHA-256 hash'i |

### 8.3 Metadata örneği (`manifest.json`)

```json
{
  "event_id": "c3f1a7e2-9b1d-4c2e-a0f4-5d8e7b6a1c90",
  "violation_type": "HELMET",
  "camera_id": "CAM-01",
  "occurred_at": "2026-11-25T14:32:07.412+03:00",
  "track_id": 42,
  "vehicle_class": "motorcycle",
  "vehicle_class_ratio": 0.92,
  "rider_count": 2,
  "violator_count": 1,
  "heads": [
    { "label": "helmet",    "conf": 0.91, "bbox": [812, 402, 858, 451], "position": "driver" },
    { "label": "no_helmet", "conf": 0.88, "bbox": [842, 380, 885, 428], "position": "passenger" }
  ],
  "decision": { "window": 7, "positive_frames": 6, "mean_conf": 0.86 },
  "plate": {
    "status": "READ",
    "text": "34ABC12",
    "consensus_conf": 0.96,
    "reads": [
      { "text": "34ABC12", "conf": 0.91 },
      { "text": "34ARC12", "conf": 0.62 },
      { "text": "34ABC12", "conf": 0.88 }
    ]
  },
  "speed_kmh_estimate": null,
  "model": { "detector": "yolo26s-helmet6-v2", "ocr": "PP-OCRv6_small" },
  "files": [
    { "name": "original.jpg",  "sha256": "…" },
    { "name": "annotated.jpg", "sha256": "…" },
    { "name": "plate.jpg",     "sha256": "…" },
    { "name": "clip.mp4",      "sha256": "…" }
  ]
}
```

### 8.4 Edge → Backend iletimi

- `POST /api/v1/ingest/violations` — `multipart/form-data` (`manifest` alanı JSON + dosyalar).
- Kimlik doğrulama: kameraya ait **API anahtarı** (`X-Camera-Key` header).
- Backend hash'leri yeniden hesaplayıp manifest ile karşılaştırır; uyuşmazlıkta isteği reddeder.
- `event_id` idempotency anahtarıdır: aynı paket iki kez gelirse ikinci kayıt oluşturulmaz.
- Backend erişilemezse paket `outbox/` klasörüne yazılır ve artan aralıklarla tekrar denenir.

**Dosya güvenliği (ingest):**

| Multipart alanı | Manifest adı | Tür | Zorunlu | Boyut sınırı (18.4) | İçerik kontrolü |
|---|---|---|---|---|---|
| `manifest` | — | JSON metni | Evet | `INGEST_MAX_MANIFEST_BYTES` | Geçerli JSON + şema doğrulaması |
| `original` | `original.jpg` | JPEG | Evet | `INGEST_MAX_IMAGE_BYTES` | JPEG imzası (`FF D8 FF`) |
| `annotated` | `annotated.jpg` | JPEG | Evet | `INGEST_MAX_IMAGE_BYTES` | JPEG imzası |
| `plate` | `plate.jpg` | JPEG | Hayır (plaka kırpması varsa) | `INGEST_MAX_IMAGE_BYTES` | JPEG imzası |
| `clip` | `clip.mp4` | MP4 | Evet | `INGEST_MAX_CLIP_BYTES` | MP4 imzası (`ftyp` kutusu) |

- Tür, istemcinin bildirdiği `Content-Type` ile değil, **dosyanın ilk baytlarıyla** doğrulanır; uymayan, fazla, eksik veya sınırı aşan dosya isteği reddeder.
- Manifest'teki `files` listesi gönderilen dosyalarla birebir eşleşmelidir; her dosyanın SHA-256'sı yeniden hesaplanır.
- Dosyalar **sunucunun ürettiği adlarla** saklanır (`<kamera>/<yıl>/<ay>/<gün>/<event_id>/<tür>.<uzantı>`); istemciden gelen dosya adı hiçbir zaman yol olarak kullanılmaz.
- Manifest'teki `camera_id`, API anahtarının ait olduğu kamerayla aynı olmalıdır.

### 8.5 Genişletilebilir ihlal altyapısı

```python
class ViolationRule(ABC):
    violation_type: str
    def update(self, track_state, frame_ctx) -> RuleResult | None: ...
```

- `HelmetRule` gerçeklenir. `WrongDirectionRule`, `RedLightRule`, `StopLineRule` yalnızca arayüz düzeyinde öngörülür.
- Veritabanında `violation_type` ve kurala özel veri için `details JSONB` alanı bulunur.
- Kamera konfigürasyonu kural bazlı bölgeleri (ROI, çizgi, yön vektörü) tutabilecek şekilde tasarlanır.

---

## 9. Backend (NestJS)

### 9.1 Modüller

| Modül | Görev |
|---|---|
| `AuthModule` | Giriş, JWT, bcrypt, guard'lar |
| `UsersModule` | Kullanıcı CRUD (Admin) |
| `CamerasModule` | Kamera kayıtları, API anahtarı üretimi, kamera durumu |
| `IngestModule` | Edge'den gelen kanıt paketlerini alma, doğrulama, kaydetme |
| `ViolationsModule` | Listeleme, filtreleme, detay, görevli incelemesi (inceleme kuyruğu), soft delete |
| `EvidenceModule` | Kanıt dosyalarını **yetki kontrolüyle** sunma, hash doğrulama |
| `SearchModule` | Plaka arama |
| `StatsModule` | Dashboard istatistikleri |
| `AuditModule` | Audit log yazma ve okuma |
| `RealtimeModule` | Socket.IO gateway |
| `RetentionModule` | Saklama süresi dolan kayıt ve dosyaların zamanlanmış temizliği |

### 9.2 Rol bazlı erişim (RBAC)

| İşlem | Admin | Operator | Auditor |
|---|:---:|:---:|:---:|
| Canlı izleme | ✓ | ✓ | – |
| İhlal listesi ve detayı | ✓ | ✓ | – |
| Kanıt dosyalarını görüntüleme | ✓ | ✓ | – |
| Plaka arama | ✓ | ✓ | – |
| İstatistikler | ✓ | ✓ | ✓ |
| Görevli incelemesi (onay, plaka düzeltme/girme, plaka tespit edilemedi, red; karar 80) | ✓ | ✓ | – |
| İhlal düzenleme / silme (soft delete) | ✓ | – | – |
| Kamera ve kullanıcı yönetimi | ✓ | – | – |
| Audit log okuma | ✓ | – | ✓ |

### 9.3 REST API

| Metot | Yol | Rol | Açıklama |
|---|---|---|---|
| POST | `/api/v1/auth/login` | – | Giriş, JWT döner. Aynı IP'den `LOGIN_RATE_LIMIT_WINDOW_SECONDS` içinde `LOGIN_RATE_LIMIT_MAX` denemeden fazlası **429** döner ve audit'e yazılır |
| GET | `/api/v1/auth/me` | Hepsi | Oturumdaki kullanıcı |
| POST | `/api/v1/ingest/violations` | Kamera anahtarı | Kanıt paketi alma |
| POST | `/api/v1/ingest/heartbeat` | Kamera anahtarı | Canlılık sinyali + saatlik sayaçlar |
| GET | `/api/v1/violations` | Admin, Operator | Filtreli liste, sayfalama; `plate` filtresi yalnızca onaylı plakada; `reviewStatus=PENDING&order=asc` inceleme kuyruğu (en eski önce) |
| GET | `/api/v1/violations/:id` | Admin, Operator | Detay (kişiler, OCR okumaları, dosyalar) |
| PATCH | `/api/v1/violations/:id/review` | Admin, Operator | Görevli incelemesi: `decision` = `CONFIRMED` / `PLATE_UNIDENTIFIED` / `REJECTED`, `plateText` (yalnızca `CONFIRMED`; verilmezse `READ` önerisi, öneri yoksa zorunlu; Türk formatı denetlenir), `note`. OCR önerisi değişmez; sonuç `confirmed_plate` + `plate_source` olarak yazılır ve audit'e (öneri, kesin plaka, kaynak, kullanıcı) kaydedilir |
| DELETE | `/api/v1/violations/:id` | Admin | Soft delete (gerekçe zorunlu) |
| GET | `/api/v1/evidence/:fileId` | Admin, Operator | Dosya sunma (erişim audit log'a yazılır) |
| GET | `/api/v1/evidence/:fileId/verify` | Admin, Auditor | Hash doğrulama |
| GET | `/api/v1/search/plates?q=34ABC12` | Admin, Operator | Plakanın geçmiş ihlalleri; yalnızca `CONFIRMED` ihlallerin onaylı plakasında arar (karar 81) |
| GET | `/api/v1/stats/summary` | Hepsi | Resmî ihlal sayısı (`CONFIRMED` + `PLATE_UNIDENTIFIED`), tespit edilen / bekleyen / reddedilen / plakası tespit edilemeyen, motosiklet sayısı, ihlal oranı (onaylı ihlal / motosiklet), OCR okuma oranı (`READ` / tespit) ve OCR kabul oranı (aynen onaylanan öneri / incelenmiş `READ`) |
| GET | `/api/v1/stats/by-hour` | Hepsi | Saatlere göre ihlal dağılımı |
| GET | `/api/v1/stats/by-camera` | Hepsi | Kameralara göre dağılım |
| GET/POST/PATCH | `/api/v1/cameras` | Admin | Kamera yönetimi (`plateFormat`: `TR` varsayılan, `IN`; karar 96) |
| GET | `/api/v1/cameras/live` | Admin, Operator | Canlı izleme ve filtreler için salt okunur kamera listesi (`id`, `name`, `location`, `streamUrl`, `status`, `lastSeenAt`) |
| GET/POST/PATCH | `/api/v1/users` | Admin | Kullanıcı yönetimi |
| GET | `/api/v1/audit-logs` | Admin, Auditor | Audit log listesi |

### 9.4 Socket.IO olayları

Bağlantı JWT ile doğrulanır. İstemciler kamera odalarına (`camera:CAM-01`) veya genel odaya katılır.

| Olay | Yön | İçerik |
|---|---|---|
| `violation:new` | Sunucu → İstemci | İhlal özeti (id, kamera, zaman, OCR önerisi, plate_status, review_status, rider/violator sayısı, küçük resim URL'si) |
| `violation:updated` | Sunucu → İstemci | İnceleme sonucu (review_status, onaylı plaka) veya silme |
| `camera:status` | Sunucu → İstemci | Kamera çevrimiçi/çevrimdışı, FPS |
| `stats:tick` | Sunucu → İstemci | Periyodik özet sayaçlar (opsiyonel) |

### 9.5 Soft delete ve audit log

- Silme fiziksel değildir: `deleted_at`, `deleted_by`, `delete_reason` doldurulur, kayıt arayüzde gizlenir.
- Audit log'a yazılan işlemler: giriş/başarısız giriş, ihlal görüntüleme, kanıt erişimi, inceleme, düzenleme, soft delete, kullanıcı/kamera değişiklikleri, retention temizliği.
- Audit log **yalnızca eklemelidir**. Veritabanı düzeyinde iki katmanla korunur: (1) en az yetki — uygulama tabloların sahibi olmayan ayrı bir kullanıcıyla bağlanır (`DATABASE_URL`); bu kullanıcının `audit_logs` üzerinde yalnızca `INSERT` ve `SELECT` yetkisi vardır (`UPDATE`, `DELETE`, `TRUNCATE`, `ALTER` yok). Tabloların sahibi (`MIGRATION_DATABASE_URL`) yalnızca migration ve test sıfırlaması için kullanılır. (2) `UPDATE`/`DELETE` satırlarını reddeden tetikleyici.

### 9.6 Saklama süresi (retention)

- `RETENTION_DAYS` (varsayılan 30) süresini aşan ihlallerin kanıt dosyaları silinir; metadata konfigürasyona göre anonimleştirilir veya silinir.
- Temizlik her gece zamanlanmış görevle çalışır ve audit log'a yazılır.

---

## 10. Veritabanı Şeması (PostgreSQL)

```sql
users (
  id UUID PK, email TEXT UNIQUE, password_hash TEXT,
  full_name TEXT, role TEXT CHECK (role IN ('ADMIN','OPERATOR','AUDITOR')),
  is_active BOOLEAN, created_at TIMESTAMPTZ
)

cameras (
  id TEXT PK,                 -- 'CAM-01'
  name TEXT, location TEXT,   -- 'Ana Yol', 'Kavşak', 'Giriş'
  stream_url TEXT,            -- MJPEG adresi
  api_key_hash TEXT,
  config JSONB,               -- ROI, homografi noktaları vb.
  plate_format ENUM('TR','IN') DEFAULT 'TR',  -- plaka kuralının ülkesi; edge'deki ocr.plate_format ile aynı olmalı (karar 96)
  last_seen_at TIMESTAMPTZ, status TEXT
)

violations (
  id UUID PK,                 -- edge event_id (idempotency)
  camera_id TEXT FK -> cameras,
  violation_type TEXT,        -- 'HELMET'
  occurred_at TIMESTAMPTZ,
  track_id INT,
  rider_count SMALLINT, violator_count SMALLINT,
  decision_conf REAL,
  plate_text TEXT NULL,       -- OCR önerisi (yalnızca READ), normalize: '34ABC12'; inceleme değiştirmez
  plate_status TEXT CHECK (plate_status IN ('READ','UNREADABLE','NO_PLATE')),
  plate_conf REAL NULL,
  review_status TEXT CHECK (review_status IN ('PENDING','CONFIRMED','PLATE_UNIDENTIFIED','REJECTED')),
                              -- her ihlal PENDING gelir (karar 74); 'NONE' artık yazılmaz
  confirmed_plate TEXT NULL,  -- görevlinin onayladığı plaka; aranabilen tek plaka (karar 81)
  plate_source TEXT NULL CHECK (plate_source IN ('OCR_ACCEPTED','OFFICER_CORRECTED','OFFICER_ENTERED')),
  reviewed_by UUID NULL, reviewed_at TIMESTAMPTZ NULL, review_note TEXT NULL,
  speed_kmh_estimate REAL NULL,
  details JSONB,
  created_at TIMESTAMPTZ,
  deleted_at TIMESTAMPTZ NULL, deleted_by UUID NULL, delete_reason TEXT NULL
)
INDEX ON violations (plate_text);
INDEX ON violations (confirmed_plate);
INDEX ON violations (review_status, occurred_at);
INDEX ON violations (occurred_at);
INDEX ON violations (camera_id, occurred_at);

violation_riders (
  id UUID PK, violation_id UUID FK,
  label TEXT CHECK (label IN ('helmet','no_helmet')),
  conf REAL, bbox INT[4], position TEXT NULL   -- 'driver' | 'passenger' | NULL
)

ocr_reads (
  id UUID PK, violation_id UUID FK,
  frame_index INT, raw_text TEXT, corrected_text TEXT, conf REAL
)

evidence_files (
  id UUID PK, violation_id UUID FK,
  kind TEXT CHECK (kind IN ('ORIGINAL','ANNOTATED','PLATE','CLIP','MANIFEST')),
  storage_path TEXT, mime_type TEXT, size_bytes BIGINT,
  sha256 CHAR(64), created_at TIMESTAMPTZ, purged_at TIMESTAMPTZ NULL
)

-- Sadece sayı tutar; görüntü ve plaka içermez
traffic_counts (
  camera_id TEXT FK, bucket_start TIMESTAMPTZ,   -- 1 saatlik dilimler
  motorcycle_count INT, bicycle_count INT,
  PRIMARY KEY (camera_id, bucket_start)
)

audit_logs (
  id BIGSERIAL PK, at TIMESTAMPTZ, user_id UUID NULL,
  actor_type TEXT,            -- 'USER' | 'CAMERA' | 'SYSTEM'
  action TEXT, entity_type TEXT, entity_id TEXT, ip TEXT, details JSONB
)
```

> `traffic_counts`, "günlük motosiklet sayısı" ve "ihlal oranı" istatistikleri içindir; yalnızca sayı tuttuğu için gizlilik ilkesiyle çelişmez. Edge servis sayaçları heartbeat ile gönderir.

---

## 11. Frontend (Dashboard)

### 11.1 Sayfalar

| Sayfa | İçerik | Rol |
|---|---|---|
| **Giriş** | E-posta + parola | – |
| **Canlı Monitör** | Kamera seçimi, MJPEG görüntü (`<img src={streamUrl}>`), kamera durumu, son ihlaller şeridi (inceleme durumu sekmeleri: Bekleyen, Onaylanan, Plaka tespit edilemedi, Reddedilen; açılışta Bekleyen; karar 101). `DEMO_MODE` açıkken demo paneli: durum (Çalışıyor/Durdu), geri sayım; **Canlı demoyu başlat** yalnızca Admin'de (karar 100) | Admin, Operator |
| **İhlaller** | Filtreli tablo (tarih, kamera, plaka durumu, inceleme durumu, sıra), sayfalama; **İnceleme kuyruğu** düğmesi (bekleyenler, en eski önce). Son filtre, sayfa ve sıra kullanıcı ve sekme başına saklanır; menüden dönünce geri gelir, adresteki filtre önceliklidir; **Filtreleri temizle** ve çıkış sıfırlar (karar 99) | Admin, Operator |
| **İhlal Detayı** | Orijinal/analiz görüntüsü, plaka kırpması, video, kişi listesi, OCR okumaları ve uzlaşma sonucu, hash doğrulama, silme. Bekleyen ihlalde üstte inceleme paneli: büyük plaka kırpması, plaka alanı (yalnızca `READ` önerisiyle dolu gelir), **İhlali onayla / Plaka tespit edilemedi / Reddet** + not | Admin, Operator |
| **Plaka Arama** | Onaylı plaka → geçmiş ihlaller | Admin, Operator |
| **İstatistikler** | Günlük motosiklet sayısı, onaylı ihlal sayısı ve oranı, bekleyen/reddedilen/plakası tespit edilemeyen, OCR okuma ve kabul oranı, saatlere göre ihlal, kameralara göre dağılım (grafikler yalnızca onaylı ihlaller) | Hepsi |
| **Kameralar** | Kamera ekleme/düzenleme, API anahtarı | Admin |
| **Kullanıcılar** | Kullanıcı ve rol yönetimi | Admin |
| **Audit Log** | Filtreli log listesi | Admin, Auditor |

### 11.2 Gerçek zamanlı davranış

- `violation:new` geldiğinde sayfa yenilenmeden **toast bildirimi** gösterilir, açık listeler güncellenir.
- İncelenmemiş (`PENDING`) her ihlal "Manuel inceleme gerekli" rozetiyle gösterilir (karar 74).
- Onaylanmamış plaka **"OCR önerisi"** etiketiyle ve onaylı plakadan görsel olarak ayrı (kesikli çerçeve) gösterilir (karar 81).
- Bildirim örneği: `CAM-01 · 2 kişi, 1 kasksız · OCR önerisi: 34 ABC 12`

### 11.3 Plaka gösterimi

Veritabanında plaka boşluksuz tutulur (`34ABC12`); arayüzde gruplar arasına boşluk eklenir (`34 ABC 12`). Arama girişi aynı şekilde normalize edilir.

---

## 12. Gizlilik ve Kanıt Bütünlüğü

| İlke | Uygulama |
|---|---|
| **Sürekli kayıt yok** | Kareler yalnızca bellekte işlenir; ihlal yoksa diske yazılmaz |
| **Sadece ihlal anı saklanır** | Ring buffer + ihlal sonrası kareler yalnızca ihlalde kanıt olarak yazılır |
| **Plaka arama sadece ihlallerde** | Geçişler saklanmadığı için arama yalnızca **geçmiş ihlalleri** listeler; yalnızca görevlinin onayladığı plakada aranır, onaysız OCR önerisi başka birinin plakası olabileceği için aranmaz (karar 81) |
| **Görevli onayı** | Hiçbir ihlal görevli onayı olmadan kesinleşmez; OCR yalnızca öneri verir (karar 74) |
| **Geçiş istatistiği anonim** | `traffic_counts` yalnızca sayı tutar |
| **Kanıt bütünlüğü** | SHA-256 hash edge'de hesaplanır, backend'de doğrulanır ve saklanır |
| **Değiştirilemez iz** | Soft delete + yalnızca eklemeli audit log (uygulama veritabanı kullanıcısı audit log'u değiştiremez, silemez, boşaltamaz; 9.5) |
| **Erişim kontrolü** | Kanıt dosyaları JWT + rol kontrolüyle **yalnızca** `GET /api/v1/evidence/:fileId` üzerinden sunulur, her erişim loglanır. Kanıt deposu hiçbir şekilde statik olarak (dosya sunucusu, statik klasör, doğrudan URL) yayınlanmaz |
| **Saklama süresi** | Konfigüre edilebilir retention ile otomatik temizlik |
| **Yüz bulanıklaştırma** | Bu aşamada **yok** (bilinçli karar) |
| **Eğitim verisi** | Kamu veri setleri lisanslarına uygun kullanılır; Drive klasörü paylaşıma açılmaz |

---

## 13. Veri Setleri ve Veri Hazırlama

### 13.1 Genel strateji

- Kendi video çekimi **yapılmaz**.
- Ham veri **dizüstü bilgisayarda** (`datasets_raw/`) tutulur ve orada işlenir. Drive'a yalnızca **işlenmiş ve sıkıştırılmış** paketler yüklenir.
- Sistem birden fazla aşamadan oluşur; **her veri seti belirli bir aşamaya hizmet eder**:

| Aşama | Öğrenilen / ölçülen | Veri setleri |
|---|---|---|
| Kask + araç tespiti (6 sınıf) | `motorcycle`, `rider`, `helmet`, `no_helmet`, `plate` | **RideSafe-400 (ana)**, Roboflow setleri |
| Bisiklet ayrımı | `bicycle` | COCO alt kümesi + COCO modeliyle ön-etiketleme |
| Plaka tespiti + OCR | İki satırlı plaka bulma/okuma | RodoSol-ALPR, sentetik Türk motosiklet plakası |
| Sistem seviyesi karar | Kayan pencere, kişi sayısı, kasksız sayısı | HELMET (Myanmar), RideSafe-400 test videoları |

### 13.2 Veri seti durumu ve rolleri

Ham veri yerleşimi (dizüstü, proje kökü):

```
datasets_raw/
├── ridesafe400/      # RideSafe-400: tüm etiket zip'leri + videoset1 videoları
├── roboflow/         # Roboflow kask + plaka setleri (YOLO formatı)
├── coco_subset/      # COCO 2017: bicycle + motorcycle içeren görüntüler
├── helmet_mm/        # HELMET (Myanmar): yalnızca part 4 (part_4.zip) + annotation.zip
├── RodoSol/          # RodoSol-ALPR
└── tr_plates_250/    # Turkish License Plate 250 (yalnızca OCR testi)
```

| Veri seti | Durum | Rol | Not |
|---|---|---|---|
| **RideSafe-400** | Etiketler (4 videoset) + videoset1 ve videoset2 videoları indirildi. v1: videoset1; **v2: videoset1 + videoset2** (karar 59) | **Ana eğitim verisi** + çok kişili motor kontrolü | Resmi video→bölme listesi yok; bölme video bazında kendimiz yapılır (bkz. a). Diğer videosetler gerekirse sonra indirilir ve aynı script'le eklenir |
| **Roboflow setleri** | İndirildi | **Değerlendirildi, reddedildi** (karar 61) | Yapay gürültü/mozaik/döndürme, farklı kutu tanımı, eksik etiket |
| **COCO alt kümesi** | İndirildi | `bicycle` | Yalnızca üzerinde kimse olmayan bisiklet görüntüleri (karar 62); ön-etiketleme yok |
| **HELMET (Myanmar)** | Kısmi: **yalnızca part 4** (140 klip; diğer parçalar bozuk/eksik olduğu için silindi) | **Sadece değerlendirme** | Eğitime girmez |
| **RodoSol-ALPR** | Zip indirildi, sağlam, açılmadı: 20.000 görüntü + etiket (`cars-br`, `cars-me`, `motorcycles-br`, `motorcycles-me`, her biri 5.000) ve `split.txt` | Plaka tespiti + iki satır OCR testi | Türk formatı değil |
| **Turkish License Plate 250** | İndirildi (2026-12-17) | **Yalnızca bağımsız OCR testi** (karar 67) | 250 gerçek Türkiye otomobil plakası, tek satır; bkz. g) |
| **Sentetik TR plaka** | Üretilecek | Türk formatında OCR testi / ince ayar | Script ile |
| EdgeVision (Mendeley) | Opsiyonel, indirilmedi | Ek kask verisi | İhtiyaç olursa |
| Roboflow "Triple Ride Detection" | Opsiyonel, indirilmedi | Ek çok kişili motor örneği | İhtiyaç olursa |
| AI City Track 5 | Erişim yok | Kullanılmıyor | Serbest erişimden kaldırıldı |
| Kaggle HelmetViolations | — | Kullanılmıyor | Yukarıdan (top-view) çekim |

#### a) RideSafe-400 — ana eğitim verisi

- **Kaynak:** Hugging Face `6619-yogesh/RideSafe-400` (DashCop, WACV 2025). Lisans **CC BY-NC-SA** (ticari olmayan kullanım; raporda atıf yapılır).
- **İçerik:** Dashcam ile çekilmiş 400 video (her biri ~60–72 sn), toplam ~37,8 GB. 4 videoset; her biri iki video zip'i ve bir XML etiket zip'i.
- **Etiket formatı:** CVAT for Video 1.1 XML. Etiketler: `rider`, `motorcycle`, `helmet`, `no-helmet`, `license plate`. Ayrıca rider ve motosiklet için poligon (polyline) maskeleri var — **kullanılmaz**.
- **Rider–motor ilişkisi:** Rider'ın `association_id` değeri motosikletin `motor_track_id` değerine eşitse rider o motora aittir. Bu bilgi kişi sayısı ve çok kişili motor mantığının doğrulanmasında **gerçek etiket** olarak kullanılır.
- **Resmi bölme:** README'de yalnızca sayılar var (300 eğitim / 50 doğrulama / 50 test video); hangi videonun hangi bölmede olduğunu gösteren liste **yoktur** (`vids_names_videosetX.txt` yalnızca video adlarını içerir).
- **Kullanılan bölme (v1; v2 için bkz. 13.4):** videoset1'in 100 videosu **video bazında** %70 eğitim / %15 doğrulama / %15 test olarak, sabit seed (0) ile bölünür. Liste tekrarlanabilirlik için `ml/configs/ridesafe_split.json` dosyasına kaydedilir. Diğer videosetlerin videoları ileride indirilirse aynı script ile, mevcut atamalar değişmeden eklenir.
- **Kontrol edilecekler (ilk iş):**
  1. `helmet` / `no-helmet` kutuları **sadece kafayı mı** kapsıyor? (Bizim tanımımız kafa düzeyi.) Kişinin tamamını kapsıyorsa bkz. 13.5.
  2. Motosikletler ağırlıklı olarak **arkadan mı** görünüyor? (Dashcam ön araç akışını arkadan görür; doğrulanacak.)
  3. Karelerde **bisiklet** var mı? Bu sette `bicycle` sınıfı yoktur → ön-etiketleme gerekir (bkz. 13.3, adım 5).
- **Plakalar** Hindistan plakasıdır: `plate` tespiti için kullanılır, Türk OCR testi için kullanılmaz.

#### b) Roboflow setleri — değerlendirildi, reddedildi (karar 61)

> Üç set incelendi (`docs/reports/v2_options.md` 5): görüntülere tuz-biber gürültüsü, mozaik, döndürme ve renk bozma gömülü; iki sette `rider` kutusu motosikleti de kapsıyor; `motorcycle` etiketi hiçbirinde, `no_helmet` ikisinde yok; etiketler eksik. v1.1 kafaların en fazla %22'sini bulduğu için ön-etiketleme de güvenilir değil. Aşağıdaki maddeler tarihçe içindir.

- İndirilen setler: "Motorcycle Helmet and License plate detection", "Helmet Detection and Number Plate Detection", "Helmet, Rider, ANPR Detection" (YOLO formatı).
- Görüntü sayısı küçük ama çeşitliliği artırır. Lisanslar ve kutu geometrisi kontrol edilir; Roboflow'un **augmentation ile çoğaltılmış kopyaları** doğrulama/test bölmelerine girmemelidir.

#### c) COCO alt kümesi — bisiklet sınıfı

- COCO 2017 eğitim setinden `bicycle` ve `motorcycle` içeren ~3000 görüntü (YOLO formatında, yalnızca bu iki sınıf dışa aktarıldı).
- Bu görüntülerde `rider`, `helmet`, `no_helmet`, `plate` etiketleri **yoktur** → eğitilmiş v1 modeliyle ön-etiketlenir (bkz. 13.3).

#### d) HELMET (Myanmar) — sadece değerlendirme

- 910 klip (10 sn, 10 FPS, 1920x1080), 12 gözlem noktası, kameralar ~2,5 m yükseklikte. OSF'den indirme çok yavaş olduğundan **mevcut parçalar** kullanılır; tamamı gerekmez.
- Etiketler **motosiklet düzeyindedir**: motor kutusu + kişi sayısı + pozisyona göre kask var/yok. **Kafa kutusu yoktur.** Plaka okunamaz.
- **Rolü:** Eğitime girmez. Edge karar hattı bu klipler üzerinde çalıştırılır ve sistem seviyesi metrikler (ihlal precision/recall, kişi sayısı, kasksız sayısı doğruluğu) ölçülür (bkz. 15.2).
- Klip bazında açı etiketi (uzaklaşan / yaklaşan / karışık) manuel olarak eklenir; arka açılı klipler ana sonuç için kullanılır.

#### e) RodoSol-ALPR — plaka

- 20.000 gişe görüntüsü; **10.000'i motosiklet**, plakaları **iki satırlı** (3 + 4 karakter), arkadan çekilmiş.
- **Rolü:** `plate` tespitinin genellemesini sınamak, iki satır birleştirme ve OCR'ı test etmek. Gerekirse ayrı plaka detektörü eğitimi.
- Türk formatı olmadığından bu sette regex ve konuma göre düzeltme **uygulanmaz**; ham OCR başarısı ölçülür.
- **İndeks (`convert_rodosol.py`, 2026-12-17):** görüntüler zip içinde kalır; `ml/datasets/interim/rodosol/index.csv` her görüntü için metin, düzen, köşeler ve köşelerden kutu tutar. 20.000 görüntünün hiçbiri atlanmadı; resmi bölme korunur (eğitim 8.000 / doğrulama 4.000 / test 8.000). Hepsi 1280×720.
- **Motosiklet plakaları** iki satır (üstte 3 harf, altta 4 karakter); Brezilya düzeni `AAA9999`, Mercosur `AAA9A99`. Kutu medyanı 102×90 px; 40 test örneğinde kutular ve iki satır düzeni gözle doğrulandı. RideSafe videolarındaki plakalardan çok daha büyük ve net: bu set OCR'ın iyi koşuldaki başarısını ölçer.
- **Test bölmesindeki tekrar:** 4.000 motosiklet test görüntüsünde yalnızca **1.422 farklı plaka** var (bir plaka 74 kez). Sonuçlar görüntü başına verilir, ama belirsizlik plaka bazında yeniden örneklenerek hesaplanır; plaka başına tek görüntüyle sonuç da ayrıca raporlanır. Test plakalarının hiçbiri eğitim bölmesinde yok.

#### f) Sentetik Türk motosiklet plakası

- `ml/scripts/synth_tr_plates.py` ile iki satırlı, 15x24 cm oranında, geçerli il kodları ve 7.5'teki formatlarla rastgele plakalar üretilir.
- Augmentation: perspektif, bulanıklık, gürültü, parlama, düşük çözünürlük, kir/leke.
- **Rolü:** Satır birleştirme, regex, konuma göre düzeltme ve karakter bazlı uzlaşmanın **Türk formatında** test edilmesi. Opsiyonel olarak PP-OCRv6 tanıma ince ayarı.
- **Düzen (2026-12-17):** ölçüler resmi yönetmelikten alındı (Araçların Satış, Devir ve Tescil Hizmetlerinin Yürütülmesi Hakkında Yönetmelik, Md. 33–35, Ek-5): 240 mm genişlik × 150 mm yükseklik; üst satır il kodu + harfler, alt satır rakamlar; harf seti Q, W, X'siz. TR bandının motosiklet plakasındaki yeri kaynakta gösterilmediği için kapalı. Üretilen set gerçek veriden belirgin kolay (55 px'te %97); ince ayar verisi olacaksa zorlaştırılmalı (`docs/reports/ocr_eval.md` 4.4, 11).

#### g) Turkish License Plate 250 — gerçek TR plakası (yalnızca test)

- Kaynak: Zenodo, DOI [10.5281/zenodo.23369685](https://zenodo.org/records/23369685), v1, veri toplayıcı A. S. Bozkır (Hacettepe Üniversitesi).
- **Lisans:** kayıtta "CC BY 4.0" yazıyor, ama aynı sayfada "The dataset is only available for academic purposes" ve "shared for non-commercial academic research only" notları var. Daha kısıtlayıcı olan geçerli sayılır: **yalnızca akademik, ticari olmayan kullanım**. Sayfa ayrıca plakaların kişisel veri sayılabileceğini (KVKK, GDPR) ve araç sahiplerini tanımlamaya çalışılmamasını belirtiyor. Kullanılırsa iki çalışma atıf alır (Karadag vd., Procedia Computer Science 2025, doi 10.1016/j.procs.2025.09.114; Soyogul ve Bozkır, ISMSIT 2026).
- **Kullanım kuralı:** görüntüler repoya ve raporlara konmaz (yalnızca sayısal sonuçlar); yeniden dağıtılmaz.
- **İçerik (doğrulandı):** 250 görüntü (230–1600 px genişlik), her birinde tek otomobil plakası; hepsi **tek satır**, iki satırlı motosiklet plakası yok. Plaka genişliği medyan 96 px (%10: 65, %90: 162). Metin dosya adında (örn. `01 DVZ 18.jpg`).
- **Etiket biçimi sayfadakinden farklı:** `.txt` dosyaları YOLO değil; tek satır, virgülle ayrılmış `y_min, x_min, y_max, x_max` (normalize), sınıf yok. Biçim, setin kendi `_bbox.jpg` önizlemeleriyle doğrulandı.
- **Düzeltmeler** (`ml/configs/tr_plates_250_fixes.csv`, ham dosyalara dokunulmaz; her satırda nasıl bulunduğu yazılı): ilk bakışta 3 dosya adı (boşluk/virgül), 2 metin hatası ve 5 dışarıda bırakılan görüntü (3 kutu başka araçta veya yanlış yerde, 1 plaka görünmüyor, 1 aynı görüntünün farklı metinle kopyası). Kalan **245 görüntü**.
- **Etiket hata oranı, OCR'dan önce (karar 68):** kalan 245 görüntüden sabit tohumla rastgele 50'si tam çözünürlükte gözle kontrol edildi (`ml/configs/tr_plates_250_audit.csv`): **2 metin hatası** (%4, Wilson %95 aralığı %1,1–13,5), 1 belirsiz (M/N). Bu, setin genel etiket hata oranının OCR'dan bağımsız tahminidir. Bulunan 2 hata düzeltildiği için kalan hatalar örneklem dışındaki **195 görüntüde** beklenir: ~8 (aralık ~2–26). Buna göre kusursuz bir OCR'ın bile ulaşabileceği tam eşleşme oranı ~%96,8 (aralık ~%89,3–99,1). Belirsiz görüntüde (`06 AFM 986`) tam eşleşme hesabında **M de N de doğru sayılır** (`accept_alt`); görüntü dışarıda bırakılmaz.
- **OCR sonrası düzeltme kuralı (karar 68):** yalnızca OCR'ın uyuşmadığı görüntülere bakarak yapılan düzeltmeler hep OCR lehine olur ve sonucu yapay olarak yükseltir. Bu yüzden F8 raporu OCR sonucunu hem OCR'dan önceki etiketlerle hem düzeltilmiş etiketlerle ayrı verir ve OCR sonrası kaç düzeltme yapıldığını yazar.
- **Rolü:** Türk formatında regex, konuma göre karakter düzeltme ve OCR başarısının gerçek görüntülerde ölçülmesi. Kapsamadığı: iki satır birleştirme (motosiklet plakası yok) ve RideSafe videolarındaki kadar küçük plakalar.

### 13.3 Veri hazırlama iş akışı (dizüstü)

Hazırlama **iteratif** yapılır: önce etiketleri en eksiksiz olan veriyle ilk model (v1) eğitilir, sonra bu model diğer setlerdeki eksik etiketleri doldurmak için kullanılır (v2).

**v1 — RideSafe-400 tabanlı veri seti (`helmet6_v1`)**

1. **XML → YOLO dönüştürme** (`convert_ridesafe.py`): CVAT video XML'i okunur; `outside="1"` olan kutular atlanır; sınıflar 13.6'daki tabloya göre eşlenir; poligonlar yok sayılır. Rider–motor eşleşmeleri ayrı bir `associations.json` dosyasına yazılır (değerlendirme için).
2. **Kare örnekleme** (`extract_frames.py`): Ardışık neredeyse aynı kareleri önlemek için her `every_n_frames` karede bir kare alınır (hedef: video başına ~2–3 FPS). Kareler uzun kenarı en fazla 1280 px olacak şekilde küçültülür, JPEG kalite 85 ile kaydedilir. Etiket koordinatları normalize olduğundan küçültmeden etkilenmez.
3. **Boş kare dengesi:** Hiç nesne içermeyen kareler toplam karelerin en fazla ~%10'u kadar tutulur.
4. **Geometri kontrolü** (`visualize_samples.py`): Rastgele 30 kare kutularla çizilip incelenir (özellikle `helmet` / `no_helmet` kutu kapsamı).
5. **Bisiklet ön-etiketleme** (`prelabel.py`): RideSafe karelerinde `bicycle` sınıfı etiketsizdir. Model bu bisikletleri "arka plan" olarak öğrenirse COCO'dan eklenen bisiklet etiketleriyle çelişir. Bu yüzden kareler **COCO ile eğitilmiş hazır `yolo26s.pt`** ile taranır; COCO sınıf 1 (`bicycle`) güven ≥ 0.65 olan kutular `bicycle` olarak eklenir (ilk denemede 0.5 ile hata oranı yüksek çıktı; aşağıdaki kural 4). Mevcut `motorcycle` kutularıyla IoU > 0.5 çakışan **veya alanının en az %60'ı bir `motorcycle` kutusunun içinde kalan** bisiklet tahminleri atılır. Ardından 50 örnek görsel olarak kontrol edilir.
6. **Bölme:** Video bazında (resmi liste bulunursa o kullanılır).
7. **Paketleme** (`package_dataset.py`): `helmet6_v1.zip` + içinde `data.yaml` ve `manifest.json` (kaynaklar, sınıf eşleme, görüntü/kutu sayıları, sınıf dağılımı, tarih, script sürümü).

**v2 — genişletilmiş veri seti (`helmet6_v2`)**

8. **RideSafe videoset1 + videoset2** (karar 59, 60): adım 1–6 `ml/configs/prep_v2.yaml` ile; bölme 13.4'teki 10 dakika kuralına göre, eğitimde 15, val/test'te 10 karede bir örnekleme.
9. **COCO bisikletleri** (`convert_coco_subset.py`, karar 62): yalnızca motosiklet içermeyen ve üzerinde kimse olmayan bisiklet görüntüleri, yalnızca eğitim bölmesine. `rider`/kafa/plaka **ön-etiketlenmez**; v1.1'in plaka (≥ 0.10), rider veya kafa (≥ 0.25) gördüğü görüntüler çıkarılır. RideSafe'te plakaların %99,9'u motosiklet üzerindedir (otomobil plakaları etiketsiz), bu yüzden otomobil plakası etiketlemek ana veriyle çelişirdi. En büyük bisikleti görüntünün uzun kenarının %10'undan küçük olanlar da elenir; kalanların **hepsi** gözle kontrol edilir ve uygun olmayanlar `ml/configs/coco_bicycle_excluded_v2.csv`'ye nedeniyle yazılır (v2: 1.189 aday → 294 görüntü). Görüntülerin %15'i bisiklet ölçümü için paket dışında tutulur.
10. Roboflow kullanılmaz (karar 61); bu nedenle ayrı bir birleştirme adımı (`merge_datasets.py`) gerekmez.
11. **Paketleme:** `helmet6_v2.zip`.

> **Ön-etiketleme kuralları:** (1) Yalnızca **eksik sınıflar** eklenir; kaynakta var olan etiketlere dokunulmaz. (2) Aynı sınıfta mevcut bir kutuyla IoU > 0.5 çakışan tahmin eklenmez. (3) Her kaynak için en az 50 örnek görsel olarak kontrol edilir ve kontrol sonucu `manifest.json`'a yazılır. (4) Ön-etiket hata oranı yüksekse eşik yükseltilir veya o kaynak çıkarılır.

**Ek veri paketleri**

12. **Plaka paketi (opsiyonel, `plates_v1.zip`):** RodoSol motosiklet görüntüleri (köşe noktalarından `plate` kutusu) + RideSafe ve Roboflow plaka kırpmaları. Ana modelin `plate` başarısı yetersiz kalırsa ikinci aşama plaka detektörü için kullanılır.
13. **OCR test paketi (`ocr_eval_v1.zip`):** RodoSol motosiklet test plakası kırpmaları + sentetik TR plakaları + metin etiketleri.
14. **HELMET değerlendirme paketi (`helmet_mm_eval.zip`, opsiyonel):** Değerlendirme Colab'da yapılacaksa seçili klipler + motor düzeyi etiketler + açı etiketleri. Varsayılan olarak bu değerlendirme dizüstünde yapılır.

### 13.4 Bölme (split) kuralları

- Bölme **kare bazında değil, video/klip/kaynak bazında** yapılır. Aynı videodan kareler hem eğitimde hem testte olursa sonuçlar gerçekte olduğundan iyi çıkar (veri sızıntısı).
- Varsayılan oranlar: eğitim %70, doğrulama %15, test %15 (v1).
- **v2: 10 dakika kuralı (karar 59).** RideSafe videoları aynı yolculukların ardışık 1 dakikalık parçalarıdır; rastgele video bölmesi komşu parçaları eğitim ve teste dağıtır. v2'de val/test videolarının hiçbiri v1/v1.1 eğitiminde kullanılmamıştır ve eğitim videolarına (v1'inkiler dahil) ve birbirlerine 10 dakikadan yakın değildir. Araya düşen videolar kullanılmaz. Atamalar: `ml/configs/ridesafe_split_v2.json` (131 eğitim / 16 val / 16 test / 37 kullanılmayan).
- Test bölmesindeki her RideSafe videosu için baskın açı manuel etiketlenir (`rear` / `front` / `mixed`). **Ana test sonucu `rear` alt kümesi üzerinden raporlanır.**
- Eğitimde tüm açılar kullanılır (kask her açıdan görünür; daha fazla eğitim verisi).

### 13.5 Kutu geometrisi uyumsuzluğu

Bir kaynakta `helmet` / `no-helmet` kutusu kafa yerine **kişinin tamamını** kapsıyorsa:
- Kutu `rider` olarak eşlenir.
- Kafa kutusu, kafa tespiti yapabilen bir modelle (v1 veya kafa ön-etiket modeli) rider kutusunun üst bölgesinde aranarak üretilir; kask durumu kaynaktaki etiketten alınır.
- Bu dönüşüm `manifest.json`'a not edilir.

### 13.6 Sınıf eşleme tablosu

| Kaynak sınıf | Hedef sınıf | Not |
|---|---|---|
| RideSafe `motorcycle` | `motorcycle` | |
| RideSafe `rider` | `rider` | |
| RideSafe `helmet` | `helmet` | Geometri kontrolü (13.5) |
| RideSafe `no-helmet` | `no_helmet` | Geometri kontrolü (13.5) |
| RideSafe `license plate` | `plate` | |
| RideSafe poligonlar | – | Kullanılmaz |
| Roboflow `with helmet` / `Helmet` | `helmet` | Geometri kontrolü |
| Roboflow `without helmet` / `No Helmet` | `no_helmet` | Geometri kontrolü |
| Roboflow `rider` / `motorcyclist` | `rider` | |
| Roboflow `number plate` / `license_plate` / `licenseplate` | `plate` | |
| COCO alt kümesi dışa aktarımı `bicycle` (**0**) | `bicycle` (1) | `datasets_raw/coco_subset` etiket ID'leri |
| COCO alt kümesi dışa aktarımı `motorcycle` (**1**) | `motorcycle` (0) | `datasets_raw/coco_subset` etiket ID'leri |
| Hazır COCO modeli `bicycle` (**1**) | `bicycle` (1) | Yalnızca ön-etiketleme (`yolo26s.pt`) |
| Hazır COCO modeli `motorcycle` (**3**) | `motorcycle` (0) | Yalnızca ön-etiketleme (`yolo26s.pt`) |
| COCO `person` (0, hazır model) | – | Kullanılmaz (yayaları da içerir) |
| RodoSol plaka köşeleri | `plate` | Yalnızca plaka paketinde |
| HELMET motor kutusu | – | Eğitime girmez; değerlendirme etiketi |

> **İki ayrı COCO ID eşlemesi:** `datasets_raw/coco_subset` dışa aktarımı yeniden numaralandırılmıştır (0=`bicycle`, 1=`motorcycle`). Ön-etiketlemede kullanılan hazır COCO modeli (`models/pretrained/yolo26s.pt`) ise orijinal COCO ID'lerini kullanır (0=`person`, 1=`bicycle`, 3=`motorcycle`). Bu iki eşleme **ayrı konfigürasyon** olarak tutulur ve birbirinin yerine kullanılmaz.

### 13.7 Boyut ve depolama bütçesi

| Öğe | Yer | Yaklaşık boyut |
|---|---|---|
| RideSafe etiket zip'leri (4) | Dizüstü | 0,65 GB |
| RideSafe videoset1 videoları | Dizüstü | 9,3 GB (+ açılmış hali ~9,3 GB; zip'ler sonra silinebilir) |
| HELMET part 4 | Dizüstü | ~4 GB |
| `helmet6_v1.zip` | Drive | 3,0 GB |
| `helmet6_v2.zip` | Drive | ~4–5 GB (boyut hedefi yok, karar 60) |
| `runs/` (eğitim başına) | Drive | ~50–200 MB |
| `weights/` | Drive | Model başına ~20–50 MB |

> Drive'da 15 TB alan vardır; **depolama bir kısıt değildir** ve paket boyutu için üst sınır yoktur (karar 60). Kare örnekleme oranı (`every_n_frames`) ve JPEG kalitesi yalnızca eğitim süresi ve doğruluğa göre seçilir. Ham veri ve video yine Drive'a yüklenmez (dizüstünde işlenir).

---

## 14. Model Eğitimi (Google Colab + Drive)

### 14.1 İş bölümü: dizüstü ve Colab

| İş | Nerede | Neden |
|---|---|---|
| Ham veriyi indirme ve saklama | Dizüstü | Büyük dosyalar Drive kotasını aşar |
| Dönüştürme, kare örnekleme, birleştirme, paketleme | Dizüstü (CPU) | GPU gerektirmez |
| Ön-etiketleme (çıkarım) | Dizüstü (RTX 3050) — yavaş kalırsa Colab | Çıkarım 4 GB VRAM'de çalışır |
| **Model eğitimi** | **Colab** | Dizüstü GPU eğitim için yetersiz |
| Model değerlendirme (mAP, P, R) | Colab | Eğitimle aynı ortam |
| Sistem seviyesi değerlendirme (HELMET) | Dizüstü | Edge hattının kendisi çalıştırılır |
| OCR ince ayarı (opsiyonel) | Colab | GPU gerektirir |
| Edge servis (çıkarım, OCR) | Dizüstü | Çalışma zamanı |

### 14.2 Google Drive klasör yapısı

```
MyDrive/
└── kask_ihlal/
    ├── datasets/                         # yalnızca işlenmiş, sıkıştırılmış paketler
    │   ├── helmet6_v1.zip
    │   ├── helmet6_v2.zip
    │   ├── plates_v1.zip                 # opsiyonel
    │   └── ocr_eval_v1.zip
    ├── runs/                             # Ultralytics çıktıları (project dizini)
    │   └── detect/
    │       ├── yolo26s_helmet6_v1_e100/
    │       │   ├── weights/{best.pt,last.pt}
    │       │   ├── args.yaml
    │       │   ├── results.csv
    │       │   └── *.png                 # karışıklık matrisi, PR eğrileri
    │       └── yolo26s_helmet6_v2_e100/
    ├── weights/
    │   ├── pretrained/                   # yolo26n.pt, yolo26s.pt, (yolo11s.pt)
    │   └── final/                        # onaylanmış modeller
    │       ├── yolo26s-helmet6-v1.pt
    │       ├── yolo26s-helmet6-v1.json   # metrikler + veri sürümü + parametreler
    │       ├── yolo26s-helmet6-v2.pt
    │       └── yolo26s-helmet6-v2.json
    ├── reports/                          # değerlendirme çıktıları
    │   ├── eval_yolo26s_helmet6_v2_test_rear.json
    │   └── eval_yolo26s_helmet6_v2_test_all.json
    └── notebooks/                        # repo'daki notebook'ların Colab kopyaları
        ├── 01_train_detector.ipynb
        ├── 02_evaluate_detector.ipynb
        ├── 03_train_plate_detector.ipynb # opsiyonel
        └── 04_ocr_finetune.ipynb         # opsiyonel
```

**Adlandırma kuralları**

- Veri paketi: `<isim>_v<N>.zip` (örn. `helmet6_v2.zip`). Paket bir kez yüklendikten sonra **değiştirilmez**; değişiklik yeni sürüm demektir.
- Eğitim çalışması: `<model>_<veri>_e<epoch>[_<not>]` (örn. `yolo26s_helmet6_v2_e100_img960`).
- Onaylanmış model: `<model>-<veri>.pt` + aynı adlı `.json` (metrikler, veri sürümü, eğitim parametreleri, Ultralytics sürümü).
- Notebook'ların asıl kaynağı **repo**dur (`ml/notebooks/`); Drive'daki kopyalar çalıştırma içindir.

### 14.3 Colab oturum akışı

Her eğitim notebook'u şu adımları izler:

```python
# 1) Drive'ı bağla ve GPU'yu kontrol et
from google.colab import drive
drive.mount('/content/drive')
!nvidia-smi

# 2) Sabit yollar
DRIVE = '/content/drive/MyDrive/kask_ihlal'
DATA_ZIP = f'{DRIVE}/datasets/helmet6_v2.zip'
LOCAL = '/content/datasets/helmet6_v2'

# 3) Bağımlılıklar (sürüm sabitlenir, requirements ile aynı)
!pip -q install ultralytics==8.4.183

# 4) Veriyi Colab'ın yerel diskine kopyala ve aç
#    (Drive üzerinden binlerce küçük dosya okumak çok yavaştır)
!mkdir -p /content/datasets
!cp "{DATA_ZIP}" /content/datasets/
!unzip -q /content/datasets/helmet6_v2.zip -d {LOCAL}

# 5) data.yaml yolunu yerel klasöre göre yaz
import yaml
cfg = yaml.safe_load(open(f'{LOCAL}/data.yaml'))
cfg['path'] = LOCAL
yaml.safe_dump(cfg, open(f'{LOCAL}/data.yaml', 'w'))

# 6) Eğitim: çıktılar doğrudan Drive'a yazılır (oturum kopsa da korunur)
from ultralytics import YOLO
model = YOLO(f'{DRIVE}/weights/pretrained/yolo26s.pt')
model.train(
    data=f'{LOCAL}/data.yaml',
    imgsz=960, epochs=100, patience=20, batch=-1,
    amp=True, cos_lr=True, close_mosaic=10, workers=2,
    fliplr=0.5, flipud=0.0,
    save_period=5,
    project=f'{DRIVE}/runs/detect',
    name='yolo26s_helmet6_v2_e100',
)
```

**Oturum kesilirse (devam ettirme):**

```python
# Drive bağlanır, veri tekrar /content'e kopyalanır (adım 1–5), ardından:
model = YOLO(f'{DRIVE}/runs/detect/yolo26s_helmet6_v2_e100/weights/last.pt')
model.train(resume=True)
```

**Eğitim sonrası:**

```python
# Test bölmesinde değerlendirme, rapor Drive'a
metrics = model.val(data=f'{LOCAL}/data.yaml', split='test',
                    project=f'{DRIVE}/runs/detect', name='val_test_v2')

# Onaylanan model weights/final'e kopyalanır (+ metrik json)
!cp "{DRIVE}/runs/detect/yolo26s_helmet6_v2_e100/weights/best.pt" \
    "{DRIVE}/weights/final/yolo26s-helmet6-v2.pt"
```

**Colab kuralları**

- Veri **her oturumda** Drive'dan `/content`'e kopyalanıp açılır; eğitim yerel diskten okur.
- Eğitim çıktıları (`project`) **Drive'a** yazılır; `save_period=5` ile ara ağırlıklar korunur.
- Ultralytics sürümü sabitlenir ve `weights/final/*.json` içine yazılır (edge tarafında aynı sürüm kullanılır).
- Rastgelelik için `seed=0` ve `deterministic=True` (varsayılan) korunur; tekrarlanabilirlik raporda belirtilir.
- Ücretsiz Colab oturumu sınırlı süreli ve kesilebilir olduğundan uzun eğitimler `resume` ile parçalı yürütülebilir.

### 14.4 Kask + araç detektörü — eğitim ayarları

> Aşağıdaki tablo v1 ayarlarıdır. **v2 (karar 63, `ml/configs/train_detector_v2.yaml`):** `imgsz` 1280, 45 epoch, `patience` 0, `batch` 4 (sabit), `optimizer` AdamW, `lr0` 0.001; augmentation v1.1 ile aynı. `optimizer: auto` ve `batch: -1` kullanılmaz: ilki adım sayısına, ikincisi GPU'ya göre değişir ve parçalı eğitimi tutarsız yapar.

| Parametre | Değer | Not |
|---|---|---|
| Model | `yolo26s` | Ana model. `yolo26n` hız karşılaştırması için opsiyonel |
| `imgsz` | 960 | Küçük nesneler (kafa, plaka) için. Karşılaştırma: 640 |
| `epochs` / `patience` | 100 / 20 | Erken durdurma ile |
| `batch` | -1 (otomatik) | Colab GPU belleğine göre ayarlanır |
| `amp` | True | Karma hassasiyet |
| `fliplr` | 0.5 | Yatay çevirme. Plaka metni ters döner ama `plate` tespiti için sorun değildir |
| `flipud` | 0.0 | Dikey çevirme kullanılmaz |
| `mosaic` / `close_mosaic` | varsayılan / 10 | Son 10 epoch mozaiksiz |

**Eğitim sırası:**
1. `yolo26s` + `helmet6_v1` → v1 modeli (ön-etiketleme için de kullanılır).
2. `yolo26s` + `helmet6_v2` → v2 modeli (ana model).
3. (Opsiyonel) `yolo11s` + `helmet6_v2` → karşılaştırma tablosu.
4. (Opsiyonel) `imgsz=640` vs `960` karşılaştırması.

### 14.5 Plaka ve OCR

- Plaka tespiti ana modelin `plate` sınıfıyla yapılır.
- RodoSol üzerindeki plaka recall'u yetersizse **ikinci aşama plaka detektörü** (motor kırpması üzerinde çalışan küçük bir `yolo26n`) `plates_v1.zip` ile Colab'da eğitilir (`03_train_plate_detector.ipynb`).
- OCR hazır PP-OCRv6 ile başlar. Sentetik TR plakalarında karakter doğruluğu yetersizse tanıma modeli Colab'da ince ayarlanır (`04_ocr_finetune.ipynb`, opsiyonel). **Durum:** iki ince ayar denemesi TR250 kontrolünü geçemedi; hazır model kalır, OCR eğitimi donduruldu (karar 84).

### 14.6 Modelin edge'e aktarılması

1. Onaylanan `weights/final/yolo26s-helmet6-vN.pt` ve `.json` Drive'dan indirilir → repo'da `models/` klasörüne konur.
2. `edge/config/*.yaml` içindeki `model.detector` yolu güncellenir.
3. (Opsiyonel) Dizüstünde hız için ONNX veya TensorRT FP16'ya dışa aktarılır: `yolo export model=... format=engine half=True`.
4. `models/README.md` dosyasına model adı, veri sürümü ve metrikler eklenir.

---

## 15. Değerlendirme ve Metrikler

### 15.1 Model seviyesi (detektör) — Colab

- Sınıf bazında ve ortalama **mAP@0.5**, **mAP@0.5:0.95**, **Precision**, **Recall**
- Karışıklık matrisi (özellikle `helmet` ↔ `no_helmet` ve `motorcycle` ↔ `bicycle`)
- **Arka açı test alt kümesi** ve tüm test kümesi ayrı ayrı raporlanır
- Ön-etiketlenmiş sınıfların test kümesindeki etiket kalitesi ayrıca belirtilir (ön-etiketli veriyle ölçülen metrik kesin doğruluk değildir)
- Önerilen güven eşikleri ve diğer ayarlar **doğrulama (val) bölmesinde** seçilir; test bölmesi yalnızca nihai raporlama için kullanılır

### 15.2 Sistem seviyesi — dizüstü

**HELMET klipleri** üzerinde edge karar hattı çalıştırılır ve motor düzeyindeki gerçek etiketlerle karşılaştırılır. **RideSafe-400 test videoları** da rider–motor ilişki etiketleri sayesinde aynı amaçla kullanılır.

| Metrik | Tanım |
|---|---|
| İhlal Precision | Üretilen ihlallerin kaçı gerçekten ihlal |
| İhlal Recall | Gerçek ihlallerin kaçı yakalandı |
| Yanlış alarm oranı | İhlal olmayan motorlarda üretilen ihlal / toplam ihlal olmayan motor |
| Kişi sayısı doğruluğu | `rider_count` gerçek değerle eşleşme oranı |
| Kasksız sayısı doğruluğu | `violator_count` gerçek değerle eşleşme oranı |

**Ablasyon:** Tek kare kararı vs. kayan pencere (farklı `window_seconds` / `min_positive_ratio` / `min_frames` değerleri, karar 57). Bu tablo temporal kararın yanlış alarmı ne kadar azalttığını sayısal olarak gösterir.

**Pencere değerlerinin seçim ölçütleri (karar 58):** val'de recall, precision ve negatiflerde yanlış alarm oranına ek olarak, edge'in **ölçülen gerçek FPS'inde** pencereye sığan en az kare sayısı (düzenli aralıkta ⌈`window_seconds` · FPS⌉) `min_frames`'ten küçük olmamalıdır; aksi halde kural hiç tetiklenmez. Kasklı → `no_helmet` karışma oranı val ve test için ayrıca raporlanır.

### 15.3 OCR seviyesi

| Metrik | Veri |
|---|---|
| Plaka tam eşleşme oranı | RodoSol motosiklet test alt kümesi, Turkish License Plate 250 (gerçek TR, tek satır), sentetik TR plakaları |
| Karakter doğruluğu | Aynı |
| Tek kare OCR vs. çoklu kare uzlaşması | Uzlaşmanın katkısını gösteren ablasyon |
| `plate_status` dağılımı | READ / UNREADABLE / NO_PLATE oranları |

### 15.4 Performans — dizüstü

- Uçtan uca FPS (kamera başına), tespit ve OCR süreleri
- İhlal anından dashboard bildirimine kadar geçen süre
- `.pt` vs ONNX/TensorRT FP16 hız karşılaştırması (opsiyonel)

---

## 16. Fonksiyonel Gereksinimler

### Tespit ve karar

| Kod | Gereksinim |
|---|---|
| FR-01 | Sistem RTSP kaynağından (veya video dosyasından) kare okuyabilmelidir |
| FR-02 | Sistem her karede `motorcycle`, `bicycle`, `rider`, `helmet`, `no_helmet`, `plate` nesnelerini tespit etmelidir |
| FR-03 | Sistem motosiklet ve bisikletleri kareler arasında takip etmeli ve track ID atamalıdır; rider, kafa ve plaka her karede araca bağlanır (karar 88) |
| FR-04 | Sistem kafaları, rider'ları ve plakayı ilgili araca tekil olarak bağlamalıdır |
| FR-05 | Sistem aracın türünü track boyunca çoğunluk oylamasıyla belirlemelidir |
| FR-06 | Sistem bisikletler için ihlal üretmemelidir |
| FR-07 | Sistem, motosiklete bağlı kafalardan en az biri kayan pencere kuralına göre kasksız ise kask ihlali üretmelidir |
| FR-08 | Sistem her track için en fazla bir ihlal üretmelidir |
| FR-09 | Sistem motosikletteki kişi sayısını ve kasksız kişi sayısını hesaplamalıdır |

### Plaka

| Kod | Gereksinim |
|---|---|
| FR-10 | Sistem ihlal üreten motosikletin plakasını birden fazla kareden okumalıdır |
| FR-11 | Sistem iki satırlı plakanın satırlarını doğru sırada birleştirmelidir |
| FR-12 | Sistem okumayı Türk plaka formatına göre doğrulamalı ve konuma göre karakter düzeltmesi yapmalıdır |
| FR-13 | Sistem okumaları karakter bazlı, güven ağırlıklı oylama ile tek bir sonuca bağlamalıdır |
| FR-14 | Sistem plaka durumunu `READ`, `UNREADABLE` veya `NO_PLATE` olarak belirlemeli; her ihlali (`READ` dahil) görevli incelemesine (`PENDING`) almalıdır; `READ` plakası yalnızca öneridir (karar 74) |

### Kanıt ve olay

| Kod | Gereksinim |
|---|---|
| FR-15 | Sistem son birkaç saniyeyi yalnızca bellekte tutmalı, ihlal yoksa hiçbir görüntüyü diske yazmamalıdır |
| FR-16 | Sistem ihlal anında orijinal görüntü, analiz görüntüsü, plaka kırpması, kısa video ve manifest içeren kanıt paketi oluşturmalıdır |
| FR-17 | Sistem her kanıt dosyası için SHA-256 hash üretmeli; backend bu hash'i doğrulayıp saklamalıdır |
| FR-18 | Edge servis backend'e ulaşamadığında paketi yerelde bekletmeli ve tekrar denemelidir |
| FR-19 | Backend aynı olay paketinin tekrar gönderilmesinde yinelenen kayıt oluşturmamalıdır |

### Backend ve güvenlik

| Kod | Gereksinim |
|---|---|
| FR-20 | Kullanıcılar e-posta ve parola ile giriş yapabilmelidir |
| FR-21 | Sistem Admin, Operator ve Auditor rollerine göre erişimi kısıtlamalıdır (bkz. 9.2) |
| FR-22 | Kameralar backend'e yalnızca kendilerine ait API anahtarıyla veri gönderebilmelidir |
| FR-23 | Admin ihlali gerekçe girerek silebilmeli; silme soft delete olmalıdır |
| FR-24 | Sistem kritik işlemleri ve kanıt erişimlerini değiştirilemez audit log'a yazmalıdır |
| FR-25 | Sistem saklama süresi dolan kanıtları zamanlanmış görevle temizlemelidir |
| FR-26 | Admin ve Operator ihlali inceleyip onaylayabilmeli (OCR önerisini kabul ederek, düzelterek veya plakayı girerek), "plaka tespit edilemedi" diyebilmeli veya reddedebilmelidir (karar 74, 79, 80) |
| FR-27 | Auditor bir kanıt dosyasının bütünlüğünü (hash) doğrulatabilmelidir |

### Arayüz

| Kod | Gereksinim |
|---|---|
| FR-28 | Arayüz seçilen kameranın işlenmiş canlı görüntüsünü göstermelidir |
| FR-29 | Yeni ihlal sayfa yenilenmeden bildirim olarak görünmelidir |
| FR-30 | Kullanıcı ihlalleri tarih, kamera, plaka durumu ve inceleme durumuna göre filtreleyebilmelidir |
| FR-31 | Kullanıcı ihlal detayında tüm kanıtları görebilmelidir |
| FR-32 | Kullanıcı plaka numarasıyla o plakanın geçmiş (onaylı) ihlallerini arayabilmelidir |
| FR-33 | Dashboard günlük motosiklet sayısı, onaylı ihlal sayısı ve oranı, inceleme bekleyen ihlal sayısı, OCR okuma ve kabul oranı ve saatlere göre ihlal dağılımını göstermelidir |
| FR-34 | Sistem birden fazla kamerayı tek merkezde yönetebilmeli ve çevrimiçi durumlarını göstermelidir |

### Model geliştirme

| Kod | Gereksinim |
|---|---|
| FR-35 | Ham veri setleri script'lerle 6 sınıflı YOLO formatına dönüştürülebilmelidir |
| FR-36 | Eksik sınıflar ön-etiketleme script'iyle, mevcut etiketlere dokunmadan doldurulabilmelidir |
| FR-37 | İşlenmiş veri seti sürümlü bir zip paketi ve manifest olarak üretilebilmelidir |
| FR-38 | Eğitim Colab notebook'u Drive'daki paketi kullanarak eğitimi başlatabilmeli ve kesintiden sonra devam ettirebilmelidir |
| FR-39 | Sistem seviyesi değerlendirme script'i HELMET ve RideSafe test videolarında 15.2 metriklerini üretebilmelidir |

### Opsiyonel

| Kod | Gereksinim |
|---|---|
| FR-O1 | Sistem kamera kalibrasyonu (homografi) ile motosikletin tahmini hızını hesaplayabilir |
| FR-O2 | Sistem kafaların konumuna göre sürücü / yolcu tahmini yapabilir |

---

## 17. Fonksiyonel Olmayan Gereksinimler

| Kod | Gereksinim |
|---|---|
| NFR-01 | **Performans:** Dizüstü RTX 3050 (4 GB) üzerinde kamera başına en az ~10 FPS işlem hedeflenir; ölçülüp raporlanır |
| NFR-02 | **Gecikme:** İhlal, track kapanışından itibaren birkaç saniye içinde dashboard'a düşer |
| NFR-03 | **Gizlilik:** İhlal dışı görüntü kalıcı olarak saklanmaz |
| NFR-04 | **Güvenlik:** Parolalar bcrypt ile saklanır; tüm API'ler JWT veya kamera anahtarı ister; kanıt dosyaları yetkisiz erişime kapalıdır |
| NFR-05 | **Denetlenebilirlik:** Kanıt hash'leri ve audit log ile her kayıt geriye dönük doğrulanabilir |
| NFR-06 | **Dayanıklılık:** Ağ kesintisinde ihlal kaybolmaz (outbox); kamera kopmasında servis yeniden bağlanır |
| NFR-07 | **Genişletilebilirlik:** Yeni ihlal türleri ortak kural arayüzüyle eklenebilir |
| NFR-08 | **Taşınabilirlik:** Sunucu bileşenleri Docker Compose ile tek komutla ayağa kalkar |
| NFR-09 | **Yapılandırılabilirlik:** Tüm eşikler ve süreler konfigürasyondan değiştirilebilir |
| NFR-10 | **Tekrarlanabilirlik:** Veri hazırlama script'lerle yapılır; veri paketleri sürümlü ve değişmezdir; eğitim parametreleri, kütüphane sürümleri ve metrikler kayıt altındadır |
| NFR-11 | **Eğitim dayanıklılığı:** Colab oturumu kesildiğinde eğitim kaybolmaz; Drive'daki `last.pt` ile devam eder |
| NFR-12 | **Depolama verimliliği:** Drive'a yalnızca işlenmiş paketler yüklenir; toplam kullanım ücretsiz kota içinde tutulur |

---

## 18. Konfigürasyon Parametreleri

### 18.1 Edge (`edge/config/cam01.yaml`)

```yaml
camera:
  id: CAM-01
  source: rtsp://localhost:8554/cam01
  backend_url: http://localhost:3000/api/v1
  api_key: ${CAM01_API_KEY}
  target_fps: 15
  reconnect_initial_seconds: 1   # yeniden bağlanma gecikmesi, iki katına çıkarak en fazla:
  reconnect_max_seconds: 30
  stall_seconds: 5               # bu süre kare gelmezse akış kopmuş sayılır (NFR-06)

model:
  detector: models/yolo26s-helmet6-v2.pt
  imgsz: 1280                # v2 (karar 64)
  half: true
  det_conf: 0.25
  tracker: bytetrack.yaml

association:
  rider_motor_overlap_min: 0.30
  head_up_expand_ratio: 1.5
  head_rider_top_ratio: 0.50   # kafa merkezi rider kutusunun üstten bu oranlık kısmında olmalı (6.3)

decision:
  window_seconds: 0.45      # pencere süresi (sn) (karar 57, 91)
  min_positive_ratio: 0.50  # penceredeki pozitif kare oranı alt sınırı
  min_frames: 3             # pozitif kare sayısı alt sınırı
  head_count_conf: 0.25           # kafa sayımı eşiği (rider_count, no_helmet_count); varsayılan = det_conf
  no_helmet_mean_conf_min: 0.70   # pozitif karelerdeki no_helmet güven ortalaması alt sınırı
  vehicle_class_ratio: 0.70
  head_merge_iou: 0.5             # kişi sayımında bu kadar çakışan kafa kutuları tek kafa (6.6, karar 93)
  repeat_gap_seconds: 1.0         # tekrar önleme (6.5, karar 92): iki iz arası en fazla süre
  repeat_distance: 1.0            # merkez uzaklığı / ortalama araç kutusu yüksekliği üst sınırı
  repeat_size_ratio: 0.7          # küçük / büyük araç kutusu yüksekliği alt sınırı
  repeat_same_iou: 0.5            # aynı karede bundan az çakışan kutular iki ayrı araç

ocr:
  plate_format: TR             # plaka kuralının ülkesi: TR | IN (7.5, karar 96)
  device: cpu
  det_model: PP-OCRv6_small_det   # yalnızca joint modunda
  rec_model: PP-OCRv6_small_rec
  rec_model_dir: null          # ince ayarlı tanıma modeli (karar 75); null = hazır model
  model_cache_dir: ocr_cache/  # model indirmeleri; Paddle ASCII olmayan yolu açamadığı için 8.3 kısa yolla verilir
  enable_mkldnn: false         # paddlepaddle 3.3.1 + oneDNN PP-OCRv6'da hata veriyor
  cpu_threads: 2                  # OCR CPU iş parçacığı; tespit döngüsüne CPU bırakır
  read_mode: lines             # lines: iki bant, yalnızca tanıma (7.3a, karar 72) | joint: tespit + tanıma + 7.4
  line_bands: [[0.00, 0.56], [0.44, 0.96]]   # [üst, alt] kırpma yüksekliği payı
  country_strip: {TR: 0.0, IN: 0.14}  # üst satırdan atılan sol pay, ülke şeridi (7.3a, karar 97)
  line_overlap_min: 0.70       # joint: dikey örtüşme / küçük kutu yüksekliği (7.4, karar 70)
  enhance:                     # 7.3
    min_width: 320
    clahe_clip: 2.0
    clahe_tile: 4
    sharpen: 0.5
    sharpen_sigma: 1.0
  best_n_crops: 8
  consensus_conf_min: 0.70
  char_conf_min: 0.95          # READ için kazanan her karakterin OCR güveni alt sınırı (7.6, karar 94)
  min_agreeing_reads: 2        # sonucu aynen veren okuma sayısı alt sınırı (7.6, karar 73, 94)

evidence:
  buffer_seconds: 4
  post_event_seconds: 2
  output_dir: evidence_tmp/    # paket burada hazırlanır, tek adımda outbox'a taşınır
  outbox_dir: outbox/          # her kamera kendi alt klasörünü kullanır (outbox/CAM-01)
  rejected_dir: outbox_rejected/  # backend'in reddettiği (HTTP 4xx) paketler
  jpeg_quality: 90
  ffmpeg: ffmpeg               # clip.mp4 (H.264) kodlayıcısı
  clip_crf: 23
  clip_encoder: h264_nvenc        # GPU'nun H.264 kodlayıcısı; yoksa kendiliğinden libx264
  clip_threads: 2                 # libx264 iş parçacığı

uploader:
  timeout_seconds: 30
  poll_seconds: 2              # outbox tarama aralığı
  retry_initial_seconds: 2     # tekrar deneme gecikmesi, iki katına çıkarak en fazla:
  retry_max_seconds: 300

runtime:
  track_lost_seconds: 2        # bu süre görülmeyen track kapanır (sayaç, bellek)
  heartbeat_seconds: 10        # CAMERA_OFFLINE_AFTER_SECONDS (30) altında kalmalı
  fps_log_seconds: 10          # işleme FPS'i ve pencereye sığan kare sayısı logu
  state_dir: state/            # saatlik sayaçlar (yeniden başlatmada korunur)
  measure_dir: null               # F9 ölçüm logu (JSON Lines) klasörü; null = kapalı

stream:
  enabled: true
  host: 127.0.0.1
  port: 8001
  width: 960
  fps: 10
  jpeg_quality: 80

speed_estimation:
  enabled: false
  image_points: []     # 4 nokta [x, y]
  world_points_m: []   # 4 nokta [x, y] metre
```

### 18.2 Veri hazırlama (`ml/configs/prep.yaml`)

Örnek, gerçek dosyanın özetidir (v1 paketi; v2 için `ml/configs/prep_v2.yaml`). `class_maps`, `ridesafe` ve `package` bölümleri için dosyanın kendisine bakılır.

```yaml
raw_root: datasets_raw
out_root: ml/datasets
classes: [motorcycle, bicycle, rider, helmet, no_helmet, plate]   # sıra = YOLO id (6.1)
frame_sampling:
  every_n_frames: 10        # RideSafe etiket adımının (5) katı olmalı; 25 FPS → 2,5 FPS
  max_long_side: 1280
  jpeg_quality: 85
  max_empty_ratio: 0.10
  min_box_px: 2             # bu boyuttan küçük kutular (orijinal piksel) atılır
prelabel:
  coco_model: models/pretrained/yolo26s.pt
  v1_model: models/yolo26s-helmet6-v1.pt
  conf_min: 0.50
  iou_dedup: 0.50
  review_samples: 50
  imgsz: 1280
  device: 0                 # GPU indeksi veya "cpu"
  jobs:                     # iş bazlı ön-etiketleme kuralları (13.3)
    ridesafe_bicycle:
      model: coco_model
      class_map: coco_pretrained_model
      add_classes: [bicycle]
      conf_min: 0.65                                  # iş bazlı üst yazım
      suppress_against: {bicycle: [bicycle, motorcycle]}   # IoU > iou_dedup ise atılır
      contain_against: {bicycle: {motorcycle: 0.60}}       # alanın ≥ %60'ı motosiklet kutusunda ise atılır
split:
  train: 0.70
  val: 0.15
  test: 0.15
  by: video                 # video | source
  seed: 0
```

### 18.3 Eğitim (`ml/configs/train_detector.yaml`)

```yaml
drive_root: /content/drive/MyDrive/kask_ihlal
dataset_zip: datasets/helmet6_v2.zip
pretrained: weights/pretrained/yolo26s.pt
run_name: yolo26s_helmet6_v2_e100
ultralytics_version: "8.4.183"
train:
  imgsz: 960
  epochs: 100
  patience: 20
  batch: -1
  amp: true
  cos_lr: true
  close_mosaic: 10
  fliplr: 0.5
  flipud: 0.0
  save_period: 5
  seed: 0
```

### 18.4 Backend (`.env`)

```env
DATABASE_URL=postgresql://traffic_app:change-me-app@localhost:5432/traffic   # uygulama (en az yetki, 9.5)
MIGRATION_DATABASE_URL=postgresql://app:app@localhost:5432/traffic           # tablo sahibi: yalnızca migration
JWT_SECRET=change-me
JWT_EXPIRES_IN=8h
STORAGE_DRIVER=local          # local | minio
STORAGE_PATH=./storage/evidence
RETENTION_DAYS=30
RETENTION_MODE=purge_files    # purge_files | anonymize | delete
CORS_ORIGIN=http://localhost:5173
SEED_ADMIN_EMAIL=admin@example.com   # ilk Admin (yalnızca seed; kullanıcı zaten varsa dokunulmaz)
SEED_ADMIN_PASSWORD=change-me-now
SEED_ADMIN_NAME=Sistem Yöneticisi
LOGIN_RATE_LIMIT_MAX=10              # aynı IP'den pencere başına giriş denemesi
LOGIN_RATE_LIMIT_WINDOW_SECONDS=60
INGEST_MAX_IMAGE_BYTES=5242880       # 5 MB (original, annotated, plate)
INGEST_MAX_CLIP_BYTES=26214400       # 25 MB (clip.mp4)
INGEST_MAX_MANIFEST_BYTES=262144     # 256 KB
CAMERA_OFFLINE_AFTER_SECONDS=30      # bu süre heartbeat gelmezse kamera OFFLINE
STATS_TIMEZONE=Europe/Istanbul       # saatlere göre dağılım ve gün sınırları
RETENTION_CRON=0 3 * * *             # retention temizliği (her gece 03:00)
# Canlı demo (karar 100). Varsayılan kapalı; demo betikleri süreç ortamında açar.
DEMO_MODE=false                      # true: /demo uç noktaları ve "Canlı demoyu başlat"
DEMO_CONTROL_URL=http://127.0.0.1:8090   # demo denetim servisi (yalnızca 127.0.0.1)
DEMO_CONTROL_SECRET=                 # paylaşılan gizli anahtar (X-Demo-Secret)
DEMO_RUN_SECONDS=60                  # bir demo turunun süresi
```

### 18.5 Frontend (`.env`)

```env
VITE_API_URL=http://localhost:3000/api/v1
VITE_WS_URL=http://localhost:3000
```

---

## 19. Repo ve Klasör Yapısı

```
görüntü_isleme_proje/
├── README.md
├── docs/
│   ├── PROJE.md                     # bu doküman
│   └── PLAN.md                      # planlama (ayrı dosya)
├── datasets_raw/                    # (git dışı) ham veri setleri — bkz. 13.2
├── ml/
│   ├── datasets/                    # (git dışı) işlenmiş YOLO veri setleri ve zip'ler
│   ├── configs/
│   │   ├── prep.yaml
│   │   └── train_detector.yaml
│   ├── scripts/
│   │   ├── common.py                    # ortak yardımcılar (yol, Unicode güvenli görüntü G/Ç)
│   │   ├── make_split.py                # video bazlı bölme (ridesafe_split*.json)
│   │   ├── convert_ridesafe.py          # CVAT video XML → YOLO + associations.json
│   │   ├── extract_frames.py            # videolardan kare örnekleme
│   │   ├── convert_roboflow.py          # Roboflow setleri → sınıf eşleme
│   │   ├── convert_coco_subset.py       # COCO alt kümesi → sınıf eşleme
│   │   ├── convert_helmet_mm.py         # HELMET → değerlendirme etiketleri
│   │   ├── convert_rodosol.py           # RodoSol köşeleri → plate kutusu, OCR metinleri
│   │   ├── prelabel.py                  # eksik sınıfları ön-etiketleme (COCO / v1 modeli)
│   │   ├── visualize_samples.py         # geometri ve ön-etiket kontrolü
│   │   ├── merge_datasets.py            # birleştirme + tekrar temizliği + split
│   │   ├── package_dataset.py           # zip + data.yaml + manifest.json
│   │   └── synth_tr_plates.py           # sentetik Türk motosiklet plakası
│   ├── notebooks/                   # Colab notebook'larının asıl kaynağı
│   │   ├── 01_train_detector.ipynb
│   │   ├── 02_evaluate_detector.ipynb
│   │   ├── 03_train_plate_detector.ipynb   # opsiyonel
│   │   └── 04_ocr_finetune.ipynb           # opsiyonel
│   ├── evaluate/
│   │   ├── eval_system.py           # HELMET + RideSafe sistem seviyesi (15.2)
│   │   ├── eval_association.py      # edge/app/association.py ile eşleştirme ölçümü (edge/.venv)
│   │   ├── eval_ocr.py              # OCR metrikleri (15.3)
│   │   └── ...                      # diğer analiz/simülasyon script'leri (docs/reports)
│   └── tests/                       # pytest
├── models/                          # (git dışı) Drive'dan indirilen ağırlıklar
│   ├── pretrained/                  # yolo26n.pt, yolo26s.pt
│   └── README.md                    # model adı, veri sürümü, metrikler
├── edge/
│   ├── app/
│   │   ├── main.py
│   │   ├── capture.py
│   │   ├── detector.py
│   │   ├── association.py
│   │   ├── track_state.py
│   │   ├── rules/{base.py, helmet_rule.py}
│   │   ├── ocr/{worker.py, preprocess.py, plate_format.py, consensus.py}
│   │   ├── evidence/{ring_buffer.py, packager.py, uploader.py}
│   │   ├── stream.py
│   │   └── speed.py                 # opsiyonel
│   ├── config/
│   ├── tests/
│   └── requirements.txt
├── backend/
│   ├── src/
│   │   ├── auth/ users/ cameras/ ingest/ violations/
│   │   ├── evidence/ search/ stats/ audit/ realtime/ retention/
│   │   └── main.ts
│   ├── prisma/schema.prisma
│   └── test/
├── frontend/
│   └── src/{pages, components, api, hooks, socket}/, main.tsx
└── infra/
    ├── docker-compose.yml           # postgres, backend, frontend, mediamtx, (minio)
    ├── mediamtx.yml
    └── scripts/
        ├── publish_video.sh
        └── publish_video.ps1
```

`.gitignore` en az şunları içerir: `datasets_raw/`, `ml/datasets/`, `models/**/*.pt`, `models/**/*.engine`, `models/**/*.onnx`, `edge/evidence_tmp/`, `edge/outbox/`, `backend/storage/`, `.env`, `node_modules/`, `__pycache__/`, `runs/`.

---

## 20. Geliştirme ve Test Ortamı

### 20.1 Kamera simülasyonu

```bash
ffmpeg -re -stream_loop -1 -i samples/cam01.mp4 -c copy -f rtsp rtsp://localhost:8554/cam01
ffmpeg -re -stream_loop -1 -i samples/cam02.mp4 -c copy -f rtsp rtsp://localhost:8554/cam02
```

Örnek videolar olarak RideSafe-400 test videoları ve HELMET klipleri kullanılabilir (eğitimde kullanılmamış olanlar). Çoklu kamera senaryosu iki video ile simüle edilir; edge servis her kamera için ayrı süreç çalıştırır.

### 20.2 Test türleri

| Tür | Kapsam |
|---|---|
| Birim test (Python, pytest) | `plate_format`, `consensus`, `association`, `helmet_rule`, `ring_buffer`, `convert_ridesafe`, `prelabel` (mevcut etiketlere dokunmama) |
| Birim test (NestJS, Vitest) | RBAC guard'ları, ingest doğrulaması (hash, idempotency), soft delete |
| Entegrasyon | Edge → Backend → Socket.IO → Frontend uçtan uca akış |
| Senaryo testleri | Tek kişi kasklı (ihlal yok), tek kişi kasksız, 2 kişi 1 kasksız, 3 kişi, bisikletli kasksız (ihlal yok), plakasız motor (`NO_PLATE`), okunamayan plaka (`UNREADABLE`), yan yana iki motor |
| Notebook testi | `01_train_detector.ipynb` küçük bir alt kümeyle (`fraction=0.05`, `epochs=1`) uçtan uca çalıştırılır |

### 20.3 Ortamlar

| Ortam | Bileşenler |
|---|---|
| Dizüstü (Windows, RTX 3050 4 GB) | Edge servis (host), veri hazırlama, ön-etiketleme, sistem değerlendirmesi, Docker Compose (PostgreSQL, backend, frontend, MediaMTX) |
| Google Colab | Eğitim, model değerlendirmesi, opsiyonel OCR ince ayarı |
| Google Drive | `kask_ihlal/` klasörü (bkz. 14.2) |

Edge servis GPU erişimi nedeniyle Docker yerine **doğrudan host üzerinde** çalıştırılır.

---

## 21. Bilinen Kısıtlar ve Riskler

| Kısıt / Risk | Etki | Önlem |
|---|---|---|
| Türk motosiklet kask+plaka veri seti yok | Türkiye koşullarında başarı düşebilir | Çeşitli ülkelerden veri, sentetik TR plakası; raporda "domain shift" olarak tartışılır |
| RideSafe Hindistan dashcam verisi | Kamera açısı/yüksekliği sabit trafik kamerasından farklı | Açı etiketli test alt kümesi; HELMET ile sabit kamera değerlendirmesi |
| AI City Track 5 erişilemiyor | En bilinen benchmark kullanılamıyor | RideSafe-400 ana veri; AI City kullanılmıyor |
| Ön-etiketleme hataları | Yanlış etiketler modeli bozabilir | Yalnızca eksik sınıflar, güven eşiği, örnekleme kontrolü, manifest kaydı |
| Etiket geometrisi farklılıkları | Karışık kutu boyutları | Görsel kontrol + 13.5 dönüşümü |
| Video karelerinden veri sızıntısı | Gerçekte olduğundan iyi metrikler | Video/klip bazlı bölme |
| Yolcu ve kasksız örnek azlığı | Düşük recall | Augmentation, örnekleme ağırlığı; raporda kısıt |
| Arkadan bakışta yolcu sürücüyü kapatır | Kişi sayısı eksik hesaplanabilir | Penceredeki mod (karar 93); görünen kasksız kişi yeterli |
| Küçük ve iki satırlı plaka | OCR başarısı düşebilir | En iyi kare seçimi, iyileştirme, format kuralları, uzlaşma, `UNREADABLE` durumu |
| Colab oturum süresi sınırlı / kesilebilir | Eğitim yarıda kalır | Çıktılar Drive'a, `save_period`, `resume=True` |
| Colab GPU türü garanti değil | Eğitim süresi değişir | `batch=-1`; gerekirse `imgsz=640` veya `yolo26n` |
| ~~Drive kotası~~ | Kısıt değil: 15 TB alan var (karar 60) | Ham veri yine yüklenmez |
| Drive'dan küçük dosya okuma yavaş | Eğitim çok yavaşlar | Zip → `/content` kopyala → aç |
| Dizüstü 4 GB VRAM'de çıkarım hızı | FPS düşebilir | `imgsz=640`, FP16, TensorRT; OCR CPU'da |
| HELMET indirmesi çok yavaş | Değerlendirme verisi sınırlı | Mevcut parçalar yeterli; RideSafe test videoları ek değerlendirme |
| RideSafe lisansı ticari değil (CC BY-NC-SA) | Ticari kullanım yasak | Ders projesi kapsamında uygun; atıf yapılır |

---

## 22. Karar Günlüğü

| # | Konu | İlk tasarım | Güncel karar | Gerekçe |
|---|---|---|---|---|
| 1 | Kamera açısı | Belirtilmemişti | Motosikletler **arkadan** görülür | Türkiye'de motosiklet plakası sadece arkada |
| 2 | Sınıflar | helmet, no_helmet, head, motorcycle, person | motorcycle, **bicycle**, **rider**, helmet, no_helmet, **plate** | `head` çakışıyordu, `person` yayaları yakalıyordu, `plate` eksikti, bisiklet ayrımı gerekti |
| 3 | Temporal karar | Ardışık 5 karenin tamamı | Kayan pencere (7 karenin ≥5'i) + track başına tek ihlal | Kare kaçırma toleransı; çoklu kaydın önlenmesi |
| 4 | Yanlış alarm hedefi | "Sıfıra indirmek" | "En aza indirmek" ve ölçmek | Ölçülebilir hedef |
| 5 | OCR uzlaşması | En yüksek güvenli ortak karar | İki satır birleştirme + TR regex + konuma göre düzeltme + **karakter bazlı** oylama | İki satırlı plaka, karakter karışmaları |
| 6 | Backend | NestJS / .NET Core | **NestJS** + Socket.IO | Socket.IO ile doğal uyum |
| 7 | Canlı görüntü | Belirtilmemişti | Python **MJPEG**, frontend `<img>` | Görüntüyü WebSocket ile taşımak ağır |
| 8 | Kanıt iletimi | JSON evidence package | Multipart (metadata + dosyalar) | Base64 JSON verimsiz |
| 9 | Kısa video | Belirtilmemişti | **RAM ring buffer** | Sürekli kayıt olmadan olay öncesi video |
| 10 | Plaka arama | İhlaller **ve geçiş kayıtları** | Sadece **geçmiş ihlaller** | Gizlilik ilkesiyle çelişki |
| 11 | Kanıt bütünlüğü | Belirtilmemişti | SHA-256 hash | "Denetlenebilir kanıt" iddiasının karşılığı |
| 12 | Admin silme | Silebilir/düzenleyebilir | Soft delete + audit log | Silinen kayıt denetlenemez |
| 13 | Yüz bulanıklaştırma | – | **Şimdilik yok** | Kullanıcı kararı |
| 14 | Çok kişili motor | Sadece sürücü | Sürücü + tüm yolcular; karar birimi motosiklet | Yolcular için de kask zorunlu |
| 15 | Bisiklet | Belirtilmemişti | `bicycle` sınıfı; tespit edilir, ihlal üretilmez | Plakaya göre ayrım güvenilmez |
| 16 | Plakasız motor | Belirtilmemişti | İhlal + `NO_PLATE` + manuel inceleme | Plaka yokluğu araç türünü belirlemez |
| 17 | Hız tahmini | Ar-Ge özelliği | **Opsiyonel** | Ana teslim buna bağlı değil |
| 18 | Model | YOLO | **YOLO26s** (+ opsiyonel YOLO11 karşılaştırması) | Güncel, küçük nesnelerde iyileştirilmiş |
| 19 | Kendi veri | – | Kendi video çekimi **yok** | Kullanıcı kısıtı |
| 20 | HELMET'in rolü | Ana kask eğitimi | **Sadece sistem seviyesi değerlendirme** | Etiketler motor düzeyinde, kafa kutusu yok, plaka okunamaz |
| 21 | Bisiklet ön-etiketleme | HELMET karelerine uygulanacaktı | **RideSafe ve Roboflow** karelerine uygulanır (COCO `yolo26s.pt`) | HELMET artık eğitime girmiyor; asıl etiketsiz bisiklet sorunu eğitim setlerinde |
| 22 | Açı filtresi | Arka açılı kareler filtrelenir | Eğitimde tüm açılar; değerlendirmede **arka açı esas** | Kask her açıdan görünür; daha fazla eğitim verisi |
| 23 | Kaggle HelmetViolations | Önerilmişti | Kullanılmaz | Top-view çekim |
| 24 | Canlı açık kameralar | Fikir | Sadece opsiyonel demo | Düşük kalite, kullanım koşulları |
| 25 | AI City Track 5 | Ana kask eğitim verisi | **Kullanılmıyor** | Serbest erişimden kaldırıldı, indirme sayfası şifreli |
| 26 | Ana kask verisi | AI City | **RideSafe-400** | Erişilebilir, sınıfları örtüşüyor, rider–motor ilişkisi ve 1/2/3 kişi bilgisi var |
| 27 | **Eğitim ortamı** | Dizüstü RTX 3050 | **Google Colab** | 4 GB VRAM eğitim için yetersiz |
| 28 | **Eğitim depolaması** | Yerel | **Google Drive** `kask_ihlal/` (datasets, runs, weights, reports, notebooks) | Oturumlar arası kalıcılık, yedek |
| 29 | Veri hazırlama yeri | Belirtilmemişti | **Dizüstü**; Drive'a yalnızca işlenmiş zip | Drive kotası ve yükleme süresi |
| 30 | Colab veri okuma | – | Zip'i `/content`'e kopyala ve aç | Drive'dan küçük dosya okuma çok yavaş |
| 31 | Veri sürümleme | – | Değişmez, sürümlü paketler (`helmet6_vN.zip` + manifest) | Tekrarlanabilirlik |
| 32 | Ön-etiketleme stratejisi | Tek adım | **İteratif:** v1 (RideSafe) → v1 modeliyle eksik sınıfları doldur → v2 | Eksik etiketli kaynakları güvenle eklemek |
| 33 | Edge'de OCR cihazı | Belirtilmemişti | **CPU** | 4 GB VRAM YOLO'ya; PaddlePaddle–CUDA uyumluluk riski |
| 34 | Ana test sonucu | – | RideSafe test videolarının **arka açı** alt kümesi + HELMET sistem değerlendirmesi | Gerçek kullanım senaryosunu temsil eder |
| 35 | HELMET parçaları | "En az part 7" | **Yalnızca part 4** (140 klip); bozuk/eksik part 1–3 silindi | Elde sağlam olan tek parça; değerlendirme için yeterli |
| 36 | RideSafe kapsamı ve bölme | 4 videoset, resmi bölme | Şimdilik **yalnızca videoset1** (100 video); video bazında %70/%15/%15, seed 0, `ml/configs/ridesafe_split.json` | Diğer videosetlerin videoları indirilmedi; resmi video→bölme listesi yok |
| 37 | COCO ID eşlemeleri | Tek "COCO ID" varsayımı | Alt küme dışa aktarımı (0=bicycle, 1=motorcycle) ve hazır COCO modeli (1=bicycle, 3=motorcycle) **ayrı konfigürasyon** | Dışa aktarım yeniden numaralandırılmış; karışırsa sınıflar ters eşlenir |
| 38 | Kafa sayımı / güven eşiği | Tek `no_helmet_conf_min` | `head_count_conf` (sayım, varsayılan = `det_conf`) + `no_helmet_mean_conf_min` (ortalama, 0.60) | Tek eşikle ortalama koşulu anlamsızlaşıyordu |
| 39 | OCR düzeltme ve uzlaşma sırası | Örnek, düzeltmeyle çelişiyordu | Önce konuma göre düzeltme, sonra uzlaşma; 7.6 örneği ve güveni formülle yeniden hesaplandı, 8.3 manifest örneği de aynı değerlere çekildi (`34ARC12`, 0.96) | 7.1 ile tutarlılık; testler formülü esas alır |
| 40 | Ultralytics sürümü | `<sabit_sürüm>` | **8.4.183** (edge, Colab ve `weights/final/*.json`) | Dizüstünde kurulu, YOLO26 destekli; ağırlık uyumu |
| 41 | Kare JPEG kalitesi | 90 | **85** (`every_n_frames` 10 korunur, ~2,5 FPS) | 90 ile `helmet6_v1` ≈ 3,7 GB, 85 ile ≈ 2,9 GB: 13.7'deki ≤ 2–3 GB hedefine girer, kare hızı hedefi korunur |
| 42 | RideSafe bisiklet ön-etiketi | Güven ≥ 0.5, `motorcycle` ile IoU > 0.5 bastırma | Güven ≥ **0.65** + alanının ≥ %60'ı bir `motorcycle` kutusu içindeyse bastırma (iş bazlı ayar) | İlk tur: 50 örnekte 13 hata (5'i etiketli motosikletin alt kısmı). İkinci tur: 6/50, motosiklet karışması yok. 13.3 kural 4 uygulandı |
| 43 | Kafa → rider "üst bölge" | Sayısal değer yoktu | `association.head_rider_top_ratio: 0.50` | Sabit eşik olmaması kuralı; RideSafe eğitim videolarında kafa merkezlerinin %99,9'u rider kutusunun üst yarısında |
| 44 | `READ` için OCR güveni | Yalnızca uzlaşma güveni | Uzlaşma güvenine ek olarak kazanan **her** karakterin OCR güveni ≥ `ocr.char_conf_min` (0.50); 7.6 formülü ve örneği değişmez | Uzlaşma güveni yalnızca uyumu ölçüyordu: tek ve düşük güvenli bir okuma 1.00 alıp `READ` olabiliyordu |
| 45 | Kafa ataması yedek kuralı | "Rider tespit edilemediyse" (araç düzeyinde) | **Kafa düzeyinde**: rider üzerinden atanamayan her kafa, genişletilmiş motor bölgesindeyse o motora atanır; tekil atama korunur | Rider→motor kuralı gerçek çiftlerin %82'sini tutuyor; bağlanamayan yolcunun kafası sayılmıyor, kasksızsa ihlal kaçıyordu. RideSafe doğrulama bölmesinde kafa→motor doğruluğu %90,9 → %92,3 (`ml/evaluate/eval_association.py`) |
| 46 | Backend test aracı | Jest | **Vitest** (NestJS 12 ile) | NestJS 12 yalnızca ESM dağıtılıyor ve resmi iskeleti Vitest kullanıyor; Jest'in ESM desteği deneysel. API Jest ile neredeyse aynı; frontend ile tek test aracı |
| 47 | İlk Admin hesabı | Belirtilmemişti | `SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD`, `SEED_ADMIN_NAME` (18.4) ile `prisma db seed` | Kullanıcı yönetimi yalnızca Admin'e açık; ilk Admin başka yoldan oluşturulamaz |
| 48 | Ingest dosya güvenliği | Yalnızca hash doğrulaması | Tür başına boyut sınırı (18.4) + dosya imzasıyla tür kontrolü (JPEG, MP4, JSON); dosyalar sunucunun ürettiği adlarla saklanır, istemci dosya adı yol olarak kullanılmaz (8.4) | Kullanıcı kararı: kötü niyetli veya bozuk yükleme ve yol geçişi (path traversal) riskleri |
| 49 | Giriş denemesi sınırı | Yoktu | IP başına `LOGIN_RATE_LIMIT_MAX` deneme / `LOGIN_RATE_LIMIT_WINDOW_SECONDS` (varsayılan 10 / 60 sn); aşılırsa 429 + audit (9.3) | Kullanıcı kararı: parola deneme saldırılarına karşı |
| 50 | Kanıtların sunulması | "Yetki kontrolüyle" | Kanıt deposu hiçbir şekilde statik sunulmaz; yalnızca `GET /evidence/:fileId` (12) | Kullanıcı kararı: yetkisiz erişimin tek yolu kapatılır |
| 51 | Backend işletim parametreleri | Sabit değer yoktu | `CAMERA_OFFLINE_AFTER_SECONDS` (30), `STATS_TIMEZONE` (Europe/Istanbul), `RETENTION_CRON` (her gece 03:00) | Sabit değer kullanılmaması kuralı (NFR-09); `camera:status`, saatlik dağılım ve "her gece" temizliği bu değerlere ihtiyaç duyuyordu |
| 52 | Audit log'un veritabanı düzeyinde korunması | Yalnızca `UPDATE`/`DELETE` tetikleyicisi (sahip kullanıcı `TRUNCATE` edebiliyordu) | En az yetki: uygulama ayrı kullanıcıyla bağlanır, `audit_logs` üzerinde yalnızca `INSERT`/`SELECT`; tablo sahibi yalnızca migration ve test sıfırlaması için (`MIGRATION_DATABASE_URL`, 9.5, 18.4) | Kullanıcı kararı: tetikleyici yerine en az yetki ilkesi; testle doğrulanır |
| 53 | Operator'ün kamera listesine erişimi | 9.2'de Operator canlı izleyebiliyor, 9.3'te `GET /cameras` yalnızca Admin (çelişki) | Ayrı salt okunur uç: `GET /api/v1/cameras/live` (Admin, Operator); yönetim uçları yalnızca Admin kalır (9.3) | Kullanıcı kararı: Canlı Monitör ve kamera filtresi Operator için de çalışmalı; yapılandırma ve anahtar bilgisi açılmaz |
| 54 | Çalışma düzeni | Tek Claude Code session'ı | İki session: **DEV** (backend, frontend, edge, infra, entegrasyon) ve **ML** (veri, notebook'lar, eğitim, model analizi, ağırlıklar). Kurallar ve dosya sahipliği kök `CLAUDE.md`'de, anlık durum ve mesajlar `docs/SHARED_STATE.md`'de; PROJE.md 13–15 ML'nin, diğer bölümler DEV'in; karar günlüğü yalnızca eklemeli ve satırlar `[DEV]`/`[ML]` etiketli; ML → DEV bağı model `.pt` + `.json` arayüz sözleşmesi | Kullanıcı kararı: ML ve geliştirme işleri paralel yürüsün; ortak hafıza repo dosyaları [DEV] |
| 55 | Doküman tutarlılığı (ML) | PLAN F1'de kare JPEG kalitesi 90; 13.2'de RodoSol "içerik doğrulanacak" | PLAN F1 → JPEG **85** (karar 41); 13.2 RodoSol satırı zip içeriğiyle güncellendi (4 × 5.000 görüntü, 10.000'i motosiklet, `split.txt`). Karar değişikliği yok | Doküman ile gerçek durum arasındaki farklar giderildi [ML] |
| 56 | Eşik seçimi bölmesi | Belirtilmemişti | Önerilen güven eşikleri ve ayarlar **val** bölmesinde seçilir; test yalnızca nihai raporlama (15.1) | Kullanıcı kararı: test bölmesinde seçilen eşik test sonucunu iyimser gösterir [ML] |
| 57 | Karar penceresi tanımı | Kare cinsinden: son W = 7 kare, K = 5 pozitif (`window_frames`, `min_positive_frames`) | **Saniye cinsinden**: son `window_seconds` içinde görülen n kare; pozitif ≥ max(`min_frames`, ⌈`min_positive_ratio` · n⌉); pencerenin dolması beklenmez (6.5, 18.1). Ara değerler eski kuralın 15 FPS karşılığı (0.45 sn / 0.70 / 5); nihai değerler v2 ile val'de ölçülüp seçilir | Kullanıcı kararı (seçenek A): kural FPS'ten bağımsız olsun. v1 simülasyonunda (val, 5 FPS) W7/K5 recall 0.21; pencere ve oran ayarı recall/yanlış alarm dengesini değiştiriyor (`reports/v1_model_analysis.md` 7) [ML] |
| 58 | Edge geçici modeli ve pencere seçim ölçütü | Geçici model v1 (`imgsz` 960); pencere değerleri için yalnızca recall / yanlış alarm | v2'ye kadar edge'de **`yolo26s-helmet6-v1.1`, `imgsz` 1280**. Pencere değerleri v2 ile seçilirken edge'in gerçek FPS'inde sığan en az kare sayısı da ölçüttür (15) | Kullanıcı kararı: v1.1 test `no_helmet` mAP50 0.447 → 0.548; dedektör batch 1'de ~23 ms (v1 ~21 ms, prizde). Düşük FPS'te kural hiç tetiklenmeyebilir (`reports/v1_1_model_analysis.md` 6, 7) [ML] |
| 59 | v2 bölmesi | Video bazında rastgele %70/15/15 (videoset başına) | **10 dakika kuralı:** val/test videoları v1/v1.1 eğitiminde kullanılmamış ve o eğitim videolarına, v2 eğitimine ve birbirlerine > 10 dk uzak; araya düşen videolar kullanılmaz (13.4). v1.1 ve v2 aynı temiz testte karşılaştırılır; eski test ayrıca raporlanır | Kullanıcı kararı: klipler ardışık yolculuk parçaları; v1'de 15 test videosunun 9'u bir eğitim klibine ≤ 5 dk (`reports/v2_options.md` 3) [ML] |
| 60 | v2 örnekleme ve paket boyutu | 10 karede bir; paket ≤ 3–4 GB | Eğitimde **15**, val/test'te 10 karede bir; paket boyutu sınırı **kaldırıldı** (13.7) | Kullanıcı kararı: Drive'da 15 TB alan var; seçim eğitim süresi ve doğruluğa göre [ML] |
| 61 | Roboflow setleri | Destek eğitim verisi | **Değerlendirildi, reddedildi** | Kullanıcı kararı: gömülü gürültü/mozaik/döndürme, uyumsuz kutu tanımı, eksik etiket; v1.1 ile ön-etiketleme güvenilir değil (`reports/v2_options.md` 5) [ML] |
| 62 | COCO kullanımı | Tümü, eksik sınıflar v1 ile ön-etiketli | Yalnızca üzerinde kimse olmayan bisiklet görüntüleri; plaka görünen görüntüler **çıkarılır**, plaka ön-etiketlenmez | Kullanıcı kararı. RideSafe'te plakaların %99,9'u motosiklet üzerinde, otomobil plakaları etiketsiz: COCO'da etiketlemek ana veriyle çelişirdi [ML] |
| 63 | v2 eğitim ayarları | 100 epoch, `patience` 20, `batch` ve optimizer otomatik | 1280, 45 epoch, `patience` 0, `batch` 4, AdamW `lr0` 0.001; augmentation v1.1 ile aynı | Kullanıcı kararı: yalnızca verinin katkısı ölçülsün. `batch` sabit, çünkü eğitim T4/L4 oturumlarına bölünebilir [ML] |
| 64 | Edge modeli | v2'ye kadar `yolo26s-helmet6-v1.1` (karar 58) | **`yolo26s-helmet6-v2`**, `imgsz` 1280, `det_conf` 0.25 | Kullanıcı kararı. Temiz testte beş sınıf ortalaması mAP50 0.722 → 0.736; bisiklet tespiti %8 → %51, motosiklet sanma %3 → %0; hız aynı ([v2 raporu](reports/v2_model_analysis.md)) [ML] |
| 65 | Model eğitimi | v2'den sonra gerekirse yeni sürümler | **v2 projenin ana modeli; eğitim donduruldu.** Hedefli bir v3 yalnızca F9 sistem ölçümü modelin belirli bir noktada yetersiz kaldığını gösterirse değerlendirilir | Kullanıcı kararı. v2'nin v1.1'e karşı kazancı karar simülasyonuna yansımadı; genel bir yeniden eğitim yerine ölçülen eksiğe göre hedefli iş [ML] |
| 66 | `decision.*` seçimi | Değerler v2 ile seçilecekti (karar 57) | Seçim **F9'da**, edge'in gerçek FPS'inde (karar 58). **Öncelik düşük yanlış alarm:** masum birine ceza kesilmesi, kaçan bir ihlalden daha kötü; F9 raporu seçenekleri bu açıdan da sunar | Kullanıcı kararı. 5 FPS simülasyonunda ortalama güven eşiği 0.60 → 0.70: yanlış alarm ~%2,5 → ~%0,7, recall ~0,40 → ~0,29 [ML] |
| 67 | Turkish License Plate 250 | Veri planında yoktu | **Yalnızca bağımsız OCR testi**; eğitime ve ince ayara girmez. Lisans: akademik, ticari olmayan kullanım; görüntüler repoya/rapora konmaz. 2 metin ve 3 ad düzeltmesi, 5 görüntü dışarıda (245) | Kullanıcı kararı. Gerçek Türk plakası olan tek set; eğitimde kullanılırsa OCR'ın Türk formatındaki başarısı bağımsız ölçülemez [ML] |
| 68 | TR plaka etiket kontrolü yöntemi | Etiket hataları OCR'ın uyuşmadığı görüntülere bakarak düzeltilecekti | OCR'dan **önce** sabit tohumlu rastgele 50 görüntü gözle kontrol edilir ve hata oranı raporlanır (sonuç: 2/50, %4). OCR sonrası düzeltme yapılırsa sonuç **hem önceki hem düzeltilmiş** etiketlerle ayrı verilir ve düzeltme sayısı yazılır | Kullanıcı kararı. Yalnızca uyuşmayanları düzeltmek hep OCR lehine sonuç verir ve test sonucunu yapay olarak yükseltir [ML] |
| 69 | TR plaka belirsiz etiket ve hata tahmini | — | Belirsiz etiket (`06 AFM 986`): M ve N ikisi de doğru sayılır. Kalan etiket hatası örneklem dışındaki 195 görüntü üzerinden verilir: ~8 (aralık ~2–26); kusursuz OCR'ın tam eşleşme tavanı ~%96,8 (~%89,3–99,1) | Kullanıcı kararı. Örneklemdeki 2 hata düzeltildiği için hata tahmini 245 değil 195 görüntüye uygulanır [ML] |
| 70 | İki satırlı plakada satır birleştirme (7.4) | Bir kutu, dikey merkezi o satırdaki bir kutunun dikey aralığına düşerse aynı satıra girer | Bir kutu, o satırdaki bir kutuyla **dikey örtüşmesi / küçük kutunun yüksekliği ≥ 0.7** ise aynı satıra girer. Eğik plakada eski kural iki satırı birleştirip sırayı bozuyordu (RodoSol motosiklet boyut taraması 8.368 okuma: 236'sı yalnızca bu yüzden yanlış; 0.7 ile 230 düzelir, 0 bozulur; 4.000 görüntüde %46,6 → %53,3). Karşılaştırılan diğer seçenekler: OCR öncesi otomatik eğim düzeltme (522 düzelen / 257 bozulan), eğime göre gruplama (230 / 5). Eşik konfigürasyondan okunur. Tek satırlı plakanın yan yana bölünmüş kutuları aynı satırda kalmalı: birim testi istenir (TR250 verisiyle sınanamadı). Kullanıcı kararı. [ML] |
| 71 | Minimum okunabilir plaka genişliği (varsayım 2) | 1080p'de kabaca ~60–80 px | **≥ ~90 px (ön değer)**; F8 boyut taraması (RodoSol iki satır + TR250 tek satır, tek kırpma) ve v2 dedektörünün plaka recall'u (30 px üstünde ≥0,96) ile. OCR ince ayarı sonrası güncellenecek. Mesafe karşılığı 24 cm plaka genişliğiyle hesaplanır (yönetmelik: motosiklet plakası 240 mm genişlik × 150 mm yükseklik). Bölüm 3 DEV'in; kullanıcı isteğiyle ML düzenledi. Kullanıcı kararı. [ML] |
| 72 | İki satırlı plakanın okunma yöntemi | Tüm kırpma OCR (det + rec) ve satır birleştirme (7.4) | **Satır satır okuma:** kırpma (7.3 iyileştirmesiyle) iki sabit banda bölünür, her satır yalnızca tanıma modeliyle okunur, metinler üstten alta birleştirilir, sonra 7.5 düzeltmesi ve 7.6 uzlaşması. Türk bantları resmi düzene göre (yönetmelik Md. 33–35, Ek-5: plaka 240 mm genişlik × 150 mm yükseklik, iki satır) sentetik veride seçildi: üst %0–56, alt %44–96. RodoSol'de (kendi bantlarıyla) tam eşleşme %33,8 → %41,1 (format düzeltmeli %38,2 → %47,4), süre 148 → 93 ms. Hazır büyük tanıma modelleri (PP-OCRv6 medium, PP-OCRv5 server) yardımcı olmadı. Sınır: Türk iki satırlı plakası için gerçek test yok; sentetik veri fazla kolay. `docs/reports/ocr_eval.md`. Kullanıcı kararı. [ML] |
| 73 | `READ` kuralı (7.6) | Uzlaşma güveni ≥ 0.70 ve her kazanan karakter ≥ `char_conf_min` 0.50 | **Ön değer:** ek olarak (a) uzlaşma sonucunu kendi düzeltilmiş okumasıyla aynen veren **en az 2 bağımsız okuma** (farklı kareler) ve (b) `char_conf_min` **0.90** (PaddleOCR satır başına güven verdiği için pratikte satır güveni). Şartı sağlamayan sonuç `READ` olmaz, plakayı görevli girer. RodoSol gerçek izlerinde (Q'suz, ≥ 2 okuma, 1.880 iz) yanlış plaka %9,4 → %0,5, doğru `READ` %87,5 → %60, manuel %3 → %40. Eşikler F9'da ince ayarlı modelle yeniden seçilecek. `docs/reports/ocr_eval.md` 10. Kullanıcı kararı. [ML] |
| 74 | İhlalin kesinleşmesi | Yalnızca `UNREADABLE`/`NO_PLATE` manuel inceleme (FR-14); `READ` doğrudan normal ihlal | **Hiçbir ihlal görevli onayı olmadan kesinleşmez.** `READ` = OCR önerisi: görevli plaka kırpmasına bakıp onaylar veya düzeltir. OCR'ın güvenli sonuca ulaşmadığı durumda (kullanıcının "PENDING" dediği) plakayı görevli kendisi girer. Gerekçe: en sıkı kuralda bile yanlış plaka sıfır değil; masum birine ceza en kötü hata. Backend/frontend inceleme akışını, istatistikleri ve plaka aramayı etkiler; 7.6, 9, 10, 11, 12 ve FR-14/26/33 DEV ile koordineli güncellenecek (SHARED_STATE). Kullanıcı kararı. [ML] |
| 75 | OCR tanıma modeli ince ayarı (7.7) | Opsiyonel | **Yapılacak (Colab).** Ana veri gerçek RodoSol satırları (eğitim bölmesi; motosiklet iki satırı + otomobil tek satırı; otomobil katkısı ayrı deneyle), sentetik Türk satırları Türk karakter düzenini öğretmek için destek. Sentetik üreteç gerçekçi bozulmalarla kısa sürede zorlaştırılır. Önce kısa deneme koşusuyla süre ölçülür. Hazır büyük modeller yardımcı olmadı (karar 72). Kullanıcı kararı. [ML] |
| 76 | Plaka harf seti (7.5) | `[A-Z]` | **Resmi Türk seti:** A B C D E F G H I J K L M N O P R S T U V Y Z (Q, W, X yok; yönetmelik Ek karakter çizimi). Regex harf sınıfı `[A-PR-VYZ]`; konuma göre düzeltmede harf bölgesinde Q → O. TR250'de doğru okumalar değişmedi, her boyutta ~1 yanlış plaka `READ`'den çıktı (orijinal: yanlış 19 → 18). DEV uygular. Kullanıcı kararı. [ML] |
| 77 | Doküman tutarlılığı (18.1, 18.2, 19) | 18.1'de `imgsz` 960; 18.2 `prep.yaml` örneği eski; 19'da bazı ML dosyaları yok | 18.1 `imgsz` **1280** (karar 64 ile; `edge/config` iki kamerada da 1280); 18.2 örneği gerçek dosyaya göre (`classes`, `min_box_px`, `prelabel.imgsz/device`, `jobs`); 19'a `common.py`, `make_split.py`, `eval_association.py`, `ml/tests/` eklendi | Karar değişikliği yok; ML'nin 2026-12-11 tutarlılık mesajı [DEV] |
| 78 | Edge işletim parametreleri (18.1) | Sabit değer yoktu | `camera.reconnect_*` (1 → 30 sn, iki katına), `stall_seconds` 5; `evidence.jpeg_quality` 90, `clip_crf` 23, `ffmpeg`, `rejected_dir`; `uploader.*` (zaman aşımı 30 sn, tarama 2 sn, tekrar 2 → 300 sn); `runtime.track_lost_seconds` 2, `heartbeat_seconds` 10, `fps_log_seconds` 10, `state_dir`; `stream.host` 127.0.0.1, `jpeg_quality` 80 | Kodda sabit değer olmaması kuralı (NFR-09); karar mantığını etkilemeyen işletim değerleri, küçük teknik varsayım. Ayrıca: plaka kırpma sıralaması genişlik × tespit güveni × log(1 + Laplacian varyansı) (7.2, ayarlı sabit yok); saatlik sayımda track kapanınca, sınıf oyu kesinse ve en az `decision.min_frames` karede görüldüyse bir kez sayılır; sayaç saatleri UTC [DEV] |
| 79 | Görevli plakayı da okuyamazsa (karar 74) | — | Ayrı inceleme sonucu **`PLATE_UNIDENTIFIED`** ("plaka tespit edilemedi"): ihlal sayılır ama kesin plaka yoktur; istatistikte ayrı görünür, plaka aramasında çıkmaz | Kullanıcı kararı [DEV] |
| 80 | İnceleme yetkisi (FR-26, 9.2) | Yalnızca Admin | **Admin ve Operator** onaylar / plakayı düzeltir / reddeder; Auditor yalnızca okur; her inceleme audit log'a yazılır | Kullanıcı kararı; karar 74 ile inceleme günlük iş oldu [DEV] |
| 81 | Onaysız plaka önerisinin gösterimi (11.2) | READ plakası doğrudan gösterilirdi | Toast ve listede **"OCR önerisi"** etiketiyle, onaylı plakadan görsel olarak ayrı; plaka araması yalnızca onaylı (kesin) plakada | Kullanıcı kararı; onaylanmamış öneri başka birinin plakası olabilir (KVKK) [DEV] |
| 82 | TR250 bölmesi ve OCR onay kuralı | TR250'nin 245 görüntüsü tek bağımsız test (karar 67) | TR250 sabit tohumla (0) rastgele ikiye bölündü: **karar yarısı 120, test yarısı 125** (`ml/configs/ocr.yaml` → `tr250_gate`, `gate_tr250.py`). Model onayı **yalnızca karar yarısına** göre; test yarısına nihai rapora kadar bakılmaz. **Kriter** (tek kırpma, orijinal boyut): doğru READ hazır modelden az olmayacak (**≥ 105/120**) **ve** güven ≥ 0,90'daki yanlış plaka hazır modelden fazla olmayacak (**≤ 7**). Hazır model kendi en iyi ayarıyla (iyileştirmesiz), aday model edge'deki gibi 7.3 iyileştirmesiyle ölçülür | Kullanıcı kararı. İlk ince ayarlı model TR250 sonucuyla reddedildiği için set artık yeni deneme için tam bağımsız değil; kural eğitimden önce sabitlendi. Sınır: hazır modelin ve ilk modelin sonuçları iki yarıda da önceden görüldü [ML] |
| 83 | Son OCR ince ayar denemesi (koşullu karar) | Karar 75: ince ayar yapılacak | RodoSol otomobil satırları yerine **tek satırlı sentetik Türk plakaları**, daha az epoch; tek deneme. **Koşul:** model karar 82 kriterini geçemezse hazır modelle (`PP-OCRv6_small_rec`) devam edilir ve **OCR eğitimi dondurulur** | Kullanıcı kararı. İlk model (`ocr_rec_v1_all`) TR250'de geriledi (doğru READ %84,9 → %76,3; yanlış plaka %8,0 → %15,0). Olası neden (sınanmadı): tek satırlı örneklerin hepsi Brezilya düzenindeydi [ML] |
| 84 | OCR eğitimi donduruldu | Karar 83: son deneme karar 82 kriterine bağlı | Son model (`ocr_rec_v2`) kriteri **geçemedi**: karar yarısında doğru READ **101/120** (gereken ≥ 105), güven ≥ 0,90'da yanlış plaka **12** (izin verilen ≤ 7). **Hazır model `PP-OCRv6_small_rec` kalır** (`ocr.rec_model_dir: null`), OCR eğitimi dondurulur | Karar 83'ün koşulu. Ayar bir kez ölçüldü, başka ayar denenmedi; test yarısı yeni model için açılmadı. 90 px ve altında doğru okuma arttı, ama 70 ve 55 px'te güvenli yanlış da arttı (9 → 14, 3 → 16) [ML] |
| 85 | F9 ölçüm planı | PLAN F9: ölçümler F6 + F7 (+ F8) sonrası | [f9_measurement_plan.md](reports/f9_measurement_plan.md) onaylandı. **Doğruluk ölçümleri F6'yı beklemez:** edge'in kendi dedektörü, takibi ve karar hattı video dosyasından çalıştırılır. FPS, gecikme, canlı doğrulama ve nihai `decision.*` seçimi F6 bitince | Kullanıcı kararı. Edge hattı backend olmadan bir HELMET klibinde ve bir RideSafe videosunda denendi [ML] |
| 86 | HELMET bölmesi (F9) | Resmi bölme | **77 klip ayar** (Mandalay, resmi train + val), **30 klip aynı bölge testi** (Mandalay, resmi test), **33 klip görülmemiş bölge testi** (Naypyitaw, tamamı). Raporda iki test sonucu **yan yana** verilir; testler seçilen ayarla bir kez çalıştırılır | Kullanıcı kararı. Resmi bölmede iki bölge de hem eğitimde hem testte; F8'de benzer testteki başarı genelleme kanıtı çıkmadı. Sınır: yeni bölge küçük (45 ihlalli / 66 ihlalsiz motosiklet) [ML] |
| 87 | `decision.*` seçiminde ek şart | Öncelik düşük yanlış alarm (karar 66) | Karar 66 geçerli; **ek olarak kural edge'in gerçek FPS'inde çalışabilmelidir.** Ölçülen düşük FPS'te tetiklenemeyen seçenek kabul edilmez; her seçenek düşük FPS'teki recall'uyla birlikte sunulur | Kullanıcı kararı. Ara ayar (0,45 sn / en az 5 kare) 10 FPS'te 5 karenin 5'ini ister, ~8,9 FPS altında hiç ihlal üretmez [ML] |
| 88 | Takip yalnızca araçlara uygulanır (hata düzeltmesi) | 6.2: motosiklet, bisiklet ve rider track ID alır; kafalar kare kare bağlanır. Edge kodu ise bütün sınıfları ByteTrack'ten geçirip eşleşmeyen tespitleri atıyordu | ByteTrack'e yalnızca `motorcycle` ve `bicycle` verilir. `rider`, `helmet`, `no_helmet` ve `plate` her karede dedektörden alınıp ilişkilendirmeye girer | Kullanıcı kararı. F9 durak 1: 10 FPS'te 4 HELMET klibinde `no_helmet` kutularının yalnızca %14'ü takipten sonra kalıyordu. Düzeltmeyle recall RideSafe 15 FPS'te %31 → %44, HELMET'te %5 → %38; HELMET yanlış alarmı %1,4 → %6,5 ([f9_system_eval.md](reports/f9_system_eval.md)). `rider` kimliği karar mantığında kullanılmıyordu [ML] |
| 89 | Türk plakası kaydı | Karar 19: kendi video çekimi yok; F9 planında küçük bir kayıt önerilmişti | Kayıt **yapılmaz**, karar 19 geçerli. Gerçek Türk motosiklet plakasında uçtan uca okumanın ölçülmediği raporda kısıt olarak yazılır | Kullanıcı kararı [ML] |
| 90 | Edge işletim parametreleri: iki kamera koşusu (18.1) | OCR ve klip kodlama sınırsız iş parçacığı; ortak `outbox/` | `ocr.cpu_threads` 2; `evidence.clip_encoder` `h264_nvenc` (olmazsa kendiliğinden `libx264`), `clip_threads` 2; `outbox/`, `evidence_tmp/`, `outbox_rejected/` altında kamera başına klasör; paket sırası bekleyen klip kareleri RAM'de JPEG olarak tutulur; `runtime.measure_dir` (F9 ölçüm logu, varsayılan kapalı) | İki kameralı koşuda bulundu: ortak outbox'taki paket diğer kameranın anahtarıyla gidip 403 alıyordu, bekleyen ham kareler belleği tüketip süreci düşürdü. Karar mantığını etkilemeyen işletim değerleri, küçük teknik varsayım (karar 78 gibi) [DEV] |
| 91 | **Nihai karar kuralı** | Ara değerler (karar 57): `window_seconds` 0,45, `min_positive_ratio` 0,70, `min_frames` 5, `no_helmet_mean_conf_min` 0,60 | `window_seconds` **0,45**, `min_positive_ratio` **0,50**, `min_frames` **3**, `no_helmet_mean_conf_min` **0,70**. `head_count_conf` 0,25 ve `vehicle_class_ratio` 0,70 aynı | Kullanıcı kararı (karar 58, 66, 87). Ayar bölmesinde RideSafe 15 FPS: yanlış alarm %7,4 → %1,0, recall %43,6 → %37,2; 8,3 FPS'te recall %0 → %35. DEV'in canlı kayıtlarında kuralın tetiklenemediği anlar en çok %10 → %1,5 ([f9_system_eval.md](reports/f9_system_eval.md) 8.2, 8.7) [ML] |
| 92 | Aynı motosiklete tekrar ihlali önleme | Yalnızca track başına tek ihlal (6.5) | Yeni ihlalin izi, ihlali kaydedilmiş bir izin devamıysa kayıt açılmaz: kopma ≤ 1,0 sn, kutu merkezi uzaklığı ≤ 1,0 × ortalama kutu yüksekliği, yükseklik oranı ≥ 0,7 ve iki iz aynı karede ayrı kutular (IoU < 0,5) olarak görünmemiş. Değerler konfigürasyonda | Kullanıcı kararı. Ayar bölmesinde tekrarlar RideSafe 15 FPS'te 11 → 8, HELMET'te 9 → 7; doğru ihlal kaybı 0 ve 170'te 2 ([f9_system_eval.md](reports/f9_system_eval.md) 8.3) [ML] |
| 93 | Kişi sayısı hesabı | 6.6: penceredeki kafa sayılarının maksimumu | Penceredeki değerlerin **modu**; sayımdan önce IoU ≥ 0,5 ile çakışan kafa kutuları tek kafa sayılır (güveni yüksek kutu ve etiketi kalır). Kasksız sayısı da aynı birleştirmeyle. Birleştirme **yalnızca sayımda**, ihlal kararında kullanılmaz | Kullanıcı kararı. Fazla sayımın %46'sı aynı kafanın iki kutusu, %29'u yan motorun kafası. Doğruluk HELMET'te %37 → %65, RideSafe 15 FPS'te %71 → %88 ([f9_system_eval.md](reports/f9_system_eval.md) 8.4) [ML] |
| 94 | Plaka READ eşiği | `char_conf_min` 0,90, `min_agreeing_reads` 2 (karar 73, ön değer) | `char_conf_min` **0,95**, `min_agreeing_reads` 2, `consensus_conf_min` 0,70 | Kullanıcı kararı. **Gerçek Türk motosiklet plakasında ölçüm yapılamadığı için temkinli eşik seçildi.** RodoSol val'de yanlış plaka %1,4 → %0,3, doğru READ %54,5 → %40,6; kalanı görevli girer ([f9_system_eval.md](reports/f9_system_eval.md) 9.2) [ML] |
| 95 | Örtüşme eşiği ve görüntü boyutu kesinleşti | `rider_motor_overlap_min` 0,30 ve `imgsz` 1280 F9'da doğrulanacaktı | İkisi de aynı kalır | Kullanıcı kararı. 0,05 / 0,15 / 0,30 arasında anlamlı fark yok; 960 ve 640 recall'u 5–11 puan düşürüyor, dedektör kazancı birkaç ms ([f9_system_eval.md](reports/f9_system_eval.md) 8.5, 9.4) [ML] |
| 96 | Plaka formatı (7.5) kamera ayarı | Yalnızca Türk formatı (karar 76); edge, backend ve panel her kamerada aynı kuralı kullanıyor | Format **kamera ayarıdır, varsayılan `TR`**; ikinci seçenek `IN` (Hindistan standart serisi). Edge: `ocr.plate_format` (veya `--plate-format`); backend: `cameras.plate_format`; görevlinin girdiği plaka da kameranın ülkesine göre doğrulanır. TR kuralları, OCR modeli ve eşikler (karar 73, 94) değişmedi. Demo: CAM-01 `IN`, videosu RideSafe `20221010143306_0060` (v1 ve v2 bölmesinde **test**); CAM-02 `TR` | Kullanıcı kararı (2026-12-21), kod dondurmasına tek istisna. Açık veri setlerinde Türk motosiklet videosu yok; demo videolarındaki plakalar Türk kuralından geçemediği için plaka okuma canlı gösterilemiyordu. Video, plakaların okunabilir göründüğü bir sahne olarak seçildi; okuma başarısının ölçümü değildir [DEV] |
| 97 | Hindistan plakasında ülke şeridi (7.3a) | Kırpma tam genişlikte okunuyor; soldaki "IND" şeridi fazladan harf okunuyor (`LTS17C3932`) ve format kuralı okumayı eliyor | `IN` için **üst satır** bandı kırpmanın soldan %14'ü atılarak okunur (`ocr.country_strip`); alt satır tam genişlikte kalır. `TR` 0: Türk okuması bit düzeyinde aynı. OCR modeli ve eşikler değişmedi | Kullanıcı kararı (dondurmaya ikinci istisna; tercih: harf atmak yerine kırpma). Çevrimdışı, aynı kırpmalarla: demo videosunda `READ` 0/4 → 2/4; başka 4 RideSafe videosunda (45 iz) doğru 18 → 18, yanlış 0 → 0, yani genel kazanç gösterilmedi. Şeridi iki satırdan da kesmek %14'ten sonra geçerli ama yanlış plaka üretti (`TS07EA3262` → `TS07A3262`; %14'te 2, %20'de 7). Baştaki L/I harfini atma kuralı demo videosunda işe yaramadı (0/4): fazla harf satır güvenini de düşürüyor. %14 payı demo videosu da görülerek seçildi. Canlı (yalnızca CAM-01, 12–13 FPS, ~10 dk): önce 55 ihlalde 1 `READ`, sonra 45 ihlalde 8 `READ`; sekizi de aynı motosiklet (`TS17C3932`, video döngüde), gözle doğrulandı [DEV] |
| 98 | Plaka → araç ataması (6.3) ve Hindistan seri harfi (7.5) | Plaka merkezi birden çok araç kutusundaysa en yakın araca atanıyor; `IN` seri 1–3 harf | (a) **Masum sürücüye plaka atanmasını önleme:** plaka merkezi aynı karede 2+ araç kutusundaysa hiçbirine atanmaz ve okunmaz; "görüldü" sayılır (`UNREADABLE`). Ülkeden bağımsız, eşiksiz. (b) `IN` otomatik okumada seri **en çok 2 harf**; görevli 3 harfli plakayı elle girebilir | Kullanıcı kararı (2026-12-21, dondurmaya son istisna). Canlı demoda iki hata çıktı: kasksız kuryenin ihlaline yanındaki **kasklı** sürücünün plakası (`TS35D1579`) yazıldı; kuryenin plakası `TS15FTH2422` okundu (doğrusu `TS15FH2422`; karar 97'nin kırpması bu yanlışın güvenini 0,92'den 0,94–0,98'e çıkarmıştı). **Bu yüzden karar 97'deki "yanlış 0" sonucu genel değildir.** Ölçüm (temiz RideSafe testi, 16 video 12,5 FPS + riskli videolarda farklı kare örneklemeleri; toplam 270 ihlal): ihlallerde `READ` 24 → 22; giden 2 okuma yanlış motor (1) ve yanlış yazı (1), **doğru okuma 22 → 22**, kalan 22'si yazı ve sahiplik açısından gözle doğrulandı. Plakası okunabilir bütün motor izlerinde (ihlalsizler dahil) 45 → 38: 2 yanlış okuma ve ihlalsiz motorların 5 okuması gitti. Üç harfli gerçek seri görülmedi, (b)'nin gerçek kaybı bu veride 0. TR ayarlı CAM-02 videosunda plaka ataması 381 → 326 kare (−%14), `READ` önce ve sonra 0/21. **Türk motosiklet videosu olmadığı için TR'de okuma kaybı ölçülemedi**; Türk yazı kuralları değişmedi. Kalan risk: yan motor hiç tespit edilmezse plakası yine yanlış motora düşebilir (etiketli ~2.300 eşleşmede 2 kare; ikisi de park etmiş, ~15 px, okunamaz). **Kafa ataması değişmedi:** yandaki motorun kasksız kafası kasklı sürücünün motoruna yazılabiliyor (demo verisinde 6 okunmuş ihlalin 1'i, `AP28DV7786`); görevli onayı bunun için zorunlu. CAM-01 demo videosu 8 temiz test videosunun birleşimi oldu [DEV] |
| 99 | İhlaller sayfasında filtrenin korunması (11.1) | Menüden İhlaller'e dönülünce filtre sıfırlanıyor, tüm liste geliyor | Son filtre, sayfa ve sıra `sessionStorage`'da kullanıcı kimliğiyle saklanır (sekme kapanınca silinir); adres parametresizse geri yüklenir, adreste filtre varsa o geçerlidir; **Filtreleri temizle** düğmesi, giriş, çıkış ve süresi dolan oturum saklanan durumu siler. Depolama hatası yalnızca filtrenin hatırlanmaması demektir | Kullanıcı kararı (2026-12-22, dondurmaya istisna, 1. parça). Yalnızca frontend; edge, backend, eşikler ve uç noktalar değişmedi [DEV] |
| 100 | Canlı demo düğmesi (11.1, 18.4) | Demo betikle başlıyor, videolar döngüde; önceki denemelerin ihlalleri listede birikiyor | `DEMO_MODE=true` ile (varsayılan kapalı: uç noktalar 404, düğme yok). Admin **Canlı demoyu başlat**'a basınca: önceki turların ihlalleri **soft delete** (`deleted_by` boş = SYSTEM, sebep `demo reset`, audit `DEMO_RESET`), videolar baştan, edge tespiti açık; `DEMO_RUN_SECONDS` (60) sonra tespit ve video durur (`DEMO_AUTO_STOP`, SYSTEM). Çalışırken basılırsa uygulama içi onay penceresi, onayla yeniden başlar (`DEMO_RESTART`). Tur: kamerası turda ve `occurred_at` tur aralığında olan ihlal (`demo_runs`, `violations.demo_run_id`); turu olmayan ihlale (hazır demo verisi) dokunulmaz. Sıfırlanmış turun geç gelen paketi soft delete saklanır (`DEMO_LATE_DISCARD`). Süreçleri backend değil, 127.0.0.1'deki demo denetim servisi (`scripts/demo_control.mjs`) yönetir; edge'e yalnızca 127.0.0.1'de gizli anahtarlı tespit aç/kapa eklendi (`--control-port`, `--detection-off`), karar mantığı, OCR ve eşikler değişmedi. Sistem "Durdu" açılır; yedek: `-AutoRun` | Kullanıcı kararı (2026-12-22, dondurmaya istisna, 2. parça). Paylaşılan anahtar her başlatmada üretilir ve yalnızca betiğin başlattığı süreçlerin ortamına verilir (`backend/.env` değişmez). Varsayım: Operator durumu görür, düğmeyi görmez [DEV] |
| 101 | Canlı Monitör son ihlaller şeridi (11.1) | Şerit yalnızca yeni ihlalleri ekliyordu; başka sayfada verilen inceleme kararı şeritte görünmüyordu, onaylananlar bekleyenlerle karışıyordu | Şerit `violation:updated` olayıyla kartı yerinde günceller (durum, onaylanan plaka), silinen ihlali kaldırır; bütün açık panellere yansır. Şeridin üstünde sayılı sekmeler: **Bekleyen** (varsayılan), **Onaylanan**, **Plaka tespit edilemedi**, **Reddedilen**; kartta inceleme durumu etiketi. Seçili sekme kullanıcı başına sessionStorage'da tutulur (karar 99 ile aynı kural, çıkışta silinir). Şerit sınırı 20 → 50. Yalnızca frontend; backend, edge, OCR ve eşikler değişmedi | Kullanıcı kararı (2026-12-22, dondurmaya istisna). Şerit hâlâ yalnızca sayfa açıldıktan sonra gelen ihlalleri tutar; sayfa yenilenince boşalır [DEV] |
| 102 | Demo CAM-02 videosu (sentetik) | CAM-02'nin Myanmar (HELMET) videosunda plaka okunmuyordu; demoda Türk plakası gösterilemiyordu | CAM-02 = `samples/sentetik_birlesik.mp4`: yapay zekâyla üretilmiş 6 kısa klibin düz birleşimi (1920×1080, 25 FPS, 32 sn, saniyede bir anahtar kare), sağ üstte "Sentetik video (yapay zekâ ile üretildi)"; plaka ülkesi TR; panelde "CAM-02 Sentetik (yapay zekâ ile üretildi), TR". Düğmeyle her turda **bir kez** oynar (denetim servisinde kamera başına `loop`), `-AutoRun`'da döngü. Hazır demo verisi: eski 19 CAM-02 ihlali soft delete (Admin, sebepli, audit'te), sentetik videodan bir geçişle 2 ihlal (`34 KZ 4821`, `41 HS 6245`, ikisi READ ve bekliyor); toplam 84. Sunumda videonun yapay zekâyla üretildiği söylenir. Yalnızca betik, yapılandırma ve veri; edge, backend ve frontend kodu değişmedi | Kullanıcı kararı (2026-12-22; eski CAM-02 ihlallerinin soft delete'i kullanıcı seçimi). Sentetik testte 4 kasksız kişiden 2'si yakalandı (yukarıdan görünen yolcu ve şapkalı sürücü kaçtı: kamera açısı farkı); klip 6'da takip kopunca çift ihlal olabilir. Başarı ölçümü değildir [DEV] |
| 103 | Demo CAM-01 videosu (RideSafe videoseti 3) | Birleşik CAM-01 videosunun (7 dk 40 sn) ilk 60 sn'sinde, yani bir demo turunda, ~7 ihlal ve 1 doğru plaka vardı | CAM-01 = `samples/cam01_vs3_20220809135333.mp4`: eğitimde kullanılmayan RideSafe-400 videoseti 3'ten tek bir 60 sn'lik video (2560×1440, 25 FPS; ses çıkarıldı, yeniden kodlanmadı); panelde konum "Eğitimde kullanılmayan RideSafe videoseti 3'ten, Hindistan plakaları"; plaka ülkesi IN, ad ve döngü aynı. Eski video `samples/cam01.mp4` olarak duruyor. Hazır demo verisine yeni videonun bir düğme turundan 16 ihlal eklendi (`demo_run_id` boşaltıldı: hazır veri; tur kaydı silindi); toplam 100. Önerilen canlı onay `TS 07 HD 7562`, canlı reddetme `AP 28 CE 5133`. Yalnızca betik, yapılandırma ve veri; edge, backend ve frontend kodu değişmedi | Kullanıcı kararı (2026-12-23). Dört aday video etiketlerle karşılaştırıldı; yalnızca bu video plaka okudu. Etikete göre 22 kasksız sürücülü motosikletten 12'si yakalandı, kasksız kişi olmadan yazılmış ihlal görülmedi; 5 okumanın yazısı doğru, ama `AP 28 CE 5133` iki kayıtta yandaki kasklı sürücünün motoruna yazıldı. Takip kopunca aynı araç tekrar kaydedilebilir; plaka bazlı tekrar birleştirme gelecek çalışmadır. Başarı ölçümü değildir [DEV] |

---

## 23. Kaynaklar

**Veri setleri**
- RideSafe-400 (Hugging Face): https://huggingface.co/datasets/6619-yogesh/RideSafe-400
- DashCop proje sayfası: https://dash-cop.github.io/
- HELMET dataset (OSF): https://osf.io/4pwj8/
- RodoSol-ALPR: https://github.com/raysonlaroca/rodosol-alpr-dataset
- COCO: https://cocodataset.org
- Roboflow — Motorcycle Helmet and License plate detection: https://universe.roboflow.com/object-detection-helmetslicense/motorcycle-helmet-and-license-plate-detection
- Roboflow — Helmet Detection and Number Plate Detection: https://universe.roboflow.com/helmetdetection-and-numberplatedetection/helmet-detection-and-number-plate-detection-gqppa
- Roboflow — Helmet, Rider, ANPR Detection: https://universe.roboflow.com/onlytusik/helmet-rider-anpr-detection
- (Opsiyonel) EdgeVision Dataset: https://data.mendeley.com/datasets/j82bnw7gsr/1
- (Opsiyonel) Roboflow — Triple Ride Detection: https://universe.roboflow.com/harshas-workspace/triple-ride-detection

**Makaleler**
- *DashCop: Automated E-ticket Generation for Two-Wheeler Traffic Violations Using Dashcam Videos* (WACV 2025). https://arxiv.org/abs/2503.00428
- Lin, Deng, Albers, Siebert (2020). *Helmet Use Detection of Tracked Motorcycles Using CNN-Based Multi-Task Learning.* IEEE Access. https://doi.org/10.1109/ACCESS.2020.3021357
- Siebert, Lin (2020). *Detecting motorcycle helmet use with deep learning.* https://arxiv.org/abs/1910.13232
- Laroca et al. (2022). *On the Cross-dataset Generalization in License Plate Recognition* (RodoSol-ALPR). https://arxiv.org/abs/2201.00267
- Sapkota, Karkee. *Ultralytics YOLO Evolution: YOLO26, YOLO11, YOLOv8, YOLOv5.* https://arxiv.org/abs/2510.09653
- *PP-OCRv6* teknik raporu. https://arxiv.org/abs/2606.13108

**Araçlar ve dokümantasyon**
- Ultralytics (YOLO26, eğitim, resume): https://docs.ultralytics.com
- Google Colab: https://colab.research.google.com
- PaddleOCR / PP-OCRv6: https://www.paddleocr.ai
- NestJS: https://docs.nestjs.com — WebSockets: https://docs.nestjs.com/websockets/gateways
- Prisma: https://www.prisma.io/docs
- MediaMTX: https://github.com/bluenviron/mediamtx
- Hugging Face Hub (`snapshot_download`): https://huggingface.co/docs/huggingface_hub

**Mevzuat**
- 2918 sayılı Karayolları Trafik Kanunu, m.78 (koruma başlığı)
- Karayolları Trafik Yönetmeliği, m.150 ve ek 1 sayılı cetvel (sürücü ve yolcu koruyucu tertibatı)
