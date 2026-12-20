# F9 — Sistem seviyesi değerlendirme: nihai rapor

Hazırlayan: ML (ölçüm, rapor); hız ve gecikme koşuları DEV ([f9_performance.md](f9_performance.md)). Tarih: 2026-12-20. Ayrıntılar ve ayar seçimi: [f9_system_eval.md](f9_system_eval.md). Plan: [f9_measurement_plan.md](f9_measurement_plan.md).

Model `yolo26s-helmet6-v2`, `imgsz` 1280, edge commit `c662733` (karar 91–95 uygulanmış). Köşeli parantezler %95 aralık (klip/video bazlı bootstrap).

## 1. Özet

- **Sistem ihlal bulur ama tek başına ceza kesemez.** Test bölmelerinde ihlallerin üçte biri yakalandı (kalabalık sahnede %31, RideSafe'te %33). Üretilen ihlallerin, etiketlere göre, kalabalık sahnede ~%43'ü, diğer setlerde ~%15'i yanlış. Görevli onayı (karar 74) zorunlu bir güvenlik adımıdır.
- **Yanlış plaka riski düşük tutuldu:** READ kuralı RodoSol testinde 1.880 izde 3 yanlış plaka verdi (%0,16). Bedeli: izlerin %56'sında plakayı görevli giriyor. Gerçek Türk motosiklet plakasında ölçüm yapılamadı (karar 89).
- **Canlı hat ile dosya sonucu tutarlı:** HELMET videosunda canlı edge'in 210 ihlalinin 204'ü dosyadan geçirilen aynı karelerde de çıkıyor (%97,6 uyum).
- **Hız hedefi karşılandı, gecikme hedefi yalnızca seyrek ihlalde:** kamera başına 10–13 FPS. Seyrek ihlalde ihlal 11 sn içinde ekranda (medyan). Dakikada ~20 ihlalde OCR ve paketleme yetişmiyor; bekleme dakikalara çıkıyor.

## 2. Nihai ayarlar (kullanıcı kararları)

| Konu | Değer | Karar |
|---|---|---|
| Karar kuralı | pencere 0,45 sn, oran 0,50, en az 3 kare, ortalama `no_helmet` güveni ≥ 0,70 | 91 |
| Tekrar önleme | kopma ≤ 1 sn, merkez uzaklığı ≤ 1,0 kutu yüksekliği, yükseklik oranı ≥ 0,7; iki iz aynı karede ayrı kutu olarak görülmemiş | 92 |
| Kişi sayısı | penceredeki modu, üst üste kafa kutuları (IoU ≥ 0,5) yalnızca sayımda birleştirilir | 93 |
| READ | en az 2 aynı okuma, satır güveni ≥ 0,95, uzlaşma güveni ≥ 0,70 | 94 |
| Kafa → motosiklet örtüşmesi, görüntü boyutu | 0,30; 1280 | 95 |
| Takip | yalnızca `motorcycle` ve `bicycle` | 88 |

Ayarlar ayar seçimi bölmelerinde seçildi; test bölmeleri ayarlar commit edildikten sonra bir kez çalıştırıldı (karar 56) ve sonuçlara göre hiçbir ayar değişmedi.

## 3. Sistem seviyesi (PROJE 15.2)

### 3.1 Test sonuçları

| | HELMET, aynı bölge (Mandalay) | HELMET, yeni bölge (Naypyitaw) | RideSafe test |
|---|---|---|---|
| Kaynak, kare hızı | 30 klip, 10 FPS | 33 klip, 10 FPS | 16 video, 12,5 FPS |
| **İhlal recall** | 51/165 = %30,9 [22,4–41,5] | 41/45 = %91,1 [83,3–97,8] | 84/254 = %33,1 [17,6–44,6] |
| **Yanlış alarm oranı** | 34/523 = %6,5 [4,2–9,2] | 6/66 = %9,1 [2,6–16,1] | 10/246 = %4,1 [0–8,7] |
| **İhlal precision** | %57,3 [43,4–70,9] | %83,7 [72,5–93,5] | %84,9 [78,4–97,4] |
| **Kişi sayısı doğruluğu** | 36/51 = %70,6 [55,3–86,4] | 30/41 = %73,2 [56,2–88,1] | ölçülmedi |
| **Kasksız sayısı doğruluğu** | 33/51 = %64,7 [51,6–79,0] | 30/41 = %73,2 [59,5–87,1] | ölçülmedi |
| Tekrarlı ihlal | 1 | 8 | 14 |

- Precision, etiketsiz nesnedeki ihlali yanlış sayar. HELMET'te bunların hepsine gözle bakıldı: 6'sının 6'sında kasksız biri açıkça görünüyor (etiket eksiği). Sayılar etiketlerin ham halidir.
- RideSafe'te kişi sayısı referansı yok; motosiklete bağlı sürücü sayısı farklı bir büyüklük.
- Yeni bölgedeki yüksek recall sistemin yeni yerde daha iyi olduğunu göstermez: sahne sakin (klip başına ~3 motosiklet, aynı bölgede ~23) ve küme küçük.
- **Testte yanlış alarm ayar bölmesinden yüksek:** HELMET aynı bölge %4,0 → %6,5, RideSafe 15 FPS %1,0 → %3,7. Aralıklar örtüşüyor; geçerli sayı test sayısıdır.

RideSafe test, kare hızına göre (canlı edge 9,7–13,1 FPS ölçüldü):

| FPS | Recall | Yanlış alarm | Precision |
|---|---|---|---|
| 15 | 86/254 = %33,9 [19,7–45,9] | 9/246 = %3,7 [0–8,3] | %86,0 |
| 12,5 | 84/254 = %33,1 [17,6–44,6] | 10/246 = %4,1 [0–8,7] | %84,9 |
| 10 | 64/254 = %25,2 [14,0–35,5] | 5/246 = %2,0 [0–4,3] | %83,1 |
| 8,3 | 58/254 = %22,8 [13,5–34,6] | 5/246 = %2,0 [0–4,3] | %86,6 |

Arkadan görünen 10 videoda 12,5 FPS'te recall %39,5, yanlış alarm %4,6.

### 3.2 Ablasyon: tek kare kuralı ve kayan pencere (ayar seçimi bölmesi)

Yanlış alarm / recall (%). Test bölmesinde yalnızca seçilen kural çalıştırıldı.

| Kural | RideSafe 15 FPS | RideSafe 10 FPS | RideSafe 8,3 FPS | HELMET 10 FPS |
|---|---|---|---|---|
| Tek kare, güven ≥ 0,70 | 9,8 / 45,5 | 9,3 / 42,3 | 7,8 / 39,7 | 19,6 / 53,7 |
| Ara ayar 0,45 sn / 0,70 / 5 kare / 0,60 | 7,4 / 43,6 | 3,9 / 37,2 | **0 / 0** | 6,5 / 38,1 |
| **Nihai 0,45 sn / 0,50 / 3 kare / 0,70** | **1,0 / 37,2** | **1,5 / 35,9** | **1,5 / 35,3** | **4,0 / 31,0** |

Aynı güven eşiğinde pencere, yanlış alarmı RideSafe'te 5–10 kat, HELMET'te ~5 kat azaltıyor; recall bedeli 4–23 puan. Ara ayar 8,3 FPS'te hiç ihlal üretmiyordu (karar 87'deki risk).

