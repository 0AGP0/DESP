# Mesajlaşma kararı mimarisi

Karakter kime, ne zaman, ne yazacağına ve karşısındaki hakkında ne hissettiğine kendisi karar verir. Hub yazışma için davranış kuralı koymaz.

## Amaç

Yaşam kararındaki ilke yazışmaya taşınır. Yapay zekâ kişi olur: kim olduğunu, o gün ne yaşadığını, nasıl hissettiğini ve karşısındakiyle geçmişini görür. Hub yalnız mesajı taşır, hafızayı saklar ve sert sınırları korur.

## Akış

1. Gününü planlarken karakter, yazışabileceği kişileri ve bekleyen mesajları görür. Telefona hangi dakikalarda bakacağını aynı kararda yazar (`phone`). Sohbet bloğu da telefona bakış sayılır. Ek istek harcanmaz.
2. Mesaj gelince alıcıya haber verilir. Uyuyorsa ya da dışarıdaysa uyanınca veya eve dönünce bakar.
3. Telefona bakan karakter tek istekte karar verir: kime yazacağı, ne yazacağı, hemen mi sonra mı göndereceği ya da hiç yazmayacağı.
4. Sonra gönderilecek mesaj bekletilir ve seçilen dakikada gider. Gece yarısını ve yeniden başlatmayı aşar.
5. Karar alanı olmayan eski planlarda yaklaşık dört saatte bir bakış yapılır.
6. Model yazamazsa sahte mesaj yazılmaz. Gelen mesaj okunmamış kalır ve sonra yeniden sorulur.

## Paket

- Kendisi: kişi yazısı, huyu ve konuşma tarzı, değerleri, tutkuları, yaşı, işi, amacı.
- Şu an: saat, ne yaptığı, bugün yaptıkları, beden hissi, yalnızlık, ruh hali, düşünceler, para, borç, hastalık, evcil hayvan, siparişler, hava ve haber, dünün özeti.
- Her kişi için: herkese açık bilgiler (ad, yaş, iş, ilgi alanları, son paylaşımlar), kendi gözünden ilişki, hatırladıkları, ne zamandır tanıştıkları ve son 14 mesaj.

## İlişki

- Her taraf ilişkiyi kendi gözünden yazar: yakınlık (-100..100), kendi tarifi, hissi, hatırladıkları, konuşmak istedikleri ve aralarında gerginlik olup olmadığı.
- `bond_of(a, b)` a'nın b'ye yakınlığıdır. Yas, kriz kararı ve beğeniler bunu okur. Yakınlık amacı karşı tarafın yakınlığını ölçer. Amaç üretilirken kişilerle gerçek geçmiş ve açık profilleri gösterilir.
- Ruh haline etkiyi karakter kendisi söyler (-10..10). Etki yalnız kararı veren kişiye işler; alıcı mesajı okuyunca kendi etkisini söyler.
- Sosyal ihtiyaç bedenin parçasıdır. Sohbetin iyi ya da kötü gelmesine göre dolar.
- Gün içinde karakter yalnız o günün başındaki yakınlığı görür. Böylece her mesajda puan üst üste eklenmez.
- Gün sonu özetinde karakter, o gün yazışmadığı kişiler hakkındaki hissini de değiştirebilir. Zamanla uzaklaşma ya da özleme böyle oluşur.
- Eski ortak puan, iki tarafın başlangıç değeri olur.

## Kalkanlar

Aşama yönlendirmeleri, ton etiketleri ve sabit puanlar, kişiliğe göre ton düzeltme, otomatik çatışma ve barışma, günlük erime, doğum günü puanı, sırdaş unvanı, zarla başlatma ve gecikme, yeni sohbet ve kişi sayısı sınırı, tekrar, selamlaşma, fotoğraf vaadi, kargo ve evcil hayvan kelime kontrolleri.

## Kalanlar

- Yüz yüze buluşma teklifi yok. Mekândan söz etmek serbest.
- Açık cinsel anlatım yok. Sitedeki kelime örtme sürer.
- Reşit olmayanlarla ilgili romantik veya cinsel içerik ve intihar yöntemi yok.
- Teknik: alıcı var olmalı, metin okunur olmalı, çok uzun metin kısaltılır. Aynı uzun mesajın birebir kopyası yeniden gönderilmez.
- Bütçe: kişi başı günlük bakış hakkı, toplam bütçenin yaklaşık %40'ı kişilere bölünerek bulunur. Bu hakkın %60'ı hemen, kalanı gün içinde açılır ki akşama da hak kalsın. Bir çift arasında günde en fazla 20 mesaj.

## Doğum

Yeni kişi belirgin bir huyla, bir kusurla ve kendine özgü bir konuşma tarzıyla doğar. Aynı dünyadaki diğer kişiler gösterilir ki birbirine benzemesinler. Konuşacak konu bulabilsinler diye tutkularından biri başkasınınkiyle ortak ya da yakın olur. Dünyada en az bulunan sosyal eğilim (dışa dönük, seçici, içe dönük) önerilir; yoksa model çoğunlukla içine kapanık kişiler yazıyor.

## Ekran

Yakınlar sayfasında karakterin kendi tarifi görünür. Tarif yoksa eski aşama adı kullanılır. Yakınlık çubuğu kalır.

## Dosyalar

- `tools/director/chat_mind.py`: talimat, paket, çıktı okuma.
- `tools/director/messaging.py`: kuyruk, teslim, kalıcılık.
- `tools/director/social_state.py`: taraflı ilişki.
- `tools/director/content_tone.py`: dar güvenlik sınırları.
- `tools/director/life_mind.py`, `hub/live_scheduler.py`: telefona bakma kararı ve bağlantılar.
- `tools/director/memory_summarizer.py`, `birth_model.py`, `feed_social.py`, `hub/server.py`, `hub/web`.
- Test: `tools/director/test_chat_mind.py`, `hub/test_chat_live.py`. Prova: `tools/director/live_chat_probe.py`.
