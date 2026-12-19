# F9 — Sistem değerlendirmesi: sonuçlar

Hazırlayan: ML. Plan: [f9_measurement_plan.md](f9_measurement_plan.md). Durum: **durak 1** (A0 + A1–A2, temel ölçüm), 2026-12-19.
Bütün sayılar **ayar seçimi bölmesindendir**; test bölmeleri çalıştırılmadı.

## 1. Durak 1 özeti

- **Mevcut edge hattı ihlallerin çoğunu kaçırıyor.** RideSafe'te 15 FPS'te ihlalli motosikletlerin %31'i, 10 FPS'te %19'u; HELMET'te 10 FPS'te %5'i yakalandı.
- **Nedenlerden biri takip adımı.** Dedektörün bulduğu baş kutularının çoğu karar kuralına ulaşmıyor (bölüm 3). Yalnızca araçlar takip edilirse aynı model ve aynı kuralla recall %44 / %37 / %38 oluyor; yanlış alarm da artıyor.
- **8,3 FPS'te hiç ihlal üretilmedi** (RideSafe, üç takip biçiminde de 0). Ara ayarda `min_frames` 5 ve pencere 0,45 sn; karar 87'deki risk gerçek çıktıyla doğrulandı.
- Bunlar ara `decision.*` değerlerinin sonucudur. Kural seçenekleri durak 2'de ölçülecek.

## 2. Temel sonuç

Ayar: `edge/config/cam01.yaml` (model v2, imgsz 1280, pencere 0,45 sn, oran 0,70, en az 5 kare, ortalama güven 0,60). Köşeli parantez: %95 aralık, klip/video bazlı bootstrap.

| Set, FPS | Takip biçimi | Recall | Yanlış alarm (ihlalsiz motosiklet) | Precision | Tekrarlı ihlal |
|---|---|---|---|---|---|
| RideSafe, 15 | **edge (mevcut)** | 48/156 = %30,8 [19,1–45,7] | 13/204 = %6,4 [2,0–12,2] | %75,0 | 12 |
| | yalnızca araçlar | 68/156 = %43,6 [27,7–63,7] | 15/204 = %7,4 [2,4–13,9] | %80,0 | 13 |
| RideSafe, 10 | **edge (mevcut)** | 30/156 = %19,2 [10,9–29,8] | 5/204 = %2,5 [0–6,5] | %78,9 | 10 |
| | yalnızca araçlar | 58/156 = %37,2 [22,7–55,4] | 8/204 = %3,9 [0,5–8,9] | %86,6 | 13 |
| RideSafe, 8,3 | üçü de | **0/156** | 0/204 | – | 0 |
| HELMET, 10 | **edge (mevcut)** | 29/549 = %5,3 [2,4–8,8] | 21/1466 = %1,4 [0,8–2,4] | %56,9 | 3 |
| | yalnızca araçlar | 209/549 = %38,1 [33,0–43,6] | 96/1466 = %6,5 [5,3–8,0] | %67,2 | 10 |

- Yakın motosikletlerde (kafa ≥ 32 px) RideSafe recall'u 15 FPS'te %48,4 → %69,5, 10 FPS'te %29,5 → %58,9.
- Precision, etiketsiz nesnedeki ihlalleri yanlış sayar (0–6 adet); tekrarlı ihlalleri ve RideSafe'te kafası bağlanamayan motosikletlerdeki 1–6 ihlali saymaz.
- **Tekrarlı ihlal:** takip kimliği değişince aynı motosiklete ikinci kayıt açılıyor. RideSafe'te 15 FPS'te 48 doğru ihlale 12 tekrar. FR-08 track başına sağlanıyor, motosiklet başına sağlanmıyor.

**Kişi sayısı (A2, HELMET, doğru yakalanan 209 ihlal, yalnızca araç takibi):** toplam kişi sayısı %29,2, kasksız sayısı %53,6 doğru. Toplam kişi genelde **fazla** sayılıyor (134 fazla, 14 eksik); kasksız sayısında fazla ve eksik dengeli (48 / 49). Mevcut edge ile yalnızca 29 ihlal var, oranlar %27,6 / %27,6.

## 3. Bulgu: takip adımı başları eliyor

**Ne oluyor?** `YoloDetector.track` bütün sınıfları ByteTrack'ten geçiriyor. Ultralytics yalnızca takibe bağlanabilen tespitleri döndürüyor ve dedektörün kutusu yerine takip filtresinin tahminini veriyor. Baş kutusu küçük olduğundan motosiklet hızlı geçerken art arda iki karede kendisiyle örtüşmüyor; takip kurulamıyor ve tespit atılıyor.

**Tasarım farklı:** PROJE 6.2'ye göre takip kimliğini yalnızca `motorcycle`, `bicycle` ve `rider` alır. Kafa ve plakanın takibe ihtiyacı yok; her karede araca geometriyle bağlanıyorlar (6.3).

Dört HELMET klibinde (10 FPS), dedektörün bulduğu kutulardan takip sonrasında kalanlar (aynı sınıf, IoU ≥ 0,3):

| Sınıf | Dedektör | Kalan |
|---|---|---|
| no_helmet | 855 | **%14** |
| helmet | 1685 | %30 |
| plate | 357 | %11 |
| rider | 2604 | %61 |
| motorcycle | 1755 | %77 |

