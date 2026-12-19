# F8 — OCR değerlendirmesi ve plaka okuma gereksinimleri

Tarih: 2026-12-17. Hazırlayan: ML. Durum: **F8 onaylandı (2026-12-19)**; OCR ince ayarı denendi ve donduruldu, hazır model kalıyor (karar 84; 13. bölüm).
İlgili kararlar: 67–71 (PROJE 22). İlgili öneri: [ocr_finetune_proposal.md](ocr_finetune_proposal.md).

## 1. Özet

- **Plaka okuma, sistemin en zayıf halkası.** Dedektör 30 px'in üstündeki plakaların %96–99'unu buluyor; sınırı OCR çiziyor.
- **Tek satırlı Türk plakası (TR250):** tek kırpmada tam boyutta %84,9, 90 px'te %80, 70 px'te %61 tam eşleşme.
- **İki satırlı plaka (RodoSol motosiklet):** en iyi hazır yöntem satır satır okuma, yani c yöntemi (sabit bant + iyileştirme). Tam boyutta %70,8, 90 px'te %67,9 (format düzeltmeli). Daha büyük hazır tanıma modelleri yardımcı olmadı. İnce ayar RodoSol'de çok iyi sonuç verdi ama gerçek Türk plakalarında (TR250) kriteri geçemedi; hazır model kalıyor (karar 84).
- **Sistemin çalışma gereksinimi:** plaka genişliği **≥ ~90 px (ön değer)**. 1080p ve 30° yatay görüş açısında bu, kameraya ~9,6 m'den yakın geçmek demek. RideSafe test videolarında (dashcam) motosikletlerin yalnızca %2,8'inin plakası 90 px'e ulaşıyor.
- **En kritik risk: yanlış plaka.** OCR başka bir plakayı geçerli formatta "okuyabiliyor":
  - TR250'de tek kırpmada READ sonuçlarının tam boyutta %8,4'ü yanlış.
  - Gerçek çok kareli izlerde (RodoSol, Q'suz) mevcut edge kuralıyla izlerin %9,4'ü yanlış plakayla READ oluyor.
  - Daha sıkı READ kuralları bunu %0,5–0,2'ye indiriyor; bedeli manuel incelemenin %3'ten %40–56'ya çıkması (10. bölüm).

## 2. Veri

| Set | Rol | İçerik | Not |
|---|---|---|---|
| RodoSol-ALPR, motosiklet testi | İki satır OCR testi | 4.000 görüntü, 1.422 farklı plaka; her plakadan 1 görüntülük alt küme de kullanıldı | Brezilya/Mercosur; Türk düzeltmesi uygulanmaz. Belirsizlik plaka bazında yeniden örneklenir |
| RodoSol, motosiklet val | Ayar seçimi | Sabit tohumla 600 plaka | Bantlar ve eşikler burada seçildi; test hiç kullanılmadı |
| Turkish License Plate 250 (TR250) | Bağımsız gerçek TR testi | 245 görüntü (5'i çıkarıldı), tek satırlı otomobil plakası | Yalnızca akademik, ticari olmayan kullanım; görüntü yok, yalnızca sayılar (karar 67). Atıf: Karadag vd., Procedia CS 2025, doi 10.1016/j.procs.2025.09.114; Soyogul ve Bozkır, ISMSIT 2026 |
| Sentetik Türk motosiklet plakası | Türk düzeni, bant ayarı, uzlaşma | 600 ayar + 1.000 test + 200 plaka × 5 genişlik × 8 karelik iz | Resmi düzene göre (5. bölüm); gerçek veriden belirgin kolay (sınırlama) |

**TR250 etiket kalitesi (karar 68, 69).**
- **Denetim:** OCR'dan önce sabit tohumla rastgele 50 etiket gözle denetlendi. 2 hata bulundu (%4, Wilson %95 aralığı %1,1–13,5).
- **Kalan hata tahmini:** denetim dışındaki 195 görüntüde ~8 etiket hatası bekleniyor (aralık ~2–26). Kusursuz bir OCR'ın tam eşleşme tavanı bu yüzden ~%96,8 (~%89,3–99,1).
- **Belirsiz etiket:** `06 AFM 986` için M ve N ikisi de doğru sayıldı.
- **OCR sonrası düzeltme:** yapılmadı (0). Bu yüzden sonuçlar tek etiket kümesiyle veriliyor.

## 3. Yöntem

**Akış.** PROJE 7'deki edge akışı kullanıldı. PaddleOCR 3.7.0 + paddlepaddle 3.3.1 (CPU), modeller PP-OCRv6 small det/rec. Satır birleştirme, konuma göre düzeltme ve uzlaşma edge kodu değiştirilmeden içe aktarıldı (`edge/app/ocr`).

**Windows notları.**
- Paddle, ASCII olmayan yoldaki model dosyalarını açamıyor; kısa yol kullanıldı.
- `enable_mkldnn=False` gerekiyor.

**Ölçüm birimi.**
- Aksi yazılmadıkça **tek kırpma**: bir plaka görüntüsü, bir okuma.
- Çok kareli uzlaşma 10. bölümde ayrıca simüle edildi.

**Boyut taraması.**
- Her kırpma 120 / 90 / 70 / 55 / 40 / 30 px genişliğe küçültüldü.
- O boyutta bulanıklık (σ 0,6) ve JPEG (kalite 75) uygulandı, sonra kaynak boyuta geri büyütüldü.
- Kaynaktan büyük boyutlar atlandı. Bu yüzden 120 px'te örnek sayısı az: TR250'de 67, RodoSol'de 66.

**RodoSol uyarlamaları.**
- Plakanın üstündeki şehir/ülke şeridi atılır (en büyük satırın %60'ından kısa satırlar).
- "Format düzeltmeli" değerlerde edge'in harf↔rakam eşlemeleri Brezilya düzenine uygulanır (AAA9999 / AAA9A99).

**Metrikler.** Tam eşleşme, karakter doğruluğu (1 − Levenshtein / uzunluk), READ oranı ve READ içindeki yanlış plaka oranı.

## 4. Sonuçlar

### 4.1 Tek satır: TR250 (tüm kırpma, iyileştirme yok, Türk düzeltmeli)

| Genişlik | n | Tam eşleşme | READ oranı | READ içinde yanlış plaka | Karakter doğruluğu |
|---|---|---|---|---|---|
| orijinal (medyan 96 px) | 245 | **%84,9** (%80,4–89,4) | %92,7 | %8,4 | %95,9 |
| 120 px | 67 | %86,6 | %95,5 | %9,4 | %95,2 |
| 90 px | 136 | %80,1 (%73,5–86,0) | %94,1 | %14,8 | %93,9 |
| 70 px | 210 | %61,4 | %81,9 | %25,0 | %85,1 |
| 55 px | 237 | %20,7 | %41,8 | %50,5 | %49,5 |
| 40 / 30 px | 245 | %0 | – | – | – |

- **Düzeltmesiz (ham) okuma:** orijinal boyutta %82,9. Konuma göre düzeltme +2 puan kazandırıyor.
- **Tüm kırpmayı tek satır olarak yalnızca tanıma modeline vermek** ("whole"): daha hızlı (44 ms) ama daha kötü (orijinal %78,4).
- **7.3 iyileştirmesi:** TR250'de hafif zararlı (%84,9 → %81,6).

### 4.2 İki satır: RodoSol (her plakadan 1 görüntü, 1.422 plaka × 7 boyut)

**Satır birleştirme (karar 70).** Eğik plakada eski kural iki satırı birleştirip sırayı bozuyordu (236 okuma, %2,8). Dikey örtüşme eşiği 0,7 ile 230'u düzeldi, hiçbiri bozulmadı. 4.000 görüntünün tamamında orijinal boyutta: %46,6 (%42,7–50,3) → %53,3 (%49,1–57,2).

**Okuma yöntemleri** (karar 70'li taban yönteme göre; boyut taramasının tamamında 8.368 okuma):

| Yöntem | Ham | Düzelen / bozulan | Format düzeltmeli | Süre / kırpma |
|---|---|---|---|---|
| Tüm kırpma, iyileştirme yok (taban) | %33,8 | – | %38,2 | 148 ms |
| Koşullu iyileştirme (eşik 70 px, val'de seçildi) | %35,3 | 500 / 379 | %40,4 | 148–299 ms |
| Satır satır, det kutuları + bant yedeği | %31,0 | 699 / 934 | %34,4 | 109 ms |
| Satır satır, sabit bant | %38,0 | 814 / 463 | %42,2 | 94 ms |
| **c: satır satır, sabit bant + iyileştirme** | **%41,1** | **1.002 / 397** | **%47,4** | **93 ms** |

**c yönteminin genişliğe göre sonuçları** (format düzeltmeli; parantezde taban yöntem):

| | Orijinal | 90 px | 70 px | 55 px |
|---|---|---|---|---|
| c yöntemi | %70,8 (%57,0) | %67,9 (%56,4) | %62,6 (%50,7) | %50,5 (%40,0) |

Ham değerler %62,7 / %59,1 / %53,5 / %43,3.

**Kalan hatalar.** c yönteminde orijinal boyuttaki hataların ~%75'i aynı uzunlukta yanlış karakter: Q→O 147, I→1 75, D→0 38, G→6 37, O→0 28, B→8 19. **Türk plakalarında Q, W ve X kullanılmaz** (5. bölüm). En sık hata (Q→O) Türk senaryosunda oluşmaz.

### 4.3 Daha büyük hazır tanıma modelleri (sabit tohumlu 300 plaka, 55/70/90 px)

| Tanıma modeli | RodoSol, c, format düzeltmeli (55 / 70 / 90 px) | TR250 "whole" (55 / 70 / 90 px) | Süre / kırpma |
|---|---|---|---|
| PP-OCRv6 small | %54,7 / %63,5 / %69,5 | %20,3 / %57,6 / %75,7 | 89 ms |
| PP-OCRv6 medium | %52,7 / %65,5 / %69,1 | %22,8 / %66,7 / %81,6 | 427 ms |
| PP-OCRv5 server | %43,0 / %57,0 / %61,7 | %11,8 / %51,4 / %75,0 | 1.493 ms |

- PP-OCRv6'da "server" tanıma modeli yok; en büyüğü medium.
- Medium'un iki satırda kazancı yok; tek satırda 70–90 px'te +6–9 puan getiriyor ama 5 kat yavaş.
- v5 server her yerde daha kötü.
- **Hazır model değiştirmek çözüm değil.** İnce ayar önerisi: [ocr_finetune_proposal.md](ocr_finetune_proposal.md).

### 4.4 Türk düzeniyle satır bantları

- **Bantlar:** sentetik ayar kümesinde (600 plaka) seçildi: üst satır yüksekliğin %0–56'sı, alt satır %44–96'sı. 36 adayın hepsi %97–98 verdi; sentetik veri bu seçimi ayırt etmiyor. Bantlar yönetmelik geometrisiyle uyumlu: karakterler plaka yüksekliğinin %10–43'ünde ve %57–90'ında.
- **Sentetik test (1.000 plaka), c yöntemi Türk bantlarıyla:** orijinal %97,6, 90 px %97,8, 70 px %97,2, 55 px %96,9. Gerçek veriden çok daha yüksek; sentetik plakalar fazla temiz (11. bölüm).
- **Aynı Türk bantları RodoSol'de** (300 plaka): 55 / 70 / 90 px'te %39,3 / %48,8 / %48,0. RodoSol bantlarıyla %54,7 / %63,5 / %69,5. Düşüş beklenen bir sonuç: Brezilya plakasının üstündeki şehir şeridi bantlara giriyor.
- **TR250 tek satırlı olduğu için bantlardan etkilenmez.** Türk iki satırlı plakası için gerçek bir test seti yok.

## 5. Türk motosiklet plakasının resmi düzeni (doğrulandı)

Kaynak: **Araçların Satış, Devir ve Tescil Hizmetlerinin Yürütülmesi Hakkında Yönetmelik**
- mevzuat.gov.tr metni: <https://mevzuat.gov.tr/MevzuatMetin/yonetmelik/7.5.24356.pdf>
- ekler: `7.5.24356-Ek.doc`, 2026-12-17'de indirildi.

| Konu | Hüküm | Değer |
|---|---|---|
| Ölçü | Md. 33(1)(b)(1) | Motorlu bisiklet, motosiklet, yük motosikleti: **15×24 cm**. Ek-5 çizimleri **240 mm genişlik × 150 mm yükseklik** gösterir |
| Düzen | Md. 33(1)(b)(3), Ek-5 çizimleri (6 motosiklet varyantı) | **İki satır.** Üst satır: il kodu (2 rakam) + harf grubu (1–3 harf). Alt satır: rakam grubu (2–5 rakam). Karakter yüksekliği 50 mm, satır arası 20 mm. Rakam 28 mm, harf 35 mm genişlik, karakterler arası 8 mm. Satırlar üstten 15–65 mm ve 85–135 mm'de. Kenar (bordür) 5 mm |
| Harf/rakam grupları | Md. 34(1) | 1 harf + 4/5 rakam, 2 harf + 3/4 rakam, 3 harf + 2/3 rakam (PROJE 7.5 ile aynı) |
| Karakter seti | Ek karakter çizimi | A B C D E F G H I J K L M N O P R S T U V Y Z ve 0–9; **Q, W, X yok** |
| Renk | Md. 35(1)(b) | Resmi olmayan araç: beyaz zemin, siyah karakter |
| TR bandı | Md. 35(2), Ek-5/M | Her plakada il kodundan önce 4×10 cm mavi kutu içinde "TR" bulunur. **Ancak Ek-5/M yalnızca 520 mm'lik plakada çizilmiş (solda 40×100 mm); motosiklet çizimlerinde bandın yeri gösterilmiyor.** 3 harfli düzende sol boşluk 10 mm olduğundan bant sola sığmıyor. Motosiklet plakasındaki yeri bu kaynaktan **belirlenemedi** |
| Kare kod | Md. 35(3), Ek-5/O | 1/1/2024'ten beri basılan plastik olmayan plakalarda il kodu ile harf grubu arasında 15×15 mm kare kod ve 12 haneli seri numarası |

Sentetik üreteç (`ml/scripts/synth_tr_plates.py`) bu ölçüleri birebir kullanıyor. TR bandı belirsizlik nedeniyle kapalı, kare kod %50 olasılıkla var. Edge'deki `PLATE_RE` `[A-Z]` kabul ediyor; resmi sete daraltılması DEV'e öneri olarak iletildi.

## 6. Dedektörün plaka genişliğine göre recall'u (v2, det_conf 0,25)

| Plaka genişliği | < 30 px | 30–40 | 40–55 | 55–70 | 70–90 | 90–120 |
|---|---|---|---|---|---|---|
| Recall (val + test, n) | 0,589 (4.981) | 0,959 (777) | 0,985 (645) | 0,981 (425) | 0,967 (359) | 0,995 (200) |

30 px'in üstünde dedektör sorun değil. Tek kırpmada sistem başarısı ≈ dedektör recall'u × OCR başarısı ≈ OCR başarısı.

![Plaka genişliğine göre OCR başarısı ve dedektör recall'u](figures/ocr_plate_width.png)

*Şekil: tek kırpma, CPU, PP-OCRv6 small. Sol: RodoSol iki satır, c yöntemi, ham (format düzeltmesiz). Sağ: TR250 tek satır, Türk düzeltmeli.*

## 7. Sistemin çalışma gereksinimi: minimum plaka genişliği

**Minimum okunabilir plaka genişliği: ≥ ~90 px (ön değer; hazır modelle, karar 84).** PROJE varsayım 2 buna göre güncellendi (karar 71).

**Gerekçe:**
- Tek satır ~90 px'te %80'e ulaşıyor.
- İki satır 90 px'te kendi tam boyut düzeyine çıkıyor (%68 / %71).
- 70 px'te belirgin düşüş var: tek satırda %61, iki satırda %63.
- 55 px'in altında okuma pratikte yok.

**Mesafe karşılığı (kaba hesap).** Varsayımlar:
- İğne deliği kamera modeli.
- Plaka kameraya dik; eğik bakışta mesafe cos(açı) ile kısalır.
- Plaka genişliği **24 cm** (yönetmelik, 5. bölüm).
- Odak uzaklığı (px) = (görüntü genişliği / 2) / tan(yatay görüş açısı / 2).
- Mesafe = odak uzaklığı × 0,24 m / 90 px.

| 90 px için en uzak mesafe | Yatay görüş açısı 30° | 60° | 90° |
|---|---|---|---|
| 1080p (1920 px) | 9,6 m | 4,4 m | 2,6 m |
| 1440p (2560 px) | 12,7 m | 5,9 m | 3,4 m |
| 4K (3840 px) | 19,1 m | 8,9 m | 5,1 m |

70 px'lik düşük başarılı sınır için mesafeler ~1,3 kat daha uzun. Tipik bir trafik kamerası dar açılı (≲30°) olduğu için 1080p'de motosikletin plakası ~10 m'den yakın geçmelidir. Geniş açılı genel gözetim kamerası (60–90°) plaka okumaya uygun değil.

**RideSafe'teki plaka genişlikleri.** Her plaka, aynı karedeki motosiklet izine bağlandı (RideSafe plakalarında iz yok). Her motosikletin en büyük plaka genişliğine bakıldı.

| RideSafe (2560×1440) | Plakası görünen motosiklet | Medyan | ≥ 55 px | ≥ 70 px | ≥ 90 px |
|---|---|---|---|---|---|
| Test videoları (16) | 435 | 20,7 px | %14,9 | %7,4 | **%2,8** |
| Val videoları (16) | 325 | 29,1 px | %24,0 | %13,8 | %8,0 |
| Test, en az 3 örnek karede | | | %10,8 | %5,7 | %0,9 |

**Not:** RideSafe bir **dashcam** veri seti: araç içinden, geniş açıyla ve değişken mesafeden çekilmiş. Hedef senaryoyu (sabit, plakaya göre konumlanmış trafik kamerası) temsil etmiyor. Bu tablo, sabit bir kurulumun neden gerekli olduğunu gösteriyor; hedef sistemin okuma oranı değil.

## 8. Satır birleştirme ve düzeltme akışı (DEV'e not)

Karar 70 (örtüşme ≥ 0,7) DEV'e iletildi. c yöntemi edge yöntemi olarak öneriliyor; uygulama mesajı karar 72 ile gidiyor. Satır satır okumada akış:
1. Plaka kırpması (7.3 iyileştirmesiyle) Türk bantlarına bölünür.
2. Her satır yalnızca tanıma modeliyle okunur.
3. Üst satır + alt satır metni sırayla birleştirilir; `merge_lines` gerekmez.
4. Birleşik metin `normalize` → `best_correction` (7.5) → `consensus` (7.6) akışından geçer.

Konuma göre düzeltme satır bilgisini de kullanabilir: üst satır = il kodu + harfler, alt satır = yalnızca rakam. Bu ek bir kısıt (ör. alt satırdaki O → 0); ayrı bir öneri.

## 9. Hız

CPU (8 çekirdek), kırpma başına:

| Yöntem | Süre |
|---|---|
| c (small) | 93 ms |
| Tüm kırpma | 148 ms |
| Tüm kırpma + iyileştirme | 299 ms |
| medium | 427 ms |
| v5 server | 1.493 ms |

İz başına en çok 8 kırpma okunduğunda c ile ~0,75 s/iz.

## 10. Yanlış plaka riski ve READ kuralı seçenekleri

**Sorun.** OCR, başka bir plakayı geçerli Türk formatında döndürebiliyor. Böyle bir sonuç READ olursa ceza yanlış kişiye gider. Tek kırpmada güven puanı bu hatayı ayırt etmiyor:

| TR250, tek kırpma (orijinal + 120/90/70 px birleşik, 591 READ), satır güveni ≥ eşik | 0,5 | 0,9 | 0,95 | 0,99 |
|---|---|---|---|---|
| READ içinde yanlış plaka | %14,7 | %10,1 | %6,4 | %3,4 |
| Korunan doğru okumalar | %100 | %93 | %61 | %17 |

**Simülasyon.** Edge'in kendi `read_crop` + `consensus` koduyla, iz başına en çok 8 okuma (`best_n_crops`). PaddleOCR karakter başına değil satır başına güven verdiği için "karakter güveni" pratikte satır güveni.

**Ana kanıt: gerçek görüntüler.** RodoSol testinde aynı plakanın farklı görüntüleri birer iz sayıldı.
- Gerçek metninde **Q olmayan** izler kullanıldı. Q→O hatası Türk plakasında oluşamaz; Q'lu izlerle yanlış oranları 2–3 kat daha yüksek çıkıyor.
- Yalnızca **en az 2 okumalı** izler alındı (1.880 iz). Tek okumalı izlerde seçenek 1 her zaman manuel inceleme demek.

| Kural | Doğru READ | **Yanlış plaka** | Manuel inceleme |
|---|---|---|---|
| Şimdiki edge (`consensus_conf_min` 0,70, `char_conf_min` 0,50) | %87,5 | **%9,4** | %3,1 |
| **1)** En az 2 okuma uzlaşma sonucuyla aynı, değilse PENDING | %75,5 | %3,9 | %20,5 |
| 1') En az 3 okuma aynı | %40,4 | %1,1 | %58,6 |
| **2)** 1. şart yalnızca 90 px altında | %80,4 | %6,2 | %13,4 |
| **3)** Uzlaşma güveni ≥ 0,90 | %85,3 | %7,5 | %7,2 |
| **3)** Karakter (satır) güveni ≥ 0,90 | %65,0 | %1,3 | %33,7 |
| **3)** Karakter (satır) güveni ≥ 0,95 | %46,0 | %0,37 | %53,7 |
| **1 + 3)** 2 okuma + karakter ≥ 0,90 | %60,0 | **%0,53** | %39,5 |
| **1 + 3)** 2 okuma + uzlaşma ≥ 0,90 + karakter ≥ 0,95 | %43,6 | **%0,16** | %56,3 |

