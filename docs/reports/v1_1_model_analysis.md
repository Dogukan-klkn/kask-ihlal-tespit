# v1.1 model analizi (`yolo26s-helmet6-v1.1`) ve v1 ile karşılaştırma

- **Tarih:** 2026-12-12 · **Hazırlayan:** ML session
- **Model:** `models/yolo26s-helmet6-v1.1.pt` (Colab L4, `helmet6_v1`, repo commit `5e477c9`, config [`train_detector_v1_1.yaml`](../../ml/configs/train_detector_v1_1.yaml))
- **Yöntem:** [v1 raporuyla](v1_model_analysis.md) aynı kod, aynı val/test bölmesi; tek fark `imgsz` 1280. Eşikler val'de seçildi (karar 56).

## 1. Özet

1. **v1.1 bütün sınıflarda mAP'te v1'den iyi.** Test mAP50 0.600 → 0.676, mAP50-95 0.336 → 0.401; `no_helmet` mAP50 0.447 → 0.548.
2. **Aynı veriyle daha uzun eğitim kazandırmaz.** En iyi epoch 30; sonrasında eğitim kaybı düşerken val sınıflandırma kaybı yükseliyor (aşırı öğrenme).
3. **Mevcut karar kuralı** (W=7, K=5, 5 FPS simülasyon) val'de kasksız motosikletlerin %38'ini yakalıyor (v1: %21), yakın kafalarda %50 (v1: %30). Precision 0.95 → 0.92.
4. **Kazancın nedeni ayrıştırılamıyor:** çözünürlükle birlikte optimizer ve eğitim takvimi de değişti (2. bölüm).
5. **`det_conf` 0.25 kalsın.**

## 2. Eğitim eğrisi

| Epoch | 1 | 14 | 20 | **30** | 40 | 50 | 60 |
|---|---|---|---|---|---|---|---|
| Train box | 1.880 | 1.649 | 1.591 | 1.517 | 1.443 | 1.389 | 1.321 |
| Val box | 1.856 | 1.757 | 1.740 | **1.715** | 1.722 | 1.736 | 1.750 |
| Train cls | 1.957 | 0.923 | 0.856 | 0.769 | 0.697 | 0.656 | 0.597 |
| Val cls | 1.388 | 1.120 | 1.088 | **1.063** | 1.130 | 1.172 | 1.181 |
| Val mAP50-95 | 0.297 | 0.363 | 0.365 | **0.396** | 0.383 | 0.385 | 0.381 |

- Val kaybı epoch ~30'dan sonra yükseliyor, mAP ise hafifçe geriliyor. Teslim edilen `best.pt` epoch 30'un ağırlığıdır, yani bu bölümden etkilenmez.
- Mozaiksiz son 10 epoch (51–60) mAP'i artırmadı.
- v1'de val kaybı yükselmeye başlamadan eğitim durmuştu (34 epoch).
- Süre: L4'te medyan 420 sn/epoch, toplam 7,0 saat.

**Deneydeki kontrolsüz değişiklik:** `optimizer: auto`, toplam adım 10.000'i geçerse MuSGD (lr 0.01), geçmezse AdamW seçiyor. 9.732 eğitim görüntüsüyle 100 epoch ≈ 15.300, 60 epoch ≈ 9.180 adım. Epoch sayısının 60'a indirilmesi bu yüzden optimizer'ı AdamW'ye (lr 0.001) çevirdi. v1 ile v1.1 arasında çözünürlük, optimizer, takvim ve batch birlikte farklı. **v2 config'inde optimizer ve `lr0` açıkça yazılmalı.**

## 3. Sınıf bazında sonuçlar

**Resmi test sonuçları (Colab `val`, mAP50 / mAP50-95):**

| Sınıf | v1 | v1.1 |
|---|---|---|
| Tümü | 0.600 / 0.336 | **0.676 / 0.401** |
| motorcycle | 0.766 / 0.433 | 0.812 / 0.489 |
| rider | 0.735 / 0.411 | 0.785 / 0.474 |
| helmet | 0.503 / 0.260 | 0.616 / 0.343 |
| no_helmet | 0.447 / 0.201 | **0.548 / 0.255** |
| plate | 0.425 / 0.220 | 0.561 / 0.308 |
| bicycle (11 örnek, anlamsız) | 0.723 / 0.488 | 0.733 / 0.535 |

