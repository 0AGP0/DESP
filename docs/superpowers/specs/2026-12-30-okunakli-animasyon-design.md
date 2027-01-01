# Okunaklı OLED animasyonları

## Amaç

Karakter tipi aynı kalır. OLED’de yapılan iş, gövde pozundan okunur. Bugün birçok mekanik aynı animasyonu paylaşır; paylaşım bazen işe uymaz.

## İstek

- Karakter: 20×24, 1-bit, siyah zemin, beyaz silüet, yüz yok, kıyafet detayı yok.
- Animasyonlar daha okunaklı olur.
- Aynı animasyon, görünüşü farklı işlere yetmez.
- 55 etkinliğe 55 ayrı sheet yok. 20×24’te ayırt edilemeyen işler aynı aileyi paylaşır.

## Bugün

Kaynak: `include/agent_sprites.h`, `src/room_view.cpp`, `src/verbs.cpp`, `data/catalog_v1.json`.

Canlı poz seçimi kabaca şöyledir:

- Ayakta bekleme / yürüme: `idle`, `walk`
- Kanepe ve yatak kenarı: `sit-front` (+ elde telefon / kitap / yemek)
- Masa: `sit-type` veya `eat-desk`
- Tuvalet: `sit-compact`
- Uyku ve kestirme: `lie`
- Lavabo işleri: `wash`
- Pencere ve egzersiz: `Look`, gövde `idle`
- Diğer ayakta işler, kapı, teslimat: `use`
- Duş: karakter yok, su efekti
- `use-up` dosyada durur, çizilmez

Oturma sheet’lerinde dosyada 4 kare vardır; canlı oyun yalnız 0 ve 1’i nefes olarak oynatır.

## Yaklaşımlar

1. Mevcut 10 sheet’i netleştirmek. Paylaşım kalır. İstenen okunurluk gelmez.
2. Görünüşü farklı işlere ayrı animasyon ailesi. Seçilen yol.
3. Her etkinliğe ayrı animasyon. Çoğu kare kopya olur, OLED’de fark okunmaz.

## Karakter ve çizim kuralları

- Boyut, 1-bit silüet ve yüzsüzlük değişmez.
- Eldeki cisim (telefon, kitap, yemek, kutu) yardımcı işarettir. İş, cisim olmasa da gövdeden okunmalıdır.
- Cisim pikselleri sheet’e gömülmez. Bugünkü gibi gövde ayrı, cisim ayrı çizilir. Böylece aynı telefon bloğu iki kez binmez. Kahve fincanı da eldeki cisimdir; gövde yudumu okutur.
- Yeni kareler LibreSprite’ta çizilir. Kullanıcı her aileyi görüp onaylar.
- Onay yüzeyi: LibreSprite’taki canlı sheet, yanında büyütülmüş yatay PNG. İlk turda bakış ile egzersiz yan yana durur. Oda içi OLED yerleşimi firmware turuna kalır.
- İlk tur yalnız bir sorunlu gruptur. Onaydan sonra yayılır.
- Firmware’e yazma ve karta yükleme bu tasarımın ilk turunda yoktur. Ayrı açık istek gerekir.
- Odalar, eşya bitmap’leri ve web takip yüzeyi değişmez.

## Animasyon aileleri

Mevcut aileler netleşir. Yeni aile yalnız silüette okunan fark için açılır.

| Aile | Ne okunur | Paylaşan etkinlikler |
|---|---|---|
| Ayakta bekleme | boşta duruş, nefes | serbest dolaşma |
| Yürüme | adım | oda içi yürüyüş, kapıya gidiş |
| Kanepe dinlenme | önden otur, boş el | dinlen, müzik |
| Dizi izleme | önden otur, bakış televizyona | dizi |
| Telefon | otur, telefon elde, baş eğik | tel sohbet, kaydırma, turnuva, bilmece; yatakta telefon, sudoku, günlük, fotoğraf arşivi, ortak öykü |
| Kitap | otur, kitap kucakta | kitap; yatakta okuma; masada ders |
| Yatak kenarı müzik / nefes | yatak kenarında oturuş; kanepe dinlenmesinden bacak ve sırt ile ayrılır | yatakta müzik, nefes |
| Masada yazma | yan otur, eller masada | bilgisayar, posta, ürün bakma, hikâye yazma |
| Masada çizim | yan otur, bir el kâğıtta | çizim |
| Göz molası | masada otur, eller yazmaz, baş kalkık | göz molası |
| Masada yemek | yan otur, el ağızda | masada ye |
| Kanepe atıştırma | önden otur, el ağızda | atıştır |
| Tuvalet | kompakt oturuş | tuvalet |
| Uzanma | yatay nefes | uyu, kestir |
| El yıkama | lavaboda iki el | yıka |
| Diş fırçalama | lavabo, el ağıza | diş fırçala |
| Yüz bakımı | lavabo, eller yüzde | cilt bakım |
| Tırnak | lavabo, baş ve eller aşağıda | tırnak kes |
| Lavabo silme | lavaboya eğil, silme kolu | lavabo temizle |
| Pencere bakışı | ayakta, baş cama | pencere, cam |
| Egzersiz | ayakta, kol ve bacak hareketi | egzersiz |
| Giyinme | dolap önü, kollar hareketli | giyin |
| Dolap | dolaba uzanma / karıştırma | dolap, gardırop ayıkla |
| Kahve | ayakta yudum; fincan ayrı cisim olarak biner | kahve |
| Silme / toplama | eğil, sil veya topla | sehpa sil, yatak topla, masa topla |
| Lamba / komodin / sehpa | kısa ayakta kullanma | lamba, komodin, sehpa |
| Kapı | kapıya uzanma | oda kapıları, hol kapıları |
| Teslimat | dış kapıda paket alma | teslimat |
| Dışarı | dış kapıda bekleme / çıkış | dışarı |
| Duş | karakter yok, su | duş |
| Oda geçişi | yürü + kapı | salona, banyoya, yatağa, hole |

