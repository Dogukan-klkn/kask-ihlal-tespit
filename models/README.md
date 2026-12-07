# Modeller

Ağırlık dosyaları (`*.pt`, `*.onnx`, `*.engine`) git dışındadır. Onaylanmış modeller Google Drive'daki `kask_ihlal/weights/final/` klasöründen indirilip buraya konur (PROJE.md 14.6). Her modelin metrikleri ve eğitim bilgileri, Drive'da aynı adlı `.json` dosyasında bulunur.

| Dosya | Kaynak | Veri sürümü | Ultralytics | Test mAP@0.5 | Test mAP@0.5:0.95 | Not |
|---|---|---|---|---|---|---|
| `pretrained/yolo26n.pt` | Ultralytics (COCO) | — | — | — | — | Hız karşılaştırması (opsiyonel) |
| `pretrained/yolo26s.pt` | Ultralytics (COCO) | — | — | — | — | Eğitim başlangıcı; `bicycle` ön-etiketleme (COCO ID 1) |
| `yolo26s-helmet6-v1.pt` | Colab (K1) | `helmet6_v1` | 8.4.183 | _eğitim sonrası_ | _eğitim sonrası_ | Ön-etiketleme ve hattın uçtan uca doğrulanması |
| `yolo26s-helmet6-v2.pt` | Colab (F7) | `helmet6_v2` | 8.4.183 | _eğitim sonrası_ | _eğitim sonrası_ | Ana model |
