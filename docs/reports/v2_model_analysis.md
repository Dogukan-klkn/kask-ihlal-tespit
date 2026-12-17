# v2 model analizi (`yolo26s-helmet6-v2`) ve v1.1 ile karşılaştırma

- **Tarih:** 2026-12-17 · **Hazırlayan:** ML session
- **Model:** `models/yolo26s-helmet6-v2.pt` (Colab T4, `helmet6_v2`, config [`train_detector_v2.yaml`](../../ml/configs/train_detector_v2.yaml), repo commit `ccd2ac1`)
- **Karşılaştırma:** v1.1, aynı temiz val/test bölmesinde, aynı kodla (laptop `predict`). Temiz bölme: v1/v1.1'in eğitim videolarına en az 10 dakika uzak 16 val + 16 test videosu (karar 59–60). Eşikler val'de seçildi (karar 56).

## 1. Özet

1. **v2 algılamada v1.1'den biraz iyi.** Temiz test beş sınıf ortalaması mAP50 0.722 → **0.736** (+0.014, video bazlı %95 aralık +0.007 … +0.027). En büyük kazanç `helmet`'te (+0.042); `no_helmet` +0.015.
2. **Bisiklette büyük fark:** paket dışında tutulan 44 COCO görüntüsündeki 95 bisikletin v1.1 yalnızca %8'ini buluyor, %3'ünü motosiklet sanıyor. v2 %51'ini buluyor, hiçbirini motosiklet sanmıyor.
3. **İhlal kararı düzeyinde fark yok.** 5 FPS simülasyonunda iki model aynı yanlış alarm oranında aynı oranda kasksız motosiklet yakalıyor (farklar 1–3 motosiklet).
4. **Kasklı → `no_helmet` (sahte ihlal) sonucu karışık:** testte %11,3 → %7,2 (iyileşti), val'de %5,5 → %7,8 (kötüleşti). İki farkın aralığı da sıfırı dışlıyor ama yönleri ters; ikisi de birkaç videoya bağlı.
5. **Hız aynı** (mimari ve `imgsz` değişmedi): batch 1 ~20–23 ms.
6. **Öneri:** edge modeli v2 olsun (bisiklet riski ve küçük algılama kazancı). `det_conf` 0.25 kalsın. Karar kullanıcının.

## 2. Eğitim

| Epoch | 1 | 10 | 20 | **28** | 35 | 45 |
|---|---|---|---|---|---|---|
| Train cls | 1.867 | 1.001 | 0.883 | 0.781 | 0.695 | 0.692 |
| Val cls | 1.320 | 1.067 | 1.025 | **1.004** | 1.029 | 1.032 |
| Val mAP50-95 | 0.337 | 0.426 | 0.476 | **0.501** | 0.492 | 0.497 |

- En iyi epoch 28/45; sonrasında val cls kaybı hafifçe yükseliyor (1.004 → 1.032). v1.1'de aynı artış 1.063 → 1.181'di: veri çeşitliliği aşırı öğrenmeyi azalttı.
- T4'te medyan 1.034 sn/epoch (~17 dk), toplam ~13 saat; eğitim birkaç oturumda `RESUME` ile tamamlandı.

## 3. Algılama (temiz bölme, mAP50)

| Sınıf | Test v1.1 → v2 (fark, %95 aralık) | Test, arka görünüm (10 video) | Val v1.1 → v2 |
|---|---|---|---|
| motorcycle | 0.846 → 0.852 (+0.005; −0.012 … +0.031) | 0.872 → 0.869 | 0.825 → 0.854 |
| rider | 0.834 → 0.836 (+0.002; −0.006 … +0.015) | 0.837 → 0.840 | 0.801 → 0.822 |
| helmet | 0.672 → **0.714** (+0.042; +0.018 … +0.071) | 0.729 → 0.769 | 0.770 → 0.773 |
| no_helmet | 0.586 → **0.600** (+0.015; +0.003 … +0.031) | 0.633 → 0.648 | 0.584 → 0.607 |
| plate | 0.673 → 0.676 (+0.003; −0.001 … +0.017) | 0.786 → 0.794 | 0.764 → 0.774 |
| **Ortalama** | 0.722 → **0.736** (+0.014; +0.007 … +0.027) | 0.771 → 0.784 | 0.749 → 0.766 |