### 3.3 Kural, canlı kare hızında tetiklenebiliyor mu? (karar 58)

DEV'in kare zamanlarıyla: 0,45 sn'lik pencerede 3 kareden az kare bulunan an payı. B3'te (nihai ayar, iki kamera) iki kamerada da %0. Ara ayarda bu pay 10 FPS'lik kaynakta %10'du. Kural FPS bakımından ayrıntılı olarak [f9_system_eval.md](f9_system_eval.md) 8.7'de.

### 3.4 Kasklı kafanın `no_helmet` sanılması

Dedektör düzeyinde (v2, tespit edilen kafalar, güven ≥ 0,25): val %7,8 [3,8–12,8], test %7,2 [3,9–13,0] ([v2_model_analysis.md](v2_model_analysis.md) 4). Sistem düzeyinde HELMET test yanlış alarmlarının en sık görülen nedeni de bu.

### 3.5 Diğer F9 maddeleri

- **`rider_motor_overlap_min`:** 0,05 / 0,15 / 0,30 için kafa → motosiklet doğruluğu %96,9 / %96,8 / %96,8; ihlal sonuçları arasında anlamlı fark yok → 0,30.
- **Park halindeki motosikletler:** 77 HELMET klibinde hareketsiz 12 iz; nihai kuralla hiçbiri ihlal üretmedi. Örnek küçük; ek kural gerekçesi yok.
- **`imgsz`:** 960 recall'dan 3–6, 640 5–11 puan götürüyor; dedektör kazancı 1–5 ms → 1280.

