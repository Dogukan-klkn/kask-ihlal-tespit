# Modeller

Ağırlık dosyaları (`*.pt`, `*.onnx`, `*.engine`) git dışındadır. Onaylanmış modeller Google Drive'daki `kask_ihlal/weights/final/` klasöründen indirilip buraya konur (PROJE.md 14.6). Her modelin metrikleri ve eğitim bilgileri, Drive'da aynı adlı `.json` dosyasında bulunur.

| Dosya | Kaynak | Veri sürümü | Ultralytics | Test mAP@0.5 | Test mAP@0.5:0.95 | Not |
|---|---|---|---|---|---|---|
| `pretrained/yolo26n.pt` | Ultralytics (COCO) | — | — | — | — | Hız karşılaştırması (opsiyonel) |
| `pretrained/yolo26s.pt` | Ultralytics (COCO) | — | — | — | — | Eğitim başlangıcı; `bicycle` ön-etiketleme (COCO ID 1) |
| `yolo26s-helmet6-v1.pt` | Colab (K1) | `helmet6_v1` | 8.4.183 | 0.600 | 0.336 | Ön-etiketleme ve hattın uçtan uca doğrulanması. Onaylandı; laptop'ta mevcut (2026-12-12), `.json` arayüz alanlarıyla tamamlandı |
| `yolo26s-helmet6-v1.1.pt` | Colab (L4) | `helmet6_v1` | 8.4.183 | 0.676 | 0.401 | `imgsz` **1280**, en iyi epoch 30/60. `det_conf` 0.25. Onaylandı; laptop'ta mevcut (2026-12-12). [Analiz ve v1 karşılaştırması](../docs/reports/v1_1_model_analysis.md) |
| `yolo26s-helmet6-v2.pt` | Colab (T4, F7) | `helmet6_v2` | 8.4.183 | 0.685 (temiz test) | 0.440 (temiz test) | `imgsz` 1280, en iyi epoch 28/45. `det_conf` 0.25. Onaylandı; laptop'ta mevcut (2026-12-17). Temiz testte v1.1'den beş sınıf ortalaması +0.014; bisiklet tespiti %8 → %51. Test sütunları farklı test kümeleri: v1/v1.1 eski test, v2 temiz test. [Analiz](../docs/reports/v2_model_analysis.md) |

## `yolo26s-helmet6-v1` test sonuçları

`helmet6_v1` test kümesi: 1850 görüntü, 28538 kutu, 15 RideSafe videosu. `imgsz` 960, Colab Tesla T4.

| Sınıf | Kutu | Precision | Recall | mAP@0.5 | mAP@0.5:0.95 |
|---|---|---|---|---|---|
| Tümü | 28538 | 0.706 | 0.562 | 0.600 | 0.336 |
| motorcycle | 9478 | 0.821 | 0.693 | 0.766 | 0.433 |
| bicycle | 11 | 0.345 | 0.818 | 0.723 | 0.488 |
| rider | 7356 | 0.819 | 0.670 | 0.735 | 0.411 |
| helmet | 3232 | 0.667 | 0.455 | 0.503 | 0.260 |
| no_helmet | 3394 | 0.772 | 0.333 | 0.447 | 0.201 |
| plate | 5067 | 0.811 | 0.404 | 0.425 | 0.220 |

### Arayüz (`yolo26s-helmet6-v1.json` → `interface`)

- Sınıflar ve sıra: `motorcycle, bicycle, rider, helmet, no_helmet, plate` (0–5) · `imgsz` 960 · veri `helmet6_v1` · Ultralytics 8.4.183.
- Önerilen güven: `det_conf` **0.25**, değişiklik önerilmiyor (val'de kafa sınıflarının en iyi F1 noktası 0.23–0.24). Sınıf bazlı val en iyi F1 eşikleri: motorcycle 0.34, rider 0.34, helmet 0.24, no_helmet 0.23, plate 0.29 (bicycle anlamsız).
- Eşikler **val**'de seçildi (karar 56). `decision.*` değerleri `.json`'da yok; seçenekler [v1 analiz raporunda](../docs/reports/v1_model_analysis.md) (7. bölüm), seçimi kullanıcı yapar.
- Drive'dan gelen özgün `.json`'un alanları değiştirilmedi; özgün kopya `ml/datasets/work/runs/yolo26s_helmet6_v1_e100/yolo26s-helmet6-v1.drive.json` (git dışı).
- Ultralytics 8.4.183'te `half` parametresi kullanımdan kalkıyor; yerine `quantize=16` geliyor (`half=True` hâlâ ona çevriliyor).

Notlar:
- `bicycle` etiketleri ön-etiketlemeyle üretildi (RideSafe'te bisiklet sınıfı yok) ve testte yalnızca 11 örnek var. Bu sınıfın metrikleri kesin doğruluk değildir (PROJE.md 15.1).
- Küçük nesnelerde (`helmet`, `no_helmet`, `plate`) recall düşük: test `no_helmet` recall'u 16 pikselden küçük kafalarda 0.10, 32 pikselden büyüklerde 0.70–0.84. Eğitim erken durdurmayla 34. epoch'ta bitti (en iyi epoch 14). Ayrıntılar: [v1 analiz raporu](../docs/reports/v1_model_analysis.md).
- Arka açı test alt kümesi (11 video, 1 578 görüntü) laptop'ta raporlandı: sonuçlar tüm test kümesiyle neredeyse aynı (rapor 4. bölüm).
- Paketin `manifest.json` dosyasındaki `git_commit` değeri `e7784ec`. Commit geçmişi yeniden yazıldıktan sonra aynı içeriğin commit'i `a25e6cd`.
