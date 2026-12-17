# Öneri: plaka tanıma modelinin ince ayarı (PP-OCRv6 small rec)

Durum: **öneri — kullanıcı kararı bekliyor** (2026-12-17 güncellendi: büyük hazır modeller ölçüldü). Tarih: 2026-12-17. Hazırlayan: ML. İlgili: PLAN F8, karar 65 (dedektör eğitimi donduruldu; bu öneri yalnızca OCR tanıma modeli içindir), karar 70.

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
4. **Açık:** ince ayar onayı; sentetik üretecin önce zorlaştırılması.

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
