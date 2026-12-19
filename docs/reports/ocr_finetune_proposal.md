# Öneri: plaka tanıma modelinin ince ayarı (PP-OCRv6 small rec)

Durum: **kapandı (karar 84, 2026-12-19): iki ince ayar denemesi de TR250 kontrolünü geçemedi; hazır model kalır, OCR eğitimi donduruldu. Sonuç: 7. bölüm.** Uygulama: 6. bölüm. Tarih: 2026-12-17. Hazırlayan: ML. İlgili: PLAN F8, karar 65 (dedektör eğitimi donduruldu; bu öneri yalnızca OCR tanıma modeli içindir), karar 70.

## 1. Neden

İki satırlı plaka, F9 için en büyük risk. RodoSol motosiklet testinde (1.422 plaka, her plakadan 1 görüntü, tek kırpma, CPU) en iyi hazır yöntem bile güvenilir düzeye çıkmıyor:

| Yöntem (karar 70 satır birleştirmesiyle) | Orijinal boyut | 90 px | 70 px | 55 px | Süre / kırpma |
|---|---|---|---|---|---|
| Tüm kırpma, iyileştirme yok (taban) | %57,0 | %56,4 | %50,7 | %40,0 | ~148 ms |
| Satır satır (sabit bant) + iyileştirme | **%70,8** | **%67,9** | **%62,6** | %50,5 | ~93 ms |

Değerler, edge'deki konuma göre düzeltmenin Brezilya formatındaki karşılığı uygulanarak hesaplandı. Ham değerler 2. bölümde.

Tek satırlı Türk otomobil plakası (TR250) ise 90 px'te %80, tam boyutta %85 okunuyor. Hazır modelin zayıf kaldığı yer, iki satırlı plaka.

En iyi yöntemde, orijinal boyuttaki hataların ~%75'i aynı uzunlukta yanlış karakter. En sık karışmalar:
- Q→O (147)
- I→1 (75)
- D→0 (38)
- G→6 (37)
- O→0 (28)
- B→8 (19)

Konuma göre düzeltme bunların bir kısmını kurtarıyor. Harf–harf (Q→O) ve rakam bölgesindeki D→0 gibi karışmalar ise modelin kendisinde. Ayrıca küçük plakada karakterler bulanık okunuyor. İnce ayar tam bu iki noktayı hedefler.

## 2. Ölçülen hazır seçenekler (a–c), RodoSol test

Taban yöntem, tüm kırpma, iyileştirme yok ve karar 70. Değerler tüm boyutların birleşimi (8.368 okuma); düzelen ve bozulan sayıları tabana göre.

| Seçenek | Ham tam eşleşme | Düzelen / bozulan | Format düzeltmeli | Süre |
|---|---|---|---|---|
| Taban | %33,8 | – | %38,2 | 148 ms |
| b) Koşullu iyileştirme, T = 70 px (val'de seçildi) | %35,3 | 500 / 379 | %40,4 | 148–299 ms |
| a) Satır satır, det kutuları + sabit bant yedeği | %31,0 | 699 / 934 | %34,4 | 109 ms |
| a) Satır satır, sabit bant | %38,0 | 814 / 463 | %42,2 | 94 ms |
| c) Satır satır, det kutuları + koşullu iyileştirme (T = 40) | %35,5 | 817 / 679 | %41,0 | 275 ms |
| **c) Satır satır, sabit bant + koşullu iyileştirme (T = 40)** | **%41,1** | **1.002 / 397** | **%47,4** | **93 ms** |

**Notlar:**
- **Sabit bant oranları RodoSol'e ayarlı.** Bantlar `[0,25–0,64]` ve `[0,56–1,0]`, 600 val plakasında seçildi. Üstteki %25, Brezilya plakasının şehir şeridini atlıyor. Türk motosiklet plakasında böyle bir şerit yok; bantlar Türk plakası için yeniden ayarlanmalı (sentetik veriyle).
- **Det kutulu varyant düzende bağımsız ama daha zayıf.**
- **Koşullu iyileştirmenin ağırlığı yönteme göre değişiyor.** Satır satır okumada iyileştirmenin ek süresi yok (93 ms). Tüm kırpma okumasında süreyi ikiye katlıyor (148 → 299 ms) ve TR250'de az da olsa zarar veriyor (%38,4 → %37,1, boyut taraması dahil).

