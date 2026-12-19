# F9 — Sistem değerlendirmesi: ölçüm planı

Tarih: 2026-12-19. Hazırlayan: ML. Durum: **onaylandı (karar 85–87).** İlgili: PROJE 15.2–15.4, PLAN F9, karar 57, 58, 65, 66, 73, 84–87.

## 1. Özet

- **Doğruluk ölçümlerinin çoğu F6'yı beklemiyor.** Edge'in kendi dedektörü, takibi, ilişkilendirmesi ve karar kuralı (`YoloDetector` + `CameraPipeline`) backend ve canlı yayın olmadan, video dosyasından çalışıyor. 2026-12-19'da iki dosyada denendi: 1 HELMET klibi ve 1 RideSafe val videosu; dedektör + takip kare başına ~28 ms.
- **F6'yı bekleyenler:** gerçek FPS (bir ve iki kamera), bildirim gecikmesi, kesinti dayanıklılığı ve bunlara bağlı nihai `decision.*` seçimi.
- **Ölçülemeyen:** gerçek Türk motosiklet plakasında uçtan uca plaka okuma. Böyle bir veri yok (8. bölüm, soru 2).

**Dosyadan çalıştırma neyi ölçer, neyi ölçmez?** Gerçek model, takip ve kural kullanılır; önceki simülasyonlarda araç ve takip etiketten geliyordu. Kare zamanı videodan gelir ve kareler sabit aralıkla verilir. Canlı sistemdeki düzensiz kare düşmesi, yayın bozulması ve GPU paylaşımı dahil değildir.

## 2. Ne şimdi, ne F6'dan sonra?

| # | Ölçüm | Şimdi (dosyadan) | F6 gerekli mi? |
|---|---|---|---|
| A1 | İhlal precision / recall / yanlış alarm | ✅ | Hayır; sonda seçilen ayarla bir canlı doğrulama (B3) |
| A2 | Kişi ve kasksız sayısı doğruluğu | ✅ HELMET | Hayır |
| A3 | Tek kare ve zaman penceresi ablasyonu; `decision.*` seçenekleri | ✅ 15 / 12,5 / 10 / 8,3 FPS için | **Nihai seçim: evet** (gerçek FPS, karar 58) |
| A4 | `rider_motor_overlap_min` 0,05 / 0,15 / 0,30 | ✅ | Hayır |
| A5 | Park halindeki motosiklette yanlış alarm | ✅ HELMET (sabit kamera) | Hayır |
| A6 | READ kuralı eşikleri, hazır modelle | ✅ RodoSol + sentetik | Hayır |
| A7 | İhlallerde plaka durumu ve plaka boyutu | ✅ kısmen: metin doğruluğu ölçülemez | Hayır |
| A8 | `imgsz` 640 / 960 / 1280: doğruluk ve dedektör süresi | ✅ | Hayır |
| B1 | Uçtan uca FPS, 1 ve 2 kamera; tespit ve OCR süresi (NFR-01, NFR-02) | ❌ | **Evet** |
| B2 | İhlal anından dashboard bildirimine süre | ❌ | **Evet** |
| B3 | Canlı hat ile dosyadan çalıştırmanın aynı ihlalleri üretmesi | ❌ | **Evet** |
| B4 | Nihai `decision.*` seçimi ve test raporu | ❌ | **Evet** (B1'in FPS'i) |

## 3. Veri ve bölme