**Val'de en iyi F1 eşiği, test'e uygulanmış (laptop `predict`, P / R / F1):**

| Sınıf | Eşik | Test (tümü) | Test (arka) | v1 test F1 |
|---|---|---|---|---|
| motorcycle | 0.25 | 0.847 / 0.735 / 0.787 | 0.852 / 0.732 / 0.787 | 0.749 |
| rider | 0.35 | 0.867 / 0.691 / 0.769 | 0.878 / 0.691 / 0.773 | 0.734 |
| helmet | 0.27 | 0.719 / 0.545 / 0.620 | 0.719 / 0.544 / 0.619 | 0.543 |
| no_helmet | 0.27 | 0.696 / 0.469 / 0.560 | 0.706 / 0.468 / 0.563 | 0.484 |
| plate | 0.27 | 0.818 / 0.519 / 0.635 | 0.821 / 0.519 / 0.636 | 0.534 |

## 4. Boya göre recall (test, güven ≥ 0.25, v1 → v1.1)

| Sınıf | < 16 px | 16–32 px | 32–64 px | ≥ 64 px |
|---|---|---|---|---|
| helmet | 0.14 → 0.22 | 0.62 → 0.70 | 0.83 → 0.88 | 0.96 → 0.97 |
| no_helmet | 0.10 → 0.22 | 0.37 → **0.54** | 0.70 → 0.78 | 0.84 → 0.86 |
| plate | 0.23 → 0.38 | 0.77 → 0.83 | 0.87 → 0.86 | 0.89 → 0.89 |

- Kazanç 32 pikselin altında yoğunlaşıyor. 16 pikselin altındaki kasksız kafaların ~%78'i hâlâ kaçıyor; bu boyda `no_helmet` precision'ı da yalnızca 0.42.
- Plaka genişliğine göre: < 40 px 0.34 → 0.47; 40–60 px 0.91 → 0.94; 60–80 px 0.86 → **0.80**; ≥ 80 px 0.90 → 0.90. 60–80 px'teki düşüş testte 172 plakaya dayanıyor; val'de aynı aralık 0.93.

## 5. `helmet` ↔ `no_helmet` karışması (tespit edilen kafalar içinde, güven ≥ 0.25)

| | v1 val | v1.1 val | v1 test | v1.1 test |
|---|---|---|---|---|
| Kasksız → `helmet` (kaçan ihlal) | %25,2 | %21,5 | %24,4 | **%16,4** (308 / 1 880) |
| Kasklı → `no_helmet` (sahte ihlal riski) | %8,6 | %6,5 | %7,7 | **%10,1** (197 / 1 947) |

Kaçan ihlal yönündeki karışma iki bölmede de azaldı. Sahte ihlal yönü val'de iyileşirken testte kötüleşti; nedeni aşağıda incelendi.

### 5.1 Kasklı → `no_helmet`: val ve test neden ayrışıyor?

Aynı videonun kafaları birbirine çok benzediği için belirsizlik videolar yeniden örneklenerek hesaplandı (10.000 bootstrap, [`head_confusion_by_video.py`](../../ml/evaluate/head_confusion_by_video.py)).

| | v1 | v1.1 | Fark (eşli, %95 aralık) |
|---|---|---|---|
| Val | %8,6 (5,1–16,6) | %6,5 (3,6–11,9) | −2,1 puan (−5,6 … −0,0) |
| Test | %7,7 (4,6–12,3) | %10,1 (5,8–16,8) | +2,4 puan (−0,2 … +6,1) |

| Test, kafa yüksekliği | v1 | v1.1 |
|---|---|---|
| < 16 px | 8 / 194 (%4,1) | **64 / 363 (%17,6)** |
| 16–32 px | 65 / 703 (%9,2) | 99 / 808 (%12,3) |
| ≥ 32 px | 54 / 757 (%7,1) | **34 / 776 (%4,4)** |

