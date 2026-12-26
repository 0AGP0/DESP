# Gün planı kilidi

## Amaç

17 Aralık 2026’dan beri Haldun ve Refik için yeni gün planı kabul edilmiyor. Canlı hayat son onaylı 16 Aralık planını yeni gün gibi oynatıyor. İzleyici aynı saatleri, aynı yağmur yürüyüşünü ve aynı şarkıyı görüyor.

Bu iş, her gün o güne ait ayrıntılı bir plan üretilene kadar dener. Plan yokken eski gün yeni gün gibi yazılmaz. Kurallar gevşetilmez. Sahte plan yazılmaz.

## Kararlar

- Klon kapısı, yatış penceresi ve kişilik yatış/uyanış aralığı aynı kalır.
- Model geçerli plan yazana kadar deneme sürer. Altı turdan sonra vazgeçilmez.
- Ödeme, kota ve ağ hatası içerik reddi sayılmaz; deneme hakkı yanmaz.
- Plan yokken karakter evde bekler.
- Plan yokken duranlar: günlük olayları, iş ücreti, yemek, sipariş, lüks, gezinme, yazışma, paylaşım, evcil bakımı, ilaç, danışmanlık, yatırım, eşya kullanımı ve satış.
- İhtiyaçlar, uyku borcu ve hastalık ilerlemesi plan gelene kadar donar.
- Kira vadesi takvimde kalır. Plan gecikmesi kirayı silmez. Vade gelince ödeme yapılır; bu satır günlükte görünür. Bu, bekleme günlüğünün tek istisnasıdır.
- Saat 1’e 1 akar. Plan gün ortasında gelirse kaçmış bloklar geri yazılmaz; plan o andan sonrasını oynatır.
- Plan gelince o günün uyku muhasebesi bir kez, yeni plandan yazılır. Eski planın yatışı kullanılmaz.
- Plan gelince müzik, günlük menü, gezinme ve eşya siparişi başlar. Saati geçmiş blok için geçmiş saatli günlük satırı yazılmaz. Henüz gelmemiş blokların paketleri üretilir. Alışveriş dakikası geçmişse sipariş, planın geldiği dakikada aynı gün bir kez denenir.
- Geçmiş günlük yeniden yazılmaz.
- Cihaz yazılımı da plan yokken son kayıtlı günü yeni gün gibi oynatmaz; evde bekler. Hub kapalıyken veya cihaz yeniden açılınca da eski gün yeni gün gibi başlamaz. Cihaza yükleme ayrı açık istek ister.
- Canlı sunucuya alma bu işin parçası değil.

## Kapsam dışı

İş sayfası, günlükte konuşmacı adı, evcil türü, yemek sırası, haber çelişkisi, uyku ve dışarı parlaklığı, dışarı intent uyuşmazlığı. Bunlar sonraki dalga.

## Bugün nasıl kırılıyor

- Plan iki denemede düşüyor: benzerlik, yatış aralığı, bozuk JSON, ödeme hatası.
- Kuyruk en fazla altı tur deniyor, sonra `failed` oluyor.
- Plan yokken yürütücü son onaylı planı oynatıyor.
- Müzik, gezinme ve sipariş yalnız gün başında yeni plan yazıldıysa üretiliyor.
- Sonradan plan gelse bile uyku ve tarihçe yazılıyor; müzik, gezinme ve sipariş o gün çoğu zaman hiç başlamıyor.
- Cihaz senkronu bugünün planı yoksa son onaylı planı gönderiyor. Açılışta da son kayıtlı plan yükleniyor.

## Beklenen görünüm

Plan yokken web üstte beklediğini söyler, oda evde kalır, günlükte o güne ait yeni yaşam satırı olmaz. Kira günüyse yalnız kira satırı düşer. Plan gelince gün o andan itibaren ayrıntılı akar.

Cihazda karakter evde durur. Eski günün yürüyüşü ve odaları yeni gün gibi oynamaz.

## Yaklaşımlar

1. Kuralları gevşetmek. Plan kolay geçer, günler yine benzer. Seçilmedi.
2. Üretimi düzeltmek ve plan yokken eski günü yeni gün gibi oynatmamak. Seçildi.
3. Plan yoksa tüm hayatı ve kirayı durdurmak. Seçilmedi; karakter evde bekler, kira takvimde kalır.

## Benim kararlarım

- Cihaz kaynak kodu bu işte değişir; yükleme ayrı kalır.
- Kira ödemesi plan beklemesinde de yapılır.
- Uyku borcu ve hastalık, ihtiyaçlarla birlikte donar.
- Geç planda geçmiş saatli paket satırı yazılmaz; kalan günün paketleri üretilir.

## Bırakılanlar

Deneme aralığı, bekleme metninin tam cümlesi ve cihazdaki bekleme pozunun adı uygulayıcıya bırakılır. Metin Türkçe ve kısa olur. Sahte ajanda, şablon gün ve eski notun bugüne kopyalanması bırakılmaz.
