# DESP meslek ve çalışma hayatı

**Durum** · 1 Ocak 2027. Geçiş ve testler bölüm 10’da. Sayısal örnekler denge denemeleri içindir.

## 1. Ana karar

Kariyer bir karakterin yaşam boyu taşıdığı beceriler, verdiği sözler ve yaşadığı sonuçlardan oluşur. İşveren, görev ve çalışma yeri değişebilir. Karakter işini kaybettiğinde daha önce öğrendiklerini korur.

Aynı hayata üç açıdan bakarız.

- **Karakter** ne yapacağına karar verir. Fazla mesaiyi reddedebilir, iş arayabilir, bir projeye zaman ayırabilir.
- **Dünya motoru** gerçek zamanı, uygun teklifleri, işin hangi kısmının yapıldığını, kazanılan ücreti ve sonuçlarını hesaplar.
- **İzleyici** karakterin yaşadıklarını görür. Kullanıcıya vardiya seçtiren ya da işe gönderen bir kontrol eklenmez.

Mevcut Python hub, dünyayı yöneten tek süreç olarak kalır. Yedi kişilik bir dünya için ayrı servis, iş kuyruğu veya ikinci bir veritabanı gerekmez. [Ürün özeti](PRODUCT_VISION.md) ve [ürün mimarisi](ARCHITECTURE_PRODUCT.md) ile uyumlu olarak dünya gerçek zamanda ilerler. Sosyal görüşmeler çevrimiçidir. Cihaz açık olmasa da hayat devam eder.

## 2. Tek bir meslek türü alanının yerine bağımsız boyutlar

| Boyut | Örnek değerler | Neyi belirler? |
|---|---|---|
| Meslek ve alan | Ses restorasyonu, kartografya, moderasyon | Görevlerin içeriği ve kullanılan beceriler |
| Çalışma ilişkisi | İşveren, bağımsız müşteri, kendi işletmesi | Gelirin kaynağı ve işin sona erme koşulları |
| Yer | Ev, işyeri, saha | Ulaşım, bulunulan yer, cihaz gösterimi |
| Zaman | Sabit vardiya, esnek çalışma, teslim tarihi | Taahhüt, gecikme ve izin |
| Ödeme | Saatlik, dönemlik maaş, teslim başına, işletme kârı | Hangi olayın ne kadar gelir doğurduğu |
| Yaşam durumu | Öğrenci, iş arıyor, ara verdi, emekli | Uygun fırsatlar, zaman ve gelir kısıtları |

Hibrit çalışma, aynı sözleşmenin farklı günlerde farklı yerler belirlemesidir. Öğrenci yarı zamanlı çalışabilir. Bir işi olan karakter başka iş arayabilir. İş önceliği, son teslimi yaklaşan proje ile o anki sağlık, kira baskısı ve dinlenme ihtiyacına göre değişebilir.

**Açık içerik, sınırlı kurallar.** Yapay zekâ meslek, kurum, uzmanlık, görev ve doğal anlatımı yazar. Motor geçerli çalışma biçimlerini ve sayısal sınırları bilir. Yeni bir meslek eklemek için kodda meslek adına göre dallanma yapılmaz.

## 3. Saklanan durum ve sorumluluklar

Kalıcı kaynak mevcut `world.json` içindeki karakterdir. Yeni alanlar `agents[aid].career_v2` altında tutulur. `cast.json` kimlik ve sahiplikte kalır. Ortak fırsatlar yalnızca gerektiğinde `world.json` içindeki `labor_market` alanına yazılır.