**Genişliğe göre** (aynı izler; her hücre doğru / yanlış / manuel):

| Kural | 55–70 px (n 480) | 70–90 px (n 478) | ≥ 90 px (n 833) |
|---|---|---|---|
| Şimdiki edge | %81 / %13,1 / %5 | %89 / %8,6 / %3 | %90 / %7,7 / %2 |
| 1) 2 okuma | %67 / %5,6 / %28 | %76 / %3,4 / %21 | %80 / %3,6 / %16 |
| 2) 2 okuma, yalnızca < 90 px | %67 / %5,6 / %28 | %76 / %3,4 / %21 | %90 / %7,7 / %2 |
| 3) karakter ≥ 0,90 | %51 / %1,7 / %48 | %65 / %1,1 / %34 | %72 / %1,2 / %27 |
| 1+3) 2 okuma + karakter ≥ 0,90 | %47 / %0,4 / %53 | %59 / %0,6 / %41 | %67 / %0,6 / %32 |
| 1+3) 2 okuma + uzlaşma ≥ 0,90 + karakter ≥ 0,95 | %29 / %0,2 / %71 | %43 / %0,2 / %57 | %52 / %0,1 / %48 |

**Gözlemler:**
- **Yanlış plaka yalnızca küçük plakaların sorunu değil.** Mevcut kuralla ≥ 90 px'te de izlerin %7,7'si yanlış READ. Seçenek 2 büyük plakalardaki bu hatayı olduğu gibi bırakıyor.
- **Uzlaşma güveni eşiği (3, conf ≥ 0,90) neredeyse etkisiz.** Hatalar sistematik: aynı plakanın her görüntüsünde aynı karakter karışıyor; oylar "emin" ama yanlış.
- **En etkilisi, satır güveni eşiğiyle 2 okuma şartının birleşimi.** Ancak gerçek ardışık kareler, RodoSol'ün ayrı çekimlerinden daha benzer olacağı için 2 okuma şartının gerçek etkisi burada ölçülenden **daha zayıf** olabilir.
- **Sentetik Türk izleri** (1.000 iz × 8 kare): mevcut kuralla yanlış %0,8; karakter ≥ 0,95 ile %0, manuel %28. Sentetik veri fazla kolay olduğu için yalnızca yön gösteriyor.

