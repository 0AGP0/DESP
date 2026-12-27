# Uyku oynatma — ilk düzeltme

## Amaç

Kabul edilmiş plan oynasın. Yatış saatini yapay zekâ seçer. Cihaz, plan yokken uydurma gece ve 960 dakika tavanı yüzünden uykuyu düşürmesin.

## İstek

- Sıkı sabit yatış saati yok. Kişilik penceresi ve 18:00 tabanı red olarak geri gelmez.
- 16:40 da 07:00 de kabul edilir. Host saati kişiliğe çekmez.
- Oynatma, kabul edilmiş uyku bloğunun başlangıcını izler.
- Plan yokken host 07:30 / 23:00 uydurmaz. Son yaşanan gece varsa o sürer; yoksa o anki hal kalır.

## Kararlar

### Yatış

Yatış ve uyanış yapay zekâdadır. Kişilik ritmi isteme metninde ipucu kalır. Validator erken yatışı reddetmez.

### Cihaz 960

Cihaz bir bloğu en fazla 960 dakika alıyordu. Son uyku `1440 − start` olur. Yatış 08:00’den önceyse süre 960’ı aşar, cihaz uyku bloğunu sessiz atar.

Çözüm saat yasağı değildir. `intent=sleep` bloğu cihazda 1440 dakikaya kadar alınır. Diğer bloklarda 960 tavanı durur. Hub uyku süresini 960’a kesmez.

### Cihaz 16 / hub 32

Hub cihaza süren ve gelecek en fazla 16 bloğu gönderir. Cihaz tavanı 16 kalır. Validator 32’ye izin vermeye devam eder. Tam gün cihaza basılmaz.

### Plan yokken gece

`_segment_end` ve `_asleep_since_abs` içindeki 450 / 1380 yedekleri kalkar. Uyku penceresi yoksa ve süreklilik penceresi yoksa karakter uyanık sayılır.

## Kapsam dışı

- Web’de plansız uyanık karakterin “dinleniyor” görünmesi
- Bekleme gününde ihtiyaç / hastalık dondurma
- Geçersiz ajanda JSON’unda eski planın kalması
- Belge, yorum ve kullanılmayan sabit temizliği
- Karta yazma; ayrı açık istek
- Commit

## Yaklaşımlar

1. Kabulde 08:00 veya kişilik penceresi. Saat kilitlenir. Seçilmedi.
2. Hub uykuyu 960’a keser. Web ile cihaz ayrılır. Seçilmedi.
3. Yapay zekâ saati seçer; cihaz uyku bloğunu 1440’a kadar oynatır; plansız gece uydurulmaz. Seçildi.
