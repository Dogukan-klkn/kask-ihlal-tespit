# ML özeti: kask ihlali tespiti ve plaka okuma

Hazırlayan: ML. Tarih: 2026-12-21. Kapsam: veri, dedektör (v1 → v1.1 → v2), OCR, sistem seviyesi değerlendirme (F9).
Bu belge bir özet. Her sayının ayrıntısı ve yöntemi bağlantı verilen raporda. Köşeli parantezler %95 güven aralığıdır (video veya klip bazlı bootstrap).

## 1. Ana mesajlar

1. **Veri çeşitliliği ve çözünürlük modeli iyileştirdi; aynı veriyle daha uzun eğitim iyileştirmedi.**
   - 1280 piksel çözünürlük kasksız kafa mAP50'yi 0,447'den 0,548'e çıkardı.
   - İkinci videoseti ve temiz bölme bisiklet tespitini %8'den %51'e çıkardı.
   - Kalan ana sınır küçük kafalar: 16 pikselin altındaki kasksız kafaların ~%75'i kaçıyor.
2. **Ölçüm, yanlış alarmı en az tutacak biçimde kuruldu.**
   - Kayan pencere, tek kare kararına göre yanlış alarmı 5–10 kat azaltıyor.
   - Plakada yanlış okuma %9,4'ten %0,16'ya indi. Bunun bedeli, plakaların yarısından fazlasını görevlinin girmesi.
3. **Sistem görevliye yardımcı olur, tek başına ceza kesemez.**
   - Testte ihlallerin yaklaşık üçte biri yakalanıyor.
   - Kalabalık sahnede üretilen ihlallerin etiketlere göre %43'ü yanlış.
   - Görevli onayı bir güvenlik adımı olarak tasarıma girdi.
4. **Benzer veride iyi sonuç genelleme kanıtı değildir.**
   - OCR ince ayarı Brezilya plakalarında %74'ten %99'a çıktı, ama gerçek Türk plakalarında hazır modelin gerisinde kaldı ve yanlışlarını daha emin yaptı.
   - Bu yüzden model onayı bağımsız gerçek veriyle ve önceden yazılmış bir kuralla verildi.

## 2. Veri setleri

