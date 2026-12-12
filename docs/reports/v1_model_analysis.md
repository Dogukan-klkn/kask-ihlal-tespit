# v1 model analizi (`yolo26s-helmet6-v1`) — M1

- **Tarih:** 2026-12-12 · **Hazırlayan:** ML session
- **Model:** `models/yolo26s-helmet6-v1.pt` (Colab T4, `helmet6_v1`, repo commit `5f9858d`)
- **Kod:** [`predict_cache.py`](../../ml/evaluate/predict_cache.py), [`analyze_detector.py`](../../ml/evaluate/analyze_detector.py), [`detection_metrics.py`](../../ml/evaluate/detection_metrics.py), [`simulate_decision.py`](../../ml/evaluate/simulate_decision.py)
- **İlgili kararlar:** PROJE.md 6.5, 13.4, 15.1, karar günlüğü 3, 38, 56

## 1. Özet

1. **Ölçek sorunu:** Kafa ve plaka recall'u kutu boyuna çok bağlı. Orijinal görüntüde yüksekliği 16 pikselin altında kalan `no_helmet` kafaların yalnızca %10'u bulunuyor; 32 pikselin üstündekilerde bu oran %70–84. Test kafalarının %43'ü 16 pikselin altında.
2. **v1 eksik eğitilmiş:** Eğitim 100 yerine 34 epoch sürdü. En iyi val sonucu 14. epoch'ta; "patience 20" bundan 20 epoch sonra eğitimi durdurdu. O sırada öğrenme oranı hâlâ yüksekti; kosinüs azalması ve mozaiksiz son 10 epoch hiç çalışmadı.
3. **Sınıf karışması:** Testte tespit edilen gerçek kasksız kafaların **%24'ü `helmet`** diye sınıflanıyor, bu kaçan ihlal demek. Gerçek kasklı kafaların %7,7'si `no_helmet` sanılıyor, bu da sahte ihlal riski.
4. **Karar kuralı v1 ile çok az ihlal yakalıyor:** Mevcut kural (son 7 karenin en az 5'i, ortalama güven ≥ 0.60), 5 FPS'te kasksız motosikletlerin %21'ini yakalıyor; kafası yakın olanlarda %30. Precision 0.95. Darboğaz kural değil, dedektörün kare başına `no_helmet` recall'u.
5. **Güven eşikleri (val):** Kafa sınıfları için en iyi F1 noktası 0.23–0.24, yani mevcut `det_conf` 0.25 ile uyumlu. **Değişiklik önerilmiyor.**
6. **Pencere tanımı:** Pencerenin saniye cinsinden tanımlanmasının (`window_seconds`) artıları ve eksileri 7.3'te. Önerim: tanımı saniyeye çevirmek, sayısal değerleri ise v2 ile yeniden ölçüp seçmek. Karar senin.

## 2. Yöntem ve doğrulama

- **Görüntü düzeyi:** `helmet6_v1` paketinin val (1 958) ve test (1 850) görüntüleri, laptop RTX 3050'de `model.predict` ile işlendi: FP16, `imgsz` 960, güven tabanı 0.01. Bu, edge'in kullanacağı çıkarım hattıyla aynı. Tahmin başına süre görüntü okuma dahil 26,7 ms.
- **Eşleştirme:** Aynı sınıftan GT ile IoU ≥ 0.5, güven sırasıyla açgözlü ve bire bir. AP için 101 noktalı interpolasyon kullanıldı.
- **Boyutlar orijinal video pikseliyle:** Paket görüntüleri 1280 piksele küçültülmüştü. Kutu boyları her videonun orijinal çözünürlüğüne (1920×1080 veya 2560×1440) geri çevrilerek ölçüldü.
- **Arka açı alt kümesi:** Kullanıcının etiketlediği 11 `rear` videonun 1 578 görüntüsü. `ml/configs/ridesafe_test_angles.csv`'ye göre 11 rear, 3 front, 1 mixed video var.

**Doğrulama: Ultralytics ile karşılaştırma**

| | motorcycle | bicycle | rider | helmet | no_helmet | plate |
|---|---|---|---|---|---|---|
| Colab `val` (resmi, `test_metrics.json`) | 0.766 | 0.723 | 0.735 | 0.503 | 0.447 | 0.425 |
| Laptop `val`, aynı tahminler, bu koddaki AP | 0.766 | 0.697 | 0.732 | 0.504 | 0.448 | 0.426 |
| Laptop `predict` (edge hattı), bu rapor | 0.758 | 0.713 | 0.727 | 0.486 | 0.390 | 0.419 |

- Laptop'taki Ultralytics `val` Colab sonucunu tekrarlıyor. Bu koddaki AP hesabı, Ultralytics'in TP bayraklarıyla tüm sınıflarda **dört ondalığa kadar aynı** sonucu veriyor (ikinci satır).
- Satırlar arasındaki küçük fark (ör. bicycle 0.723 ile 0.697) tek bir ölçüm sırasından geliyor: Colab `rect` modunda, laptop kontrolü kare 960×960 girişle çalıştı. Bicycle'da 11 GT olduğu için fark büyük görünüyor.
- Geliştirme sırasında bu koddaki bir AP hatası bulunup düzeltildi: PR eğrisi en yüksek recall'dan (1, 0) noktasına uzatılıyordu. Testi var.
- `predict` ile `val` arasındaki fark özellikle `no_helmet`'te (0.390 ile 0.448). Nedeni ölçüldü: `val`, aynı kutuya birden çok sınıf etiketi verebiliyor (`multi_label=True`). Bu, düşük güvenli ek kutular üretiyor; ilk 400 test görüntüsünde `no_helmet` için 3 905'e karşı 1 638. Bu kutular en yüksek recall'u ve AP'yi yükseltiyor. Güven ≥ 0.25 bölgesinde iki hat neredeyse aynı (ilk 400 görüntüde `no_helmet` 130'a karşı 119, `plate` 215'e karşı 202).
- **Sonuç:** Resmi mAP Colab değerleridir. Eşikler, boya göre recall ve simülasyon `predict` hattından alındığı için edge davranışını temsil eder.
- FP16 ile FP32 farkı ihmal edilebilir: test `no_helmet` AP50 0.394'e karşı 0.398.

## 3. Eğitim eğrisi (`results.csv`)

| | Değer |
|---|---|
| Planlanan / çalışan epoch | 100 / **34** (erken durdurma, patience 20) |
| En iyi epoch (val mAP50-95) | **14** (P 0.764, R 0.537, mAP50 0.593, mAP50-95 0.334) |
| Son epoch | P 0.626, R 0.550, mAP50 0.565, mAP50-95 0.319 |
| Val precision aralığı | 0.565 – 0.802 (epoch'tan epoch'a çok oynuyor) |
| Train box / cls kaybı (ilk → son) | 2.010 → 1.645 / 1.625 → 0.804 (hâlâ düşüyor) |
| Öğrenme oranı (pg0) son / en yüksek | 0.0227 / 0.0300 (kosinüs azalması daha başlamadı) |
| Mozaiksiz son 10 epoch | **Ulaşılmadı** |
| Epoch süresi (T4, otomatik batch 6) | Medyan **467 sn** → 100 epoch ≈ 13 saat |
| Oturum kopması | 30. epoch'ta `resume` ile devam edildi |
| Optimizer | MuSGD, `lr0` 0.01 |

**Yorum:** Val metrikleri gürültülü olduğu için "patience 20" eğitimi erken ve yüksek öğrenme oranındayken durdurdu. Kayıp hâlâ düşüyordu. v1 modeli bu yüzden eksik eğitilmiş sayılmalı. v2 için patience'ın kapatılması ya da yükseltilmesi ve epoch sayısının Colab süresine göre seçilmesi gerekiyor (8. bölüm).

## 4. Sınıf bazında sonuçlar ve eşikler

Eşikler **val'de en yüksek F1** noktasında seçildi (karar 56) ve test'e aynen uygulandı.

| Sınıf | Val eşiği | Val P / R / F1 | Test (tümü) P / R / F1 | Test (arka) P / R / F1 | Test GT |
|---|---|---|---|---|---|
| motorcycle | 0.34 | 0.860 / 0.701 / 0.772 | 0.855 / 0.666 / 0.749 | 0.859 / 0.668 / 0.751 | 9 478 |
| bicycle* | 0.55 | 0.714 / 0.556 / 0.625 | 0.444 / 0.727 / 0.552 | 0.500 / 0.800 / 0.615 | 11 |
| rider | 0.34 | 0.873 / 0.636 / 0.736 | 0.848 / 0.647 / 0.734 | 0.853 / 0.647 / 0.736 | 7 356 |
| helmet | 0.24 | 0.675 / 0.589 / 0.629 | 0.616 / 0.485 / 0.543 | 0.617 / 0.486 / 0.544 | 3 232 |
| no_helmet | 0.23 | 0.617 / 0.363 / 0.457 | 0.689 / 0.373 / 0.484 | 0.698 / 0.372 / 0.485 | 3 394 |
| plate | 0.29 | 0.769 / 0.463 / 0.578 | 0.801 / 0.400 / 0.534 | 0.804 / 0.403 / 0.537 | 5 067 |

\* `bicycle` ön-etiketli; val'de 9, testte 11 örnek var. Eşiği ve metrikleri anlamlı değil (15.1).

- Arka açı alt kümesi test kümesinin %85'i olduğu için sonuçlar tüm test kümesiyle neredeyse aynı.
- Kafa sınıflarında en iyi F1 eşiği 0.23–0.24, yani mevcut `det_conf` 0.25 ile uyumlu. `motorcycle` ve `rider` için 0.34 daha iyi; ama edge'de araçlar takipçiye girdiği için eşiği takipçi davranışıyla birlikte (F9) değerlendirmek gerekir. **Öneri:** `det_conf` 0.25 kalsın. Sınıf bazlı değerler bilgi olarak model `.json`'unda.

## 5. Kutu boyuna göre recall (test, güven ≥ 0.25)

Yükseklik orijinal video pikseli. Parantez içinde GT sayısı.

| Sınıf | < 16 px | 16–32 px | 32–64 px | ≥ 64 px |
|---|---|---|---|---|
| helmet | 0.14 (1 360) | 0.62 (1 043) | 0.83 (581) | 0.96 (248) |
| no_helmet | **0.10** (1 493) | 0.37 (928) | 0.70 (671) | 0.84 (302) |
| plate | 0.23 (3 473) | 0.77 (1 232) | 0.87 (325) | 0.89 (37) |
| rider | 0.09 (181) | 0.35 (845) | 0.57 (1 750) | 0.81 (4 580) |
| motorcycle | 0.12 (251) | 0.47 (1 235) | 0.60 (2 505) | 0.84 (5 487) |

**Tahmin boyuna göre precision (test, güven ≥ 0.25):**

| Sınıf | < 16 px | 16–32 px | 32–64 px | ≥ 64 px |
|---|---|---|---|---|
| helmet | 0.43 | 0.61 | 0.71 | 0.77 |
| no_helmet | 0.52 | 0.65 | 0.80 | 0.80 |
| plate | 0.68 | 0.84 | 0.88 | 1.00 |

- Val'de aynı tablo aynı deseni veriyor: `no_helmet` < 16 px 0.07; 16–32 px 0.38; 32–64 px 0.69; ≥ 64 px 0.87.
- Kafaların büyük kısmı küçük: testteki `no_helmet` kafaların %44'ü 16 pikselin altında. Genel recall'u bu küçük kafalar aşağı çekiyor.
- Sistem açısından önemli olan yakın kafalar. 32 pikselin üstünde `no_helmet` recall'u 0.70–0.84. Ama kasksız kafaların hâlâ %16–30'u kaçıyor.

**Plaka genişliği ve OCR varsayımı (PROJE 3.2: plaka ≥ ~60–80 px genişlik):**

| Plaka genişliği (orijinal px) | < 40 | 40–60 | 60–80 | ≥ 80 |
|---|---|---|---|---|
| Test recall (güven ≥ 0.25) | 0.34 (4 405) | 0.91 (432) | 0.86 (172) | 0.90 (58) |

OCR için okunabilir sayılan plakalar (≥ 40–60 px) %86–91 oranında bulunuyor. Plakaların %87'si 40 pikselden dar; bunlar zaten okunamayacak kadar küçük. Yani v1'in düşük `plate` recall'u (0.40) çoğunlukla OCR'ın işine yaramayacak plakalardan geliyor.

## 6. Karışıklık matrisi (test, güven ≥ 0.25, IoU ≥ 0.5, sınıftan bağımsız eşleme)

| Tahmin ↓ / Gerçek → | helmet | no_helmet | (kaçan) |
|---|---|---|---|
| helmet | 1 527 | **380** | — |
| no_helmet | **127** | 1 176 | — |
| arka plan (tespit yok) | 1 578 | 1 838 | |

- **Gerçek kasksız** kafalardan tespit edilenlerin %24'ü (380 / 1 556) `helmet` diye sınıflanıyor. Bu, kaçan ihlal demek.
- **Gerçek kasklı** kafalardan tespit edilenlerin %7,7'si (127 / 1 654) `no_helmet` diye sınıflanıyor. Bu sahte ihlal riski; kayan pencere kuralı bunun büyük kısmını eler (7. bölüm, negatiflerde yanlış alarm oranı).
- Arka açı alt kümesinde aynı oranlar çıkıyor: 374 ve 122. Val'de: 319 / 1 265 (%25) ve 166 / 1 928 (%8,6).
- Bisiklet ve motosiklet arasında yalnızca 2 + 2 karışma var. Ancak `bicycle` ön-etiketli ve az örnekli olduğu için bu sayıdan sonuç çıkarılamaz.

## 7. Track düzeyinde karar simülasyonu

### 7.1 Kurgu

- **Kareler:** val ve test videolarının tüm etiketli kareleri, yani 5 FPS (val 4 680, test 4 500 kare). Görüntüler tam çözünürlükte, edge'in göreceği gibi işlendi. `model.predict` süresi kare başına ~20 ms (batch 8; video çözme hariç).
- **Kafalar:** v1'in tahminleri.
- **Motosiklet ve rider:** Gerçek etiket kutuları ve track numaraları, edge'in `associate()` fonksiyonu ve `edge/config/cam01.yaml` ile ilişkilendirildi. Yani **takipçi ve araç tespiti kusursuz varsayılıyor**; bunlar F9'da ölçülecek.
- **Gerçek etiket (motosiklet başına):** Kafa track'leri motosiklete geometriyle bağlandı (`eval_association` referans B).
  - pozitif: en az bir kafası `no_helmet` olan motosiklet
  - negatif: kafaları var ve hepsi `helmet`
  - kafasız: hiç kafası bağlanmamış motosiklet; yalnızca sahte ihlal sayılır
  - En az 3 karede görülmeyen motosikletler değerlendirmeye alınmadı.
- **"Yakın":** motosikletin en büyük kafası ≥ 32 px.
- **Ortalama güven:** pozitif karelerdeki en yüksek `no_helmet` güveninin ortalaması; edge `helmet_rule` ile aynı tanım.

### 7.2 Sonuçlar

Ayarlar: `head_count_conf` 0.25, `no_helmet_mean_conf_min` 0.60. Seçim **val**'de yapılır, test yalnızca rapor içindir.

**Val:** 15 video; 177 pozitif, 211 negatif, 227 kafasız motosiklet (yakın: 125 pozitif, 134 negatif).

| Kural (5 FPS) | Pencere süresi | Recall (tümü) | Recall (yakın) | Precision | Negatiflerde yanlış alarm |
|---|---|---|---|---|---|
| Tek kare (W=1, K=1) | 0,2 sn | 0.47 | 0.66 | 0.83 | %6,6 |
| W=3, K=2 (≡ S=0,6 sn, r=0,5) | 0,6 sn | 0.36 | 0.50 | 0.90 | %2,4 |
| W=5, K=3 | 1,0 sn | 0.27 | 0.38 | 0.92 | %0,9 |
| **W=7, K=5 (mevcut)** | 1,4 sn | **0.21** | **0.30** | **0.95** | %0,5 |
| W=10, K=5 | 2,0 sn | 0.20 | 0.28 | 0.97 | %0 |
| S=1,0 sn, r=0,5, en az 2 kare | 1,0 sn | 0.29 | 0.40 | 0.93 | %0,9 |
| S=1,0 sn, r=0,7, en az 2 kare | 1,0 sn | 0.27 | 0.37 | 0.94 | %0,5 |
| S=2,0 sn, r=0,5, en az 2 kare | 2,0 sn | 0.24 | 0.34 | 0.95 | %0 |

**Test** (yalnızca rapor; 15 video, 224 pozitif / 224 negatif; yakın 135 / 129):

| Kural | Recall (tümü / yakın / arka+yakın) | Precision | Negatiflerde yanlış alarm |
|---|---|---|---|
| Tek kare | 0.41 / 0.68 / 0.67 | 0.89 | %3,6 |
| W=3, K=2 | 0.32 / 0.53 / 0.55 | 0.89 | %2,7 |
| **W=7, K=5 (mevcut)** | **0.19 / 0.31 / 0.36** | **0.93** | %0,4 |
| S=1,0 sn, r=0,5 | 0.27 / 0.45 / 0.49 | 0.91 | %1,8 |
| S=2,0 sn, r=0,5 | 0.20 / 0.33 / 0.37 | 0.98 | %0 |

- **Eşiklerin birlikte etkisi (karar 38 doğrulandı):** `head_count_conf` 0.25'ten 0.35'e çıkınca, ortalama ≥ 0.50 ile mevcut kuralın val recall'u 0.21'den 0.33'e (yakında 0.46'ya) çıkıyor, precision 0.91'e iniyor. Bunun nedeni: düşük güvenli kareler pozitif sayılınca ortalamayı aşağı çekiyor. İki eşik birlikte ayarlanmalı. Tüm kombinasyonlar `decision_sim_val.json` dosyasında.
- **Gecikme:** Doğru tetiklenen ihlallerde, motosikletin ilk görülmesinden tetiklemeye kadar medyan süre 1,4–1,8 sn.
- **Kafasız motosikletlerde** sahte ihlal: bütün kurallarda 1–5 adet (227 motosiklet içinde).

