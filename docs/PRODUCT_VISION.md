# DESP — Ürün özeti (kilitli)

**SSOT:** [`ARCHITECTURE_PRODUCT.md`](./ARCHITECTURE_PRODUCT.md)  
Bu dosya kısa; çelişirse mimari belge + bu kilit maddeler kazanır.

## Ürün (unutulmayacak)

1. **Fiziksel form:** Ev şeklinde kasa. **Tek ekran** evin penceresi; içerideki odalardan birine bakıyorsun.  
2. **Hedef donanım:** **1 ekran**. Odalar hol üzerinden bağlı; ev çıkış kapısı holun sol duvarında, kargo oradan gelir. (Breadboard OLED sayısı geçici.)  
3. **Takip yüzeyi:** Kullanıcı hayatı **web uygulamasından** izler (chat, surf, ihtiyaç, hikâye, ölüm…). Cihazda ayrı “chat UI / companion app ekranı” **yok**.  
4. **Cihaz:** Ambient fishtank — pencereden görünen yaşam. Komut konsolu değil.  
5. **Sosyal:** Yalnız online. Facebook-benzeri: profil + keşif + **1:1 DM** (tek global grup yok).  
6. **Hafıza:** Yaşananlar hatırlanır (K7).  
7. **Ölüm:** Ölüm anında agent’ın bulunduğu oda, tek ekranda `DeadFloor`.  
8. **Buton yok:** Kullanıcı yalnız web’den izler.
9. **Atom bizde, içerik yapay zekâda:** Dünya atomları, odalar, ihtiyaçlar ve cihazın oynattığı katalog bizde kalır. Kişi, tutku, amaç, meslek, hayvan, dışarı yer adı, alışveriş ve kültür içeriğini yapay zekâ kurar. Kapalı içerik listesi ürün kilidi değildir.

## Şu an (dürüst)

**Yazılım:** hub + web takip + sahiplenme + C3 SoftAP/bind/sync (saat/ajanda/poz) + rate-limit — donanım hariç kapalı.  
**Kalan:** OLED lehim / fiziksel Presence doğrulama; 7× kutu; (bilinçli) OTA + katalog ölçeği. Ayrıntı: `PRODUCT_CLOSEOUT.md`.
