# F9 — Sistem değerlendirmesi: sonuçlar

Hazırlayan: ML. Plan: [f9_measurement_plan.md](f9_measurement_plan.md). Durum: durak 1 onaylandı; durak 2 ve 3 onaylandı (karar 91–95); **test bölmeleri seçilen ayarla bir kez çalıştırıldı (bölüm 10)**, 2026-12-20. **Nihai rapor ve B3 doğrulaması: [f9_final.md](f9_final.md)** (2026-12-21).
Bölüm 2–9'daki sayılar **ayar seçimi bölmesindendir**; test sonuçları yalnızca bölüm 10'dadır.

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

## 8. Durak 2: karar kuralı, tekrar ve kişi sayısı

Hepsi `vehicles` takip biçimiyle (karar 88) ve ayar seçimi bölmesinde. Test bölmeleri çalıştırılmadı. Kural yazımı: pencere (sn) / oran / en az kare / ortalama güven.

### 8.1 Özet

- **Ara ayardaki yanlış alarmın ana kaldıracı ortalama güven eşiği.** 0,60 → 0,70 yanlış alarmı RideSafe 15 FPS'te %7–8'den %1'e indiriyor, recall'dan ~6 puan alıyor.
- **`min_frames` 5 → 3 kuralı düşük FPS'te çalışır yapıyor.** 8,3 FPS'te recall %0 → %35.
- **Önerilen kural: 0,45 / 0,5 / 3 / 0,70.**
- Tekrar önleme kuralı tekrarların yaklaşık dörtte birini siliyor; kalanlar uzun kopmalardan geliyor.
- Kişi sayısındaki fazlalığın ana nedeni **aynı kafanın iki kez sayılması**; ikinci neden yan motorun kafası.

### 8.2 Kural seçenekleri (A3)

51 ayar, 7 koşulda denendi (`sweep_rules.py`). Öne çıkanlar, yanlış alarm / recall (%):

| Kural | RideSafe 15 | RideSafe 10 | RideSafe 8,3 | RideSafe 6,25 | HELMET 10 |
|---|---|---|---|---|---|
| Ara ayar 0,45 / 0,7 / 5 / 0,60 | 7,4 / 43,6 | 3,9 / 37,2 | **0 / 0** | **0 / 0** | 6,5 / 38,1 |
| Tek kare, güven 0,70 | 9,8 / 45,5 | 9,3 / 42,3 | 7,8 / 39,7 | 7,4 / 35,9 | 19,6 / 53,7 |
| **A: 0,45 / 0,5 / 3 / 0,70** | **1,0 / 37,2** | **1,5 / 35,9** | **1,5 / 35,3** | 1,5 / 31,4 | **4,0 / 31,0** |
| B: 1,0 / 0,7 / 3 / 0,70 | 0,5 / 32,1 | 0,5 / 30,1 | 1,0 / 28,8 | 1,0 / 26,9 | 2,6 / 26,8 |
| C: 1,4 / 0,7 / 5 / 0,70 | 0,5 / 28,8 | 0,5 / 28,2 | 1,0 / 28,2 | 1,0 / 25,0 | 1,4 / 19,5 |
| D: 1,0 / 0,7 / 3 / 0,60 | 3,4 / 39,1 | 2,5 / 36,5 | 1,5 / 35,3 | 2,0 / 32,7 | 10,2 / 45,7 |

%95 aralıklar ve düşük FPS davranışı:

| Kural | RideSafe 10 yanlış alarm | RideSafe 10 recall | HELMET yanlış alarm | HELMET recall | 8 FPS'te pencereye sığan / gereken kare | Altında hiç tetiklenmez |
|---|---|---|---|---|---|---|
| Ara ayar | 0,5–8,9 | 22,7–55,4 | 5,3–8,0 | 33,0–43,5 | 4 / 5 ❌ | ~8,9 FPS |
| A | 0–3,6 | 20,8–55,4 | 3,0–5,2 | 26,2–35,9 | 4 / 3 ✅ | ~4,4 FPS |
| B | 0–1,5 | 17,3–46,0 | 1,8–3,5 | 22,6–31,1 | 8 / 6 ✅ | ~2 FPS |
| C | 0–1,5 | 16,5–42,3 | 0,9–2,1 | 15,8–23,4 | 12 / 9 ✅ | ~2,9 FPS |
| D | 0,5–4,6 | 21,0–56,7 | 8,7–11,9 | 41,1–50,7 | 8 / 6 ✅ | ~2 FPS |