| Kayıt | Başlıca alanlar | Değiştiren |
|---|---|---|
| Profil | Eğitim, alan deneyimi, beceriler, tercih edilen saatler, geçmiş işler | Doğum ve gerçekten yaşanmış kariyer olayları |
| Sözleşme | Kalıcı kimlik, sürüm, kurum, rol, başlangıç, bitiş, ücret koşulları, kademe, izin | Teklif kabulü, terfi, koşul değişimi veya ayrılış |
| Yükümlülük | Vardiya veya teslim kimliği, zaman aralığı, yer, mola, gereken iş, durum | Takvim ve karakterin kabul ettiği kararlar |
| İş kaydı | Yükümlülük, sözleşme sürümü, gerçekleşen süre, çıktı, koşullar, performans | Yalnızca yaşanan zamanın işlenmesi |
| Hakediş | Olay kimliği, miktar, oluşma ve ödeme zamanı, ödenme durumu | Gelir hesabı ve mevcut ekonomi defteri |
| Fırsat | İlan, uygunluk, son başvuru, koşullar, başvuru sonucu | Dünya ve karakter kararı |
| Geçmiş | Olay kimliği, gün, dakika, tür, kısa açıklama, ilgili kayıtlar | Kesinleşen değişiklikler |

İlk sürümde bir ana sözleşme ve onun görevleri yeterli. Veri modeli birden fazla sözleşmeyi destekler. Eşzamanlı işler açılmadan önce tüm işlerde ortak süre sınırı ve çakışma denetimi çalışmalıdır. Profildeki öğrenci veya iş arama bilgisi sözleşmenin yerine geçmez.

### Örnek sözleşme

Bu örnek canlı karakterlerin sözleşmesini değiştirmez. Başlangıç tarihi vardiyanın başladığı yerel gündür. Dakikalar yarı açık aralıklarla hesaplanır.

```json
{
  "schema_version": 2,
  "contract_id": "job-17",
  "revision": 1,
  "role": "Ses restorasyonu",
  "rank": "Kayıt teknisyeni",
  "relationship": "employee",
  "schedule": {
    "time_zone": "Europe/Istanbul",
    "weekdays_iso": [1, 2, 3, 4, 5],
    "start": "22:00",
    "end": "02:00",
    "end_day_offset": 1,
    "holiday_policy": "off"
  },
  "locations": ["home"],
  "pay": {"basis": "hourly", "base_kurus": 40000, "night_bonus_bps": 1500},
  "skills": ["ses temizleme", "arşivleme"]
}
```

## 4. Karakterin işe girişi ve çeşitlilik

1. Doğumda kişilikle birlikte kısa bir eğitim ve meslek geçmişi önerilir. Geçmiş, biyografik başlangıç bilgisidir. Eski tarihli sahte para hareketleri, arkadaşlıklar veya günlük olayları yazılmaz.
2. Karakterin deneyimi, işi için gereken beceriler ve çalışma tercihi değerlendirilir. Yaş tek başına kıdem vermez. Alan değiştiren deneyimli biri yeni alanda daha alt kademeden başlayabilir. Kod herkesi stajyer başlatmaz; `experience_years` ve `starting_tier` yapay zekâ yanıtından gelir. Stajyer olmak yasak değildir. Mevcut çalışan karakterde iş, kurum ve hobiler durur; eksik kademe bir kez aynı kuralla sorulur.
3. Aday meslekler için aynı alandaki diğer roller, görevler, vardiyalar ve çalışma ortamları karşılaştırılır. Yalnızca unvanın farklı olması çeşitlilik sayılmaz. Karaktere uygunluk temel ölçüttür. Yakın iki aday arasında az temsil edilen tercih edilir.
4. Hobinin mesleğe dönüşmesi şart değildir. Aynı meslekten iki kişi farklı hayatlar sürebilir. Daha çok çeşitlilik için mevcut karakterlere zorla başka iş atanmaz.
5. Meslek adı ile kıdem ayrıdır. Örneğin “Dijital kartografya” meslek alanı, “Stajyer haritacı” bugünkü unvan, “Kartograf” bir sonraki basamaktır. Kademeler tekrar etmez. Meslek hedefi metin yerine sözleşme ve kademe kimliğine bağlanır.
6. İşsiz veya öğrenci başlayan birinin ilk kira dönemine kadar barınma ve yemek ihtiyacı başlangıç bütçesiyle karşılaştırılır. Karşılayamıyorsa işe erişim, burs ya da birikim gibi gerçek bir kaynak tanımlanmadan bu başlangıç kabul edilmez.