### 3.6 Edge'in kendi koduyla yeniden üretim

Test sonuçları, DEV'in uygulamasından önce, kuralın ML tarafındaki referans kopyasıyla üretildi. Aynı önbelleklenmiş tespitler edge `c662733`'ün `CameraPipeline`'ından (tekrar önleme ve kişi sayısı edge'in kendisinde) yeniden geçirildi; ayar değişmedi.

| Koşu | İhlal: referans / edge | Fark |
|---|---|---|
| HELMET test, aynı bölge | 90 / 89 | 1 tekrar daha az (oranlar aynı) |
| HELMET test, yeni bölge | 57 / 57 | yok |
| RideSafe test 15 / 12,5 / 8,3 FPS | 119 / 117 / 82, aynı | yok |
| RideSafe test 10 FPS | 92 / 91 | 1 etiketsiz ihlal az, 1 doğru ihlal başka bir izde; recall ve yanlış alarm aynı |
| Ayar bölmeleri (HELMET 10, RideSafe 15) | 238 / 237, 71 / 71 | HELMET'te 1 doğru ihlal az (168 → 167) |

**Farkın nedeni:** edge'de bir iz kaybolup aynı numarayla geri gelince yeni bir iz durumu açılıyor ve eski kutu geçmişi siliniyor; referans kopya aynı numaranın bütün geçmişini kullanıyordu. Tekrar önleme bu yüzden 8 koşunun 3'ünde 1–2 ihlali farklı sınıflandırıyor. Etkisi her iki yöne de var ve oranları değiştirmiyor; edge'in davranışı geçerli kabul edildi.

## 4. Canlı hat ile dosya tutarlılığı (B3)

Canlı koşu: iki kamera, 10 dk, nihai ayar (DEV, `edge/measure/b3_2cam`). Aynı video dosyadan, canlı hattın işlediği karelerle geçirildi (`ml/evaluate/compare_live.py` v1.1.0):
- Kare, logdaki `stream_ms`'ten seçildi; videonun döngüdeki konumu kare başına tespit sayısından bulundu. CAM-02'de tespit sayısı farkı 0,0, yani kare eşlemesi tam.
- Kural zamanı canlıdaki yakalama zamanı.
- Tekrar önleme yalnızca edge'in içinde çalıştı, ölçüm kodunda ayrıca uygulanmadı.
- İki ihlal, araları ≤ 0,5 sn ve araç kutuları IoU ≥ 0,5 ise aynı sayıldı; ilk 30 sn atıldı.

| Kamera (video) | Canlı | Dosya | Ortak | Uyum | Canlının önceki döngüyle uyumu | Ortak ihlalde kişi / kasksız sayısı aynı |
|---|---|---|---|---|---|---|
| CAM-01 (RideSafe, 1440p) | 10 | 10 | 10 | %100 | %100 | 10/10, 10/10 |
| CAM-02 (HELMET, 10 FPS) | 210 | 208 | 204 | **%97,6** | %90,3 | 203/204, 204/204 |