Aynı aile içindeki etkinlikler 20×24’te aynı iş gibi durur. Sudoku ile fotoğraf arşivi ikisi de telefona bakmaktır.

Kapı, teslimat ve dışarı ayrı aile olarak başlar. Yan yana bakışta ayırt edilemezlerse kullanıcı onayıyla birleşir.

Kimlik eşlemesi `data/catalog_v1.json` içindeki `id` alanıdır. Aile tablosundaki Türkçe adlar bu kimliklere bağlanır; çizim yayılmadan önce 55 satırlık liste kontrol edilir.

`use-up` giyinme ailesinin adayıdır; canlı çizim onu bugün seçmez. Yeni giyinme sheet’i onaylanırsa firmware onu veya yeni diziyi kullanır.

## İlk çizim turu

LibreSprite’ta ilk grup: **pencere bakışı** ve **egzersiz**.

Neden: ikisi de bugün ayakta bekleme gövdesini kullanır. Cam bakmak ile egzersiz aynı duruşta okunmaz. Kullanıcı iki sheet’i yan yana görür.

Her sheet 20×24 hücre, yatay kareler, 1-bit. Egzersiz en az 4 kare. Bakış en az 4 kare; baş veya gövde cama dönük durur, idle nefesi kopyalanmaz.

Kullanıcı bu iki sheet’i onaylamadan diğer ailelere geçilmez.

## Sonraki turlar

Onay sırası, en çok yanıltan paylaşımdan başlar:

1. Pencere bakışı, egzersiz
2. Lavabo ailesi: yıka, diş, cilt, tırnak, lavabo sil
3. Ayakta işler: giyin, dolap, kahve, silme/toplama, kapı
4. Oturma: dinlenme, dizi, telefon, kitap, göz molası, çizim
5. Mevcut idle, walk, yemek, tuvalet, uzanma sheet’lerinin netleşmesi

## Firmware (sonra)

Poz seçimi etkinlik kimliğine veya aileye bağlanır. Yalnız oda noktasına bakmak yetmez: aynı pencerede bakış ile egzersiz ayrılır, aynı lavaboda diş ile yıkama ayrılır.

Oturma oynatması, onaylanan kare sayısının tamamını kullanır. Bugünkü “yalnız ilk 2 kare” kuralı yeni sheet’lerde varsayılan değildir.

Kalp atışı poz adı yeni aileleri taşıyacak kadar genişler. Hub sözleşmesi gerekirse ayrıca yazılır.

Karta yükleme yok.

## Kapsam dışı

- Karakter tipini değiştirmek
- Oda sanatını yenilemek
- Web’de OLED sahnesini tekrar etmek
- 55 benzersiz animasyon
- Bu turda firmware veya flash

## Yapımcı kararları

- Cisim overlay olarak kalır.
- Onay LibreSprite + PNG iledir.
- Kapı / teslimat / dışarı önce ayrı çizilir, okunmazsa birleşir.
- 55 kimlik listesi çizim yayılmadan yazılır.

## Kabul

- Karakter hâlâ 20×24 yüzsüz silüet.
- İlk turda bakış ile egzersiz LibreSprite’ta ayrı sheet olarak durur ve kullanıcı onaylar.
- Sonraki her aile, paylaştığı eski animasyondan gövdeyle ayrılır.
- Cihaz kodu, kullanıcı istemeden değişmez.