| Set | İçerik (sayıldı) | Ayar seçimi | Nihai rapor |
|---|---|---|---|
| **HELMET part_4** (Myanmar, sabit kamera, 10 FPS) | 140 klip × 10 sn; 2.814 motosiklet izi: 759 ihlalli, 2.055 ihlalsiz | Mandalay, resmi train + val: 77 klip (549 ihlalli / 1466 ihlalsiz) | (1) Aynı bölge: Mandalay resmi test, 30 klip (165 / 523). (2) **Yeni bölge: Naypyitaw, 33 klip** (45 / 66) |
| **RideSafe** (Hindistan, araç kamerası, 25 FPS) | Temiz bölme: 16 val + 16 test videosu, her 5. kare etiketli | 16 val | **16 test** |
| **RodoSol** motosiklet (Brezilya plakası, Q'suz) | En az 2 görüntüsü olan plaka: val 313, test 479 | val | test |

- **Ayar yalnızca seçim bölmesinde yapılır**, test bölmesi seçilen ayarla bir kez çalıştırılır (karar 56). HELMET, model eğitiminde hiç kullanılmadı.
- **Önceden görülenler:** RideSafe testi ve RodoSol testi daha önceki simülasyonlarda kullanıldı, tam kapalı değil. HELMET ilk kez kullanılacak.
- **HELMET resmi bölmesi tek başına yetmez:** part_4 yalnızca iki bölgeden geliyor ve resmi bölme ikisini de hem eğitime hem teste koyuyor. F8'in dersi (benzer testteki başarı genelleme kanıtı değil) nedeniyle Naypyitaw bütünüyle teste ayrılır. Bu kısım küçük: 66 ihlalsiz motosiklette tek bir yanlış alarm ~1,5 puan eder.

## 4. Ortak tanımlar

- **Eşleştirme:** bir ihlal, karardan önceki 1 sn içinde sistem izinin karelerin çoğunda örtüştüğü etiketli motosiklete bağlanır (IoU ≥ 0,5). HELMET etiketi motoru ve üstündekileri birlikte çerçevelediği için orada sistemin araç + sürücü kutularının birleşimi kullanılır. Değerler `ml/configs/system_eval.yaml` içinde.
- **Gerçek ihlal:** HELMET'te etikette en az bir `NoHelmet`. RideSafe'te kafanın motosiklet bağı etiketli olmadığı için geometriyle kurulan referans kullanılır (`eval_association.py` referans B); bu bağın kendisi de hata içerir.
- **Recall:** ihlalli motosikletlerin kaçına ihlal üretildi. **Yanlış alarm oranı:** ihlalsiz motosikletlerin kaçına ihlal üretildi. **Precision:** üretilen ihlallerin kaçı doğru.
- **Tekrarlı ihlal ayrı sayılır:** takip kimliği değişirse aynı motosiklete iki ihlal yazılabilir. Önceki simülasyonlar bunu göremiyordu.
- **Etiketsiz nesnedeki ihlal** yanlış alarm sayılır, ayrıca gözle incelenir (etiket eksiği mi, gerçek hata mı) ve iki sonuç da verilir.
- **Alt gruplar:** tümü ve yakın motosikletler (RideSafe'te kafa ≥ 32 px; HELMET'te kafa kutusu etiketi olmadığından motosiklet kutusunun yüksekliğine göre, eşik ölçümden önce yazılır). RideSafe'te ayrıca arka görünüm.
- **Belirsizlik:** %95 aralık, klip/video bazlı bootstrap.

## 5. Şimdi yapılacak ölçümler (A)

**A0. Altyapı.** `convert_helmet_mm.py` (etiket kodları → kişi ve kasksız sayısı), `replay_edge.py` (edge hattını dosyadan çalıştırır, ihlalleri ve izleri kaydeder), `eval_system.py` (eşleştirme ve metrikler). Hepsi birim testli. Edge kodu değiştirilmez, yalnızca içe aktarılır.

**A1–A2. Mevcut ayarla temel ölçüm.** `edge/config/cam01.yaml` değerleriyle, seçim bölmesinde. Çıktı: 15.2 tablosu ve en sık hata türleri.

**A3. Karar kuralı seçenekleri.**
- Kurallar: tek kare; pencere 0,45 / 0,6 / 1,0 / 1,4 sn; oran 0,5 / 0,7; en az 3 / 5 kare; ortalama güven 0,60 / 0,70 / 0,80.
- Kare hızları: RideSafe 15, 12,5, 10, 8,3 ve 6,25 FPS; HELMET 10 ve 5 FPS.
- **Düşük FPS şartı (karar 87):** bir seçenek ancak B1'de ölçülen düşük FPS'te (en düşük %5) pencereye `min_frames`'ten fazla kare sığıyorsa aday olur. Her seçenek için hangi FPS'in altında hiç tetiklenmediği ve düşük FPS'teki recall'u tabloda verilir. İncelenecek yollar: daha uzun pencere ve daha az en az kare; ikisinin yanlış alarma etkisi ayrı gösterilir.
- Sunum: önce yanlış alarm, sonra recall (karar 66). Aynı yanlış alarmda en yüksek recall veren 3–4 seçenek.
- **Şimdiden bilinen sorun:** 10 FPS'te 0,45 sn'lik pencereye en çok 5 kare sığıyor ve `min_frames` 5. Yani ara ayar 10 FPS'te 5 karenin 5'inin de pozitif olmasını ister; ~8,9 FPS'in altında hiç tetiklenmez. HELMET'in temel sonucu bu yüzden düşük recall gösterebilir.

**A4. `rider_motor_overlap_min`.** 0,05 / 0,15 / 0,30: ihlal metrikleri ve RideSafe'te kafa → motor doğruluğu, gerçek dedektör çıktısıyla.

**A5. Park halindeki motosikletler.** HELMET'te kutusu neredeyse hareket etmeyen izler ayrılır; ihlal üretenler sayılır ve gözle incelenir. Sorun çıkarsa çözüm seçenekleri sana sunulur, kendiliğinden kural eklenmez.

**A6. READ kuralı.** Hazır modelle en az okuma sayısı (1 / 2 / 3) × satır güveni (0,85 / 0,90 / 0,95). Eşik RodoSol val'de seçilir, test'te raporlanır; sentetik Türk izleri yalnızca yön gösterir. Çıktı: doğru / yanlış / görevliye düşen oranı. Mevcut kural için önceki ölçüm (RodoSol test): %60,0 / %0,53 / %39,5.

**A7. İhlallerde plaka.** Her ihlal için plaka görüldü mü, kaç kırpma var, ≥ 90 px mi, sonuç READ / UNREADABLE / NO_PLATE mi. Videolardaki plakalar Türk değil, metin doğruluğu ölçülemez. Yabancı plakanın geçerli Türk plakası olarak READ edilmesi ise **yanlış okuma stres testi** olarak sayılır.

**A8. `imgsz`.** 640 / 960 / 1280: aynı ihlal metrikleri ve dedektör süresi. Model 1280 ile eğitildi; düşük boyut yalnızca B1'de FPS yetmezse gündeme gelir.

## 6. F6 bitince yapılacak ölçümler (B)

**B1. Performans.** Prizde, Performans modunda, aynı iki video ile 10'ar dakika: 1 kamera, 2 kamera, 2 kamera + art arda ihlal (OCR yükü). FPS'in medyanı ve en düşük %5'i, dedektör ve OCR süresi, GPU belleği. Hedef: kamera başına ≥ ~10 FPS (NFR-01).

**B2. Gecikme.** Karar anı → paket hazır → backend kabulü → dashboard bildirimi; medyan ve %95'lik değer. Karar sonrası 2 sn'lik klip toplama süresi (`post_event_seconds`) bu toplamın içindedir ve ayrı gösterilir.

**B3. Canlı doğrulama.** Aynı video hem canlı hattan hem dosyadan; ihlal listeleri karşılaştırılır. Fark büyükse A sonuçları canlı FPS ve kare düşmesiyle yenilenir.

**B4. Nihai seçim ve test.** B1'in FPS'iyle A3 seçenekleri daraltılır, değeri **sen seçersin**, test bölmeleri o ayarla bir kez çalıştırılır. Ardından DEV `edge/config`'i günceller.

**DEV'den gerekenler** (plan onaylanınca mesaj yazılır): iki kameralı entegrasyon; kare başına dedektör süresi, kırpma başına OCR süresi ve B2'deki dört zaman damgasının logu; ihlal listesinin (zaman, iz, sayılar) dışa aktarımı.

## 7. Sıra ve duraklar

1. A0 + A1–A2 → **durak 1:** temel sonuç.
2. A3 + A4 + A5 → **durak 2:** karar seçenekleri (henüz seçim yok).
3. A6 + A7 + A8 → **durak 3:** READ eşiği seçimi.
4. F6 bitince B1–B3 → **durak 4:** `decision.*` seçimi.
5. B4 → nihai test ve F9 raporu.

GPU işi laptop'ta, paylaşılan GPU satırına yazılarak yapılır. Bir tam geçiş (HELMET 14.000 kare + 32 RideSafe videosu 12,5 FPS'te 24.000 kare) yalnızca dedektör ve takip süresiyle ~18 dakika (tahmin; video çözme hariç). Kural seçenekleri kaydedilmiş tespitlerle denenir; yalnızca her yeni FPS ve `imgsz` için yeni geçiş gerekir.