**Manuel inceleme tahmini.** ≥ 90 px'lik plakası olan her 1.000 ihlal izi için (RodoSol, Q'suz, ≥ 2 okuma):

| Kural | Yanlış plakayla READ | Manuel incelemeye düşen |
|---|---|---|
| Şimdiki edge | ~77 | ~23 |
| 1) 2 okuma | ~36 | ~165 |
| 3) karakter ≥ 0,90 | ~12 | ~265 |
| 1+3) 2 okuma + karakter ≥ 0,90 | ~6 | ~323 |
| 1+3) 2 okuma + uzlaşma ≥ 0,90 + karakter ≥ 0,95 | ~1 | ~484 |

Bu değerler iki satırlı Brezilya plakasında, hazır OCR ile ölçüldü. Eşikler F9'da hazır modelle yeniden ölçülecek; gerçek iki satırlı Türk plakası verisi yok.

**Not (öneri).** En sıkı kuralda bile yanlış plaka sıfır değil. PROJE'de manuel inceleme yalnızca UNREADABLE/NO_PLATE için zorunlu (FR-14). READ ihlallerde de ceza öncesi plakanın kırpmayla insan tarafından onaylanması ayrı bir karar olarak değerlendirilebilir. Seçenek 1 için edge'de yeni bir durum (`PENDING`) veya UNREADABLE'a eşleme gerekir (DEV/kullanıcı kararı).