**Üretim bütçesi.** Doğumda mevcut kariyer çağrısı genişletilir. İş için her dakika yeni çağrı yapılmaz. Günlük görevlerin içeriği yakın saatler için yapılan mevcut plan isteğinde üretilir. Geçersiz içerik mevcut yeniden deneme akışına düşer. Yanıt gelmediğinde yeni başarı, sözleşme veya çalışma süresi uydurulmaz.

## 5. Gün nasıl ilerler?

```text
Sözleşme + takvim → yaklaşan vardiyalar, teslimler, izinler
                             ↓
İhtiyaçlar + anılar + karakterin verdiği karar → kısa vadeli plan
                             ↓
Zaman ve yer denetimi → gerçekleşmiş çalışma aralıkları
                             ↓
Ücret ve beceri hesabı → tek dünya kaydı → günlük, web, cihaz
```

- Vardiya bir beklentidir. Gelecekteki çalışma doğrudan gelir üretmez. Karakter işe gidebilir, izin isteyebilir, gecikebilir veya gitmeyebilir.
- İşyerindeki karakter için önce yolculuk, sonra iş ve mola, ardından dönüş planlanır. Evde çalışma yolculuk gerektirmez. Yol masrafı, dışarıda gezme masrafından ayrı tutulur.
- Plan girdisinde `activity`, `location`, `commitment_id` ve `action` ayrıdır. Örneğin işyerinde ücretli iş için `activity=work`, `location=workplace`, `action=perform` kullanılır. Ders, kişisel araştırma, sohbet ve yolculuk ancak sözleşmede açık ücret koşulu varsa ödeme üretir. Serbest metinle “çalıştım” demek yetmez.
- Bir dakika en fazla bir işe yazılır. Uykuda, hastalık nedeniyle yarıda kesilen sürede veya aynı anda başka yerde geçirilen zamanda iş kredisi oluşmaz. Ücretli izin ayrı bir hakediştir. Günlük toplam çalışma sınırı başlangıçta mevcut 10 saattir.
- Gece vardiyası ertesi günün saatlerine taşınabilir. Yerel gün sınırında iki zaman parçası aynı vardiya kimliğini taşır. Gece primi, sözleşmede tanımlı gece dakikalarına bir kez uygulanır. Dinlenme süresi gerçek iş bitiminden hesaplanır.
- Tatil, hafta sonu, izin ve emeklilik kuralları iş bazında değerlendirilir. Bir takvim tatili tüm meslekleri aynı anda durdurmaz.
- Oyun motoru veya model erişimi kesildiyse plansız süre, karakterin işe gelmeme tercihi sayılmaz. Doğrulanamayan süre için ücret veya disiplin cezası yazılmaz.

### Tekrarlamayan iş hikâyeleri

Bir işin kalıcı bir bağlamı olur. Kayıt teknisyeni önce kaseti inceler, sonra paraziti temizler ve başka bir oturumda dinleme kontrolü yapar. İşin ilerlemesi, kalitesi ve sonucu saklanır. Aynı görevi başka sözcüklerle tekrar yazmak ilerleme kazandırmaz. Her vardiyada yeni bir drama üretmek zorunlu değildir.

Görev bağlamında yalnızca son birkaç oturum, açık meseleler ve sıradaki aşama modele iletilir. İşin bitmesi, müşteri geri bildirimi veya beceri kazanımı gibi kalıcı sonuçlar mevcut hafızaya aktarılır. Anlatım, özel görev içeriğini başka karakterlerin ekranına taşımaz.

## 6. Ekonomi ve gelişim