- Uyum = 2 × ortak / (canlı + dosya).
- Kalan %2–3'lük fark sıkıştırılmış yayından ve zamanlamadan geliyor: aynı videonun iki döngüsü bile kendi arasında %90 uyuşuyor.
- Eski ayarla (B2) uyum %85, döngüler arası uyum %67–72 idi. Yeni kural tek kare kaybına daha az duyarlı görünüyor; bu yalnızca bir gözlem, ayrıca test edilmedi.
- Canlıda tekrar önleme 0 ihlal düşürdü; dosyada da düşürmedi.
- Her ihlal aynı 60 saniyenin döngüsünden gelir; satırlar bağımsız örnek değildir. CAM-01'de yalnızca 10 ihlal var.
- Yayın başlangıcından hesaplanan ikinci konum tahmini ~2 sn farklı çıktı (tespit sayısı eşlemesi tam olduğundan sonuç ondan alındı).

## 5. Plaka okuma (PROJE 15.3)

| Metrik | Veri | Sonuç |
|---|---|---|
| Tam eşleşme, tek kırpma | TR250 (gerçek Türk, tek satır, otomobil) | %84,9 [80,4–89,4] özgün boyut; 90 px %80,1; 70 px %61,4 |
| Karakter doğruluğu | TR250 | %95,9 özgün boyut |
| Tam eşleşme, tek kırpma | RodoSol motosiklet (iki satır) | %70,8 özgün boyut; 90 px %67,9; 55 px %50,5 |
| Tam eşleşme | Sentetik iki satırlı Türk | 55 px'te bile ~%97 (gerçek veriden belirgin kolay; yalnızca yön gösterir) |
| Tek okuma vs çoklu kare kuralı | RodoSol test, 1.880 iz | Eski edge kuralı: doğru %87,5, **yanlış %9,4**. **Nihai kural: doğru %43,6 [39,8–47,2], yanlış %0,16 [0–0,37]**, görevliye %56,3 |
| `plate_status`, ihlallerde (ayar bölmesi, nihai kural) | RideSafe 15 FPS (74 ihlal) / HELMET 10 FPS (243 ihlal) | NO_PLATE %11 / %63; READ 0 / 0; kalanı UNREADABLE |
| `plate_status`, canlı (B3) | CAM-01 11 ihlal | READ 0 (yabancı plakalar; beklenen) |

- Ayrıntılar: [ocr_eval.md](ocr_eval.md), [f9_system_eval.md](f9_system_eval.md) 9.
- Videolardaki plakalar Hindistan ve Myanmar plakası; READ olmaması beklenen. Plakası görülen 1.161 izin hiçbiri yanlışlıkla Türk plakası olarak okunmadı.
- 0,95 eşiğinin gerekçesi: gerçek Türk motosiklet plakasında ölçüm yapılamadığı için temkinli eşik seçildi (karar 94).

## 6. Performans (PROJE 15.4; DEV'in ölçümleri)

| Koşu | FPS ortalama / en düşük %5 | Karar → bildirim, sn (medyan / %95) | Not |
|---|---|---|---|
| B1/B2, 1 kamera, 1440p | 13,1 / 12,5 | 6,3 / 7,3 | seyrek ihlal |
| B2, 2 kamera, CAM-01 1440p | 12,8 / 12,0 | 9,1 / 11,7 | |
| B2, 2 kamera, CAM-02 HELMET 10 FPS | 9,8 / 9,4 | 259 / 323 | yoğun ihlal, kuyruk |
| **B3, nihai ayar, CAM-01** | **12,7 / 11,8** | **11,0 / 15,3** | makine daha yüklüydü |
| **B3, nihai ayar, CAM-02** | **10,0 / 9,8** | **279 / 299** | dakikada ~21 ihlal gelir, ~11 paketlenir |