## 11. Sınırlamalar

- **Türk iki satırlı plakası için gerçek test seti yok.** İki satır sonuçları Brezilya plakasından, Türk düzeni sentetikten geliyor.
- **Sentetik plakalar fazla kolay.** 55 px'te bile %97; gerçek veride %20–55. Üreteç gerçek bozulmaları (hareket bulanıklığı, düşük kontrast, kir, yansıma, eğik açı) yetersiz modelliyor. Bantlar ve uzlaşma sonuçları için sentetik veri yalnızca yön gösteriyor. İnce ayar verisi olarak kullanılacaksa zorlaştırılmalı.
- **Tek kırpma ölçümleri edge'deki çok kareli oylamayı içermiyor**; 10. bölüm bunu simüle ediyor. Simülasyondaki "izler" RodoSol'de ayrı çekimler, gerçek ardışık kareler değil.
- **Boyut taraması yapay bir bozulma** (küçült + bulanıklaştır + JPEG + büyüt). Gerçek uzak plakada hareket bulanıklığı ve kamera gürültüsü daha fazla olabilir.
- **TR bandının motosiklet plakasındaki yeri resmi kaynakta belirlenemedi.**
- **RideSafe dashcam'dir**; hedef kamera senaryosunu temsil etmez.

## 12. Kararların durumu