- **15 video az:** v1.1'de test ile val arasındaki farkın %95 aralığı sıfırı içeriyor (−3,2 … +10,9 puan). Testteki artış da tek başına kesin değil. Veri, farkın video seçiminden gelmesiyle uyumlu; bunu kanıtlamıyor.
- **Artış birkaç videoda toplanıyor:** testteki +70 hatanın 60'ı üç videodan geliyor (`20211109124006` +22, `20211125081955` +22, `20221010143306` +16).
- **Artış küçük kafalarda:** v1.1 16 pikselin altında neredeyse iki kat fazla kasklı kafa buluyor, ama bunların sınıfını daha sık karıştırıyor. 32 piksel ve üstünde sahte ihlal yönü testte de iyileşti. Val'de 16 pikselin altında böyle bir artış yok (30/295 → 44/490, %10,2 → %9,0).
- **v2'de izlenecek:** bu oran val ve test için, boya göre ve video bazlı aralıkla raporlanacak. Küçük kafaların karar sayımına girmesini sınırlayan bir alt boy sınırı da seçenek olarak ölçülecek.

## 6. Karar simülasyonu

Kurgu v1 raporu 7.1 ile aynı (5 FPS, takip ve araç tespiti kusursuz varsayılıyor). `head_count_conf` 0.25, ortalama ≥ 0.60. Hücreler v1 → v1.1.

| Kural | Val recall | Val recall (yakın) | Val precision | Val negatiflerde yanlış alarm | Test recall | Test precision |
|---|---|---|---|---|---|---|
| Tek kare | 0.47 → 0.64 | 0.66 → 0.84 | 0.83 → 0.82 | %6,6 → %8,5 | 0.41 → 0.55 | 0.89 → 0.84 |
| S=0,6 sn, r=0,5, en az 2 | 0.36 → 0.53 | 0.50 → 0.70 | 0.90 → 0.89 | %2,4 → %2,8 | 0.32 → 0.43 | 0.89 → 0.91 |
| S=0,6 sn, r=0,5, en az 3 | 0.33 → 0.48 | 0.46 → 0.64 | 0.91 → 0.90 | %1,9 → %2,8 | 0.30 → 0.41 | 0.92 → 0.93 |
| S=1,0 sn, r=0,5, en az 2 | 0.29 → 0.46 | 0.40 → 0.62 | 0.93 → 0.90 | %0,9 → %2,8 | 0.27 → 0.38 | 0.91 → 0.92 |
| W=7, K=5 (eski kural) | 0.21 → 0.38 | 0.30 → 0.50 | 0.95 → 0.92 | %0,5 → %1,4 | 0.19 → 0.31 | 0.93 → 0.92 |

- Val'de 177 pozitif ve 211 negatif motosiklet var; negatiflerde %2,8, 6 motosiklet demek. Birkaç puanlık farklar gürültü sayılmalı.
- Karar 57'nin ara değerleri (0,45 sn / 0.70 / 5) 5 FPS'te **simüle edilemez**: 0,45 saniyeye yalnızca 3 kare düşüyor. Düzenli kare aralığında pencereye ⌈`window_seconds` · FPS⌉ kare sığar. 5 kare için FPS > 4 / 0,45 ≈ **8,9** gerekir; altında kural **hiç tetiklenmez**, hemen üstünde ise 5 karenin 5'i de pozitif olmalı. Nihai değer seçilirken edge'in gerçek FPS'inde sığan kare sayısı ölçüt olacak (karar 58).

## 7. Laptop hızı (RTX 3050 Laptop, 1080p kare, FP16)

Medyan `model.predict` süresi (ön işleme + çıkarım + son işlem). Laptop prizde, Performans modunda; 96 test karesi. Aralıklar iki turun sonucudur.

| | v1 (960) | v1.1 (1280) |
|---|---|---|
| Batch 1, medyan | 20,5 ms | 22,7–23,9 ms |
| Batch 1, p95 | 29,3–29,4 ms | 28,5–33,3 ms |
| Batch 2 (iki kamera), kare başına | 12,9–14,2 ms | 21,1 ms |
| Batch 8, kare başına | 11,6–11,8 ms | 19,9–20,1 ms |
| Pilde + Silent modda, batch 1 | 72,5 ms | 79,3 ms |