| Koşul | Ödeme anı | Koruma |
|---|---|---|
| Saatlik | Gerçekleşmiş iş dilimi kapandığında | Tekil dakika, ücretli süre sınırı ve vardiya primi |
| Maaşlı | Sözleşmedeki ödeme gününde | Haftalık hakediş, izin ve eksik günler tek kez hesaplanır |
| Proje | Kabul edilen aşamada | Aynı teslim ikinci kez ödenmez |
| İşletme | Hesap dönemi kapanınca | Satıştan gider ve iade düşülür, zarar mümkündür |

İlk aşamada saatlik ücret korunur. Temel ücret, işin beceri ve sorumluluk seviyesi ile teklif koşullarından gelir. Aynı kademedeki iki farklı iş farklı ücret verebilir. Piyasa değişimleri yeni teklifler ve sözleşme yenilemelerine yansır. Kazanılmış para geriye dönük değişmez.

Yeni sözleşmelerde normal saatlik ücret için hesap `gerçek dakika × saatlik ücret / 60` üzerinden yapılır. Prim yalnızca uygun dakikalara eklenir. Sabit ücretli işte düşük performans doğrudan ücret kesintisi yaratmaz. Kalite, ilerlemeyi ve gelecekteki teklifleri etkiler. Eski sözleşmeler, geçişe kadar mevcut performans formülünü kullanır. Kuruş cinsinden tam sayı ve bölüm kalanı saklanır. Mevcut tam liralık ekonomi defterine yazarken kalan tutar bir sonraki hakedişe taşınır.

**Denge örneği.** Mevcut tabanlarla haftalık 5.000 ₺ kira ve günde üç adet 140 ₺ öğün, haftada 7.940 ₺ eder. Saatlik 400 ₺ kazanan birinin yalnız bu giderleri karşılaması yaklaşık 19 saat 51 dakika sürer. Ulaşım, özel harcama, sağlık, vergi ve enflasyon bu örnekte yoktur. Denge testi farklı işlerin gerçek harcanabilir gelirini karşılaştırmalıdır.

**Terfi.** Genel deneyim, alana özgü beceri ve kurum kıdemi ayrı tutulur. Çalışma süresi deneyim kazandırır. Daha fazla sorumluluk için ilgili beceri, yeterli iş örneği ve bir değerlendirme gerekir. Koşullar ve eksik kalan nedenler webde anlaşılır. İş değiştirince yalnızca aktarılabilen beceriler korunur. Mevcut kazanılmış XP silinmez.

**İş arama.** Başvuru, değerlendirme, teklif ve kabul ayrı olaylardır. İş bulma sabit iki günlük bir zamanlayıcıya bağlanmaz. Yeterli fırsat çıkmazsa yeni ilan hazırlama önceliği yükselir. Teklif kabul edilirse eski sözleşmenin kapanışı, kalan alacak ve yeni başlangıç birlikte belirlenir. Kendi isteğiyle ayrılış, sözleşme bitişi ve işten çıkarılma ayrı geçmiş kayıtlarıdır.

## 7. Uygulama ve veri bütünlüğü

| Mevcut bileşen | Yeni sorumluluk |
|---|---|
| `tools/director/career_model.py` | Meslek ve teklif doğrulama, eski kariyer görünümü, kademe geçişleri |
| Yeni `tools/director/work_schedule.py` | Çalışma takvimi, gece yarısı, yer, yolculuk, devamsızlık ve çakışma |
| Yeni `tools/director/work_ledger.py` | Hakediş hesaplaması, ödenmiş zaman aralıkları, mükerrer ödeme koruması |
| `tools/director/life_mind.py` ve `life_choices.py` | Karaktere açık görevleri ve uygulanabilir seçimleri sunma |
| `tools/director/agenda_model.py` ve `validate_agenda.py` | Faaliyet ve konum ayrımı, görev bağlantısını ve süreyi doğrulama |
| `tools/director/world_sim.py` | Para, beceri, ihtiyaç ve olay değişikliklerinin tek sahibi |
| `hub/live_scheduler.py` | Gerçek zaman sırası, yeniden başlatma, geçmişi değiştirmeyen yeniden planlama |
| `hub/server.py` ve `hub/web/api-map.js` | Ücret ve ilerlemeyi sunucudan alma, eski istemci uyumu |
| `hub/web/lab/canli.js` | İş, deneyim, son gelir, geçmiş ve görev sonuçlarını gösterme |