1. **OCR ince ayarı:** kapandı, hazır model kalıyor (karar 84; 13. bölüm).
2. **READ kuralı:** ön değer en az 2 aynı okuma ve güven ≥ 0,90 (karar 73). Eşikler F9'da hazır modelle yeniden ölçülür.
3. **İnsan onayı:** READ dahil her ihlal görevli onayından geçer (karar 74).
4. **Harf seti:** resmi Türk seti, Q, W, X yok (karar 76).

## 13. Bulgu: ince ayar gerçek Türk plakalarına neden genellenemedi?

**Kısaca:** tanıma modeli iki kez ince ayarlandı. İkisi de eğitim verisine benzeyen testlerde çok iyileşti, gerçek Türk plakalarında ise hazır modelin gerisinde kaldı ve yanlışlarını daha yüksek güvenle yaptı. Hazır model kaldı, OCR eğitimi donduruldu (karar 84).

| Test (tek görüntü, orijinal boyut) | Eğitime yakınlığı | Hazır | 1. model | 2. model |
|---|---|---|---|---|
| RodoSol motosiklet, doğru READ (n 4.000) | aynı kameralar, farklı plakalar | %73,8 | **%99,3** | **%98,8** |
| Sentetik iki satırlı Türk, doğru READ (n 1.000) | aynı üreteç | %67,0 | %79,9 | %80,2 |
| **Gerçek Türk (TR250)**, doğru READ, 245 plaka | bağımsız | **%84,9** | %76,3 | – |
| **Gerçek Türk (TR250)**, doğru READ, karar yarısı 120 plaka | bağımsız | **%87,5** | – | %84,2 |