## 3. Önerilen ince ayar

**Hedef:** PP-OCRv6 small **tanıma** modeli (rec) satır kırpmalarıyla ince ayarlanır. Tespit modeli (det) ve dedektör değişmez. Satır satır okuma (c) zaten tanıma modelini satır başına çağırıyor; ince ayar bu akışa doğrudan oturur.

**Eğitim verisi** (satır düzeyinde kırpmalar):
- **RodoSol eğitim bölmesi, motosiklet:** 4.000 görüntü, 3.364 benzersiz plaka (2.000 Brezilya + 2.000 Mercosur). Köşe etiketleriyle perspektif düzeltilir, iki satıra bölünür. Satır metinleri plaka metninden gelir: ilk 3 karakter üst satır, kalan 4 karakter alt satır.
- **İsteğe bağlı: RodoSol eğitim bölmesi, otomobil** (4.000, tek satır). Tek satırlı okumayı korumak için.
- **Sentetik Türk iki satırlı motosiklet plakası** (`ml/scripts/synth_tr_plates.py`, PLAN F8'de zaten var):
  - geçerli il kodları ve 7.5 formatları;
  - Türk plaka yazı tipine yakın bir font;
  - Türk düzenine göre satır bölme.
- **Bozulmalar, boyut taramasıyla aynı türden:** plaka genişliğini 30–120 px'e küçültme, bulanıklık, JPEG sıkıştırma, hafif eğim ve parlaklık değişimi.

**Doğrulama ve test:**
- Model seçimi: RodoSol val (motosiklet, satır ve plaka düzeyi).
- **RodoSol test ve TR250 hiç kullanılmaz.** RodoSol'de bölmeler arası plaka çakışması: train–test 0, train–val 1.
- Son rapor: RodoSol test boyut taraması (bu raporla aynı protokol) ve TR250. TR250'de tek satır başarısı düşmemeli; geri gidiş kontrolü bu.

**Ortam:**
- Colab (T4), PaddleOCR/PaddleX eğitim araçları. Laptop yalnızca veri hazırlar.
- PP-OCRv6 small rec için resmi eğitim yapılandırmasının bulunduğu henüz doğrulanmadı. İlk adım bu doğrulama.
- Süre tahmini yok. Kısa bir deneme eğitiminde epoch süresi ölçülür ve plan ona göre yazılır.

**Edge etkisi (DEV):**
- Konfigürasyonda özel tanıma modeli yolu gerekir (`ocr.rec_model_dir` gibi).
- İnce ayarlı model `models/` altına, sözleşmeye uygun `.json` kartıyla konur.
- Satır satır okuma seçilirse `merge_lines` yerine satır bölme gelir; bu ayrı bir karar olur.

## 4. Büyük hazır tanıma modelleri (ölçüldü, 2026-12-17)

PP-OCRv6'da "server" tanıma modeli yok; en büyüğü `PP-OCRv6_medium_rec`. Bir önceki neslin büyük modeli `PP-OCRv5_server_rec` de ölçüldü. Ölçüm 300 plakada, 55/70/90 px'te yapıldı ([ocr_eval.md](ocr_eval.md) 4.3).
- **Medium:** iki satırda kazanç yok; tek satırda +6–9 puan, ama 5 kat yavaş.
- **v5 server:** her yerde daha kötü.

Sonuç: hazır model değiştirmek çözüm değil, ince ayar öneriliyor.

**Ek koşullar (kullanıcı kararı, 2026-12-17):**
- RodoSol otomobil satırları da eğitime girer.
- Raporda motosiklet ve otomobil satırlarının dağılımı verilir.
- Otomobil satırlarının katkısı ayrı bir deneyle ölçülür (otomobilli / otomobilsiz).

**Ön koşul:** sentetik Türk plakaları şu an fazla kolay (55 px'te %97; gerçek veride %20–55). Eğitime girmeden önce bozulmalar zorlaştırılmalı ve gerçek veriye göre ayarlanmalı: hareket bulanıklığı, düşük kontrast, yansıma, eğik açı. Türk satır düzeni resmi yönetmelikten alındı ([ocr_eval.md](ocr_eval.md) 5).

## 5. Karar gerekenler

1. ~~Önce server rec ölçümü mü?~~ Ölçüldü (4. bölüm): ince ayar öneriliyor.
2. ~~RodoSol otomobil plakaları girsin mi?~~ Evet, katkısı ayrı deneyle ölçülecek (kullanıcı kararı).
3. ~~Satır satır okuma?~~ Edge yöntemi olarak önerildi (karar 72); bantlar Türk düzenine göre ayarlandı.
4. ~~İnce ayar onayı~~ Onaylandı (karar 75); sentetik üreteç zorlaştırıldı (6. bölüm).

## 6. Uygulama (karar 75, 2026-12-17)

**Eğitim girdisi edge çıkarımıyla aynı.** Sırasıyla: kırpma → (boyut bozulması) → 7.3 iyileştirmesi → sabit bantlar → satır görüntüsü (karar 72). 3. bölümdeki "köşe etiketleriyle perspektif düzeltme" uygulanmadı: edge'de köşe yok, model edge'in gördüğü görüntüyle eğitilmeli.

**Veri paketi** `ocr_rec_v1` (`ml/scripts/build_ocr_finetune.py`, 425 MB zip):

| Kaynak | Görüntü | Satır | Eğitimdeki pay |
|---|---|---|---|
| RodoSol eğitim, motosiklet (iki satır) | 4.000 | 23.972 | %50,0 |
| RodoSol eğitim, otomobil (tek satır; şehir şeridi altındaki bant) | 4.000 | 12.000 | %25,0 |
| Sentetik Türk, zor profil (iki satır; destek) | 6.000 | 12.000 | %25,0 |
| **Eğitim toplamı** (`train_all.txt`) | | **47.972** | |
| Otomobilsiz ablasyon (`train_no_car.txt`) | | 35.972 | |
| Doğrulama: RodoSol val motosiklet | 1.000 | 4.000 | – |
| Test: RodoSol test motosiklet × (orijinal, 120, 90, 70, 55 px) | 15.696 plaka | 31.392 | – |
| Test: sentetik zor test × aynı genişlikler | 3.952 plaka | 7.904 | – |

- **Varyantlar:** RodoSol eğitim görüntüsü başına 3 örnek (kaynak boyut + 55–200 px arası 2 rastgele genişlik). 55 px'in altı alınmadı: okunamayan görüntüyü etiketle eşlemek modeli tahmine iter, yani yanlış plaka riskini artırır.
- **TR250 kullanılmadı** (bağımsız test).

**Sentetik üreteç zorlaştırıldı** (`--profile hard`): hareket bulanıklığı, ışık gradyanı/gölge, gamma, düşük çözünürlüklü yakalama, daha güçlü eğim/bulanıklık/JPEG. Hazır modelle c yöntemi, 300 plaka:

| Profil | 90 px | 70 px | 55 px |
|---|---|---|---|
| Eski | %97,8 | %97,2 | %96,9 |
| Zor (test) | %78,8 | %71,2 | %55,6 |
| Gerçek, karşılaştırma | TR250 %80; RodoSol c %68 | %61; %63 | %21; %51 |

Zor test plakalarının yaklaşık üçte biri insan gözüyle de okunamıyor. Bu yüzden eğitim bölmesi daha ılımlı ayarla üretildi: genişlik ≥ 70 px, düşük çözünürlük çarpanı ≤ 2,5.

**Eğitim:**
- **Konfigürasyon:** PaddleOCR v3.7.0 resmi `configs/rec/PP-OCRv6/PP-OCRv6_small_rec.yml`; resmi önceden eğitilmiş ağırlık `PP-OCRv6_small_rec_pretrained.pdparams`.
- **Değişiklikler:** öğrenme oranı 0,0002, ısınma 1 epoch, 10 epoch (ilk değerler). `RecConAug` çıkarıldı: rastgele satırları yan yana ekliyor, plaka satırları tek tek okunuyor.
- **Sürüm:** paddlepaddle-gpu 3.3.1 (edge ile aynı sürüm).
- **Notebook:** `ml/notebooks/03_finetune_ocr.ipynb`, konfigürasyon `ml/configs/finetune_ocr.yaml`.
- **Önce deneme modu (`TRIAL = True`):** 6.400 satır × 1 epoch, dışa aktarma, 300 test plakasında temel ve ince ayarlı model karşılaştırması, ardından tam eğitim süresi tahmini.

**Yerel doğrulama (CPU, 192 satır, 12 adım):** eğitim, doğrulama, dışa aktarma ve dışa aktarılan modelin `TextRecognition(model_dir=...)` ile yüklenmesi hatasız çalıştı. Doğruluk sonucu anlamlı değil (adım sayısı çok az).

**Colab deneme koşusu (2026-12-18, T4, 6.400 satır × 1 epoch).** Aynı test satırları, plaka düzeyi. RodoSol 200 test görüntüsü, sentetik 100 plaka; küçük örneklem.

| Set, genişlik | n | Doğru READ: temel → ince ayarlı | READ içinde yanlış plaka: temel → ince ayarlı |
|---|---|---|---|
| RodoSol, orijinal | 200 | %80,5 → **%95,0** | %12,0 → **%3,1** |
| RodoSol, 90 px | 166 | %79,5 → %92,2 | %14,3 → %6,1 |
| RodoSol, 70 px | 196 | %76,0 → %90,8 | %17,2 → %7,3 |
| RodoSol, 55 px | 198 | %66,2 → %83,8 | %27,6 → %11,7 |
| RodoSol, tümü | 764 | %75,4 → %90,5 | %17,8 → %7,0 |
| Sentetik Türk (zor), tümü | 406 | %69,7 → %76,1 | %11,0 → %10,2 |

- Kazanç RodoSol'de büyük, sentetik Türk satırlarında küçük. Sentetikte yanlış plaka oranı pratikte değişmedi (tüm plakaların %8,6'sı, iki modelde de).
- RodoSol eğitim ve test görüntüleri aynı kamera ortamından gelir (plaka çakışması yok). Kazancın bir kısmı bu ortama özgü olabilir; bağımsız kontrol TR250'dir ve tam eğitimden sonra yapılacak.
- **Süre:** adım başına ~1,2 s, ~80 satır/s; veri okuma darboğaz değil. Tam veride epoch ~10 dk, 10 epoch ~1 sa 45 dk + doğrulama ve test.
- **Doğrulama doğruluğu ilk adımlarda yanıltıcı:** yerel küçük denemede %0'a düştü; nedeni BatchNorm ortalamalarının henüz oturmaması (ağırlıklar sabitken ortalamalar tazelenince yükseldi). Notebook, en iyi doğrulama doğruluğu %50'nin altındaysa durur.

**Colab tam eğitim (2026-12-19, T4, 47.972 satır × 10 epoch, 103 dk; `ocr_rec_v1_all`, commit e53bcea).** Testin tamamı, tek görüntü, oylama ve güven eşiği yok:

| Set, genişlik | n | Doğru READ: temel → ince ayarlı | READ içinde yanlış plaka: temel → ince ayarlı |
|---|---|---|---|
| RodoSol, orijinal | 4.000 | %73,8 → **%99,3** | %17,8 → **%0,7** |
| RodoSol, 120 px | 173 | %65,3 → %97,7 | %27,6 → %1,2 |
| RodoSol, 90 px | 3.565 | %69,5 → %98,9 | %23,1 → %1,1 |
| RodoSol, 70 px | 3.961 | %64,6 → %98,3 | %27,1 → %1,5 |
| RodoSol, 55 px | 3.997 | %51,4 → %96,1 | %38,5 → %3,6 |
| RodoSol, tümü | 15.696 | %64,7 → %98,1 | %26,5 → %1,7 |
| Sentetik Türk (zor), orijinal | 1.000 | %67,0 → %79,9 | %12,1 → %12,6 |
| Sentetik, 120 px | 506 | %89,1 → %96,3 | %6,6 → %3,2 |
| Sentetik, 90 px | 700 | %80,6 → %94,0 | %10,5 → %5,1 |
| Sentetik, 70 px | 829 | %69,6 → %89,7 | %15,0 → %8,0 |
| Sentetik, 55 px | 917 | %54,3 → %81,4 | %19,7 → %13,7 |
| Sentetik, tümü | 3.952 | %69,8 → %86,9 | %13,0 → %9,2 |

- **Model artık neredeyse her plakaya READ diyor** (RodoSol %99,8; sentetik %95,7). Sentetik orijinal boyutta yanlış oranı düşmedi (%12,1 → %12,6): temel modelin biçimden elenen okumalarının bir kısmı artık biçime uyan yanlış okuma. READ kuralının güven eşikleri bu yüzden yeni modelle yeniden ölçülmeli.
- **Bu sonuç Türk plakası başarısı değildir.** RodoSol eğitim ve testi aynı kamera ortamından, sentetik eğitim ve testi aynı üreteçten gelir. TR250 kontrolü bekliyor; model ondan önce onaylanmaz.

**TR250 kontrolü (2026-12-19, CPU, gerçek Türk plakaları): model GEÇMEDİ.** Tek kırpma, Türk düzeltmeli, OCR hattının tamamı, iyileştirme yok (temel modelin en iyi ayarı):

| Genişlik | n | Doğru READ: temel → ince ayarlı | READ içinde yanlış plaka: temel → ince ayarlı |
|---|---|---|---|
| orijinal | 245 | **%84,9 → %76,3** | **%8,0 → %15,0** |
| 120 px | 67 | %86,6 → %80,6 | %9,4 → %14,3 |
| 90 px | 136 | %80,1 → %69,1 | %14,8 → %19,0 |
| 70 px | 210 | %61,4 → %52,9 | %24,6 → %27,0 |
| 55 px | 237 | %20,7 → %23,2 | %50,0 → %44,4 |

- Orijinal boyutta 30 plaka kaybedildi, 9 kazanıldı (McNemar p = 0.001).
- 7.3 iyileştirmesi ile (eğitimdeki gibi) ince ayarlı model %80,0; yanlış %14,0. Yine temel modelin %84,9 / %8,0 sonucunun altında.
- **Güven puanı daha az ayırt edici:** orijinal boyutta satır güveni ≥ 0,90 iken yanlış plaka 15/215 → 30/216.
- **İki satıra benzetilmiş okuma (tanısal):** aynı plakalar rakam grubundan önce ikiye kesilip parça parça okundu (kesim yeri gerçek metinden kestirildi, kusurlu; yalnızca iki modeli kıyaslamak için). Doğru READ orijinalde %64,9 → %61,6 (p = 0.23, fark kanıtlanmadı), 90 px %64,0 → %67,6, 70 px %47,1 → %53,3, 55 px %14,8 → %29,5. Güven ≥ 0,90 iken yanlış plaka orijinalde 7/124 → 23/169. Yani küçük boyutta kazanç var, ama yanlış okumalar daha yüksek güvenle geliyor.
- **Olası neden (sınanmadı):** eğitimdeki tüm 7 karakterli tek satırlar Brezilya otomobil plakası (önce harf, sonra rakam); tek satırlı Türk plakası hiç yok. En sık yeni hatalar harf/rakam karışması (0→O, B→8, D→0).
- **Ölçüm hatası düzeltildi:** `eval_ocr.py` 1.6.0 `joint` modunda `--rec-model-dir` yok sayılıyordu (1.6.1'de düzeltildi; yukarıdaki sayılar düzeltilmiş koşudan).

**Puanlama:**
- `ml/evaluate/score_line_preds.py`, plaka düzeyinde ve edge koduyla: Türk satırlarında `read_lines`, RodoSol'de Brezilya düzeltmesi.
- Çıktısı `simulate_plate_consensus.py` ile uyumlu; READ kuralı (karar 73) ince ayarlı modelle yeniden ölçülebilir.

## 7. Son deneme ve onay kuralı (karar 82–83, 2026-12-19)

**TR250 bölmesi.** Eğitimden önce, sabit tohumla (0): karar yarısı 120, test yarısı 125 plaka. Hazır model, tek kırpma, OCR hattının tamamı, Türk düzeltmeli, iyileştirme yok:

| Genişlik | Karar: n | Doğru READ | READ içinde yanlış | Güven ≥ 0,90 yanlış | Test: n | Doğru READ | READ içinde yanlış | Güven ≥ 0,90 yanlış |
|---|---|---|---|---|---|---|---|---|
| **orijinal** | 120 | **%87,5 (105)** | %7,1 (8/113) | **7** | 125 | %82,4 (103) | %8,8 (10/113) | 8 |
| 120 px | 36 | %88,9 | %3,0 | 1 | 31 | %83,9 | %16,1 | 4 |
| 90 px | 67 | %82,1 | %14,1 | 6 | 69 | %78,3 | %15,6 | 8 |
| 70 px | 108 | %65,7 | %22,0 | 9 | 102 | %56,9 | %27,5 | 9 |
| 55 px | 116 | %22,4 | %43,5 | 3 | 121 | %19,0 | %55,8 | 5 |

- 7.3 iyileştirmesiyle (edge ayarı), orijinal boyut: karar %83,3 (100), güvenli yanlış 5; test %80,0 (100), güvenli yanlış 11.
- Bölme rastgele; karar yarısı biraz daha kolay çıktı. Tohum yeniden seçilmedi.

**Kural.** Aday model karar yarısında, orijinal boyutta, edge'deki gibi 7.3 iyileştirmesiyle **bir kez** ölçülür. Geçmesi için **en az 105 doğru READ ve güven ≥ 0,90'da en çok 7 yanlış plaka** gerekir. Küçük genişlikler yalnızca bilgi için verilir. Geçemezse hazır model kalır ve OCR eğitimi dondurulur.

**Veri `ocr_rec_v2`** (`build_ocr_finetune.py --addon`; 95 MB ek paket, `ocr_rec_v1` ile birlikte kullanılır):

| Kaynak | Eğitim satırı | Pay | Doğrulama satırı |
|---|---|---|---|
| RodoSol motosiklet (iki satır) | 23.972 | %50 | 2.000 |
| Sentetik Türk, iki satırlı (v1 ile aynı) | 12.000 | %25 | 1.000 |
| Sentetik Türk, **tek satırlı** (RodoSol otomobil yerine) | 12.000 | %25 | 1.000 |
| Toplam | 47.972 | | 4.000 |

- **Tek satırlı düzen resmi çizimlerden** (Md. 33, Ek-5, Ek-5/M): 520 × 110 mm, karakter 36 × 77 mm, 4 cm mavi TR bandı, altı harf/rakam grubu. TR250 görüntülerine bakılarak ayar yapılmadı.
- **Satır görüntüsü** edge sırasıyla: tüm plaka kırpması → 7.3 iyileştirmesi → metin kutusu. Örneklerin %25'i yalnızca bir grup (ör. yalnızca rakamlar): metin dedektörü plakayı bölebiliyor.
- **Bozulma iki satırlıdan ılımlı** (genişlik 90–260 px): karakterler plaka genişliğine göre daha küçük; okunamayan örnek modele emin tahmin öğretir.
- **Eğitim:** 4 epoch (önceki 10), her 250 adımda doğrulama; diğer ayarlar aynı. En iyi ağırlık artık Türk satırlarını da içeren doğrulama kümesine göre seçilir.
- **Yerel deneme:** notebook'un veri, konfigürasyon ve eğitim adımları küçük örnekle CPU'da hatasız çalıştı.

**Başarı beklentisi belirsiz.** Yeni tek satırlı sentetik örneklerde (300 doğrulama satırı) reddedilen ilk model hazır modelden daha iyi: %96,3 / %89,7 doğru, güven ≥ 0,90 iken 10 / 23 yanlış. Yani ilk model Türk dizilişini okuyabiliyor; TR250'deki gerileme yalnızca Brezilya diziliş ezberiyle açıklanamaz, gerçek görüntü ve yazı tipi farkı da etkili olabilir. Ayrıca sentetikteki iyileşme TR250'deki iyileşmeyi garanti etmiyor.

**Sınırlar.**
- Hazır modelin ve ilk ince ayarlı modelin sonuçları iki yarı için de bu kuraldan önce görüldü; test yarısı yalnızca yeni model için kapalıdır.
- 120 plaka küçük bir örneklem: birkaç plakalık fark şansla oluşabilir. Kriter bir eşik kuralıdır, istatistiksel kanıt değildir.
- TR250 tek satırlı otomobil plakasıdır; iki satırlı gerçek Türk motosiklet plakası için test seti yok.

### Sonuç (2026-12-19): geçemedi, OCR eğitimi donduruldu (karar 84)

**Eğitim:** `ocr_rec_v2`, T4, 4 epoch, 43 dk, en iyi doğrulama satır doğruluğu %98,4 (commit 880dccc).

**Karar yarısı** (hazır model iyileştirmesiz, aday 7.3 iyileştirmesiyle; bir kez ölçüldü):

| Genişlik | n | Doğru READ: hazır → v2 | READ içinde yanlış: hazır → v2 | Güven ≥ 0,90 yanlış: hazır → v2 |
|---|---|---|---|---|
| **orijinal (kriter)** | 120 | **105 → 101** (%87,5 → %84,2) | 8/113 → 12/113 | **7 → 12** |
| 120 px | 36 | 32 → 33 | 1/33 → 1/34 | 1 → 1 |
| 90 px | 67 | 55 → 58 | 9/64 → 6/64 | 6 → 5 |
| 70 px | 108 | 71 → 75 | 20/91 → 20/95 | 9 → 14 |
| 55 px | 116 | 26 → 42 | 20/46 → 26/68 | 3 → 16 |

- **İki şart da sağlanmadı.** Doğru okuma farkı (9 plaka kaybedildi, 5 kazanıldı) şansla da oluşabilir (p = 0,42); yani "daha kötü olduğu kanıtlandı" değil, "kriteri geçemedi" denebilir.
- Küçültülmüş kırpmalarda doğru okuma arttı, ama 70 ve 55 px'te güvenli yanlış okuma da belirgin arttı.
- 12 yanlış okumanın 12'si de güven ≥ 0,90: güven eşiği bu modelin yanlışlarını ayıklayamıyor.

**Colab testi (tek görüntü, hazır → v2):** RodoSol tümü doğru READ %64,7 → %97,2, yanlış %26,5 → %2,6; sentetik iki satırlı Türk %69,8 → %87,1, yanlış %13,0 → %8,6. Bu testler eğitimle aynı kaynaktan gelir; TR250 sonucu bu kazancın gerçek Türk plakasına taşınmadığını gösteriyor.

**Sonuç.** Edge `PP-OCRv6_small_rec` ile kalır. TR250 test yarısı yeni model için açılmadı. Gerçek Türk motosiklet plakası verisi olmadan üçüncü bir deneme önerilmiyor.

## Ölçümün yeniden üretimi

- **Kod:**
  - `ml/evaluate/eval_ocr.py` (v1.2.0; `--lines`, `--prep`, `--rodosol-split`, `--sample`)
  - `ml/evaluate/compare_line_methods.py` (`--format-correct`)
  - `ml/evaluate/merge_options.py`
- **Konfigürasyon:** `ml/configs/ocr.yaml`.
- **Koşular:**
  - Val: 600 plaka, tohum 0.
  - Test: 1.422 plaka, boyut taraması 120 / 90 / 70 / 55 / 40 / 30 px ve orijinal.
  - Çıktılar git dışında, `ml/datasets/work/analysis/ocr/`.
