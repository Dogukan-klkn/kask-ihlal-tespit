# Demo akışı (5–7 dakika)

Sistemi başlatma ve durdurma: [README "Sistemi nasıl çalıştırırım"](../README.md#sistemi-nasıl-çalıştırırım). Bilinen kısıtlar: [README "Bilinen kısıtlar"](../README.md#bilinen-kısıtlar).

## Demo verisi

Hazır demo durumu `demo_backup\` klasöründedir (README "Demo verisi, yedek ve geri yükleme"):
- 189 ihlal (CAM-01 44, CAM-02 145).
- **CAM-01'de 9 ihlalin plakasını OCR okudu** (`READ`): 7'si `TS 17 C 3932`, 2'si `TS 35 D 1579`; hepsi kırpmadaki plakayla aynı. Video döngüde olduğu için aynı motosikletler her turda yeniden kaydedilir.
- **1 onaylı:** CAM-01, OCR önerisi `TS 17 C 3932` kabul edildi.
- **1 "plaka tespit edilemedi"** ve **1 reddedilmiş** (ikisi de CAM-02).
- Kalan 186 ihlal inceleme kuyruğunda; 8'inin plakası okunmuş.

**Plaka arama yalnızca görevlinin onayladığı plakalarda çalışır.** OCR önerisi aranmaz, onaysız ihlal aramada çıkmaz. `TS 17` araması onaylı ihlali bulur.

## Demo videosu ve plakalar (sunumda söylenecek)

> Sistem Türk plakası için tasarlandı. Açık veri setlerinde Türk motosiklet videosu olmadığı için canlı gösterim Hindistan plakalarıyla yapılıyor.

- **Video seçilmiş bir sahnedir:** CAM-01 videosu (RideSafe-400 `20221010143306_0060`), plakaların okunabilir göründüğü bir sahne olduğu için seçildi. Buradaki okumalar OCR başarısının ölçümü değildir; ölçümler [ML_SUMMARY.md](reports/ML_SUMMARY.md) bölüm 4'te.
- **Model bu videoyu eğitimde görmedi:** video, veri bölmesinin (`ml/configs/ridesafe_split.json` ve `ridesafe_split_v2.json`) **test** kümesinde.
- **Plaka ülkesi kamera ayarıdır (karar 96):** varsayılan Türkiye'dir. CAM-01 demoda Hindistan (`IN`), CAM-02 Türkiye (`TR`) olarak ayarlıdır; ayarı `scripts/demo_start.ps1` edge'e ve backend'e birlikte verir. OCR modeli ve eşikler iki ülkede aynıdır.
- **CAM-02'de plaka okunmaz:** Myanmar videosunda plakalar çok küçük ya da görünmüyor; bu kamera yoğun trafik örneğidir. İncelemede "Plaka tespit edilemedi" kullanılır.

## Hazırlık (sunumdan 15 dakika önce)

1. Bilgisayarı prize takın, güç modunu **Performans** yapın (Silent modda hız 4–9 FPS'e, bildirim gecikmesi dakikalara çıktı), VS Code ve tarayıcı dışındaki ağır programları kapatın; en az ~6 GB boş RAM olsun.
2. Temiz demo durumundan başlatın: `powershell -ExecutionPolicy Bypass -File scripts\demo_restore.ps1 -Start`. Betik "Demo is running." yazana kadar bekleyin (~1–2 dk). Demo verisini korumak istemiyorsanız yalnızca `scripts\demo_start.ps1` çalıştırın.
3. Sistem birkaç dakika çalışsın: canlı görüntü ısınır, yeni ihlaller gelir.
4. Tarayıcıda http://localhost:5173 açın. Bir sekmede **Operator** (`operator@demo.local` / `Demo-Operator-2026`) girişi yapın. Gizli pencerede **Admin** (`admin@demo.local` / `Demo-Admin-2026`) girişi hazır olsun.
5. Canlı onay için **bekleyen ve plakası okunmuş** bir CAM-01 ihlali seçin (`TS 17 C 3932`). Adresini (`/violations/<id>`) not edin. **İhlaller**'de Kamera = CAM-01, İnceleme = Bekliyor süzgeciyle bulunur. **Seçimi demo verisinden yapın** (8 bekleyen okunmuş plaka var); canlı gelen ihlalde plakanın okunması garanti değildir: 12–13 FPS'te ~10 dakikada 45 ihlalden 8'i okundu, sekizi de doğru ve aynı motosiklet (`TS 17 C 3932`; yaklaşık her video döngüsünde bir, dakikada bir). Diğer plakaların çoğu okunamayacak kadar küçük.
6. Yedek ekran görüntülerini hazırlayın (aşağıda "Yedek plan").

**Kameralar:**
- **CAM-01:** RideSafe-400 test videosu `20221010143306_0060` (arkadan, 1440p, 60 sn döngü). Dakikada ~5 ihlal; ilk dakikalarda bildirim ~30–45 sn içinde geldi (Silent mod; bu videoyla Performans modunda ölçülmedi).
- **CAM-02:** HELMET Mandalay klipleri (yandan/önden, 10 FPS, 60 sn döngü). Dakikada ~20 ihlal; paketleme yetişmediği için bildirimleri dakikalarca gecikir (README "Bilinen kısıtlar").

## Akış

| # | Süre | Ekran | Ne gösterilir | Ne söylenir |
|---|---|---|---|---|
| 1 | 0:30 | Giriş | Operator ile giriş. Menüde yalnızca rolün sayfaları görünür. | Üç rol var: Admin, Operator, Auditor. Yetki hem menüde hem API'de kontrol edilir. |
| 2 | 1:00 | **Canlı Monitör** | CAM-01'i seçin: kutular, takip numaraları, kafa etiketleri (kasklı/kasksız). Sonra CAM-02. Sol altta "Canlı bağlantı". | Edge dizüstünde çalışıyor: YOLO26 + ByteTrack, kare başına ~40–50 ms. Görüntü sürekli kaydedilmez, yalnızca ihlal anı kanıt olur. |
| 3 | 0:45 | Bildirim | Canlı Monitör açıkken sağ altta bildirim gelir (CAM-01 veya CAM-02). | Karar tek kareden değil, 0,45 sn'lik pencereden: en az 3 kare ve yarısı kasksız olmalı. Kanıt paketi hazırlanır, backend'e gönderilir, panele anında düşer. |
| 4 | 1:15 | **İhlaller** → ihlal detayı | Hazırlıkta seçtiğiniz ihlali açın: işaretli görüntü, orijinal kare, plaka kırpması, 6 sn'lik klip, kişi sayısı, OCR okumaları, "Kanıt dosyaları ve bütünlük (SHA-256)" listesi. | Her dosyanın SHA-256 değeri edge'de hesaplanır ve backend kabul ederken yeniden hesaplar; kanıt görüntülemeleri audit log'a yazılır. |
| 5 | 1:00 | Görevli incelemesi (aynı sayfa) | OCR önerisi (`TS 17 C 3932`) alanda hazır gelir: kırpmayla karşılaştırıp **İhlali onayla**. Başka bir ihlalde **Plaka tespit edilemedi** veya **Reddet (ihlal değil)** düğmesini gösterin. | Hiçbir ihlal görevli onayı olmadan kesinleşmez. OCR yalnızca öneri verir; yanlış okuma oranını %0,16'ya indirmek için temkinli eşik seçildi. Plaka ülkesi kamera ayarıdır; burada Hindistan plakası okunuyor (yukarıdaki açıklama metni). |
| 6 | 0:30 | **Plaka Arama** | `TS 17` arayın: demo verisindeki onaylı ihlal ve 5. adımda onayladığınız çıkar. Video döngüde olduğu için aynı motosiklet birden çok kez görünür. | Arama yalnızca görevlinin onayladığı plakalarda yapılır, OCR önerisinde değil. |
| 7 | 0:45 | **İstatistikler** | Bugün: motosiklet sayısı, onaylı ihlal, inceleme bekleyen, OCR okuma ve kabul oranı; saatlere ve kameralara göre ihlal grafikleri. | Resmî sayı yalnızca onaylanmış ihlallerdir. Bekleyenler ayrı gösterilir. |
| 8 | 0:45 | Admin penceresi: ihlal detayı → **Audit Log** | Aynı ihlalde **Doğrula**: SHA-256 dosyadan yeniden hesaplanır. Sonra Audit Log'da az önceki onay, kanıt erişimi ve doğrulama kayıtları. | Audit log yalnızca eklemelidir: veritabanı tetikleyicisi güncelleme ve silmeyi engeller, uygulama kullanıcısının da bu yetkisi yok. Auditor rolü yalnızca İstatistikler ve Audit Log'u okur. | Audit log yalnızca eklemelidir: veritabanı tetikleyicisi güncelleme ve silmeyi engeller, uygulama kullanıcısının da bu yetkisi yok. |

Toplam ~6:30. Zaman kalırsa: Admin ile **Kameralar** sayfasında kameranın çevrimiçi durumu ve API anahtarı yenileme.

## Kapanış mesajları (30 sn)

- Sistem görevliye yardımcı olur, tek başına ceza kesmez. Testte ihlallerin yaklaşık üçte biri yakalanıyor ([ML_SUMMARY.md](reports/ML_SUMMARY.md)).
- Yanlış alarm ve yanlış plaka en aza indirilecek biçimde ayarlandı. Bedeli: plakaların yarısından fazlasını görevli giriyor.
- Gerçek Türk motosiklet plakasıyla uçtan uca ölçüm yapılamadı; plaka okuması için kamera yerleşimi (plaka ≥ ~90 px) belirleyici.

## Yedek plan

| Sorun | Belirti | Ne yapılır |
|---|---|---|
| Yeni bildirim gelmiyor | Canlı Monitör'de toast yok | Bildirim beklemeyin. **İhlaller** listesinde hazırlıkta birikenleri gösterin. CAM-02'nin bildirimleri kuyruk yüzünden geç gelir, bu beklenen bir durum. |
| Canlı görüntü donuk veya siyah | Kare değişmiyor | Doğrudan http://localhost:8001/stream/CAM-01.mjpg açın. O da donuksa `.demo\logs\edge-cam01.err.log` dosyasının sonuna bakın. Gerekirse `demo_stop.ps1` + `demo_start.ps1 -SkipBuild` (~2 dk); bu sırada diğer sayfalarla devam edin. |
| "Bağlantı yok" (sol alt) | Socket.IO bağlantısı koptu | Sayfayı yenileyin (F5). Backend kapandıysa edge paketleri `edge\outbox\` içinde bekler; backend açılınca kayıpsız gönderilir. Bunu dayanıklılık örneği olarak anlatın. |
| Klip oynamıyor | Video alanı boş / hata | Sayfayı yenileyin. Olmazsa işaretli görüntü ve plaka kırpmasıyla devam edin. Klip dosyası SHA-256 listesinde görünür. |
| Giriş olmuyor | "Hatalı e-posta veya parola" / çok deneme | Parolayı README tablosundan kopyalayın. 10 hatalı denemeden sonra 60 sn kilit var; diğer rolün penceresine geçin. |
| Bilgisayar yavaşladı | Görüntü takılıyor, FPS düşük | Ağır programları kapatın, güç modunu kontrol edin. Düzelmezse **yalnızca CAM-01 ile** yeniden başlatın (~1–2 dk): `powershell -ExecutionPolicy Bypass -File scripts\demo_restore.ps1 -Start -SingleCamera`. Temiz demo durumuna döner; o ana kadarki yeni ihlaller ve onaylar silinir. Korumak için: `demo_stop.ps1`, ardından `demo_start.ps1 -SkipBuild -SingleCamera`. CAM-02 bu modda çevrimdışı görünür; eski ihlalleri listede kalır. Ölçüldü (Silent modda bile, 10 dk): 12–13 FPS, bildirim ortanca 7 sn, en çok 24 sn, kuyruk birikmedi. |
| Veri bozuldu / yanlış işlem yapıldı | Yanlış onay, silinen ihlal, karışık istatistik | `scripts\demo_restore.ps1 -Start` ile temiz demo durumuna dönün (~1–2 dk). |
| Hiçbir şey çalışmıyor | Betik hata verdi | Önce `demo_restore.ps1 -Start` deneyin. Olmazsa prova sırasında alınmış **ekran görüntüleriyle** akışı anlatın (her adımın bir görüntüsü). Hata mesajı `.demo\logs\` altında. |

**Yedek ekran görüntüleri:** uçtan uca denemede her adımın görüntüsü `.demo\screens\` altına alındı (git dışı). Görüntülerde veri setlerindeki gerçek kişiler var; depoya eklenmez. Bu görüntüler bu klasör silinene kadar durur; isterseniz provada yenilerini alın.