TR250 satırlarında hazır model ve 1. model iyileştirmesiz, 2. model 7.3 iyileştirmesiyle ölçüldü (1. model iyileştirmeyle %80,0).

**1. Benzer testlerdeki kazanç genelleme kanıtı değildi.** RodoSol'ün eğitim ve test görüntüleri aynı kameralardan, sentetiklerinki aynı üreteçten geliyor. Plakalar farklı olsa da ışık, açı, yazı tipi ve bozulma aynı. Yalnızca bu testlere bakılsaydı model onaylanırdı.

**2. Gerçek Türk plakasında kayıp var.** 1. modelde fark belirgin: 30 plaka kaybedildi, 9 kazanıldı (p = 0,001). 2. modelde fark küçük ve şansla da oluşabilir (9 kayıp, 5 kazanç; p = 0,42), ama önceden konan onay kriterini geçemedi. Küçültülmüş kırpmalarda 2. model daha çok doğru okudu (90 px'te 55 → 58, 55 px'te 26 → 42 plaka); ancak bu kazanç güvenli yanlışların artışıyla birlikte geldi.

**3. Asıl tehlike: yüksek güvenli yanlışlar.** Güven ≥ 0,90 iken yanlış plaka sayısı 1. modelde 15'ten 30'a (245 plaka), 2. modelde 7'den 12'ye (120 plaka) çıktı. 2. modelin 12 yanlışının **tamamı** bu eşiğin üstünde. 55 px'te sayı 3'ten 16'ya yükseldi. READ kuralı güvene dayandığı için bu yanlışlar elenemez ve görevliye "OCR önerisi" olarak gider.