- 15 FPS'te kare başına bütçe ~67 ms. v1.1 tek kamerada bunun ~%35'ini, iki kamerada (30 kare/sn) batch 1 ile ~%70'ini, batch 2 ile ~%63'ünü kullanır.
- Batch 1'de 1280'in ek maliyeti yalnızca 2–3 ms. Batch büyüdükçe fark ~1,7 kata çıkar.
- **Pilde ve Silent modda** v1.1 tek kamerada bile 15 FPS'e yetişmez (79 ms ≈ 12,6 FPS). Demo prizde ve Performans modunda yapılmalı.
- Ölçüm kısa (~40 sn) ve yalnızca dedektörü kapsıyor. Video çözme, takip, OCR, kanıt yazma, MJPEG yayını ve uzun süreli ısınma dahil değil; uçtan uca FPS F9'da ölçülecek.

## 8. v2'ye etkileri

- **Veri önceliği:** aynı veriyle daha uzun eğitim aşırı öğreniyor; sıradaki kaldıraç veri çeşitliliği (videoset2) ve augmentation.
- **Eğitim:** 1280 ile devam; epoch sayısı 40–60 arası yeterli görünüyor, veri büyüyünce yeniden bakılmalı; optimizer sabitlenmeli.

## 9. Temiz testte ölçüm (2026-12-14)

**Temiz test:** v1/v1.1'in eğitim videolarından hiçbiri değil ve onlara en az 10 dakika uzak 16 video (2.017 görüntü; [`ridesafe_split_v2.json`](../../ml/configs/ridesafe_split_v2.json)). v2 de bu videolarda ölçülecek. Tüm sayılar laptop `predict` ile, iki testte de aynı kodla hesaplandı; Colab sayılarıyla (bölüm 3) doğrudan karşılaştırılmaz.

| Test mAP50 | Eski: v1 → v1.1 | Temiz: v1 → v1.1 | Temiz, arka görünüm (10 video) |
|---|---|---|---|
| motorcycle | 0.758 → 0.802 | 0.802 → 0.846 | 0.830 → 0.872 |
| rider | 0.727 → 0.772 | 0.786 → 0.834 | 0.791 → 0.837 |
| helmet | 0.486 → 0.570 | 0.606 → 0.672 | 0.661 → 0.729 |
| no_helmet | 0.390 → 0.493 | 0.481 → 0.586 | 0.526 → 0.633 |
| plate | 0.419 → 0.552 | 0.538 → 0.673 | 0.637 → 0.786 |
| **Beş sınıf ortalaması** | 0.556 → **0.638** | 0.643 → **0.722** | 0.689 → 0.771 |

(`bicycle` ortalamaya katılmadı: eski testte 11, temiz testte 1 örnek.)

| Temiz test, güven ≥ 0.25 | v1 | v1.1 |
|---|---|---|
| `no_helmet` recall: < 16 / 16–32 / 32–64 / ≥ 64 px | 0.14 / 0.53 / 0.81 / 0.92 | 0.27 / 0.69 / 0.89 / 0.94 |
| Kasksız → `helmet` (kaçan ihlal) | %18,7 (14,9–25,3) | %15,4 (11,0–22,2) |
| Kasklı → `no_helmet` (sahte ihlal) | %10,5 (7,0–16,8) | %11,3 (6,7–20,1) |
| ... kafa < 16 px / 16–32 px / ≥ 32 px | %16,7 / %13,3 / %7,4 | %19,3 / %16,9 / **%4,3** |

| Karar simülasyonu, v1.1 | Eski test: recall / precision / yanlış alarm | Temiz test | Temiz val |
|---|---|---|---|
| W=7, K=5 | 0.31 / 0.92 / %1,3 | 0.38 / 0.90 / %2,1 | 0.38 / 0.89 / %2,2 |
| S=0,6 sn, r=0,5, en az 2 | 0.43 / 0.91 / %2,7 | 0.54 / 0.84 / **%7,7** | 0.48 / 0.79 / **%7,1** |
| S=0,6 sn, r=0,5, en az 3 | 0.41 / 0.93 / %1,8 | 0.48 / 0.89 / %2,6 | 0.44 / 0.85 / %3,8 |

