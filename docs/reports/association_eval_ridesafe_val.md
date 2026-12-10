# Kafa → motosiklet ilişkilendirme doğruluğu (RideSafe-400, doğrulama bölmesi)

- **Tarih:** 2026-12-10
- **Kod:** `edge/app/association.py` (commit `2a79486`), ölçüm: [`ml/evaluate/eval_association.py`](../../ml/evaluate/eval_association.py)
- **Veri:** RideSafe-400 videoset1, doğrulama bölmesi (`ml/configs/ridesafe_split.json`): 15 video, kare adımı 5
- **İlgili kararlar:** PROJE.md 6.3, karar günlüğü 43 ve 45

## Neyi ölçer?

Edge'deki ilişkilendirme kuralları (6.3) her karede **etiket kutuları** üzerinde çalıştırılır ve her kafanın (`helmet`, `no_helmet`) doğru motosiklete atanıp atanmadığı sayılır. Dedektör hatası bu ölçüme dahil değildir; yalnızca ilişkilendirme mantığı ölçülür.

## Referans nasıl kuruldu?

RideSafe'te sürücüler motora bağlıdır (`association_id` = `motor_track_id`, `associations.json`), ama **kafaların motor bağlantısı etiketli değildir**. Kafa için referans motor iki bağımsız kaynaktan türetildi:

1. **Etiketleme sırası:** Etiketleyiciler her motorun sürücülerini ve kafalarını art arda girmiş. Kafa, track numarası sırasında kendinden hemen önceki sürücünün veya motorun motoruna ait sayılır.
2. **Geometri:** Kafa merkezinin, track boyunca en çok içinde bulunduğu etiketli sürücü kutusunun motoru (eşitlikte en küçük motor numarası).

Etiketleme sırası tek başına kafa track'lerinin yaklaşık %14'ünde geometriyle çelişiyor, bu yüzden tek başına referans olamaz.

- **Referans A (ana ölçüt):** iki kaynağın **aynı motoru gösterdiği** kafalar. Kafaların yaklaşık %86'sı; 9976 kafa-kare çifti.
- **Referans B:** yalnızca geometri, tüm kafalar; 11653 kafa-kare çifti.

## Sonuçlar

| Kural | `rider_motor_overlap_min` | Doğruluk (A) | Doğru / Yanlış / Atanmamış (A) | Doğruluk (B) |
|---|---|---|---|---|
| Eski: yedek kural araç düzeyinde | 0.30 | %90,85 | 9063 / 463 / 450 | %89,52 |
| Yeni: yedek kural kafa düzeyinde | 0.05 | %93,70 | 9348 / 420 / 208 | %92,47 |
| Yeni | 0.10 | %93,34 | 9312 / 443 / 221 | %92,11 |
| Yeni | 0.15 | %93,03 | 9281 / 460 / 235 | %91,68 |
| Yeni | 0.20 | %92,71 | 9249 / 483 / 244 | %91,43 |
| Yeni | 0.25 | %92,49 | 9227 / 495 / 254 | %91,23 |
| **Yeni (seçilen)** | **0.30** | **%92,33** | 9211 / 508 / 257 | %91,14 |
| Yeni | 0.40 | %92,03 | 9181 / 531 / 264 | %90,82 |

Hedef %95'ti; hiçbir eşik değeriyle ulaşılamadı. Kafanın motoru o karede hiç etiketlenmemiş kareler (aşağıda ikinci satır) hesaptan çıkarılırsa doğruluk 0.30'da **%93,8**, 0.05'te **%95,2** olur.

## Hata kırılımı (yeni kural, referans A)

| Hata türü | 0.30 | 0.05 |
|---|---|---|
| Yanlış: kafanın kendi sürücüsü motora bağlanamadı (kapsama eşiğin altında), kafa yan motorun sürücü kutusunun da üst bölgesinde olduğu için oraya gitti | 333 (%43,5) | 139 (%22,1) |
| Atanmamış: kafanın motoru o karede etiketli değil, **hiçbir kuralla çözülemez** | 158 (%20,7) | 153 (%24,4) |
| Atanmamış: diğer (bağlanamayan sürücünün kafası, hiçbir motor bölgesinde değil) | 94 (%12,3) | 50 (%8,0) |
| Yanlış: kafanın sürücüsü başka bir motora bağlandı | 75 (%9,8) | 162 (%25,8) |
| Yanlış: kafa iki motorun sürücü bölgesinde, eşitlik yanlış yöne bozuldu | 70 (%9,2) | 89 (%14,2) |
| Yanlış: kafa yalnızca başka motorun sürücü kutusunda | 29 (%3,8) | 29 (%4,6) |
| Atanmamış: kafa hiçbir bölgede değil | 5 (%0,7) | 5 (%0,8) |
| Yanlış: yedek bölge üzerinden | 1 (%0,1) | 1 (%0,2) |
| **Toplam hata** | **765** | **628** |

Eşik düşünce sürücüler motora daha kolay bağlanıyor: bağlanamayan sürücü kaynaklı hatalar azalıyor, sürücünün yanlış motora bağlanması ise artıyor.

## Denenip benimsenmeyen varyant

"Kafanın en çok örtüştüğü sürücü kutusu motora bağlı değilse, kafa başka sürücüye değil yedek kurala gider" varyantı yalnızca ölçüldü, koda eklenmedi. Doğruluk (A): 0.30'da %92,67 (+0,34 puan), 0.05'te %93,73 (+0,03 puan). Kazanç küçük olduğu için benimsenmedi.

## Karar ve sonraki adım

- `rider_motor_overlap_min` **0.30** olarak kaldı. %95 hedefine ulaşılamaması kabul edildi; kalan hataların önemli kısmı kuralla çözülemeyen durumlar.
- **F9:** gerçek dedektör çıktısıyla 0.05 / 0.15 / 0.30 karşılaştırılacak ve son değer o zaman seçilecek (bkz. [PLAN.md](../PLAN.md)).

## Tekrar üretme

```powershell
edge\.venv\Scripts\python ml/evaluate/eval_association.py --split val --overlap 0.05 0.10 0.15 0.20 0.25 0.30 0.40
```

Önkoşul: `ml/scripts/convert_ridesafe.py` çıktısı (`ml/datasets/interim/ridesafe/videos/`).