- **Neden A?** Ara ayarın çalışabildiği her koşulda yanlış alarmı ondan daha düşük ve 8–10 FPS'te çalışıyor. B ve C yanlış alarmı biraz daha düşürüyor ama recall bedeli var. RideSafe'te A ile B arasındaki yanlış alarm farkı 1–2 motosiklet; ayrım yalnızca HELMET'te ölçülebiliyor.
- **Pencere süresi ikincil.** 0,45 → 1,4 sn, güven 0,70'te RideSafe yanlış alarmını %1,0'dan %0,5'e, recall'u %37'den %31'e indiriyor (oran 0,5 / en az 3).
- **0,80 fazla sıkı:** yanlış alarm ~0 ama recall HELMET'te en çok %5,5, RideSafe'te en çok %15,4.
- **Zaman penceresinin yararı:** aynı 0,70 güven eşiğinde tek kare kuralı, A'ya göre yanlış alarmı RideSafe 15 FPS'te ~10 kat, HELMET'te ~5 kat artırıyor.
- **HELMET 5 FPS'te** bütün pencereli kurallarda recall ≤ %10. Araç kutusu iki kare arasında fazla kaydığı için takip kopuyor; bunu kural ayarı çözmüyor. Yandan geçişte 10 FPS'in altı riskli. HELMET 10 FPS kaynaklı olduğundan 8–9 FPS orada ölçülemedi.

### 8.3 Tekrarlı ihlal

**Denenen kural:** yeni ihlalin izi, ihlal üretmiş daha eski bir izin devamı gibi duruyorsa kayıt açılmaz. "Devam" şartı: kopma ≤ 1 sn, kutu merkezleri arası ≤ 1,0 kutu yüksekliği, yükseklik oranı ≥ 0,7 ve **iki iz aynı anda ayrı kutular olarak görünmemiş olmalı**.

| Kural A ile | Tekrar: kapalı → açık | Doğru ihlal: kapalı → açık | Yanlış alarm: kapalı → açık |
|---|---|---|---|
| RideSafe 15 | 11 → 8 | 58 → 58 | 2 → 2 |
| RideSafe 10 | 12 → 9 | 56 → 56 | 3 → 3 |
| RideSafe 8,3 | 10 → 8 | 55 → 55 | 3 → 3 |
| HELMET 10 | 9 → 7 | 170 → 168 | 59 → 58 |

- **"Aynı anda görünmeme" şartı gerekli.** O olmadan kural yan yana giden farklı motosikletleri de birleştiriyor: aynı değerlerle RideSafe 15'te 58 doğru ihlalin 3'ü, HELMET'te 170'in 5'i siliniyordu.
- **Neden hepsi silinmiyor?** Ara ayarla RideSafe 15'teki 13 tekrar tek tek incelendi; 7'sinde kopma 5 sn'den uzun. Çoğu iki motosikletten geliyor: kamera aracı onları uzun süre izliyor. Sabit kamerada bu durum daha seyrek beklenir, ama ölçülmedi. Bu tekrarları silmek için süreyi uzatmak farklı motosikletleri birleştirme riskini artırır.
- Ara kimlikleri de izleyen daha karmaşık zincir yöntemi daha iyi çıkmadı (RideSafe 15: 9, HELMET: 7).
- Kalan tekrarları görevli onay ekranında ayıklayabilir (karar 74).

### 8.4 Kişi sayısı neden fazla?

HELMET, kural A, doğru yakalanan 170 ihlal: 63'ü doğru, **94'ü fazla**, 13'ü eksik. Fazla sayılan 158 kafanın nedeni:

| Neden | Fazla kafa | Görüldüğü ihlal (94'ten) |
|---|---|---|
| **Aynı kafa iki kez** (üst üste iki kutu, IoU ≥ 0,5) | 73 (%46) | 63 |
| **Yan motorun kafası** | 46 (%29) | 30 |
| Kafa hem kendi hem komşu kutusunun içinde, ayrılamıyor | 19 (%12) | 14 |
| Yalnızca kendi kutusunda (yanlış tespit veya etiket eksiği) | 16 (%10) | 14 |
| Hiçbir etiketli kutuda değil | 4 (%3) | 4 |

Sayı, kuralın karelerin **en büyüğünü** almasıyla büyüyor: tek karedeki hata bütün sonucu belirliyor. 94 ihlalin 41'inde pencerede en sık görülen değer (mod) doğruydu.

Sayım yöntemleri, toplam kişi sayısının doğruluğu (kural A):

| Yöntem | HELMET (170) | RideSafe 15 (58) | RideSafe 10 (56) |
|---|---|---|---|
| Bugünkü: en büyük | %37 | %71 | %75 |
| Mod | %56 | %78 | %80 |
| En büyük + üst üste kafa kutuları birleştirilir | %56 | %90 | %86 |
| **Mod + birleştirme** | **%65** | **%88** | **%88** |

- Modun bedeli: RideSafe 15'te eksik sayım 2'den 5'e çıkıyor (yolcu sürücüyü gizlediğinde). Fazla sayım ise 15'ten 2'ye iniyor.
- Kasksız sayısı (bugün de mod) birleştirmeyle HELMET'te %56 → %61.
- **Birleştirme yalnızca sayımda kullanılmalı.** Karardan önce uygulanınca HELMET'te kural A'nın yanlış alarmı 59 → 65 oluyor; yararı görülmedi.
- Yan motorun kafası geometriyle tam çözülmüyor. RideSafe referansı, motosiklete etiketle bağlı sürücü/yolcu sayısıdır.

### 8.5 Örtüşme eşiği ve park halindeki motosikletler (A4, A5)

- **`rider_motor_overlap_min`:** 0,05 / 0,15 / 0,30 için gerçek dedektör çıktısıyla kafa → motosiklet doğruluğu %96,9 / %96,8 / %96,8 (8.719 kafa). Recall farkı en çok 0,6 puan, yanlış alarm farkı en çok 1 puan ve yönü tutarsız. **0,30 kalabilir.** Doğruluk, hem kafanın hem motosikletin tespit edildiği durumlar içindir.
- **Duran motosikletler:** 77 HELMET klibinde en az 3 sn izlenip neredeyse hiç hareket etmeyen 12 iz var. Ara ayarla 2'si yanlış ihlal üretti, kural A ile hiçbiri. İkisi de etiketli, sürücülü motosikletlerdi; sürücüsüz park halinde ihlal görülmedi. Örnek çok küçük: sorun olmadığını kanıtlamaz, ek kural için de gerekçe vermez.

### 8.6 Kararlar (kullanıcı, 2026-12-20)

- **Nihai kural:** A, 0,45 / 0,5 / 3 / 0,70 (karar 91).
- **Tekrar önleme:** 8.3'teki kural, 1 sn / 1,0 / 0,7 (karar 92).
- **Kişi sayısı:** mod + kafa kutusu birleştirme, yalnızca sayımda (karar 93).
- **`rider_motor_overlap_min`:** 0,30 kalır (karar 95).

### 8.7 Ek: kurallar gerçek FPS'te (DEV'in B1 kayıtları, 2026-12-20)

[f9_performance.md](f9_performance.md) kare zamanlarıyla: pencerede `min_frames`'ten az kare bulunan, yani kuralın **hiç tetiklenemeyeceği** anların payı.

| Kural | 1 kamera | 2 kamera (CAM-01 / CAM-02) | 2 kamera, yoğun |
|---|---|---|---|
| Ara ayar | %2,6 | %2,9 / **%10,2** | %9,9 / %10,3 |
| A | %0,2 | %0,2 / %1,5 | %1,3 / %1,3 |
| B | < %0,1 | < %0,1 / < %0,1 | < %0,1 / < %0,1 |
| C | < %0,1 | < %0,1 / < %0,1 | < %0,1 / < %0,1 |

Ara ayarda 10 FPS kaynakta anların %95'inde yedek kare yok: pencerede en çok 5 kare var ve hepsinin pozitif olması gerekiyor. A'da bu pay %3–4. A, B ve C karar 87'nin şartını sağlıyor, ara ayar sağlamıyor.

## 9. Durak 3: plaka okuma eşikleri, ihlallerde plaka, görüntü boyutu

### 9.1 Özet

- **READ kuralı:** şimdiki kural (en az 2 aynı okuma, satır güveni ≥ 0,90) RodoSol val'de %1,4 yanlış plaka veriyor; F8'de testte %0,5'ti. Güveni 0,95'e çıkarmak yanlışı %0,3'e indiriyor, doğru READ %55'ten %41'e düşüyor.
- **İhlallerdeki plakaların çoğu okunamayacak kadar küçük.** Bu, videoların çekim açısı ve mesafesinin sonucu; kamera kurulumu için önemli.
- **`imgsz` 1280 kalmalı.** 960 recall'dan 3–6, 640 ise 5–11 puan götürüyor; dedektör kazancı yalnızca 1–5 ms.

### 9.2 READ kuralı (A6)

Hazır model, edge'in uzlaşma kodu, iki bant okuma, RodoSol **val**: Q'suz ve en az 2 görüntülü 313 plaka, 1.191 iz (özgün boyut + 120/90/70/55 px). Aralıklar plaka bazlı bootstrap.

| En az aynı okuma | Satır güveni | Doğru READ | **Yanlış plaka** | Görevliye düşen |
|---|---|---|---|---|
| 1 | 0,85 | %73,0 | %5,2 [3,4–7,3] | %21,8 |
| 1 | 0,90 | %63,4 | %2,8 [1,4–4,3] | %33,8 |
| 1 | 0,95 | %45,7 | %0,8 [0,3–1,6] | %53,5 |
| 2 | 0,85 | %60,5 | %2,4 [1,3–3,9] | %37,0 |
| **2 (şimdiki)** | **0,90** | **%54,5** [49–59] | **%1,4** [0,5–2,6] | **%44,1** |
| **2** | **0,95** | %40,6 [36–45] | **%0,3** [0,1–0,7] | %59,1 |
| 3 | 0,85 | %25,2 | %0,8 [0,2–1,7] | %74,0 |
| 3 | 0,90 | %22,5 | %0,5 [0,1–1,0] | %77,0 |
| 3 | 0,95 | %16,4 | 0/1191 | %83,6 |

- Yanlış sayıları küçük: şimdiki kuralda 17 iz, 11 ayrı plaka; 0,95'te 4 iz, 4 plaka. Neredeyse tümü D→O ve Y→V. D, O, Y ve V Türk plakalarında da kullanılan harfler, yani aynı karışma orada da mümkün.
- **3 okuma şartı bu veride fazla sert görünür:** izlerin %59'unda yalnızca 2 görüntü var. Edge'de iz başına 8 kırpmaya kadar okunuyor.
- **Ters yönde uyarı:** ardışık kareler birbirine RodoSol'ün ayrı çekimlerinden daha çok benzer; okumalar aynı hatayı tekrarlayabilir ve "2 aynı okuma" şartı gerçekte daha zayıf kalabilir. Satır güveni şartı bundan daha az etkilenir.
- Sentetik Türk izlerinde (1.000 iz × 8 kare) okuma sayısı fark etmiyor; 0,90'da doğru %95,8, 0,95'te %72,1, ikisinde de yanlış 0. Yalnızca yön gösterir.
- **Test ızgarası çalıştırılmadı** (karar 56: seçimden sonra bir kez). F8'den bilinen test değerleri: 2 / 0,90 için doğru %60,0, yanlış %0,53; uzlaşma güveni ≥ 0,90 ile birlikte 2 / 0,95 için %43,6 / %0,16.

### 9.3 İhlallerde plaka (A7)

Gerçek kareler edge'in `CameraPipeline`, kırpma seçimi ve PaddleOCR okuyucusundan geçirildi (`plate_status.py`). Plakalar Hindistan ve Myanmar plakası.

| | RideSafe 15 FPS, ara ayar | RideSafe 15 FPS, kural A | HELMET 10 FPS, ara ayar | HELMET 10 FPS, kural A |
|---|---|---|---|---|
| İhlal (yanlış ve tekrarlar dahil) | 104 | 74 | 321 | 243 |
| Plaka hiç görülmedi (NO_PLATE) | 12 (%12) | 8 (%11) | 185 (%58) | 152 (%63) |
| En geniş kırpma ≥ 55 px | 42 (%40) | 37 (%50) | 10 (%3) | 11 (%5) |
| En geniş kırpma ≥ 90 px | 12 (%12) | 9 (%12) | 0 | 1 |
| ≥ 90 px en az 2 kırpma | 11 (%11) | 9 (%12) | 0 | 0 |
| READ | 0 | 0 | 0 | 0 |

- **Yanlış okuma stres testi:** ihlalli veya ihlalsiz, plakası görülen 1.161 araç izinin hiçbiri şimdiki kuralla READ olmadı (izlerin 160'ında en geniş kırpma ≥ 55 px). Güven şartı tamamen kaldırılıp tek okuma yetseydi 9 iz geçerli Türk plakası sanılacaktı; 0,85 güven şartı tek okumayla bile hepsini eledi.
- **Okunabilirlik kamera kurulumuna bağlı.** HELMET yandan çekildiği için plaka çoğunlukla görünmüyor. Güvenilir okuma için plakanın arkadan ve yaklaşık ≥ 90 px genişlikte görünmesi gerekir ([ocr_eval.md](ocr_eval.md) bölüm 7). Bu oranlar Türkiye'deki sabit bir kamera için tahmin olarak kullanılamaz.

### 9.4 Görüntü boyutu (A8)

| `imgsz` | RideSafe 15: yanlış alarm / recall (A) | RideSafe 10 (A) | HELMET 10 (A) | HELMET 10 (ara ayar) | Dedektör, medyan ms (1440p / 1080p) |
|---|---|---|---|---|---|
| **1280** | 1,0 / **37,2** | 1,5 / **35,9** | 4,0 / **31,0** | 6,5 / 38,1 | 20–22 / 20–21 |
| 960 | 0,5 / 32,1 | 1,5 / 30,1 | 4,0 / 25,3 | 8,1 / 33,5 | 19–20 / 17–18 |
| 640 | 1,0 / 27,6 | 2,0 / 24,4 | **7,6** / 25,5 | **13,3** / 31,7 | 16–19 / 16–17 |

- 1280'e göre recall farkı (kural A): 960'ta −5,0 [−11,0; −1,0], −5,6 [−12,1; −1,8] ve −5,6 [−8,8; −2,8]; 640'ta −9,6 [−17,1; −3,6], −11,4 [−22,3; −4,6] ve −5,4 [−9,3; −2,0] puan. Sıra tablodaki gibi.
- 640, HELMET'te yanlış alarmı da artırıyor (A: +3,6 [1,8–5,4]).
- Dedektör süresi boş makinede, tek model, batch 1 ile ölçüldü (iki tur). B1'e göre darboğaz GPU değil CPU ve RAM; küçük boyut FPS'i az artırır. Uçtan uca FPS bu boyutlarda ölçülmedi.
- Model 1280 ile eğitildi; karşılaştırma küçük boyutlar için yeniden eğitilmiş bir modeli temsil etmez.

### 9.5 Kararlar (kullanıcı, 2026-12-20)

- **READ kuralı:** 2 aynı okuma + satır güveni ≥ **0,95** (karar 94). **Gerekçe:** gerçek Türk motosiklet plakasında ölçüm yapılamadığı için temkinli eşik seçildi. Eldeki kanıt Brezilya ve sentetik plakalardan geliyor; gerçek Türk plakasında hata oranının aynı kalacağını gösteren veri yok. Yanlış plaka masum birine ceza yazılmasına yol açabildiğinden, belirsizlik görevliye bırakılıyor. Bedeli: görevli daha çok plakayı kendisi girer.
- **`imgsz`:** 1280 kalır (karar 95).

## 10. Test sonuçları

Ayarlar karar 91–95, `ml/configs/system_eval.yaml` → `final`. Ayarlar test çalışmadan önce commit edildi (`05fcb34`); test bir kez çalıştırıldı ve sonuçlara göre hiçbir ayar değiştirilmedi. Bütün kare hızlarında ayar aynı.

### 10.1 Yan yana

| | HELMET, aynı bölge (Mandalay) | HELMET, **yeni bölge** (Naypyitaw) | RideSafe test |
|---|---|---|---|
| Kaynak, kare hızı | 30 klip, 10 FPS | 33 klip, 10 FPS | 16 video, 12,5 FPS |
| **Recall** | 51/165 = %30,9 [22,4–41,5] | 41/45 = %91,1 [83,3–97,8] | 84/254 = %33,1 [17,6–44,6] |
| **Yanlış alarm** | 34/523 = %6,5 [4,2–9,2] | 6/66 = %9,1 [2,6–16,1] | 10/246 = %4,1 [0–8,7] |
| **Precision** | %57,3 [43,4–70,9] | %83,7 [72,5–93,5] | %84,9 [78,4–97,4] |
| Precision, etiketsiz nesneler hariç | %60,0 | %87,2 | %89,4 |
| Tekrarlı ihlal | 1 | 8 | 14 |
| Yakın motosikletlerde recall | %33,6 | %95,3 | %51,3 |
| Kişi sayısı doğru | 36/51 = %70,6 [55,3–86,4] | 30/41 = %73,2 [56,2–88,1] | ölçülmedi |
| Kasksız sayısı doğru | 33/51 = %64,7 [51,6–79,0] | 30/41 = %73,2 [59,5–87,1] | ölçülmedi |

RideSafe, diğer kare hızları (edge'in ölçülen hızı 9,7–13,1 FPS):

| FPS | Recall | Yanlış alarm | Precision | Tekrar |
|---|---|---|---|---|
| 15 | 86/254 = %33,9 [19,7–45,9] | 9/246 = %3,7 [0–8,3] | %86,0 | 14 |
| 12,5 | 84/254 = %33,1 [17,6–44,6] | 10/246 = %4,1 [0–8,7] | %84,9 | 14 |
| 10 | 64/254 = %25,2 [14,0–35,5] | 5/246 = %2,0 [0–4,3] | %83,1 | 12 |
| 8,3 | 58/254 = %22,8 [13,5–34,6] | 5/246 = %2,0 [0–4,3] | %86,6 | 11 |

RideSafe 12,5 FPS, kamera açısına göre (video düzeyinde etiket): arkadan (10 video) recall 81/205 = %39,5, yanlış alarm 9/197 = %4,6; karışık (5 video) 3/44 ve 1/47; önden (1 video) 0/5 ve 0/2.

**READ kuralı, RodoSol test** (1.880 iz, 479 plaka): doğru %43,6 [39,8–47,2], **yanlış %0,16** (3 iz) [0–0,37], görevliye düşen %56,3. Plaka ≥ 90 px iken doğru %51,5, yanlış 1/833.

### 10.2 Nasıl okunmalı?

- **Yanlış alarm testte ayar bölmesinden yüksek çıktı:** HELMET aynı bölgede %4,0 → %6,5, RideSafe 15 FPS'te %1,0 → %3,7. Aralıklar örtüşüyor, ama **geçerli sayı test sayısıdır**.
- **RideSafe recall'u 10 FPS'te testte daha düşük:** %35,9 → %25,2. Kural 8,3 FPS'te de ihlal üretiyor (karar 87'nin şartı), ama düşük hız recall'u azaltıyor.
- **Yeni bölge sonucu "sistem yeni yerde daha iyi" demek değil.** Küçük bir küme (45 ihlalli, 66 ihlalsiz) ve sahne daha kolay: klip başına ~3 motosiklet var, aynı bölgede ~23. Recall'daki fark büyük ölçüde kalabalık ve takip kopmasından geliyor: aynı bölgede kaçan ve yeterince görünen 109 ihlalin 45'inde araç çok az karede takip edildi, 38'inde takip kimliği değişti. Yanlış alarm iki bölgede benzer (6,5 ve 9,1; aralıklar örtüşüyor).
- **RideSafe'in yanlış alarmı tek videoda yoğunlaşıyor:** 12,5 FPS'teki 15 yanlış ihlalin (etiketsizler dahil) 10'u `20220824153152_0060`'tan. Aralığın genişliği bundan.

### 10.3 Yanlış alarmlar ne? (gözle, sonradan; ayara etkisi yok)

HELMET'in iki test bölmesindeki 46 yanlış ihlalin hepsine bakıldı:
- **Etiketsiz nesnedeki 6 ihlalin 6'sında da kasksız biri açıkça görünüyor**: etiket eksiği, gerçek ihlal.
- En az bir "kasklı" etiketli motosiklette yolcu açıkça kasksız (etiket hatası).
- Kalanlarda en sık görülen: yandan veya arkadan görünen **kaskın `no_helmet` sanılması** (özellikle sarı, beyaz ve koyu renkli yarım kasklar), sonra yandaki motosikletin kafası. Görünenlerin bir kısmı kırpmadan kesin ayrılamadığı için sayı verilmiyor.

Tablolardaki ana sayılar etiketlerin ham halidir, düzeltilmedi.

### 10.4 Sonuç

- **Sistem tek başına ceza kesemez.** Testte üretilen her 100 ihlalin kalabalık sahnede ~43'ü, diğer iki sette ~15–16'sı etikete göre ihlalsiz ya da etiketsiz bir motosiklete ait (bir kısmı etiket eksiği, 10.3). Görevli onayı (karar 74) zorunlu bir güvenlik adımıdır.
- **İhlallerin önemli bir kısmı kaçıyor:** kalabalık sahnede ve RideSafe'te üçte ikisi. Sistem tam sayım değil, destek aracıdır.

### 10.5 Canlı hat ile dosya tutarlılığı (B3): ön ölçüm, eski ayar

DEV, karar 91–95'i henüz uygulamadı. Karşılaştırma aracı (`ml/evaluate/compare_live.py`) bu yüzden DEV'in B2 loglarında, **o koşuların kendi ayarıyla** (0,45 / 0,7 / 5 / 0,60, tekrar önleme yok) denendi. Aynı video dosyadan, canlı hattın işlediği karelerin zamanlarıyla geçirildi. Videonun döngüdeki konumu, kare başına tespit sayısından bulundu (ihlaller kullanılmadı). İki ihlal, araları ≤ 0,5 sn ve araç kutuları IoU ≥ 0,5 ise aynı sayıldı; ilk 30 sn atıldı.

| Koşu | Canlı ihlal | Dosya ihlali | Ortak | Uyum | Canlının bir önceki döngüyle uyumu |
|---|---|---|---|---|---|
| 1 kamera, CAM-01 | 10 | 10 | 10 | %100 | %100 |
| 2 kamera, CAM-01 | 10 | 10 | 9 | %90 | %56 |
| 2 kamera, CAM-02 | 257 | 273 | 226 | %85 | %70 |
| 2 kamera yoğun, CAM-01 | 250 | 253 | 214 | %85 | %72 |
| 2 kamera yoğun, CAM-02 | 243 | 253 | 210 | %85 | %67 |

Uyum = 2 × ortak / (canlı + dosya). Canlı hat, aynı videonun iki döngüsünde bile kendisiyle yalnızca %67–72 uyuşuyor; işlenen kareler her döngüde biraz farklı. Dosya ise canlıyla %85 uyuşuyor. İhlal sayısı farkı %1–6. CAM-01'de yalnızca 10 ihlal var, o satırlardan sonuç çıkarılmaz. Her ihlal aynı 60 saniyenin döngüsünden geldiği için satırlar bağımsız örnek değildir.

Nihai ayarla B3 doğrulaması: [f9_final.md](f9_final.md) bölüm 4 (%97,6 uyum).