Plaka kutularının da elenmesi OCR'a giden kırpma sayısını düşürür; bunun etkisi A7'de ölçülecek.

**Denenen biçimler** (`ml/evaluate/tracking.py`), mevcut edge'e göre fark:

| Biçim | RideSafe 15 FPS recall | RideSafe 10 FPS recall | HELMET recall | HELMET yanlış alarm |
|---|---|---|---|---|
| `keep_all`: takip aynı, eşleşmeyen tespit atılmaz, dedektör kutusu kullanılır | +13,2 puan [7,6–21,6] | +16,2 [8,0–28,3] | +19,9 [16,3–23,8] | +3,5 [2,5–4,5] |
| `vehicles`: yalnızca motosiklet ve bisiklet takip edilir, gerisi olduğu gibi | +12,5 [7,5–20,6] | +17,4 [9,0–30,1] | **+32,8 [28,7–37,3]** | +5,1 [3,9–6,4] |

- RideSafe'te iki biçim birbirine yakın; HELMET'te `vehicles` belirgin biçimde iyi.
- RideSafe'te yanlış alarm artışı 0,9 puan [0–2,3] (15 FPS) ve 1,4 puan [0–3,0] (10 FPS).
- **Artan yanlış alarm gerçek bir bedel.** Eksik tespit şimdi kuralı yapay olarak sıkılaştırıyor; ama bunu kasksızları rastgele kaçırarak yapıyor. Yanlış alarm, kuralın kendi ayarlarıyla (ortalama güven, pencere) düşürülmeli; bunun ne kadar mümkün olduğu durak 2'de ölçülecek.

## 4. Hatalar nereden geliyor?

**Kaçanlar** (en az 5 karede görünen ihlalli motosikletler, `vehicles` biçimi):

| Neden | HELMET 10 FPS (294) | RideSafe 15 FPS (86) |
|---|---|---|
| Araç çok az karede takip edildi | 151 | 17 |
| Kasksız baş görüldü, kural sağlanmadı, takip kimliği değişti | 82 | 47 |
| Kasksız baş görüldü, kural sağlanmadı | 60 | 6 |
| Yalnızca kask görüldü | 1 | 13 |
| Baş bağlanamadı | 0 | 3 |

Araç takibinin kopması da önemli bir kayıp. 10 FPS'te 5 karelik pencere 5 karenin 5'inin pozitif olmasını istediği için tek bir kopma kararı engelliyor.

**Yanlış alarmlar** (HELMET, `vehicles`, 102 ihlalden rastgele 18'i gözle incelendi): kaskın `no_helmet` sanılması, yandaki motosikletin başının bağlanması ve etiket hatası (kişi açıkça kasksız, etiket "kasklı") görüldü. 102'nin 27'sinde kutu, ihlalli bir motosikletin kutusuna değiyor. Etiketler düzeltilmedi; sayılar etiketlerin ham halidir, gerçek yanlış alarm oranı bir miktar daha düşük olabilir.

## 5. Yöntem ve doğrulama

- Dedektör her kaynak karede bir kez çalıştırılıp ham kutular kaydedildi (`replay_edge.py`); kare hızı, takip ve kural sonradan CPU'da uygulanıyor (`eval_system.py`). Edge kodu değiştirilmedi; ilişkilendirme ve karar edge'in kendi `CameraPipeline`'ı.
- **Çevrimdışı takip edge ile aynı mı?** 77 HELMET klibinde gerçek `YoloDetector.track` çıktısıyla karşılaştırıldı: ihlal sayıları aynı (29 doğru, 21 ihlalsizde, 1 etiketsizde, 3 tekrar). Kutu düzeyinde %96'sı 2 piksel içinde aynı; 7.700 karenin 54'ünde kutu sayısı farklı.
- **Etiket hizası:** sistem kutusu ile HELMET etiketinin medyan IoU'su 0,86; etiket bir kare kaydırılınca 0,41–0,42'ye düşüyor, yani kare numaraları doğru.
- Plandan fark: HELMET etiketleri ayrı bir `convert_helmet_mm.py` yerine `eval_system.py` içinde okunuyor.

## 6. Sınırlar

- RideSafe'te yalnızca 16 video var, aralıklar geniş; kafa → motor referansı geometriyle kurulduğu için kendisi de hata içerir.
- HELMET yan ve ön görünüm, 10 FPS ve kalabalık trafik; hedef sahne (arka görünüm) değil.
- **Gerçek Türk motosiklet plakasında uçtan uca okuma ölçülmedi.** Böyle bir veri yok ve kendi kaydımız yapılmayacak (karar 19, 89). Plaka okuma için eldeki kanıt: Brezilya motosiklet plakaları (RodoSol), sentetik Türk plakaları ve Türk otomobil plakaları (TR250); hiçbiri hedef durumun aynısı değil.
- Kare zamanı düzenli; canlı sistemdeki düzensiz kare düşmesi dahil değil (B bölümü).

## 7. Kararlar

- **Takip biçimi:** `vehicles` onaylandı (karar 88), uygulama DEV'de. Bundan sonraki ölçümler bu biçimle yapılır.
- **Türk plakası kaydı:** yapılmayacak (karar 89).