| Veri | Kullanım | İçerik | Not |
|---|---|---|---|
| **RideSafe-400** | Dedektör eğitimi, val/test, sistem testi | Dashcam, 400 video (~60–72 sn); v1: videoset1 (100 video), v2: videoset1 + videoset2 (200 videonun 163'ü; temiz bölmeyi bozan 37 video dışarıda) | Kafa, kask, plaka, sürücü ve motosiklet kutuları; sürücü–motosiklet bağı etiketli |
| **COCO 2017 alt kümesi** | `bicycle` | v2'de üzerinde kimse olmayan 294 bisiklet görüntüsü | Ön-etiketleme yapılmadı (karar 62) |
| **HELMET (Myanmar)** | Yalnızca sistem değerlendirmesi | 140 klip × 100 kare, 10 FPS, yandan/önden, kalabalık | Motosiklet düzeyinde etiket (kişi sayısı, kask var/yok), kafa kutusu yok; eğitime girmedi |
| **RodoSol-ALPR** | Plaka okuma testi | 10.000 motosiklet görüntüsü, iki satırlı Brezilya plakası | Türk düzeni değil |
| **Turkish License Plate 250 (TR250)** | Plaka okuma testi | 250 gerçek Türk otomobil plakası, tek satır | Görüntüler repoya ve raporlara konmaz; yalnızca sayısal sonuç |
| **Sentetik Türk motosiklet plakası** | Bant ayarı, uzlaşma, OCR ince ayar denemesi | Resmî düzene göre üretilmiş iki satırlı plakalar | Gerçek veriden belirgin kolay; yalnızca yön gösterir |
| Roboflow setleri | — | — | İncelendi ve reddedildi: gömülü gürültü/mozaik, farklı kutu tanımı, eksik etiket (karar 61) |

**Veri paketleri:**
- `helmet6_v1`: videoset1, 9.732 eğitim / 1.958 val / 1.850 test görüntüsü.
- `helmet6_v2`: 12.707 eğitim (12.457 RideSafe + 250 COCO) / 2.266 val / 2.017 test görüntüsü; 131 / 16 / 16 video.

**Temiz bölme (karar 59–60):** RideSafe videoları ardışık yolculuk parçaları. v1'in rastgele bölmesinde test videolarının 5'i bir eğitim klibine 2 dakikadan yakındı.
- v2'de val/test videoları her eğitim klibinden en az 10 dakika uzak seçildi.
- v1 ve v1.1 sonuçları eski testte, v2 sonuçları temiz testte; iki test doğrudan karşılaştırılamaz.

Ayrıntı: [PROJE.md](../PROJE.md) 13, [v2_options.md](v2_options.md).

## 3. Dedektör: v1 → v1.1 → v2

Model YOLO26s, 6 sınıf (`motorcycle, bicycle, rider, helmet, no_helmet, plate`), Colab'da eğitildi; çıkarım laptop RTX 3050'de FP16.

| Sürüm | Değişiklik | Katkı | Kaynak |
|---|---|---|---|
| **v1** | videoset1, `imgsz` 960 | Hattı ve ön-etiketlemeyi doğruladı. Eksik eğitildi: 34 epoch'ta erken durdu, en iyi epoch 14. Kasksız kafaların %24'ü `helmet` sanılıyor | [v1_model_analysis.md](v1_model_analysis.md) |
| **v1.1** | Aynı veri, `imgsz` **1280** (optimizer ve takvim de değişti) | Test mAP50 0,600 → **0,676**, mAP50-95 0,336 → 0,401; `no_helmet` mAP50 0,447 → 0,548. 5 FPS karar simülasyonunda kasksız motosiklet yakalama %21 → %38. Epoch 30'dan sonra aşırı öğrenme: daha uzun eğitim kazandırmıyor | [v1_1_model_analysis.md](v1_1_model_analysis.md) |
| **v2** | videoset2 + temiz bölme + COCO bisikletleri, AdamW sabit `lr0` | Temiz testte 5 sınıf ortalaması mAP50 0,722 → **0,736** (+0,014 [+0,007 … +0,027]). Bisiklet tespiti %8 → **%51**, motosiklet sanılan bisiklet %3 → %0. Aşırı öğrenme azaldı | [v2_model_analysis.md](v2_model_analysis.md) |

v1.1'de birden çok şey birlikte değiştiği için kazancın ne kadarının çözünürlükten geldiği ayrıştırılamıyor.

**v2 nihai test sonuçları (temiz test, 16 video, mAP50, aynı kodla):**

| Sınıf | v1.1 | **v2** | Fark [%95 aralık] | v2, arka görünüm (10 video) |
|---|---|---|---|---|
| motorcycle | 0,846 | **0,852** | +0,005 [−0,012 … +0,031] | 0,869 |
| rider | 0,834 | **0,836** | +0,002 [−0,006 … +0,015] | 0,840 |
| helmet | 0,672 | **0,714** | +0,042 [+0,018 … +0,071] | 0,769 |
| no_helmet | 0,586 | **0,600** | +0,015 [+0,003 … +0,031] | 0,648 |
| plate | 0,673 | **0,676** | +0,003 [−0,001 … +0,017] | 0,794 |
| **Ortalama** | 0,722 | **0,736** | +0,014 [+0,007 … +0,027] | 0,784 |

- Colab'ın resmî değeri temiz testte mAP50 0,685, mAP50-95 0,440 (bisiklet dahil 6 sınıf; [models/README.md](../../models/README.md)). Karşılaştırma yukarıdaki tabloyla yapılmalı.
- Kasklı → `no_helmet` (sahte ihlal yönü): test %7,2 [3,9–13,0], val %7,8 [3,8–12,8]. Kasksız → `helmet` (kaçan ihlal yönü): test %12,3, val %12,5.
- Boya göre `no_helmet` recall'u (test, güven ≥ 0,25): < 16 px 0,25; 16–32 px 0,70; ≥ 64 px 0,95.
- `det_conf` 0,25 (val'de kafa sınıflarının en iyi F1 noktası 0,27–0,31; fark < 0,01). Hız: batch 1, 1080p, ~20–23 ms.
- Kısıt: tek tohumla tek eğitim; 16 videoluk test aralıkları geniş.

## 4. Plaka okuma (OCR) ve ince ayar bulgusu

Hazır PP-OCRv6 small (CPU); iki satırlı plaka satır satır okunuyor, Türk formatına göre konuma bağlı düzeltme yapılıyor, çok kareli uzlaşma var.

| Ölçüm | Sonuç |
|---|---|
| TR250, tek kırpma, tam eşleşme | Özgün boyut %84,9 [80,4–89,4]; 90 px %80,1; 70 px %61,4; 55 px %20,7. Karakter doğruluğu %95,9 |
| RodoSol motosiklet, tek kırpma, tam eşleşme | Özgün boyut %70,8; 90 px %67,9; 55 px %50,5 |
| Dedektörün plaka recall'u | 30 pikselin üstündeki plakaların %96–99'u bulunuyor; sınırı OCR çiziyor |
| Çalışma gereksinimi | Plaka genişliği ≥ ~90 px (ön değer). 1080p ve 30° yatay görüş açısında kameraya ~9,6 m'den yakın geçiş demek |
| **READ kuralı, RodoSol testi (1.880 iz)** | Eski kural: doğru %87,5, **yanlış %9,4**. **Nihai kural (2 aynı okuma, satır güveni ≥ 0,95): doğru %43,6 [39,8–47,2], yanlış %0,16 [0–0,37]**, görevliye kalan %56,3 |

**0,95 eşiğinin gerekçesi (karar 94):** gerçek Türk motosiklet plakasında ölçüm yapılamadığı için temkinli eşik seçildi.

**İnce ayar bulgusu (karar 84):** tanıma modeli iki kez ince ayarlandı.

| Test (tek görüntü) | Hazır | İnce ayar 1 | İnce ayar 2 |
|---|---|---|---|
| RodoSol motosiklet (eğitime benzer) | %73,8 | **%99,3** | **%98,8** |
| Sentetik Türk (aynı üreteç) | %67,0 | %79,9 | %80,2 |
| **Gerçek Türk, TR250 (bağımsız)** | **%84,9** (245) / **%87,5** (120) | %76,3 (245) | %84,2 (120) |

- Gerçek Türk plakasında 1. model 30 plaka kaybetti, 9 kazandı (p = 0,001). 2. modelin farkı küçük (p = 0,42), ama önceden yazılan onay kriterini geçemedi.
- Daha tehlikelisi: güveni ≥ 0,90 olan yanlış okuma sayısı 1. modelde 15'ten 30'a, 2. modelde 7'den 12'ye çıktı. READ kuralı güvene dayandığı için bu yanlışlar elenemez.
- En olası neden (sınanmadı): eğitim ve gerçek görüntüler arasındaki görüntü farkı. Hazır model kaldı.

Ayrıntı: [ocr_eval.md](ocr_eval.md) 1, 4, 10, 13.

## 5. Sistem seviyesi sonuçlar (F9)

**Nihai ayarlar:**
- Karar penceresi 0,45 sn, oran 0,50, en az 3 kare, ortalama `no_helmet` güveni ≥ 0,70 (karar 91).
- Tekrar önleme (karar 92); kişi sayısı mod ile (karar 93).
- Yalnızca araçlar takip edilir (karar 88); `imgsz` 1280 (karar 95).

Ayarlar ayar seçimi bölmelerinde seçildi; test bölmeleri bir kez çalıştırıldı.

| | HELMET aynı bölge | HELMET yeni bölge | RideSafe test (12,5 FPS) |
|---|---|---|---|
| Recall | 51/165 = %30,9 [22,4–41,5] | 41/45 = %91,1 [83,3–97,8] | 84/254 = %33,1 [17,6–44,6] |
| Yanlış alarm (ihlalsiz motosiklet) | 34/523 = %6,5 [4,2–9,2] | 6/66 = %9,1 [2,6–16,1] | 10/246 = %4,1 [0–8,7] |
| Precision | %57,3 [43,4–70,9] | %83,7 [72,5–93,5] | %84,9 [78,4–97,4] |
| Kişi sayısı doğru | %70,6 [55,3–86,4] | %73,2 [56,2–88,1] | ölçülmedi |
| Kasksız sayısı doğru | %64,7 [51,6–79,0] | %73,2 [59,5–87,1] | ölçülmedi |

- **Yeni bölgedeki yüksek recall genelleme kanıtı değil:** sahne sakin (klip başına ~3 motosiklet, aynı bölgede ~23) ve küme küçük.
- **Testte yanlış alarm ayar bölmesinden yüksek çıktı:** HELMET %4,0 → %6,5, RideSafe %1,0 → %3,7 (15 FPS).
- **Kare hızı:** RideSafe'te recall 15 FPS'te %33,9, 10 FPS'te %25,2, 8,3 FPS'te %22,8. Kural düşük hızda da çalışıyor ama daha az ihlal yakalıyor.
- **Canlı hat ile dosya:** HELMET videosunda canlı edge'in 210 ihlalinin 204'ü dosyadan geçirilen aynı karelerde de çıkıyor (%97,6 uyum).
- **Hız ve gecikme:** kamera başına 10–13 FPS (RTX 3050). İhlal, seyrek olduğunda 6–11 sn içinde ekranda. Yoğun ihlalde plaka okuma ve paketleme kuyruğu birikiyor, gecikme dakikalara çıkıyor.
- **Yanlış alarm nedenleri** (HELMET'te gözle inceleme): en sık kaskın `no_helmet` sanılması, sonra yan motosikletin kafası. Etiketsiz motosikletlerdeki 6 ihlalin 6'sı gerçek ihlal (etiket eksiği).

Ayrıntı: [f9_final.md](f9_final.md), [f9_system_eval.md](f9_system_eval.md), [f9_performance.md](f9_performance.md).

## 6. Bilinen kısıtlar

- **Gerçek Türk motosiklet plakasında uçtan uca ölçüm yok.** Böyle bir veri yok ve kendi çekimimiz yapılmadı (karar 19, 89). Plaka sonuçları Brezilya, sentetik ve Türk otomobil plakalarından.
- **Hedef sahne ölçülmedi.** RideSafe hareketli bir dashcam; HELMET yandan ve önden, 10 FPS. Türkiye'de arkadan gören sabit bir kamera için oranlar tahmin olarak kullanılamaz.
- **Küçük test kümeleri:** RideSafe temiz testi 16 video, HELMET yeni bölgesi 45 ihlalli motosiklet; aralıklar geniş.
- **Etiket kalitesi:** bisiklet sınıfı ön-etiketli ve az; HELMET'te etiket eksikleri var. Sayılar etiketlerin ham halidir.
- **Tek eğitim:** her model sürümü tek tohumla bir kez eğitildi; eğitimler arası değişkenlik ölçülmedi.
- **Küçük kafa sınırı:** test kafalarının büyük bölümü küçük (v1 testinde %43'ü < 16 px) ve bunların çoğu kaçıyor.
- **Plaka okunabilirliği kamera kurulumuna bağlı.** HELMET ihlallerinin %63'ünde plaka hiç görülmedi; RideSafe testinde motosikletlerin yalnızca %2,8'inin plakası 90 px'e ulaşıyor.

## 7. Gelecek çalışmalar

Öneridir. Etkileri ölçülmedi; süre ve kazanç tahmini verilmiyor.

| Çalışma | Neden (ölçülen sorun) | Nasıl | Dikkat |
|---|---|---|---|
| **İki aşamalı kafa sınıflandırıcı** | Sistemde en sık yanlış alarm nedeni kaskın `no_helmet` sanılması; dedektörde kasklı → `no_helmet` %7,2, ters yön %12,3 | Dedektörün bulduğu kafa kutusu, büyütülmüş bir kırpmayla ayrı ve küçük bir sınıflandırıcıya verilir (kask / kasksız / belirsiz). "Belirsiz" ihlal üretmez | Ek süre her kafada ödenir; kırpma çok küçükse sınıflandırıcı da göremez. RideSafe kafa kutularından eğitim verisi hazır |
| **videoset3/4 ile veri artırımı** | v2'de çeşitlilik aşırı öğrenmeyi azalttı; aynı veriyle uzun eğitim kazandırmadı | RideSafe'in etiketleri elde, videoları indirilmedi. XML'den ölçülen: videoset3 / videoset4 ~14.962 / 13.774 görüntü, 24.744 / 16.219 `no_helmet`; 16 pikselin altındaki kafa oranı %22 / %18 (videoset1'de %39) | Aynı 10 dakika kuralıyla temiz bölme korunmalı; Colab eğitim süresi artar |
| **Zor örnek madenciliği** | Yanlış alarmlar belirli tiplerde toplanıyor: renkli ve yarım kasklar, şapka, otobüs yolcusu, yan motosikletin kafası | Dedektörün val/eğitim videolarındaki yüksek güvenli yanlışları ve kaçırdığı küçük kafalar toplanır, eğitimde ağırlığı artırılır veya ek örnekle desteklenir | Test videolarından örnek alınmamalı (sızıntı) |
| **Motosiklet kırpmasıyla küçük kafa tespiti** | 16 pikselin altındaki kasksız kafaların ~%75'i kaçıyor | Önce motosiklet bulunur, sonra motosikletin üst bölgesinin kırpması yüksek çözünürlükle ikinci kez taranır | Motosiklet sayısı kadar ek çıkarım; 4 GB GPU ve CPU zaten sınırda (F9 B1) |
| **HELMET ile zayıf denetimli sabit kamera uyumu** | Hedef sahne (sabit kamera) eğitimde yok; HELMET'te kafa kutusu yok, yalnızca motosiklet düzeyinde etiket var | HELMET'in kullanılmayan klipleri (part 1–3, yeniden indirilmeli) motosiklet düzeyindeki etiketle sözde kafa etiketine çevrilir (ör. dedektör kafası + "bu motosiklette 1 kasksız var" kısıtı) ve ince ayarda kullanılır | Değerlendirmede kullanılan `part_4` klipleri eğitime asla girmemeli; sözde etiket hatası ölçülmeli |
| **Gerçek Türk motosiklet plakası verisi** | Plaka için asıl hedef hiç ölçülemedi; OCR ince ayarı gerçek veri olmadan genellenemedi | Rızaya ve KVKK'ya uygun, farklı kamera ve yerlerden toplanmış, etiketli iki satırlı Türk motosiklet plakaları. Bir bölümü başka yer ve kameralardan test için ayrılır | Plaka kişisel veri; saklama ve erişim kuralları önceden yazılmalı. Önce ölçüm, sonra eğitim |

## 8. Sunuma aktarılabilecek tablolar

**T1. Model sürümleri**

| | v1 | v1.1 | v2 |
|---|---|---|---|
| Veri | videoset1 | videoset1 | videoset1 + 2 + COCO bisiklet |
| `imgsz` | 960 | 1280 | 1280 |
| mAP50, eski test (Colab, 6 sınıf) | 0,600 | 0,676 | – |
| mAP50, temiz test (5 sınıf ortalaması, aynı kod) | – | 0,722 | **0,736** |
| `no_helmet` mAP50 | 0,447 (eski) | 0,548 (eski) / 0,586 (temiz) | **0,600** (temiz) |
| Bisiklet bulunma (44 COCO görüntüsü) | ölçülmedi | %8 | **%51** |

Eski ve temiz test farklı kümeler; satırlar arası karşılaştırma yapılmaz.

**T2. Tek kare ve kayan pencere (ayar seçimi bölmesi; yanlış alarm % / recall %)**

| Kural | RideSafe 15 FPS | RideSafe 10 FPS | HELMET 10 FPS |
|---|---|---|---|
| Tek kare, güven ≥ 0,70 | 9,8 / 45,5 | 9,3 / 42,3 | 19,6 / 53,7 |
| **Nihai pencere** | **1,0 / 37,2** | **1,5 / 35,9** | **4,0 / 31,0** |

**T3. Sistem testi:** bölüm 5'teki tablo.

**T4. Plaka okuma kuralı (RodoSol testi, 1.880 iz)**

| Kural | Doğru | Yanlış plaka | Görevliye |
|---|---|---|---|
| Eski (tek uzlaşma) | %87,5 | %9,4 | %3,1 |
| **Nihai (2 okuma + güven ≥ 0,95)** | %43,6 | **%0,16** | %56,3 |

**T5. OCR ince ayarı:** bölüm 4'teki tablo (benzer veride kazanç, gerçek Türk plakasında kayıp).

**T6. Performans (RTX 3050 Laptop, 2 kamera)**

| | CAM-01 (1440p) | CAM-02 (1080p, 10 FPS kaynak) |
|---|---|---|
| FPS ortalama / en düşük %5 | 12,7 / 11,8 | 10,0 / 9,8 |
| Karar → bildirim, medyan | 11 sn | 279 sn (yoğun ihlal, kuyruk) |