**İşlem sırası.** Zaman önce son işlenmiş dakikadan şimdiye kadar ilerletilir. Değişen plan yalnız geleceğe uygulanır. Aynı işin daha önce ödenmiş dakika aralıkları çıkarılır. Yeni iş kaydı, XP, bakiye, ekonomi hareketi ve bekleyen günlük olayı aynı dünya dosyasına atomik yazılır. Günlükler bu kayıttaki olay kimliğiyle tekrar üretilebilir. Çökme sonrası açık olaylar aynı kimlikle yeniden işlenir. Kimlik salt blok başlangıcına dayanmaz. Sözleşme sürümü, yükümlülük, kazanım türü ve zaman aralığı içerir. Kısmen örtüşen aralıklar için kimliğe ek olarak dakika birleşimi kontrol edilir.

**Geriye uyum.** Yeni model etkin olan karakterde eski `_pay_life_work` ikinci kez çalışmaz. Eski `career` alanı yeni modelin salt okunur görünümüdür. Eski cihazlara işyeri veya saha önce mevcut dışarıda bulunma gösterimiyle iletilir. Ücret orijinal sunucu faaliyetinden hesaplanır. Cihazın gösterim amaçlı dışarıda bilgisi gezi harcaması tetiklemez. Daha ayrıntılı işyeri animasyonları ayrı bir OTA çalışmasıdır.

## 8. Mevcut dört karakter ve geçiş

| Karakter | Korunacak bağlam | İncelenecek tasarım örneği |
|---|---|---|
| Şeyhmus | Ses arşivi, saat tamiri, sabahçı kişilik | Gece çalışmasının yorgunluğu sürerse gündüz vardiyası talep edebilmesi |
| Tralala | Salsa dansı, sosyal tavır, moderasyon | Canlı etkinlik ve topluluk yönetimi arasında seçim yapması |
| Neo | Kod inceleme, gece tercihi, fotoğraf | Kendi belirlediği saatlerde bir inceleme projesini aşamalarla tamamlaması |
| Zekai Şahin | Haritacılık, restorasyon, terfi hedefi | Arşiv günü ve saha incelemesi, güncel unvanla uyumlu kademe hedefi |

Bunlar örnek senaryolardır. Hiçbiri yeni bir kişilik, iş, vardiya veya hedef ataması değildir. Tralala'nın dans hobisi ve diğer kayıtlı ilgiler korunur.

1. **Gölge hesap.** Dünya ve kadro yedeği alınır. İzole kopyada yeni motor eski sözleşme koşullarını okur. Eski ve yeni hesap yan yana karşılaştırılır. Tek yazıcı eski motordur. Gölge hesap model çağrısı yapmaz.
2. **Uyumlu geçiş.** Önce test dünyasında, sonra izin verilen canlı geçişte açık vardiya ve bekleyen ödeme yokken karakter başına sürüm işareti koyulur. Kimlikler, PIN ve cihaz bağları, geçmiş, XP, gelir, emeklilik, borçlar, hedefler ve ödenen süreler korunur. Aynı geçiş ikinci defa değişiklik üretmez.
3. **Yeni davranış.** Önce saatlik sözleşmeler, görev devamlılığı, yer ve vardiya açılır. Sonra iş arama, maaş ve proje gelirleri eklenir. İşletmeler maliyet ve talep testinden sonra açılır. Yeni biçimlere geçiş yaşayan karakterin gerçek seçimiyle olur.
4. **Geri dönüş.** Yeni sözleşme oluşturma kapatılır. Geçişten sonra gerçekleşen ödemeler ve XP uyumlu görünüme aktarılır. Eski motorun zaten ödenmiş aralıkları atladığı doğrulanır. Temsil edilemeyen açık sözleşmeler sonuçlanana kadar ilgili karakter yeni hesapta kalır. Eski dünya yedeğini doğrudan canlıya yüklemek yeni anıları silebilir.

