# Demo akışı (5–7 dakika)

Sistemi başlatma ve durdurma: [README "Sistemi nasıl çalıştırırım"](../README.md#sistemi-nasıl-çalıştırırım). Bilinen kısıtlar: [README "Bilinen kısıtlar"](../README.md#bilinen-kısıtlar).

## Demo verisi

Hazır demo durumu `demo_backup\` klasöründedir (README "Demo verisi, yedek ve geri yükleme"):
- 84 ihlal (CAM-01 82, CAM-02 2). İki video da bir kez oynatıldı; aynı geçiş iki kez kaydedilmedi.
- **CAM-02 sentetik videodur (karar 102):** iki ihlalin ikisinde de Türk plakası okundu: `34 KZ 4821` (klip 1) ve `41 HS 6245` (klip 6). İkisi de inceleme bekliyor; canlı onay ve Türk plakasıyla arama için kullanılır (Hazırlık 5). Eski Myanmar videosunun 19 CAM-02 ihlali soft delete edildi (sebep "CAM-02 videosu sentetik videoyla değiştirildi"; kayıtlar, kanıtlar ve audit log'daki 19 `VIOLATION_DELETED` kaydı saklanır).
- **CAM-01'de 6 farklı motosikletin plakasını OCR okudu** (`READ`; liste aşağıda).
- **1 onaylı:** `TS 17 C 3932`, OCR önerisi kabul edildi.
- **1 reddedilmiş:** `AP 28 DV 7786`. Plaka doğru, ama sürücü kasklı; sistem yandaki motorun kasksız kafasını bu motora yazmış. **Görevli onayının neden gerekli olduğunu gösteren örnek.**
- Kalan 82 ihlal inceleme kuyruğunda; 6'sının plakası okunmuş (CAM-01 4, CAM-02 2).

### Gözle kontrol edilen okumalar (2026-12-21)

Demo verisindeki **her** okunmuş plaka, kırpma ve klipteki kaynak kareyle karşılaştırıldı: yazı doğru mu, plaka ihlaldeki motora mı ait, ihlal gerçek mi.

| Saat | Plaka | İhlal kimliği | Yazı | Motor | İhlal | Not |
|---|---|---|---|---|---|---|
| 14:52:17 | `TS 07 EA 5128` | `eba93cd3` | Doğru | Doğru | Gerçek | Kişi sayısı 2 yazıyor, motorda 1 kişi var |
| 14:52:29 | `AP 28 DV 7786` | `bd829073` | Doğru | Doğru | **Yanlış alarm** | Sürücü kasklı; reddedildi |
| 14:52:49 | `AP 36 AS 3803` | `3d2490fd` | Doğru | Doğru | Gerçek | Kişi sayısı 1 yazıyor, motorda 2 kasksız kişi var |
| 14:55:13 | `TS 12 EM 3016` | `cfa17d23` | Doğru | Doğru | Gerçek | Kasket kask değil |
| 14:55:13 | `TS 13 EV 7263` | `6831ad3f` | Doğru | Doğru | Gerçek | Sürücü ve yolcu kasksız |
| 14:57:57 | `TS 17 C 3932` | `44f43aac` | Doğru | Doğru | Gerçek | Onaylandı |
| CAM-02 | `34 KZ 4821` | sentetik, klip 1 | Doğru | Doğru | Gerçek | Sürücü kasksız (2026-12-22) |
| CAM-02 | `41 HS 6245` | sentetik, klip 6 | Doğru | Doğru | Gerçek | Sürücü kasksız, güneş gözlüğü başında (2026-12-22) |

Okunmayan 76 ihlal bu kontrole dahil değildir; aralarında yanlış alarm olabilir.

**Plaka arama yalnızca görevlinin onayladığı plakalarda çalışır.** OCR önerisi aranmaz, onaysız ihlal aramada çıkmaz. `TS 17` araması onaylı ihlali bulur; `34 KZ 4821` sunumda onaylanınca `34 KZ` araması onu bulur.

## Canlı demo düğmesi (karar 100)

- Sistem **"Durdu"** durumunda açılır: video ve tespit kapalı, hazır demo verisi listede.
- **Canlı Monitör**'de yalnızca **Admin** **Canlı demoyu başlat** düğmesini görür. Basınca önceki demo turunun ihlalleri listeden kalkar, iki video da **baştan** başlar ve tespit açılır. 60 sn sonra demo kendiliğinden durur ve panelde "Demo bitti, yeniden başlatmak için düğmeye basın." yazar.
- Demo çalışırken basılırsa uygulama içinde bir onay penceresi açılır. **Yeniden başlat** denirse mevcut turun ihlalleri sıfırlanır ve videolar baştan başlar.
- Durum ve geri sayım bütün açık panellerde görünür; Operator düğmeyi görmez.
- **Hazır demo verisi hiç silinmez** (84 ihlal, onaylı ve reddedilmiş kayıtlar). Sıfırlama gerçek silme değildir: kayıtlar ve kanıtları saklanır, audit log'da `DEMO_START`, `DEMO_RESET`, `DEMO_RESTART`, `DEMO_AUTO_STOP` görünür. Önceki turdan sıfırlamadan sonra gelen paketler de gizlenir (`DEMO_LATE_DISCARD`).
- Bir turda iki kamerayla 15–25 ihlal geldi (denemede 22 ve 24); plakanın okunması garanti değildir, canlı onayı hazır veriden yapın (Hazırlık 5).
- **CAM-02 videosu turda bir kez oynar (32 sn) ve başa sarmaz;** sonra görüntü son karede (boş yol) kalır, tur 60 sn'de biter. CAM-01 tur boyunca oynar. `-AutoRun`'da iki video da eskisi gibi döngüdedir.
- Sentetik videoda bir turda 1–3 ihlal gelir; hangi motosikletlerin yakalandığı turdan tura biraz değişir (denemelerde `34 KZ 4821` + okunamayan bir plaka; bir başka turda `41 HS 6245` + `16 DF 9082`).
- İlk 60 sn'de CAM-01, birleşik videonun ilk sahnesini (`20221010143306`) gösterir; videolar her turda baştan başladığı için **aynı motosikletin bir tur içinde iki kez kaydedilmesi artık olmaz.**

## Demo videosu ve plakalar (sunumda söylenecek)

> Sistem Türk plakası için tasarlandı. Açık veri setlerinde Türk motosiklet videosu olmadığı için canlı gösterim Hindistan plakalarıyla yapılıyor.

- **Video seçilmiş sahnelerden oluşur:** CAM-01 videosu 8 RideSafe-400 videosunun birleşimidir (7 dk 40 sn); plakaların okunabilir göründüğü sahneler ve aralarına sakin sahneler seçildi. Sırası: `20221010143306`, `20211125112004`, `20220824153152` (0–24 sn), `20211109124006`, `20211125095136`, `20220824153551`, `20220824152853`, `20220824153152` (44–60 sn), `20211125111904`. `20220824153152`'nin 24–44. saniyeleri, kuyruk birikmesin diye çıkarıldı (dakikada ~50 ihlal). Demo verisi kısaltmadan önceki 8 dakikalık sürümle üretildi; `AP 28 DV 7786` bu yüzden canlı videoda görünmez. Buradaki okumalar OCR başarısının ölçümü değildir; ölçümler [ML_SUMMARY.md](reports/ML_SUMMARY.md) bölüm 4'te.
- **Model bu videoları eğitimde görmedi:** hepsi temiz veri bölmesinin (`ml/configs/ridesafe_split_v2.json`) **test** kümesinde.
- **Plaka ülkesi kamera ayarıdır (karar 96):** varsayılan Türkiye'dir. CAM-01 demoda Hindistan (`IN`), CAM-02 Türkiye (`TR`) olarak ayarlıdır; ayarı `scripts/demo_start.ps1` edge'e ve backend'e birlikte verir. OCR modeli ve eşikler iki ülkede aynıdır.
- **CAM-02 videosu yapay zekâyla üretildi (karar 102); sunumda bu söylenir.** Videonun sağ üstünde de "Sentetik video (yapay zekâ ile üretildi)" yazar. 6 kısa klip (`samples/adaylar/sentetik/`) düz birleştirildi: `samples/sentetik_birlesik.mp4`, 1920×1080, 25 FPS, 32 sn; klipler 0, 5, 10, 15, 22 ve 27. saniyede başlar (klip 4: 7 sn, iki motosiklet). Türk plakalı tek görüntü kaynağımız budur; Türk plakası okumasını ve plaka aramayı göstermek için kullanılır, başarı ölçümü değildir.
- **Sentetik testte 4 kasksız kişiden 2'si yakalandı** (TR ayarıyla bir geçiş, yanlış alarm yok, okunan plakaların hepsi doğru): klip 1 ve klip 6 yakalandı; klip 3'teki **yukarıdan görünen yolcu** (uzun saçlı, sürücü kasklı) ve klip 4'teki **şapkalı sürücü** (`16 DF 9082`) kaçtı. Kamera yukarıdan, yola bakıyor; modelin eğitildiği videolar arkadan ve yandan, yakın açıdan çekildi. Kaçırılanlar **kamera açısı farkının** örnekleridir: model yolcunun kafasını neredeyse hiç bulamıyor (en yüksek kasksız güveni 0,22), şapkayı bazı karelerde kasksız görüyor ama 0,45 sn'lik pencerede kural için yeterli değil. Klip 2 ve 5'teki kasklılara ihlal yazılmadı (doğru).
- **Klip 6'daki çift ihlal takip kopmasından kaynaklanır:** motosiklet uzaklaşırken takip numarası değişti ve aynı motosiklet iki ayrı ihlal oldu. Kutu boyu çok küçüldüğü için tekrar bastırma kuralı (karar 92) iki kaydı birleştirmedi. Aynı nedenle sistem 7 motosikleti 9 saydı. Her turda olmaz (hazır veriyi üreten geçişte tek ihlal oldu); olursa görevli ikinci kaydı reddeder.

## Hazırlık (sunumdan 15 dakika önce)

1. Bilgisayarı prize takın, güç modunu **Performans** yapın (Silent modda hız 4–9 FPS'e, bildirim gecikmesi dakikalara çıktı), VS Code ve tarayıcı dışındaki ağır programları kapatın; en az ~6 GB boş RAM ve C: diskinde ~10 GB boş yer olsun. **Performans modunda iki kamerayla en az 15 dakika prova yapın;** tıkanırsa sunumu `-SingleCamera` ile yapın (Yedek plan).
2. Temiz demo durumundan başlatın: `powershell -ExecutionPolicy Bypass -File scripts\demo_restore.ps1 -Start`. Betik "Demo is running." yazana kadar bekleyin (~1–2 dk). Sistem **"Durdu"** durumundadır. Demo verisini korumak istemiyorsanız yalnızca `scripts\demo_start.ps1` çalıştırın.
3. Provada Admin ile **Canlı demoyu başlat**'a bir kez basıp 60 sn'lik turu izleyin. Sunumdan hemen önce 2. adımı tekrarlayın (temiz veri, "Durdu").
4. Tarayıcıda http://localhost:5173 açın. Bir sekmede **Operator** (`operator@demo.local` / `Demo-Operator-2026`) girişi yapın. Gizli pencerede **Admin** (`admin@demo.local` / `Demo-Admin-2026`) girişi hazır olsun.
5. Canlı onay için **bekleyen ve plakası okunmuş** bir ihlal seçin. **Türk plakasıyla göstermek için:** CAM-02 `34 KZ 4821` (sentetik video; Kamera = CAM-02 süzgeciyle bulunur). CAM-01 seçeneği (önerilen: `TS 13 EV 7263`; plakası işaretli karede de görünür, kişi sayısı doğrudur). Adresini (`/violations/<id>`) not edin. **İhlaller**'de Kamera = CAM-01, İnceleme = Bekliyor süzgeciyle bulunur. **Seçimi demo verisinden yapın** (4 bekleyen okunmuş plaka var); canlı gelen ihlalde plakanın okunması garanti değildir. Yeni videonun canlı denemesinde (yalnızca CAM-01, Silent mod, bir tur) 42 ihlalden 3'ünün plakası okundu (`TS 07 EA 5128`, `TS 12 EM 3016`, `TS 13 EV 7263`); üçü de yazı ve motor olarak gözle doğrulandı. Canlı videodaki motosikletler demo verisindekilerle aynıdır.
6. Yedek ekran görüntülerini hazırlayın (aşağıda "Yedek plan").

**Kameralar** (düğmeyle her tur videoyu baştan 60 sn oynatır; aşağıdaki döngü davranışı `-AutoRun` içindir):
- **CAM-01:** 8 RideSafe-400 test videosunun birleşimi (arkadan, 1440p, 7 dk 40 sn). **Video bitince başa döner; aynı motosikletler 7 dk 40 sn sonra yeniden kaydedilir.** Gerçek kamerada görüntü tekrarlanmaz. Dakikada 1–12 ihlal; yoğun bölümde bildirim ~1–1,5 dk gecikebilir (Silent mod, yalnızca CAM-01: ortanca 49 sn, en çok 91 sn; ilk iki dakikada 8–13 sn). Performans modunda ölçülmedi.
- **CAM-02:** yapay zekâyla üretilmiş sentetik video (yukarıdan, 1080p, 25 FPS, 32 sn, Türk plakaları; karar 102). Düğmeyle her turda **bir kez** oynar; `-AutoRun`'da 32 sn'de bir başa döner ve aynı motosikletler yeniden kaydedilir.

## Akış

| # | Süre | Ekran | Ne gösterilir | Ne söylenir |
|---|---|---|---|---|
| 1 | 0:30 | Giriş | Operator ile giriş. Menüde yalnızca rolün sayfaları görünür. | Üç rol var: Admin, Operator, Auditor. Yetki hem menüde hem API'de kontrol edilir. |
| 2 | 1:00 | **Canlı Monitör** | Admin penceresinde **Canlı demoyu başlat**'a basın; Operator sekmesine dönün: panelde "Çalışıyor" ve geri sayım. CAM-01'i seçin: kutular, takip numaraları, kafa etiketleri (kasklı/kasksız). Sonra CAM-02. Sol altta "Canlı bağlantı". Tur 60 sn sonra kendiliğinden durur; gerekirse yeniden basın. | Edge dizüstünde çalışıyor: YOLO26 + ByteTrack, kare başına ~40–50 ms. Görüntü sürekli kaydedilmez, yalnızca ihlal anı kanıt olur. |
| 3 | 0:45 | Bildirim | Canlı Monitör açıkken sağ altta bildirim gelir (CAM-01 veya CAM-02). | Karar tek kareden değil, 0,45 sn'lik pencereden: en az 3 kare ve yarısı kasksız olmalı. Kanıt paketi hazırlanır, backend'e gönderilir, panele anında düşer. |
| 4 | 1:15 | **İhlaller** → ihlal detayı | Hazırlıkta seçtiğiniz ihlali açın: işaretli görüntü, orijinal kare, plaka kırpması, 6 sn'lik klip, kişi sayısı, OCR okumaları, "Kanıt dosyaları ve bütünlük (SHA-256)" listesi. | Her dosyanın SHA-256 değeri edge'de hesaplanır ve backend kabul ederken yeniden hesaplar; kanıt görüntülemeleri audit log'a yazılır. |
| 5 | 1:00 | Görevli incelemesi (aynı sayfa) | OCR önerisi (`34 KZ 4821` ya da `TS 13 EV 7263`) alanda hazır gelir: kırpmayla karşılaştırıp **İhlali onayla**. Başka bir ihlalde **Plaka tespit edilemedi** veya **Reddet (ihlal değil)** düğmesini gösterin. Reddedilmiş `AP 28 DV 7786` kaydını açıp nedenini anlatın. Canlı turdan bir ihlali incelediyseniz **Canlı Monitör**'e dönünce kart "Bekleyen"den çıkar; **Onaylanan** / **Plaka tespit edilemedi** / **Reddedilen** sekmesinde durum etiketiyle görünür (karar 101). | Hiçbir ihlal görevli onayı olmadan kesinleşmez. OCR yalnızca öneri verir; yanlış okuma oranını %0,16'ya indirmek için temkinli eşik seçildi. Plaka ülkesi kamera ayarıdır; CAM-01'de Hindistan, CAM-02'de (sentetik video, yapay zekâyla üretildi) Türk plakası okunuyor. |
| 6 | 0:30 | **Plaka Arama** | `TS 17` arayın: demo verisindeki onaylı ihlal çıkar. 5. adımda onayladığınız plakayı arayın (`34 KZ` ya da `TS 13`). | Arama yalnızca görevlinin onayladığı plakalarda yapılır, OCR önerisinde değil. |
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
| Demo düğmesi çalışmıyor | Basınca hata, durum "Durdu"da kalıyor ya da görüntü gelmiyor | `demo_stop.ps1`, ardından **düğmesiz** başlatın: `powershell -ExecutionPolicy Bypass -File scripts\demo_restore.ps1 -Start -AutoRun` (~1–2 dk). Video ve tespit hemen, eskisi gibi döngüde başlar; panelde "Durdu" yazar ama görüntü akar. Düğmeye basmayın: basılırsa 60 sn'lik tur başlar ve sonunda sistem durur. Tek kamera: `-AutoRun -SingleCamera`. Denendi: 20/20 adım geçti. |
| Demo tur ortasında bitti | "Demo bitti" | Beklenen: tur 60 sn. Admin penceresinde yeniden basın (önceki turun ihlalleri kalkar; hazır veri kalır). |
| Yeni bildirim gelmiyor | Canlı Monitör'de toast yok | Bildirim beklemeyin. **İhlaller** listesinde hazırlıkta birikenleri gösterin. CAM-02'de sentetik video turda bir kez oynar; 32 sn'den sonra CAM-02'den bildirim gelmez. |
| Canlı görüntü donuk veya siyah | Kare değişmiyor | Doğrudan http://localhost:8001/stream/CAM-01.mjpg açın. O da donuksa `.demo\logs\edge-cam01.err.log` dosyasının sonuna bakın. Demo "Durdu" iken bu normaldir (video kapalı; logda "cannot open stream" görünür): düğmeye basın. Demo çalışırken logda "cannot open stream" tekrarlanıyorsa video yayını kopmuştur ve kendiliğinden gelmez; bu durumda `demo_stop.ps1` + `demo_start.ps1 -SkipBuild` gerekir (~2 dk); bu sırada diğer sayfalarla devam edin. |
| "Bağlantı yok" (sol alt) | Socket.IO bağlantısı koptu | Sayfayı yenileyin (F5). Backend kapandıysa edge paketleri `edge\outbox\` içinde bekler; backend açılınca kayıpsız gönderilir. Bunu dayanıklılık örneği olarak anlatın. |
| Klip oynamıyor | Video alanı boş / hata | Sayfayı yenileyin. Olmazsa işaretli görüntü ve plaka kırpmasıyla devam edin. Klip dosyası SHA-256 listesinde görünür. |
| Giriş olmuyor | "Hatalı e-posta veya parola" / çok deneme | Parolayı README tablosundan kopyalayın. 10 hatalı denemeden sonra 60 sn kilit var; diğer rolün penceresine geçin. |
| Bilgisayar yavaşladı | Görüntü takılıyor, FPS düşük | Ağır programları kapatın, güç modunu kontrol edin. Düzelmezse **yalnızca CAM-01 ile** yeniden başlatın (~1–2 dk): `powershell -ExecutionPolicy Bypass -File scripts\demo_restore.ps1 -Start -SingleCamera`. Temiz demo durumuna döner; o ana kadarki yeni ihlaller ve onaylar silinir. Korumak için: `demo_stop.ps1`, ardından `demo_start.ps1 -SkipBuild -SingleCamera`. CAM-02 bu modda çevrimdışı görünür; eski ihlalleri listede kalır. Demo düğmesi yalnızca CAM-01'i yönetir (denendi: 18/18 adım geçti). Ölçüldü (Silent mod, bu videoyla bir tur): çoğunlukla 12–13 FPS, bildirim ortanca 49 sn, en çok 91 sn; tur sonunda kuyruk boştu. **Silent modda iki kamera ~5 dakikada tıkandı** (1–4 FPS, CAM-01 yayını koptu). |
| Veri bozuldu / yanlış işlem yapıldı | Yanlış onay, silinen ihlal, karışık istatistik | `scripts\demo_restore.ps1 -Start` ile temiz demo durumuna dönün (~1–2 dk). |
| Hiçbir şey çalışmıyor | Betik hata verdi | Önce `demo_restore.ps1 -Start` deneyin. Olmazsa prova sırasında alınmış **ekran görüntüleriyle** akışı anlatın (her adımın bir görüntüsü). Hata mesajı `.demo\logs\` altında. |

**Yedek ekran görüntüleri:** uçtan uca denemede her adımın görüntüsü `.demo\screens\` altına alındı (git dışı). Görüntülerde veri setlerindeki gerçek kişiler var; depoya eklenmez. Bu görüntüler bu klasör silinene kadar durur; isterseniz provada yenilerini alın.