### 7.3 Pencereyi saniyeyle tanımlamak (`window_seconds`, `min_positive_ratio`)

Bu bir karar değişikliği önerisidir (PROJE 6.5 ve 18.1); **seçim senin**.

Mevcut kural kare sayısıyla tanımlı: W=7 kare, edge 15 FPS'te ~0,47 sn, 10 FPS'te 0,7 sn, 5 FPS'te 1,4 sn ediyor. Aynı ayarın davranışı kare hızıyla değişiyor.

**Avantajları:**
1. **Kare hızından bağımsız:** Edge'in FPS'i yük, iki kamera ve atlanan kareler yüzünden değişecek (5.4: "inference yetişemezse eski kareler atlanır"). Saniye tanımında kuralın anlamı sabit kalır.
2. **Ölçülebilir ve aktarılabilir:** Bu simülasyon 5 FPS'te yapıldı. Saniyeyle tanımlı bir kuralın burada seçilen değeri edge'e doğrudan taşınabilir; kare tanımında 5 FPS sonucu 15 FPS'e aktarılamaz.
3. **Anlaşılır parametre:** "Son 1 saniyenin en az yarısında kasksız" ifadesi raporda ve sunumda net.

**Dezavantajları:**
1. **Kod ve doküman değişikliği:** DEV'in `track_state.py`, `helmet_rule.py`, config şeması ve testleri değişir. Track başına zaman damgası zaten tutuluyor (`TrackRegistry.update(..., timestamp)`).
2. **Yüksek FPS'te ardışık kareler birbirine çok benzer:** Oran, bağımsız kanıt sayısını olduğundan fazla gösterebilir. Bunu `min_frames` alt sınırı kısmen dengeliyor. Kare tanımında da aynı sorun var.
3. **Düşük FPS'te pencerede az kare kalır:** `min_frames` gerekli; burada 2 ve 3 denendi.
4. Yeni parametreler (S, r, `min_frames`) v2 ile yeniden ayarlanmalı.