- Aralıklar 2.000 video bootstrap'ı, iki modelde aynı çekilişler ([`compare_ap_by_video.py`](../../ml/evaluate/compare_ap_by_video.py)).
- Colab'ın verdiği test sonuçları (ortalama 0.756) bizim hesaptan yüksek; v1.1'de de böyleydi. Karşılaştırma yalnızca yukarıdaki tabloyla yapılmalı.
- Boya göre recall (test, güven ≥ 0.25) iki modelde neredeyse aynı: `no_helmet` < 16 px 0.27 → 0.25, 16–32 px 0.69 → 0.70, ≥ 64 px 0.94 → 0.95. 16 pikselin altındaki kasksız kafaların ~%75'i hâlâ kaçıyor.

## 4. `helmet` ↔ `no_helmet` karışması (tespit edilen kafalar, güven ≥ 0.25)

| | v1.1 | v2 | Fark (%95 aralık) |
|---|---|---|---|
| Test: kasklı → `no_helmet` | %11,3 (6,7–20,1) | **%7,2** (3,9–13,0) | −4,1 puan (−9,4 … −0,9) |
| Val: kasklı → `no_helmet` | %5,5 (3,1–9,0) | %7,8 (3,8–12,8) | +2,3 puan (+0,2 … +4,4) |
| Test: kasksız → `helmet` | %15,4 | %12,3 | −3,1 puan (−6,3 … +0,9) |
| Val: kasksız → `helmet` | %17,4 | %12,5 | −4,9 puan (−10,0 … −0,8) |

- Kaçan ihlal yönü (kasksız → `helmet`) iki bölmede de azaldı.
- Sahte ihlal yönü bölmeler arasında ters yönde değişti. Testte en çok hata `20211125095136` videosunda, val'de `20221121095455` videosunda; bu videolar çıkarılınca v2'nin oranı %5,3 (test) ve %5,9 (val). 16 videoluk bölmelerde bu oran birkaç videoya çok bağlı; iyileşti ya da kötüleşti denemez.
- v2'de testte 16 pikselin altındaki sahte ihlal oranı %19,3'ten %6,8'e indi (20/294).

## 5. Bisiklet (paket dışı 44 COCO görüntüsü, 95 bisiklet, güven ≥ 0.25)

| | v1.1 | v2 |
|---|---|---|
| `bicycle` olarak bulundu | %8 (8) | **%51** (48) |
| Yalnızca `motorcycle` olarak görüldü | %3 (3) | **%0** |
| Hiç bulunmadı | %88 | %49 |

- Bu görüntülerde motosiklet yok; v2 tek bir motosiklet kutusu bile üretmedi.
- Kısıt: hepsi park halinde bisiklet. Sürülen bisiklet (asıl sahte ihlal riski) ölçülmedi; RideSafe'te etiketli örneği yok.

## 6. Karar simülasyonu (5 FPS, temiz val + test)

Kurgu v1 raporu 7.1 ile aynı. Val'de 154 pozitif / 183 negatif, testte 245 / 235 motosiklet. Tablo: val ve test ortalaması (recall / negatiflerde yanlış alarm).

| Kural (`head_count_conf` 0.25) | v1.1 | v2 |
|---|---|---|
| W=7, K=5 (eski kural), ortalama ≥ 0.60 | 0.38 / %2,2 | 0.36 / %2,2 |
| S=1 sn, r=0,7, en az 3, ortalama ≥ 0.60 | 0.44 / %3,0 | 0.43 / %2,8 |
| S=1,4 sn, r=0,5, en az 3, ortalama ≥ 0.60 | 0.42 / %2,9 | 0.40 / %2,5 |
| S=1,4 sn, r=0,5, en az 3, ortalama ≥ 0.70 | 0.30 / %0,6 | 0.29 / %0,7 |