## 9. Kabul koşulları

- 22.00–02.00 aralığında 30 dakika ücretsiz molayla 210 dakika ücret oluşur. Örnekteki 400 ₺ ve tüm çalışma dakikalarına uygulanan %15 gece primiyle toplam 1.610 ₺ ödenir. Gece yarısında yeniden başlatma sonucu değiştirmez.
- 09.00–11.00 ödendikten sonra plan 10.30–12.00 olarak güncellenirse yalnızca 11.00–12.00 eklenir. Ödeme öncesi ve sonrası süreç kesintileri denenir.
- Maaşlı ve proje işinde aynı süre için ayrıca saatlik ödeme çıkmaz. Henüz kabul edilmemiş teslim gelir üretmez. Ücretli izin, hastalık, işsizlik, emeklilik, ölüm ve haleflik ayrı sınanır.
- Kişisel bilgisayar kullanımı ve ders çalışma yanlışlıkla ücret üretmez. İşyerindeki çalışma gezi giderine dönüşmez. Bağlı cihaz bulunması sonucu değiştirmez.
- Kayıtlı dört kişinin geçiş denemesinde sahiplik, iletişim geçmişi, tamamlanan hedefler, hobiler, para ve XP bire bir karşılaştırılır. Eski ve yeni web gösteriminde güncel kademe, ücret, terfi eşiği tutarlıdır.
- Yedi karakterle 30 oyun günü izole simülasyonda tekrar eden iş akışları, uyku kaybı, vardiya katılımı, işsiz kalma süresi, kira ödeme gücü, gelir dağılımı ve model bütçesi raporlanır. Kullanılan kararlar test verisi ise bu sonuç canlı yapay zekâ çeşitliliği kanıtı sayılmaz.

## 10. Hub geçişi ve doğrulama

Bölüm 1–9 hedef mimariyi anlatıyor. Hub, açılışta mevcut kayıtları ve tüm yeni doğumları sözleşme modeline alır. İlk geçişten önce veri dizininin doğrulanmış ZIP kopyasını kalıcı diskte `.career-backups` içine kaydeder. Bu arşiv sahiplik bilgileri içerir ve paylaşılmaz. Profil eklenmiş karakterler yeniden dönüştürülmez. Eski ücret yolu yalnız uyumluluk testlerinde ve profili olmayan çevrimdışı araçlarda bulunur. Emekli aylığı korunur. İşe girişte kademe yapay zekânın `starting_tier` seçimidir; kod stajyer dayatmaz. Geçişte kademesi sorulmamış çalışan karakterlere iş ve hobiler korunarak bir kez kademe sorulur.

Aynı meslek ve aynı merak birden fazla karakterde olabilir. Doğumda hobi sayısı sabitlenmez. Günlük karar listesi hobi değişimini sormaz. Yeni merak veya geri dönüş ancak yakın bir sohbet veya yaşanmış olaydan sonra açılır. Uzun süredir soğuyan ilgi ara verilebilir. Değişim en fazla yedi günde bir işlenir. Hiçbir hobi özel kilit altında değildir. İlgi geçmişi yeni kararları besler. Ortak hobinin varlığı tek başına değişiklik gerekçesi değildir.

Tek aktif sözleşme, karaktere özel bir ilan ve tek bekleyen karar var. Başvuru incelemesi bu sürümde süresi geçmemiş başvurulara teklif verir. Ortak ilan rekabeti yok.