**Sayılar ne diyor:**
- Pencere uzadıkça recall hızla düşüyor: 0,2 sn'de 0.47, 1,4 sn'de 0.21. Motosiklet yakın mesafede kısa süre görünüyor; uzun pencere kafa küçülmeden önce dolmuyor.
- Mevcut W=7, edge'de 15 FPS'te ~0,47 sn'ye denk geliyor. Simülasyonda buna en yakın satır S=0,6 sn: recall 0.36 (yakında 0.50), precision 0.90.
- Bugünkü ayar, edge'in gerçek FPS'ine bağlı olarak 0.21 ile 0.36 arasında bir recall verecek; önceden kestirilemiyor.

**Önerim (seçenekler):**
- **A — tanımı saniyeye çevir, değerleri v2 ile seç (önerilen).** v2 gelince simülasyonu yeniden çalıştırıp `window_seconds`, `min_positive_ratio`, `min_frames`, `head_count_conf` ve `no_helmet_mean_conf_min` için val'de bir çalışma noktası öneririm.
  - v1 ile şimdi seçilecek olsaydı: S=1,0 sn, r=0,5, en az 2 kare → val recall 0.29 (yakında 0.40), precision 0.93, negatiflerde yanlış alarm %0,9.
- **B — kare tanımını koru,** W/K'yı edge'in ölçülen FPS'ine göre F9'da seç. Kod değişikliği yok, ama değer kameranın FPS'ine bağlı kalır.
- **C — şimdilik hiçbir şeyi değiştirme,** kararı v2 ve F9 sonrasına bırak.