## 8. Senden beklenen kararlar

1. ✅ Kabul edildi (karar 86). **HELMET bölmesi:** 77 klip ayar, 30 klip aynı bölgeden test, 33 klip hiç görülmemiş bölgeden test. *Öneri: evet.*
2. ⏳ Netleşmedi; değişmedikçe karar 19 (kendi video çekimi yok) geçerli. **Küçük gerçek Türk kaydı:** izinli 5–10 motosikletin sabit kamera önünden, arkadan görünecek şekilde **kasklı** geçişi. Amaç plaka okuma; kasksız sürüş istenmez. Gerçek iki satırlı Türk plakasında tek kanıt bu olur. Küçük örneklem yalnızca gösterim niteliğindedir; plakalar kişisel veri olduğundan açık rıza gerekir, görüntüler repoya konmaz. *Öneri: mümkünse evet; A ölçümleri beklemez.*

## 9. Sınırlar

- **Hiçbir set hedef senaryonun aynısı değil** (sabit kamera, arka açı, Türkiye). HELMET Myanmar'dan ve bakılan 8 örnek karede motosikletler yandan veya önden görünüyor; arka açı yalnızca RideSafe'te var, o da Hindistan'dan ve hareketli kamera.
- HELMET 10 FPS; daha yüksek hızlar yalnızca RideSafe'te ölçülür.
- HELMET etiketi motosiklet düzeyindedir, kafa kutusu yoktur: kaçan ihlalin nedeni (kafa bulunamadı mı, yanlış sınıf mı) orada doğrudan ayrılamaz.
- Model eğitimi donduruldu (karar 65, 84). F9 belirgin bir model eksiği gösterirse hedefli v3 ayrıca sorulur.
