# CLAUDE.md — çalışma kuralları (iki Claude Code session'ı)

Bu repo iki session tarafından aynı klasörde paylaşılır: **DEV** ve **ML**. Ortak hafıza repo içindeki dosyalardır.

## Tek doğru kaynaklar
- `docs/PROJE.md`: kararlar ve karar günlüğü (bölüm 22).
- `docs/PLAN.md`: fazlar, sahipleri ve bağımlılıklar.
- `docs/SHARED_STATE.md`: anlık durum, sahiplik, GPU kullanımı, session'lar arası mesajlar.
- **Her yeni görevden önce `docs/SHARED_STATE.md`'yi oku; görev bitince kendi bölümünü güncelle.**

## Roller ve dosya sahipliği
| Session | Sahip olduğu dosyalar |
|---|---|
| **DEV** | `backend/`, `frontend/`, `edge/`, `infra/`, kök `README.md`, `docs/PLAN.md` (ML dışı fazlar: F6 ve sonrası DEV fazları) |
| **ML** | `ml/` (scripts, notebooks, configs, evaluate, tests), `models/README.md` ve model kartları, `docs/reports/` altındaki model raporları, `docs/PLAN.md`'deki ML faz bölümleri |
| **Ortak** | `docs/PROJE.md`, `docs/SHARED_STATE.md`, `CLAUDE.md` |

- Bir session diğerinin dosyasını **değiştirmez**. Gerekirse `SHARED_STATE.md` → "Session'lar arası mesajlar" bölümüne istek yazar ve kullanıcıya söyler.
- Ortak dosyaları düzenlemeden **hemen önce yeniden oku**, küçük ve hedefli düzenleme yap, **hemen commit et**.
- `docs/PROJE.md` sahipliği: bölüm 13, 14 (Colab/Drive akışı dahil) ve 15 **ML**'nin; diğer bölümler **DEV**'in.
- Karar günlüğü (PROJE.md 22) **yalnızca eklemelidir**: eklemeden hemen önce dosyayı yeniden oku, sıradaki numarayı al, satırı ekle, hemen commit et. Satır sonuna `[DEV]` veya `[ML]` etiketi koy.

## Git kuralları (paylaşılan çalışma klasörü)
- **Asla** `git add -A` / `git add .` / `git commit -a` kullanma; yalnızca kendi dosyalarını yol vererek ekle.
- Commit'ten önce `git status` ve `git diff --cached --stat` ile başkasının dosyasını eklemediğinden emin ol.
- Commit mesajları İngilizce; Claude/AI etiketi, `Co-Authored-By` satırı veya isim **yok**.
- Push etmeden önce `git pull --rebase`. Kimlik doğrulama gerekirse komutu kullanıcıya ver.
- 10 MB'tan büyük dosyaları kullanıcıya sormadan commit etme.

## Arayüz sözleşmesi (ML → DEV)
- ML, onaylanan her modeli `models/<model>-<veri>.pt` + aynı adlı `.json` olarak bırakır. `.json` şunları içerir: sınıf isimleri ve sırası, `imgsz`, veri sürümü, Ultralytics sürümü, test metrikleri, önerilen güven eşikleri. ML ardından `models/README.md`'yi günceller ve `SHARED_STATE.md`'ye not düşer.
- DEV, edge konfigürasyonunu (`edge/config/*.yaml`) bu dosyalara göre ayarlar.
- Sınıf sırası (PROJE.md 6.1) **değişmez**: `motorcycle, bicycle, rider, helmet, no_helmet, plate`.

## Eşik ve parametreler
- `decision.*`, `association.*`, `ocr.*`: **ML** ölçer ve öneri yazar → değeri **kullanıcı** seçer → `edge/config` dosyalarını **DEV** günceller.
- Kodda sabit eşik yok; değerler konfigürasyondan okunur (PROJE.md 18).

## Paylaşılan GPU (RTX 3050 Laptop 4 GB)
- GPU kullanan uzun bir işten (ön-etiketleme, edge çıkarım testi) önce `SHARED_STATE.md` → "GPU" satırına bak; boşsa kendi işini yaz (session, iş, başlangıç saati). Bitince satırı temizle.

## Genel kurallar
- Proje klasörü dışında dosya oluşturma (masaüstü, sistem temp dahil). Geçici dosyalar git dışı klasörlere: `backend/.test-tmp/`, `ml/datasets/work/`.
- `datasets_raw/` salt okunur; `models/` altındaki mevcut ağırlıklara dokunma.
- Hiçbir şeyi global kurma; her bileşenin kendi ortamı var (`edge/.venv`, `ml/.venv`, `node_modules`).
- Kullanıcı Türkçe konuşur: açıklamalar Türkçe, kod yorumları ve commit mesajları İngilizce.
- Kararları değiştiren her şeyi kullanıcıya sor. PROJE.md'deki küçük tutarsızlıkları (örnek, değer, bölüm referansı) karar değiştirmeden düzelt, raporla ve karar günlüğüne yaz.
- Her faz sonunda dur: ne yapıldı, nasıl test edildi, hangi FR/NFR karşılandı; onay bekle. Her mantık modülü birim testli olur.