1. **v1.1'in v1'e üstünlüğü temiz testte de aynı:** beş sınıf ortalamasında +0.079 (eski testte +0.082).
2. **Temiz testte skorlar daha yüksek, ama bu "sızıntı yokmuş" demek değil.** Temiz test daha kolay: 16 pikselin altındaki kafa oranı %33 (eski testte %43) ve aynı boyda bile recall daha yüksek. Videolar farklı olduğu için sızıntının etkisi bu karşılaştırmayla ölçülemez. v2 yalnızca aynı testteki v1.1 sayısıyla karşılaştırılmalı: **0.722**.
3. **Kasklı → `no_helmet`:** v1.1'deki artış temiz testte +0,8 puan ve belirsizlik içinde (−1,7 … +5,1). Desen yine aynı: 32 pikselin altında kötüleşme, üstünde iyileşme. Temiz val'de oran %5,5. Temiz testte v1.1'in hatalarının 49'u (toplam 233) tek videodan geliyor (`20211125095136`, 65 kasklı kafa).
4. **İki pozitif kare yetmiyor:** "en az 2" kuralında yanlış alarm temiz val ve testte %7'yi aşıyor, "en az 3"te %3–4'e iniyor. Pencere seçerken `min_frames` 2 önerilmez.

**Kısıt:** temiz val'in 5 videosu v1 val'den geliyor ve v1.1'in en iyi epoch'unun seçiminde kullanıldı. Temiz testte böyle video yok.

## 10. Kısıtlar

**Bölme sızıntısı (2026-12-13'te bulundu):** videolar ardışık yolculuk parçaları; 15 test videosunun 9'unda en yakın eğitim klibi 5 dakikadan yakın. Test metrikleri iyimser olabilir; temiz testteki ölçüm 9. bölümde. Ayrıntı ve öneri: [v2 seçenekleri, bölüm 3](v2_options.md).

v1 raporu 9. bölümdeki kısıtlar geçerli. Ek olarak tek tohumla (seed 0) tek eğitim yapıldı; eğitimden eğitime değişkenlik ölçülmedi.

## 11. Tekrar üretme

```powershell
ml\.venv\Scripts\python ml/evaluate/predict_cache.py --model models/yolo26s-helmet6-v1.1.pt --imgsz 1280 --batch 4 --source images videos --out ml/datasets/work/analysis/yolo26s-helmet6-v1.1
ml\.venv\Scripts\python ml/evaluate/analyze_detector.py --analysis ml/datasets/work/analysis/yolo26s-helmet6-v1.1 --run ml/datasets/work/runs/yolo26s_helmet6_v1_1_img1280_e60
edge\.venv\Scripts\python ml/evaluate/simulate_decision.py --split val --analysis ml/datasets/work/analysis/yolo26s-helmet6-v1.1 --head-conf 0.25 0.35 --mean-min 0.6 0.5

# Clean test (section 9): same commands for v1 with --imgsz 960 --batch 8
ml\.venv\Scripts\python ml/evaluate/predict_cache.py --config ml/configs/prep_v2.yaml --model models/yolo26s-helmet6-v1.1.pt --imgsz 1280 --batch 4 --source images videos --splits val test --out ml/datasets/work/analysis/clean-v1.1
ml\.venv\Scripts\python ml/evaluate/analyze_detector.py --config ml/configs/prep_v2.yaml --analysis ml/datasets/work/analysis/clean-v1.1 --run ml/datasets/work/runs/yolo26s_helmet6_v1_1_img1280_e60
ml\.venv\Scripts\python ml/evaluate/head_confusion_by_video.py --config ml/configs/prep_v2.yaml --analysis ml/datasets/work/analysis/clean-v1 ml/datasets/work/analysis/clean-v1.1 --out ml/datasets/work/analysis/clean_head_confusion.json
edge\.venv\Scripts\python ml/evaluate/simulate_decision.py --split test --analysis ml/datasets/work/analysis/clean-v1.1 --angles ml/configs/ridesafe_test_angles_v2.csv
```
