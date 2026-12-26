# Yaşam sürekliliği

## Amaç

İzleyici karakterin hayatını kesintisiz görür. Yapay zekâ her gün o karaktere özel bir plan yazar. Kapı, saati veya kişiliği sıkı kuralla denetlemez. Plan gecikirse hayat durmaz; eski gün yeni gün gibi de oynamaz.

Bugün olan şudur: Haldun günlerdir 18:50’de yatıyor. Yeni kapı yatışı kişilik penceresine bağlıyor; Haldun için bu pencere yaklaşık 20:44–23:44. Model yaşanan hayata yakın erken yatış yazıyor, kapı planı geri çeviriyor. Bugünün planı oluşmuyor. Güncellemeden sonra eski gün yedek olmadığı için ekranda bekleme yazısı duruyor.

## İstek

- Sıkı saat, öğün sayısı, banyo sayısı, toplam süre veya kişilik penceresi planı düşürmez.
- Yapay zekâ planı karaktere göre özel hazırlar: kişilik, yaş, iş, para, hava, sağlık, ilişkiler, dünkü hayat.
- Kullanıcı planın hazırlandığını görmez. Hayat o an yaşanıyor gibi akar.
- Sahte şablon gün yazılmaz. Dünün birebir kopyası yeni gün sayılmaz.

## Kararlar

### Yapay zekâ ne seçer

Yatış, uyanış, günün sırası, iş, yemek, bakım, hobi, dışarı, sosyal ve notlar yapay zekâdadır. Kişilik ritmi, hava, ekonomi ve digest isteme metninde ipucu olarak durur. İpucu red nedeni değildir.

Haldun 18:50’de yatmayı seçerse plan kabul edilir. 22:10 seçerse o da kabul edilir. Host saati düzeltmez.

### Kapı neye bakar

Kapı yalnız planın yaşanıp yaşanamayacağına bakar:

- Yazı okunur, gün ve karakter bellidir.
- İşler katalogdadır; cihazda olmayan hareket yoktur.
- Bir blok tek odadadır; bloklar üst üste binmez; saat günün içindedir.
- Dışarı bloğu yer ve dışarı işiyle uyumludur.

Kapı şunlarla planı düşürmez: kişilik yatış/uyanış aralığı, 18:00–23:59 zorunluluğu, en az iki öğün, en az bir banyo, toplam 480–1080 dakika, 18–26 blok hedefi, öğün veya banyo süresi tavanı. Bunlar isteme metninde öneri olarak kalabilir; red maddesi olmaz.

Günün sonunda uyku bloğu yapısal olarak istenir ki gece bitsin. Uyku saati yapay zekânındır.

Aynı atom dizisinin son günlerin kopyası olması yeni gün sayılmaz. Bu, saati kilitlemek değil, 16 Aralık’ın tekrarını kesmektir.

### Plan ne zaman yazılır

Ertesi günün planı, bugün hâlâ akarken akşamdan yazılır. Akşam, o günün kabul edilmiş planındaki yatış başladıktan sonradır. Gece yarısı yeni gün, hazır plan varsa onunla açılır; sabah uykusu o planın uyanışına kadar sürer.

Plan yoksa üretim denemesi sürer. Kota, ağ ve ödeme hatası içerik reddi sayılmaz. Sahte plan yazılmaz.

### Plan yokken hayat

Eski günün işi, yürüyüşü, şarkısı ve yemeği yeni gün gibi oynatılmaz.

Bağ, kişilik saati değil, son yaşanan gecedir. Dün kabul edilmiş yatış sürer. Uyanış, dünkü kabul edilmiş plandaki uyanış saatidir; bu, dünün gündüzünü kopyalamak değil, bitmemiş geceyi tamamlamaktır. Hiç yaşanmış gece yoksa host yeni yatış veya uyanış saati yazmaz; karakter o anki halinde kalır ve plan hemen üretilir. Uyanıştan sonra plan hâlâ yoksa karakter evde uyanık kalır. İhtiyaçlar akar. Tuvalet ve açlık beden kesicisi çalışır. Kira vadesi gelince ödenir.

Plan yokken sürenler: evcil bakımı, kapıdaki teslimatı almak, ilaç, hastalık ve ruh halinin takvim ilerlemesi.

Plan yokken yazılmayanlar: yeni iş günü, yeni gezinme, yeni yazışma üretimi, yeni paylaşım, öğün planı, yeni sipariş, yatırım. Bunlar plan gelince o andan başlar. Kaçmış blok geri yazılmaz. Geçmiş günlük yeniden yazılmaz.

Uyku muhasebesi, geceyi kapatan kabul edilmiş yatış ve onu izleyen uyanıştan bir kez yazılır. Plan geç geldi diye gece silinmez.

### Görünüm

Web ve cihaz “Bugünün planı bekleniyor” göstermez. Plan yokken gece ise uyku ve yatak görünür. Uyanmışsa evdeki o anki hal görünür. İhtiyaç çubukları gerçek değeri gösterir.

Cihaz plan yokken boş bekleyiş pozu yerine aynı sürekliliği oynar: uyku veya ev. Eski günün tam planı cihaza yeni gün diye gitmez. Cihaza yükleme ayrı açık istek ister.

### Bugünün canlısı

Bu tasarım kabul edilip uygulandıktan sonra 26 Aralık için plan yeniden üretilir. Kabul edilen plan o andan sonrasını oynatır. Sabah kaçmış işler geri yazılmaz. Gece uykusu günlükte durur.

## Kapsam dışı

- Commit ve push: ayrı açık istek.
- İş sayfası, konuşmacı adı, evcil türü gibi önceki listedeki görünüm işleri.
- Kişiliği veya saati hostun yeniden yazması.

Canlı hub’a alma bu işte açıkça istendi. Cihaz sürekliliği yazılımda değişir; karta yazma, cihaz kodu değiştiyse aynı canlı istek kapsamında yapılır.

## Yaklaşımlar

1. Kapıyı gevşetmek. Plan kolay geçer, günler kopyalanır. Seçilmedi.
2. Yalnız isteme metnini düzeltmek. Kabul artabilir; gece boşluğu ve sıkı kapı kalır. Seçilmedi.
3. Kişilik saatini tek sıkı kaynak yapmak. Plan kabulü düzelebilir; karar yapay zekâdan çıkar. Kullanıcı sıkı yapı istemedi. Seçilmedi.
4. Yapay zekâ karaktere özel plan yazar; kapı yalnız yaşanabilirliğe bakar; hayat plan gecikince de sürer. Seçildi.

## Benim kararlarım

- Ertesi gün planı, o günün yatışı başladıktan sonra yazılır.
- Plan yokken uyanış, dünkü kabul edilmiş uyanış saatidir.
- Hiç yaşanmış gece yoksa host saat uydurmaz; o anki hal sürer.
- Plan yokken evcil, kapı teslimi, ilaç, hastalık ve ruh hali sürer; yatırım ve yeni sipariş planı bekler.
- Kopya gün reddi kalır; eşik mevcut klon kapısıdır.
- Öğün, banyo, süre ve blok sayısı isteme metninde öneri kalır, red olmaz.
- Canlı 26 Aralık planı, kod hazır olduktan sonra ayrıca üretilir; geçmiş satırlar durur.

## Bırakılanlar

Deneme aralığı, akşam üretiminin tam dakikası ve cihazdaki uyku/ev pozunun adı uygulayıcıya bırakılır. Uydurma ajanda bırakılmaz.