- Dedektör + takip 35–53 ms (medyan); OCR kırpma başına 163–464 ms medyan (CPU). Darboğaz GPU değil, CPU ve RAM.
- HELMET kaynağı 10 FPS olduğundan o kamerada hızı kaynak sınırlıyor.
- 815 + 231 ihlalin hiçbiri kaybolmadı (B2 + B3: hepsi paketlendi, kabul edildi, bildirildi).
- `.pt` ile ONNX/TensorRT karşılaştırması yapılmadı (opsiyonel).

## 7. Kabul kriterleri ve gereksinimler

| Madde | Durum |
|---|---|
| 15.2 ve 15.4 tabloları `reports/`'ta (PLAN F9 kabul kriteri) | ✅ bu rapor |
| FR-39: değerlendirme script'i HELMET ve RideSafe testinde 15.2 metriklerini üretir | ✅ `ml/evaluate/final_eval.py` (v1.1.0, edge'in kendi koduyla) |
| NFR-01: kamera başına ≥ ~10 FPS, ölçülüp raporlanır | ✅ 10,0–13,1 FPS ortalama; 10 FPS kaynakta 9,8 en düşük %5 (kaynak sınırı) |
| NFR-02: ihlal birkaç saniyede dashboard'da | ⚠️ ölçüldü; **seyrek ihlalde 6–11 sn**. Dakikada ~11'den çok ihlalde OCR/paketleme kuyruğu birikiyor ve gecikme dakikalara çıkıyor. HELMET videosundaki yoğunluk aynı 60 saniyenin döngüsü; gerçek trafikte ne kadar sık olacağı bilinmiyor |
| FR-08: her iz için en fazla bir ihlal | ✅ edge; ek olarak motosiklet başına tekrar önleme (karar 92). Tekrarlar tamamen bitmedi (RideSafe testinde 117 ihlalde 14) |

## 8. Sınırlar

- **Gerçek Türk motosiklet plakasında uçtan uca ölçüm yok** (karar 19, 89). Plaka sonuçları Brezilya, sentetik ve Türk otomobil plakalarından.
- **Hedef sahne ölçülmedi:** HELMET yandan ve önden, 10 FPS, kalabalık trafik; RideSafe hareketli kamera, 16 video. Sabit, arkadan gören bir Türkiye kamerası için oranlar tahmin olarak kullanılamaz.
- Küçük kümeler: RideSafe test 16 video, HELMET yeni bölge 45 ihlalli motosiklet; aralıklar geniş.
- Etiketler düzeltilmedi; bir kısım "yanlış alarm" gerçek ihlal (etiket eksiği).
- Canlı koşular birer kez yapıldı; makine yükü koşular arasında farklıydı (B3'te CPU medyanı %97).

## 9. Açık konular (karar gerektirmeyen notlar)

- **Edge iz geçmişi (DEV'e bilgi):** aynı numarayla geri gelen izin geçmişi siliniyor (3.6). Etkisi ölçüldü, küçük ve iki yönlü; değişiklik önerilmiyor.
- **Paketleme kuyruğu:** yoğun ihlalde gecikme dakikalara çıkıyor (6). Çözüm seçenekleri (OCR'ın kırpma sayısı, ayrı süreç sayısı) DEV'in alanında; gerekiyorsa F10'da değerlendirilebilir.
- **F9 sonrası temizlik:** DEV, kullanıcıya listeyi gösterip deneme verilerini silebilir (PLAN F9).

## Yeniden üretim

```
edge\.venv\Scripts\python ml/evaluate/final_eval.py --config ml/configs/system_eval.yaml                 # test, edge'in kendi kodu
edge\.venv\Scripts\python ml/evaluate/final_eval.py --config ml/configs/system_eval.yaml --offline-rules # referans kopya
edge\.venv\Scripts\python ml/evaluate/compare_live.py --config ml/configs/system_eval.yaml --log edge/measure/b3_2cam/CAM-02_20261220_233128.jsonl --video samples/cam02.mp4 --pub-start edge/measure/b3_2cam/pub2.start --keyframe 2
```

Ham tespit önbellekleri ve sonuç dosyaları git dışında: `ml/datasets/work/analysis/f9/`.