- 4 `head_count_conf` × 2 ortalama eşiği × tüm pencere kurallarında iki modelin recall–yanlış alarm eğrileri üst üste. Algılamadaki küçük kazanç karar düzeyine yansımıyor.
- **Yanlış alarm ile recall arasında net bir seçim var:** ortalama eşiği 0.60 → 0.70 yapılınca yanlış alarm ~%2,5'ten ~%0,7'ye, recall ~0,40'tan ~0,29'a iniyor.
- "En az 2 kare" kuralı bu bölmede %5–8 yanlış alarm veriyor (v1.1 raporu bölüm 9); önerilmez.
- Nihai `decision.*` değerleri edge'in gerçek FPS'inde sığan kare sayısıyla seçilmeli (karar 58); 5 FPS'te 0,45 sn'lik ara değer simüle edilemez.

## 7. Önerilen eşikler (val, karar 56)

| | v1.1 | v2 |
|---|---|---|
| `det_conf` | 0.25 | **0.25** (değişiklik yok) |
| En iyi F1: motorcycle / rider | 0.38 / 0.39 | 0.36 / 0.40 |
| En iyi F1: helmet / no_helmet / plate | 0.37 / 0.30 / 0.37 | 0.31 / 0.27 / 0.33 |

- Kafa sınıflarının en iyi F1 noktası 0.27–0.31; 0.25 ile F1 farkı 0,01'in altında.
- `bicycle` eşiği (val'de 38 ön-etiketli kutu) anlamlı değil.

## 8. Hız (RTX 3050 Laptop, prizde, Performans modu, 1080p, FP16, 96 temiz test karesi)

| | v1.1 | v2 |
|---|---|---|
| Batch 1, medyan (iki tur) | 20,9–21,4 ms | 20,1–23,3 ms |
| Batch 2, kare başına | 20,4–20,6 ms | 20,4–21,7 ms |

Fark ölçüm gürültüsü içinde. v1.1 raporu 7. bölümdeki bütçe yorumu v2 için de geçerli.

## 9. Kısıtlar

- 16 val / 16 test videosu az; video bazlı aralıklar geniş.
- Temiz val'in 5 videosu v1 val'den geliyor (v1.1'in en iyi epoch seçiminde kullanıldı); temiz testte böyle video yok.
- Tek tohumla tek eğitim; eğitimden eğitime değişkenlik ölçülmedi.
- Karar simülasyonu takip ve araç tespitini kusursuz varsayıyor; uçtan uca ölçüm F9'da.

## 10. Tekrar üretme

```powershell
ml\.venv\Scripts\python ml/evaluate/predict_cache.py --config ml/configs/prep_v2.yaml --model models/yolo26s-helmet6-v2.pt --imgsz 1280 --batch 4 --source images videos --splits val test --out ml/datasets/work/analysis/clean-v2
ml\.venv\Scripts\python ml/evaluate/analyze_detector.py --config ml/configs/prep_v2.yaml --analysis ml/datasets/work/analysis/clean-v2 --run ml/datasets/work/runs/yolo26s_helmet6_v2_img1280_e45
ml\.venv\Scripts\python ml/evaluate/compare_ap_by_video.py --config ml/configs/prep_v2.yaml --analysis ml/datasets/work/analysis/clean-v1.1 ml/datasets/work/analysis/clean-v2 --split test --angles ml/configs/ridesafe_test_angles_v2.csv --out ml/datasets/work/analysis/cmp_ap_test.json
ml\.venv\Scripts\python ml/evaluate/head_confusion_by_video.py --config ml/configs/prep_v2.yaml --analysis ml/datasets/work/analysis/clean-v1.1 ml/datasets/work/analysis/clean-v2 --out ml/datasets/work/analysis/clean_head_confusion_v2.json
ml\.venv\Scripts\python ml/evaluate/bicycle_eval.py --config ml/configs/prep_v2.yaml --model models/yolo26s-helmet6-v2.pt --imgsz 1280 --out ml/datasets/work/analysis/bicycle_eval_v2.json
edge\.venv\Scripts\python ml/evaluate/simulate_decision.py --split test --analysis ml/datasets/work/analysis/clean-v2 --angles ml/configs/ridesafe_test_angles_v2.csv --head-conf 0.25 0.3 0.35 0.4 --mean-min 0.6 0.7
```