**4. Nedeni kesin bilinmiyor.**
- *İlk varsayım:* model Brezilya dizilişini (önce harf, sonra rakam) ezberledi. 2. denemede Brezilya otomobil satırları çıkarılıp tek satırlı Türk plakası eklendi; kriter yine geçilemedi.
- *Karşı kanıt:* 1. model de sentetik tek satırlı Türk plakasını hazır modelden iyi okuyordu (300 satır: %96,3 / %89,7). Yani Türk dizilişini okuyabiliyordu.
- *Kalan en olası açıklama (sınanmadı):* gerçek ve eğitim görüntüleri arasındaki fark (yazı tipi, kamera, ışık, kir, sıkıştırma). Model dar bir görüntü dünyasına uyum sağlarken hazır modelin genel becerisinin bir kısmını yitirmiş olabilir.

**5. Gereken: gerçek Türk motosiklet plakası verisi.** Elimizde iki satırlı gerçek Türk plakası hiç yok; TR250 tek satırlı otomobil plakası. Bu yüzden hem eğitim eksik kaldı hem de asıl hedef ölçülemiyor. Yeni bir deneme ancak farklı kameralardan, rızaya ve KVKK'ya uygun toplanmış, etiketli gerçek Türk motosiklet plakalarıyla anlamlı olur. Verinin bir bölümü başka yer ve kameralardan test için ayrılmalı; sentetik veri yalnızca destek olmalı.

**Çıkarılan ders:** model onayı eğitim verisine benzeyen testle değil, bağımsız gerçek veriyle ve önceden yazılmış bir kuralla verilmeli. Ayrıntılı tablolar: [ocr_finetune_proposal.md](ocr_finetune_proposal.md) 6. ve 7. bölüm.

## Yeniden üretim

**Kod:**
- `ml/evaluate/eval_ocr.py` (v1.4)
- `compare_line_methods.py`, `merge_options.py`
- `tune_line_bands.py`, `simulate_plate_consensus.py`, `plate_width_report.py`
- `ml/scripts/synth_tr_plates.py`

**Konfigürasyon:** `ml/configs/ocr.yaml`.

**Ham çıktılar** git dışında: `ml/datasets/work/analysis/ocr/`.

**Ana koşular:**

| Koşu | İçerik |
|---|---|
| `A_none`, `B_enhance` | Taban, iyileştirmeli |
| `test_split_*` | c ve varyantları |
| `val_*` | Seçim |
| `sub_*` | 300 plakalık keşif |
| `cons_rodosol_all`, `cons_synth_tracks` | Uzlaşma |
| `synth_test_c` | Sentetik test |