## 8. v2'ye etkileri (ayrıntı ayrı raporda)

- **Eğitim:**
  - erken durdurmanın kapatılması ya da yükseltilmesi (ör. `patience` 0 veya 50)
  - kosinüs ve mozaiksiz sonun tamamlanacağı sabit bir epoch sayısı
  - T4'te 960 piksel için ~467 sn/epoch
  - küçük nesneler için `imgsz` 1280 veya daha büyük model seçeneği
  - Süre tahminleri v2 seçenek raporunda ölçülmüş epoch süresinden türetilecek.
- **Veri:**
  - Küçük kafa oranı videoset1'de en yüksek (< 16 px: %39). Diğer videoset'lerde daha düşük: videoset2 %33, videoset3 %22, videoset4 %18 (XML'den ölçüldü). videoset2'nin eklenmesi hem kasksız örnek hem büyük kafa ekler.
  - `no_helmet` ↔ `helmet` karışması (%24) daha fazla ve daha çeşitli kasksız örnek gerektiriyor.
  - Kısmi etiket riski: v1'in kafa recall'u küçük kafalarda %10–14. COCO ve Roboflow'un v1 ile ön-etiketlenmesi küçük kafaları etiketsiz bırakır. Bu, v2 seçenek raporunda ölçülerek karşılaştırılacak.

## 9. Kısıtlar

- Simülasyonda takip ve araç tespiti kusursuz varsayıldı. Gerçek sistemde recall daha düşük, sahte ihlal ise farklı olabilir (F9).
- 5 FPS, edge'in FPS'inden düşük. Saniye tanımlı kurallar doğrudan aktarılabilir; kare tanımlı kurallar aktarılamaz.
- Gerçek etiketler RideSafe'in dashcam görüntülerinden geliyor; sabit trafik kamerası farklı olabilir (PROJE 21). HELMET ile ölçüm F9'da yapılacak.
- Val ve test 15'er video. Örneğin 0.21 ile 0.24 arasındaki farklar istatistiksel olarak küçük.
- `bicycle` sonuçları anlamsız (ön-etiketli, 9 ve 11 örnek).

## 10. Tekrar üretme

```powershell
# GPU (SHARED_STATE GPU satırı): val/test görüntüleri ve videoları
ml\.venv\Scripts\python ml/evaluate/predict_cache.py --model models/yolo26s-helmet6-v1.pt --source images videos
# Görüntü düzeyi analiz (CPU)
ml\.venv\Scripts\python ml/evaluate/analyze_detector.py --analysis ml/datasets/work/analysis/yolo26s-helmet6-v1 --run ml/datasets/work/runs/yolo26s_helmet6_v1_e100
# Karar simülasyonu (edge venv, edge/app'i import eder)
edge\.venv\Scripts\python ml/evaluate/simulate_decision.py --split val --head-conf 0.25 0.15 0.35 --mean-min 0.6 0.5
edge\.venv\Scripts\python ml/evaluate/simulate_decision.py --split test --head-conf 0.25 0.35 --mean-min 0.6 0.5
```

Çıktılar `ml/datasets/work/analysis/yolo26s-helmet6-v1/` altında: `analysis.json`, `decision_sim_{val,test}.json` ve tahmin önbellekleri.
