# Modeller

Ağırlık dosyaları (`*.pt`, `*.onnx`, `*.engine`) git dışındadır. Onaylanmış modeller Google Drive'daki `kask_ihlal/weights/final/` klasöründen indirilip buraya konur (PROJE.md 14.6). Her modelin metrikleri ve eğitim bilgileri, Drive'da aynı adlı `.json` dosyasında bulunur.

| Dosya | Kaynak | Veri sürümü | Ultralytics | Test mAP@0.5 | Test mAP@0.5:0.95 | Not |
|---|---|---|---|---|---|---|
| `pretrained/yolo26n.pt` | Ultralytics (COCO) | — | — | — | — | Hız karşılaştırması (opsiyonel) |
| `pretrained/yolo26s.pt` | Ultralytics (COCO) | — | — | — | — | Eğitim başlangıcı; `bicycle` ön-etiketleme (COCO ID 1) |
| `yolo26s-helmet6-v1.pt` | Colab (K1) | `helmet6_v1` | 8.4.183 | 0.600 | 0.336 | Ön-etiketleme ve hattın uçtan uca doğrulanması. Onaylandı |
| `yolo26s-helmet6-v2.pt` | Colab (F7) | `helmet6_v2` | 8.4.183 | _eğitim sonrası_ | _eğitim sonrası_ | Ana model |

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

Notlar:
- `bicycle` etiketleri ön-etiketlemeyle üretildi (RideSafe'te bisiklet sınıfı yok) ve testte yalnızca 11 örnek var. Bu sınıfın metrikleri kesin doğruluk değildir (PROJE.md 15.1).
- Küçük nesnelerde (`helmet`, `no_helmet`, `plate`) recall düşük. v2 (F7) için iyileştirme konusu.
- Arka açı test alt kümesi henüz raporlanmadı. `ml/configs/ridesafe_test_angles.csv` doldurulduktan sonra `02_evaluate_detector.ipynb` ile eklenecek.
- Paketin `manifest.json` dosyasındaki `git_commit` değeri `e7784ec`. Commit geçmişi yeniden yazıldıktan sonra aynı içeriğin commit'i `a25e6cd`.