- Ev, iş yeri, saha ve hibrit konumları var. Hibrit işte salı ve perşembe iş yerinde geçer. Yolculuk başına 15 dakika, gidiş dönüş toplam 40 ₺ ayrılır. Cihaza giden dışarıda gösteriminin ücret ve gezi hesabına etkisi yok.
- Saatlik işler ile maaşlı işler hafta içi, tatil dışında çalışır. Bağımsız işlerde hafta sonu da zaman ayrılabilir. İşe gitmeme kararı üç kez verilirse iş sona erer. Modelin cevap vermemesi bu sayacı etkilemez.
- Saatlik ücret 22.00–06.00 arasında %15 primli. Maaşlı vardiyada iki saat katılım eşiği ve altı saatlik ücret karşılığı var. Haftalık ödeme yapılır. İki izin hakkı verilir. Projede dört saatlik aşamalar verime göre kabul veya düzeltme alır. İşletme günlük piyasa talebi ve çalışma süresiyle satış yapar, çalıştığı gün 300 ₺ gider yazar.
- Görev aşaması, son üç oturum ve sonuç sonraki karara taşınır. İçerik benzerliğini otomatik ölçen bir denetim yok. Terfi için alan deneyimi, genel deneyim ve tamamlanmış örnekler gün açılışında değerlendirilir.
- Gölge prova komutu `python3 tools/director/career_preview.py YEDEK_WORLD_JSON YENI_GUN_AJANDA_JSON`. Yalnız kişinin henüz açılmamış bir günü için, aynı açık çalışma niyetlerini içeren uygun bir deneme planı kullanılır. Kopyalar üzerinde bakiye farkı ve XP hesaplanır. Komut dosya yazmaz. Geçmiş ajandaları doğrudan yeniden oynatma, gerçek veriye geçiş ve geri dönüş bu komutun kapsamı dışında.

### Tekrarlanabilir kontroller

```sh
python3 -m unittest discover -s tools/director
python3 -m unittest discover -s hub
node hub/test_career_map.js
node hub/test_journal_visibility.js
python3 tools/director/career_scenario.py
```

Deney 4 Ocak 2027’den başlayan 30 günlük iki sentetik seri kullanır. Başlangıç 10.000 ₺, dört kira ve 90 öğün toplamı 32.600 ₺. İlk seride yedi karakter 167 uygun günün 156’sında çalıştı. Bir karakter üç gün iş aradı. Art arda aynı başlangıç ve süre 16 kez görüldü. Gece uykusuyla çakışma ve ödenemeyen kira olmadı. Ulaşım dahil net gelir aralığı 41.312–83.196 ₺.

İkinci seride aynı 22 gün evde altışar saat çalışıldı. Aşağıdaki değerler kişi başına ve kira ile yemek düşülmeden önceki tutarlar.

| Gelir | Ödenen brüt | Bekleyen brüt | Ödenen net |
|---|---:|---:|---:|
| Saatlik | 60.000 | 0 | 59.280 |
| Maaş | 54.000 | 6.000 | 48.720 |
| Proje | 60.000 | 0 | 58.500 |
| İşletme | 53.400 | 0 | 53.112 |

Günlük vergi muafiyeti ödeme gününde kullanılıyor. Bu nedenle ödeme sıklığı net geliri değiştirir. Her iki seri sıfır model çağrısıyla çalışır. Bu deney ücret ve bütçe hesabını sınar. Gerçek model kararları, uyku borcu, enflasyon ve kullanıcıya yansıyan çeşitlilik için canlıdan ayrılmış bir pilot gerekir.

### Geçiş güvenliği

Önce dört sentetik kayıt ve canlı API'den alınan dört profilin bellek kopyalarıyla tekrar geçiş sınandı. İlk gün devam eden planlar korunur. Önceden ücretlendirilmiş dakikalar yeniden ödenmez. Sonraki günlerde mevcut vardiyalar sözleşme takvimine göre ilerler. Geri dönüş gerektiğinde eski yedeği doğrudan yüklemek sonradan oluşan anıları silebilir. Yeni ödemeleri ve anıları koruyacak şekilde ayrı kopyada uzlaştırma yapılır.
