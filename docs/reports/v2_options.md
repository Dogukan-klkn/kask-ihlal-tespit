# v2 veri ve eğitim seçenekleri

- **Tarih:** 2026-12-13 · **Hazırlayan:** ML session · **Durum:** kullanıcı kararı bekleniyor
- Sayılar ölçümdür; tahminler "tahmin" diye işaretli. Ölçüm betikleri git dışı `ml/datasets/work/analysis/` altında (`vs2_check`, `sessions`, `clean_split`, `partial_labels`, `ext_check`, `ext_report`, `v2_plan`, `leak`).

## 1. Önerilen paket

| Karar | Öneri |
|---|---|
| 1. Ana veri | videoset1 + videoset2 |
| 2. Bölme | 10 dakika korumalı yolculuk bölmesi; eski v1 testi ayrıca raporlanır |
| 3. Kare örnekleme | Eğitimde 15 karede bir; val/test'te 10 |
| 4. Roboflow | Kullanılmasın |
| 5. COCO | Yalnızca üzerinde kimse olmayan bisiklet görüntüleri (~683) |
| 6. Eğitim | `yolo26s`, 1280, 45 epoch, AdamW ve `lr0` 0.001 sabit; augmentation v1.1 ile aynı |

## 2. videoset2 sağlam

100 video ve 100 XML eşleşiyor, CRC hatası yok, videoset1 ile ortak video yok. v1 örneklemesiyle 14.403 görüntü, 17.052 `no_helmet`, 22.764 `helmet`. 16 pikselin altındaki kafa oranı %33 (videoset1'de %39).

## 3. Bölme sorunu: aynı yolculuk hem eğitimde hem testte

Videolar 1 dakikalık ardışık yolculuk parçaları (klipler arası medyan 2 dk). Mevcut bölme video bazında rastgele, yani komşu klipler farklı bölmelere düşüyor.

| Bölme | En yakın eğitim klibi ≤ 2 dk | ≤ 5 dk |
|---|---|---|
| v1 val (15 video) | 5 | 9 |
| v1 test (15 video) | 5 | 9 |
| videoset2 testi, aynı yöntemle bölünürse (15 video) | **12** | **15** |

v1.1'in başarısı, eğitim kliplerine uzak videolarda daha düşük (val + test, güven 0.25, F1):

| Eğitime uzaklık | Video | helmet | no_helmet | plate | motorcycle |
|---|---|---|---|---|---|
| ≤ 2 dk | 10 | 0.70 | 0.56 | 0.69 | 0.80 |
| 2–10 dk | 11 | 0.68 | 0.62 | 0.68 | 0.78 |
| > 10 dk | 9 | **0.53** | **0.45** | **0.54** | 0.80 |

Bu fark sızıntıyla uyumlu ama **kanıt değil**: gruplar 9–11 video ve sahneler farklı. Yine de v1 ve v1.1'in test metrikleri iyimser olabilir. İki modelin karşılaştırması aynı bölmede yapıldığı için sıralama bundan daha az etkilenir.

| Seçenek | Artı | Eksi |
|---|---|---|
| A. Mevcut yöntem (rastgele video) | Kod hazır, en çok eğitim verisi | Sızıntı belirgin artar |
| **B. 10 dk korumalı (önerilen)** | Temiz val/test; v1 atamaları değişmez | videoset2'den 16 klip kullanılmaz |
| C. 5 dk korumalı | Daha büyük temiz val/test (57 video) | videoset2'den yalnızca 42 klip eğitime girer |

**B'nin ayrıntısı:**
- videoset2'nin v1 eğitim kliplerine 10 dakikadan uzak 23 klibi val/test'e ayrılır. Eski val/test'in aynı koşulu sağlayan 5 + 4 videosuyla birlikte **32 temiz video** olur; val ve test'e yolculuk bütünlüğü korunarak yaklaşık yarı yarıya bölünür.
- 61 klip eğitime eklenir (8.955 görüntü, 11.192 `no_helmet`). Temiz kliplere 10 dakikadan yakın 16 klip dışarıda kalır.
- Ana sonuç temiz testten verilir. v1 testi yalnızca eski modellerle karşılaştırma için raporlanır; yeni eğitim klipleri ona daha yakın olabileceğinden v2 lehine iyimser olabilir. v1.1 temiz testte de ölçülür, adil karşılaştırma odur.

## 4. Ön-etiketlemenin kaçırdığı etiketler

Etiketsiz kalan nesne eğitimde "arka plan" olarak öğretilir. Tam etiketli RideSafe testi etiketsizmiş gibi v1.1 ile etiketlendiğinde:

| Sınıf | Etiketsiz kalan (güven ≥ 0.5) | Etiketsiz kalan (≥ 0.25) | Eklenen etiketin doğruluğu (0.5 / 0.25) |
|---|---|---|---|
| no_helmet | **%63** | %45 | %89 / %65 |
| helmet | %54 | %40 | %86 / %69 |
| plate | %56 | %48 | %93 / %80 |
| rider | %37 | %28 | %92 / %81 |

Bu, modelin kendi alanındaki en iyi durum. Dış kaynaklarda daha kötü (5. ve 6. bölüm). videoset2 ise tam etiketli geliyor.

## 5. Roboflow setleri

| Set | Özgün görüntü | v1.1'in bulduğu kafa kutusu (güven 0.5) | Sorun |
|---|---|---|---|
| `gqppa` | 284 | %2 | `motorcyclist` kutusu kişi **+ motosiklet**; yapay gürültü; `no_helmet` yok |
| `anpr` | 6.560 (1.640'ı incelendi) | kasklı %22, kasksız %5 | Yakın plan yüzler, döndürme, eksik etiketler; bazı `rider` kutuları tüm görüntü |
| `motorcycle-helmet` | 1.476 | %4 | Mozaik, 90° döndürme, renk bozma; `rider` kutusu motosikleti kapsıyor; `no_helmet` yok |

Gözle kontrol set başına 12 örnekle yapıldı. Hiçbirinde `motorcycle` etiketi yok ve v1.1 onu güvenilir ekleyemiyor. **Öneri: kullanılmasın.** Seçici temizlik mümkün ama elle iş gerektirir.

## 6. COCO ve bisiklet

**İhtiyaç var:** v1 paketinin eğitim bölmesinde yalnızca 100 `bicycle` kutusu var. v1.1 COCO'daki 3.565 bisikletin %6'sını buluyor; **%11'ini (402) yalnızca `motorcycle` olarak** görüyor. Bu, bisikletliye sahte ihlal riski.

**COCO'nun tamamı riskli:** v1.1 ile ön-etiketlendiğinde (0.5) motosikletteki kişilerin %69'u, bisikletteki kişilerin %85'i `rider` etiketi almıyor. (Kişiler, COCO modelinin `person` kutularından yaklaşık belirlendi.)

| Seçenek | Görüntü / bisiklet | Risk |
|---|---|---|
| **Üzerinde kimse olmayan bisiklet, motosikletsiz (önerilen)** | 683 / 1.203 | Düşük; yayalar zaten arka plan. 50 örnek gözle kontrol edilir |
| Hiç insan olmayan | 240 / 389 | En düşük, ama az |
| Tüm COCO + ön-etiket | 3.000 / 3.565 | Yüksek |

**Kalan boşluk:** bunlar park halindeki bisikletler; sürülen bisiklet örneği neredeyse gelmiyor. Ayrıca PROJE 6.1 bisiklet sürücüsünü de `rider` sayıyor, ama RideSafe'te bisiklet sürücüsü ve kafası etiketli değil. Sürülen bisiklet için ileride ~200 görüntü elle etiketlenebilir.

**Uygulama sonucu (2026-12-14):** tahmin edilen 683 yerine **294 görüntü / 522 bisiklet** kaldı (250 eğitim, 44 paket dışı kontrol). Otomatik kurallar 487 görüntü bıraktı; bunların 114'ünde bisiklet, binilip binilmediği seçilemeyecek kadar küçüktü. Kalan 373'ün hepsine gözle bakıldı ve 79'u çıkarıldı: 17 binilen bisiklet, 15 görünür plaka, 11 kask, 20 gerçek bisiklet olmayan (tabela, oyuncak, gölge), 16 belirsiz kutu. Kontrol 320 piksellik küçük görüntülerle yapıldı; çok küçük plaka veya kask gözden kaçmış olabilir.

## 7. Eğitim ayarları ve süre

Süreler v1.1'in ölçülen hızından (L4, 1280: 9.732 görüntü için 420 sn/epoch) orantıyla hesaplanan **tahminlerdir**. B bölmesi, COCO dahil:

| Eğitim örneklemesi | Eğitim görüntüsü | Epoch süresi | 45 epoch (L4) | Paket |
|---|---|---|---|---|
| 10 karede bir | ~19.400 | ~14 dk | ~10,5 saat | ~5,8 GB |
| **15 karede bir (önerilen)** | ~13.100 | ~9,5 dk | **~7 saat** | ~4,4 GB |
| 20 karede bir | ~10.000 | ~7 dk | ~5,5 saat | ~3,7 GB |

- 15 kare 0,6 saniye eder; ardışık kareler zaten çok benzer. Seyrek örneklemenin doğruluğa etkisi ölçülmedi.
- 4,4 GB, PROJE 13.7'deki 3–4 GB hedefini biraz aşar. Drive'da v1 paketi (3 GB) de duruyor; kota 15 GB.
- **Epoch:** v1.1 epoch 30'da zirve yaptı; veri çeşitlenince biraz daha geç beklenir. `patience` 0, en iyi ağırlık zaten saklanıyor.
- **Optimizer sabit:** `auto`, adım sayısına göre değişiyor. v1.1'deki AdamW ve `lr0` 0.001 açıkça yazılır.
- **Augmentation:** ilk v2 eğitiminde değiştirilmesin, ki verinin katkısı ayrı görülsün. Aşırı öğrenme sürerse ikinci deney güçlendirilmiş augmentation olur.
- **Model:** `yolo26s` kalsın; `yolo26m`, 4 GB GPU'da ve iki kamerada hız payını azaltır (ölçülmedi).

## 8. v2 raporunda izlenecekler

Temiz test ve v1 testi ayrı; kasklı → `no_helmet` oranı boya ve videoya göre; bisiklet → `motorcycle` oranı; pencere değerleri için edge FPS'inde sığan kare sayısı (karar 58).
