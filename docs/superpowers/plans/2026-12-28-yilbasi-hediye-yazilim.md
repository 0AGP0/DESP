# Yılbaşı hediye yazılımı — 6 faz

> **Sonraki sohbet bunu okuyarak uygular.** Donanım, lehim, kutu, fiş bu belgenin dışındadır.
> Commit, push, canlı dünya silme, hub dağıtımı ve USB flash yalnız kullanıcı o turda açıkça isterse yapılır.
> Sırlar, PIN, token, portal değerleri yazdırılmaz.

**Goal:** Yılbaşında 7 cihaz hediye edilebilsin. Arkadaş kurulumu kendi yapsın. Hediye sonrası cihaz USB ile geri toplanmadan hem hub hem cihaz yazılımı güncellensin.

**Architecture:** Beyin hub’da kalır (K12). Cihaz gövde + kurulum + OTA istemcisidir. Hediyeden önceki son USB turu OTA’lı firmware ve yeni bölüm tablosunu basar. Sonraki cihaz düzeltmeleri Wi‑Fi üzerinden iner. Hub değişiklikleri Railway’den gider; cihaz sözleşmesi geriye uyumlu kalır.

**Tech Stack:** ESP32-C3 Arduino, PlatformIO `esp32c3`, Python hub/`unittest`, `hub/web` Türkçe admin, Railway `desp-hub`, genel site `https://desptv.vercel.app`.

**Kapanış tanımı:** Arkadaş kutuyu açar, ev Wi‑Fi girer, OLED’deki kodla siteden isim verir, karakter yaşar. Kullanıcı cihazı geri istemeden hub ve cihaz yazılımını günceller.

---

## Sonraki sohbetin ilk işi

1. Bu dosyayı baştan sona oku.
2. `docs/ARCHITECTURE_PRODUCT.md` ürün kilitlerini oku (K5, K9, K10, K12).
3. USB kuralını oku: `.cursor/rules/desp-usb-port.mdc`.
4. Faz 1 kararları bu dosyada boşsa **kod yazma**. Kullanıcıya dört kararı sor, yanıtı bu dosyanın Faz 1 bölümüne işle, sonra Faz 2’ye geç.
5. Bu sohbet doluysa yeni faza geçmeden dur; yarım OTA bırakma.

Yeni sohbet ilk kullanıcı mesajı örneği:

```text
docs/superpowers/plans/2026-12-28-yilbasi-hediye-yazilim.md dosyasını oku.
Faz 1 kararları:
1. yatış: ...
2. plansız gün: ...
3. resmi adres: ...
4. model katmanı: ...
Sonra fazları sırayla yap. Donanıma dokunma.
Commit / canlı / flash yalnız ben söyleyince.
```

---

## Global kısıtlar

- Konuşma Türkçe. Web’de görünen her etiket Türkçe, kısaltma yok.
- Donanım kullanıcınındır. Agent kutu, lehim, pin uydurmaz.
- Yeni bug avı yok. Bu listedeki işler dışında “bir de şunu tarayayım” yok.
- Sıkı yatış/öğün/süre kapısı geri gelmez. Ürün kararı kullanıcı kilitlemeden koda yazılmaz.
- Dünya yılbaşında sıfırlanacak. Eski simit gazetesi ve Haldun/Refik arşivi hediye içeriği değildir.
- Mimari durur: kabul edilmiş uyku başlangıcı uyku saatidir; oynatma planı izler; kişilik yatışı yalnız plan ipucudur.
- `kMaxBlocks = 16`, hub `DEVICE_AGENDA_WINDOW = 16`. Cihaz uyku tavanı 1440, diğer blok 960.
- Canlı site salt okunurdur; form, silme, sıfırlama yok — kullanıcı o turda açıkça istemedikçe.
- Canlı veritabanı / Railway volume yazma yok — kullanıcı o turda açıkça istemedikçe.
- Test: `free -h`. Available 8 GB altındaysa tam paket yok. Vitest `--minWorkers=1 --maxWorkers=2`. Tam paketler paralel koşulmaz. Önce dar test.
- USB: yalnız Espressif `303a` / `USB JTAG/serial debug unit` / `/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_*`.
- `ttyUSB*` ve CH340 `1a86` yasak. İki port var diye ikisini denemek yasak.
- Flash öncesi `ls /dev/serial/by-id/`. Espressif yoksa dur, kabloyu sor.
- Birden fazla Espressif varsa serial’den `desp-cast-01` / `desp-cast-02` / kurulum kimliğini oku; yanlış karta yazma.
- Bilinen kartlar:
  - Haldun C3: `48:F6:EE:13:D3:18` → `/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_48:F6:EE:13:D3:18-if00`
  - Refik C3: `B8:1F:3F:FE:41:24` → `/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_B8:1F:3F:FE:41:24-if00`
- `platformio.ini` hâlâ Haldun by-id taşır. Başka karta yüklerken `--upload-port` ile o kartın by-id’sini ver; CH340’a düşme.
- `secrets/hub.h` içindeki değerleri sohbete yazma.

---

## 27–28 Aralık 2026 durumu (başlangıç)

| Konu | Durum |
|------|--------|
| Dal | `gun-plani-kilidi`, `origin`’den 1 commit önde (`a4fba82`), push yok |
| Hub | Railway `desp-hub` canlı, proje `13578e74-c165-41ce-974c-979109937151` |
| Site | `https://desptv.vercel.app` açılıyor. `https://desp.pages.dev` 27 Aralık 21:42’de zaman aşımı |
| Firmware site | `secrets/hub.h` → `DESP_PORTAL_HOST` = `desptv.vercel.app` |
| Cihaz hub | Railway TCP `altaria.proxy.rlwy.net` (port `secrets/hub.h` içinde; sohbete yazma) |
| Haldun kart | 27 Aralık akşamı `48:F6:…` flash edildi, `desp-cast-01` sync 200 |
| Refik kart | 27 Aralık akşamı `B8:1F:…` flash edildi, `desp-cast-02` sync 200, gündem `sleep 1110+330` |
| OTA | Yok. Kaynakta `Update` / `esp_ota` yok |
| Bölüm tablosu | `partitions/desp_c3.csv`: tek `app0` (`ota_0`, 0x2B0000), `spiffs` 0x140000. Yorum: “OTA sonra” |
| Firmware boyutu | 27 Aralık `firmware.bin` = 1 527 424 bayt. `app0` 2 818 048 bayt |
| LittleFS/SPIFFS | `platformio.ini` littlefs der; `src/` içinde LittleFS/SPIFFS kullanımı yok |
| Slot | `GENESIS_CAST_SIZE = 7`. Canlıda 27 Aralık 20:55: 2 yaşam, 5 boş |
| Sıfırlama | `DESP_SEED_ID` değişince `deploy/railway/start.py` eski dünyayı yedekleyip seed kopyalar. Admin’de tek tuş hediye sıfırlaması yok. `admin_delete_slot` yalnız hayatı başlamamış slot |
| Kurulum | SoftAP şifresiz `DESP-AABBCC`, OLED kod + site, 25 sn yanlış şifre / 3 dk STA yok kurtarma |
| Heartbeat | Cihaz `{room, pose, event_ack?}` gönderir. Hub sürüm tutmaz |
| Bütçe | Hub varsayılan günlük 400 istek. Ürün notu 7 karakter ~110–120 istek/gün der |
| Model notu | `docs/ARCHITECTURE_PRODUCT.md` §12.2: ücretsiz katman; gerçek kullanıcı verisi için karar yeniden açılır |
| Açık ürün | Yatış penceresi; plansız günde ihtiyaç/hastalık |

Hediye öncesi iki kartın mevcut firmware’i OTA alamaz. İlk OTA’lı imaj her karta bir kez USB ile gidecek. Bu, hediye sonrası geri toplama değildir; hediye öncesi son kablo turudur.

---

## Faz 1 — Kullanıcı kararları (kod yok)

Bu dört madde boşken Faz 2 başlamaz. Agent kendi seçmez.

- [x] **1. Yatış penceresi.** Seçenekler: (A) şu anki gibi pencere yok, plan kabul edilir, oynatma planı izler. (B) kabulde pencere geri gelir.
- [x] **2. Plansız gün.** Seçenekler: (A) ihtiyaç ve hastalık akar, son yaşanan gece sürer. (B) ihtiyaç/hastalık donar.
- [x] **3. Resmi adres.** Seçenekler: (A) `desptv.vercel.app` kilitlenir. (B) `desp.pages.dev` ayağa kalkar ve OLED/site o olur.
- [x] **4. Model katmanı.** Seçenekler: (A) ücretsiz katman, risk kabul. (B) ücretli katman, yılbaşından önce bağlanır.

Karar yazılınca bu bölüme işle:

```text
Tarih: 28 Aralık 2026
1. Yatış: (A) Sabit saat penceresi yok. Yapay zekâ o günün yaşananına, karaktere ve duruma göre yatışı seçer. 16:40 ancak bunun için bir gün hali varsa kabul edilir. Plan, saat erken diye reddedilmez. Oynatma planı izler.
2. Plansız gün: (B) İhtiyaç ve hastalık donar.
3. Adres: (A) desptv.vercel.app kilitlenir.
4. Model: (A) Ücretsiz katman, risk kabul.
```

**Bitti:** Dört satır dolu. Faz 2 ancak o zaman başlar.

---

## Faz 2 — Cihazı geri almadan güncelleme (OTA)

Hedef: hediyeden sonraki firmware düzeltmesi USB istemesin. Bozuk imaj eski yuvaya dönsün.

### Task 2.1: Çift OTA bölüm tablosu

**Files:**
- Modify: `partitions/desp_c3.csv`
- Modify: `platformio.ini` (gerekirse `board_build.partitions` aynı kalır)
- Test: `hub/test_firmware_agenda.py` veya yeni `hub/test_firmware_ota.py`

**Kilit:**
- 4 MB flash.
- `nvs` ve `otadata` kalır.
- `app0` (`ota_0`) + `app1` (`ota_1`) olur.
- Her yuva `firmware.bin` + en az 128 KiB pay taşır. 27 Aralık imaj 1 527 424 bayt; yuva ≥ 1 658 880 bayt hedeflenir, taşarsa SPIFFS küçülür veya kalkar.
- `src/` LittleFS kullanmıyorsa SPIFFS’i OTA için feda etmek serbest; kullanılıyorsa önce kanıtla.
- Bölüm değişince **ilk yükleme USB + tam flash** ister. Eski tek yuvalı kart OTA alamaz.

- [x] CSV’yi çift yuvaya çevir; ofsetler 4K hizalı, toplam ≤ 4 MB.
- [x] `pio run -e esp32c3` yeşil; `firmware.bin` yuva boyutundan küçük.
- [x] Sözleşme testi: CSV’de `ota_0` ve `ota_1` var, tek `app0` kalmamış.

**Bitti:** Derleme geçer, iki uygulama yuvası vardır.

### Task 2.2: Cihaz sürümü ve OTA istemcisi

**Files:**
- Create: `include/ota_update.h`, `src/ota_update.cpp`
- Modify: `src/hub_device.cpp`, `src/main.cpp`, `include/hub_device.h`
- Modify: `platformio.ini` `build_src_filter` gerekirse
- Test: `hub/test_firmware_ota.py`

**Cihaz davranışı:**
- Derleme sabiti `DESP_FW_VERSION` (ör. `2026.12.28-1`). Her OTA imajında artar.
- Heartbeat gövdesine `fw` eklenir. Needs yine yok (K12).
- Sync yanıtında isteğe bağlı `ota`: `{ "fw": "...", "url": "https://...", "sha256": "...", "size": N }`.
- Cihaz kendi `fw` ile aynıysa indirmez.
- İndirme HTTPS, boyut ve SHA-256 uyuşmadan `Update.end` yok.
- Yazma boş yuvaya; başarıda yeniden başlar; ilk sağlıklı sync sonrası yuva onaylanır.
- İndirme/hash/yazma hatasında eski yuva kalır, dünya oynamaya devam eder.
- SoftAP kurulumundayken OTA başlamaz.
- OLED’e uzun teknik metin yok. Gerekirse kısa `Guncelleniyor`.

**Arayüz:**
- `void otaBegin();` boot sonrası
- `void otaOnSync(JsonObjectConst ota);` sync içinden
- `const char *otaFirmwareVersion();`

- [x] Dar firmware sözleşme testi: heartbeat `fw` taşır; OTA URL/hash yoksa `Update` çağrılmaz; sürüm aynıysa indirme yok.
- [x] `pio run -e esp32c3` geçer.

**Bitti:** Kaynak OTA istemcisini taşır; kart henüz kullanıcı istemeden flash edilmez.

### Task 2.3: Hub firmware sunumu

**Files:**
- Create: `hub/firmware_ota.py` (sürüm, dosya yolu, sha256, boyut)
- Modify: `hub/server.py`, `hub/live_scheduler.py`
- Test: `hub/test_firmware_ota.py`, `hub/test_hub.py`

**Hub davranışı:**
- Firmware dosyası repo kökünde `firmware/esp32c3/` altında durur: `firmware.bin` + `manifest.json` (`fw`, `sha256`, `size`).
- `GET /api/device/firmware/<fw>.bin` yalnız cihaz sırrı veya kısa ömürlü indirme anahtarı ile. Anonim internete ham bin açılmaz.
- Sync, cihaz `fw` bildirdiyse ve hedef daha yeniyse `ota` nesnesi koyar.
- Heartbeat `fw` değerini `device_heartbeats[aid]["fw"]` yazar.
- Admin overview satırına `device_fw` eklenir.
- Hedef sürüm yoksa veya cihaz güncelse `ota` alanı yok / null. Eski firmware (fw göndermeyen) çalışmaya devam eder.

- [x] Test: eski heartbeat (`fw` yok) 200, sync’te zorunlu OTA yok.
- [x] Test: cihaz `fw=old`, manifest `new` → sync `ota.fw == new` ve hash/boyut dolu.
- [x] Test: cihaz zaten `new` → `ota` yok.
- [x] Test: yanlış sırla bin 401/403.
- [x] `python3 -m unittest hub.test_firmware_ota hub.test_hub -v` (dar). Worker şişirme.

**Bitti:** Hub hedef imajı sunar; eski kart kırılmaz.

### Task 2.4: Admin’de sürüm

**Files:**
- Modify: `hub/web/admin.js`, `hub/web/admin.html` gerekirse
- Test: `hub/test_admin.py` veya mevcut admin web testi

- [x] Slot satırında cihaz yazılım sürümü Türkçe görünür: `Yazılım` + sürüm; yoksa `Bilinmiyor`.
- [x] Ham `fw` kodu kullanıcıya İngilizce basılmaz.

**Bitti:** Panel 7 kartın sürümünü gösterir.

### Task 2.5: İlk USB turu (yalnız kullanıcı isteyince)

Kullanıcı “kartı taktim, OTA firmware bas” demeden flash yok.

Sıra, her takılı Espressif kart için:

1. `ls /dev/serial/by-id/`
2. Serial kimlik: Haldun `desp-cast-01`, Refik `desp-cast-02`, veya kurulumdaki yeni kart
3. `pio run -e esp32c3 -t upload --upload-port <o kartın by-id>`
4. esptool MAC by-id ile aynı
5. Serial: sync 200, heartbeat 200, `fw` yeni sürüm
6. Hub admin’de o slotun `Yazılım` alanı dolu

- [x] En az bir kartta: USB ile OTA’lı imaj → hub yeni sürüm görür.
- [x] Aynı kart USB’sizken hub hedef sürümü artırılınca kart kendi iner, yeniden açılır, yeni `fw` bildirir.
- [x] Bozuk hash denemesinde kart eski sürümde kalır (yerel/hub test yeter; canlıda bozuk imaj yayınlama).

**Faz 2 bitti:** 29 Aralık 2026 03:31, hub `2026.12.29-1` yayınladı. Haldun ve Refik USB’siz `2026.12.28-2` → `2026.12.29-1` bildirdi. Kalan kartlar Faz 6’da aynı son USB imajını alır.

---

## Faz 3 — Yılbaşı sıfırlama

Hedef: Haldun/Refik hayatı ve eski gazete silinir; 7 boş slot kalır; yanlışlıkla silinmez; kartlar bağsız çıkar.

### Task 3.1: Hediye sıfırlama komutu

**Files:**
- Create: `hub/gift_reset.py`
- Modify: `hub/live_scheduler.py`, `deploy/railway/start.py` (gerekirse)
- Test: `hub/test_gift_reset.py`

**Davranış:**
- Komut varsayılan **kuru çalışma**: ne silineceğini yazar, yazmaz.
- Gerçek silme iki kilit ister: `--apply` ve ortam/`--i-understand-gift-reset`.
- Önce zaman damgalı yedek: `world`, `social`, `cast`, threads, agendas, budget.
- Sonra genesis: 7 boş slot, yaşam yok, eski ajan/DM/akış/anı/gazete yok.
- Fixture `cast_v1` ürüne sızmaz.
- Canlı Railway volume’a agent kendiliğinden bağlanmaz.

- [x] Test: kuru çalışma dosya değiştirmez.
- [x] Test: kilitsiz `--apply` reddeder.
- [x] Test: kilitli apply sonrası 7 boş slot, `living_count == 0`, eski isim yok.
- [x] Test: yedek klasörü apply öncesi oluşur.

**Bitti:** Yerel/tmp veri kökünde prova geçer. Canlı silme yok.

### Task 3.2: Hediye kartı NVS temizliği

**Files:**
- Modify: `src/hub_device.cpp` veya `scripts/` altında USB NVS silme yordamı
- Test: `hub/test_firmware_ota.py` / mevcut firmware kaynak testi

**Davranış:**
- Hediye imajı ilk açılışta kurulum SoftAP gösterir.
- Eski `wifi_ssid`, `agent_id`, `dev_secret`, claim kalmaz. Bunu ya son USB’de `erase` + yükleme, ya da belgelenmiş NVS silme yapar.
- `erase` tüm kartı siler; OTA yuvaları da gider. Hediye öncesi son USB’de kabul edilir.
- Çalışan arkadaş cihazında uzaktan NVS silme yok (yanlışlıkla ev ağını düşürmesin), kullanıcı ayrıca istemedikçe.

- [x] Belge + yordam: hangi komut, hangi by-id, CH340 yok.
- [ ] Bir lab kartında (kullanıcı flash izniyle): sil + yükle → OLED kurulum ağı.

**Bitti:** Hediye kartı eski karaktere bağlı çıkmaz.

### Task 3.3: Sıfır dünya provası

Kullanıcı canlı silme istemeden canlı volume’a dokunma.

- [x] Yerel hub, genesis 7 slot, bir cihaz (izin varsa) kurulum + isim + bir tick.
- [ ] OLED kod + Faz 1’deki resmi adres.
- [x] Web ev ekranı açılır.

**Faz 3 bitti:** Komut + yedek + 7 boş slot + bağsız kart yordamı hazır. Canlı yılbaşı sıfırlaması ayrı, açık onaylı iştir.

---

## Faz 4 — Arkadaş kurulumu

Hedef: teknoloji bilmeyen kişi yalnız cihaz + telefon ile bitsin.

### Task 4.1: Tek resmi adres

Faz 1 karar 3’e göre:

- (A) `DESP_PUBLIC_HOST` / OLED / firmware yedek host = `desptv.vercel.app`. `desp.pages.dev` vaat edilmez.
- (B) `desp.pages.dev` ayağa kalkar (`deploy/cloudflare-pages/`), Railway `DESP_PUBLIC_HOST=desp.pages.dev`, OLED 24 karakter tamponuna sığar (`desp.pages.dev` sığar; uzun host sığmaz).

- [x] OLED’de yazan adres tarayıcıda giriş sayfasını açar.
- [x] Firmware yedek `DESP_PORTAL_HOST` aynı adrestir.
- [x] Ölü adres OLED’e yazılmaz.

### Task 4.2: Kurulum metni

**Files:**
- Modify: `src/hub_device.cpp` SoftAP HTML, `src/room_view.cpp` gerekirse
- Create: `docs/HEDIYE_KURULUM.md`

Kart metni (aynen kullanılabilir, adres Faz 1’e göre):

```text
DESP
1. Fişe tak.
2. Telefondan DESP-XXXX ağına bağlan. Şifre yok.
3. Açılan sayfada evinin Wi-Fi adını seç, şifreyi yaz, Bağlan.
4. Cihaz ekranındaki siteye gir. Ekrandaki 4 haneli kodu yaz.
5. Desp’ine isim ver, kendi 4 haneli şifreni koy.
6. Bundan sonra yalnız izlersin. Yemek, uyku, iş senden komut almaz.
Wi-Fi değişirse cihaz birkaç dakika içinde yeniden DESP-XXXX açar.
```

- [x] SoftAP sayfası Türkçe, tek iş: ağ + şifre + Bağlan.
- [x] `docs/HEDIYE_KURULUM.md` bu karttır. Secret yok.

### Task 4.3: Telefon provası (kullanıcı + cihaz gerekir)

Agent tek başına iPhone/Android kanıtlayamaz. Kullanıcı cihazı takınca:

- [ ] Android: captive portal veya `192.168.4.1` → kayıt → OLED kod.
- [ ] iPhone: aynı.
- [ ] Yanlış şifre: ~25 sn içinde SoftAP döner.
- [ ] STA kesilince ~3 dk içinde SoftAP döner.
- [ ] İsim sonrası ev ekranı, karakter odası görünür.

**Faz 4 bitti:** Adres tek, kart yazılı, en az bir Android ve bir iPhone kurulumu geçmiş. Telefon yoksa madde açık kalır; “bitti” denmez.

---

## Faz 5 — Yedi hayatın sunucuda dönmesi

Hedef: hediye günü 7 karakter hub’da yaşayabilsin; kullanıcı evlere gitmeden baksın.

### Task 5.1: Bütçe ve kota ölçümü

**Files:**
- Modify: gerekirse `hub/server.py` / Railway env (yalnız kullanıcı canlı değişiklik isterse)
- Test: mevcut bütçe testleri + kısa yerel 7 ajan gün simülasyonu

- [x] Yerel veya izinli canlıda 7 yaşam için bir günlük istek sayısı yazılır.
- [x] Sayı 400’ü veya Faz 1 model kotasını aşıyorsa tavan/katman değişmeden faz kapanmaz.
- [x] 402 / kota bitince K10: içerik `bekliyor`, sahte metin yok.

### Task 5.2: Çok cihaz

Kullanıcı kaç kart taktıysa o kadar. 4 kart varsa 4 ile kanıt; 7 vaadi 7 kartla kapanır.

- [ ] Her kart ayrı isim alır, ayrı slot.
- [ ] Admin: çevrimiçi, oda, yazılım sürümü.
- [ ] Bir tam gün: plan üretilir, cihaz oynatır, web `şimdi` ile kart odası uyumlu.
- [ ] Yeni dünyada o günün gazetesi doğar; eski Haldun/Refik satırı yok (sıfırlama sonrası).

### Task 5.3: Hub düşünce kalkış

- [x] Yerel bekçi testi veya izinli canlı: hub süreci ölünce yeniden başlar, dünya diskten durur gibi kalmaz.
- [x] `deploy/railway/start.py` “diskteki dünya korunuyor” yolu hediye dünyasını silmez.
- [x] `DESP_SEED_ID` yanlışlıkla değişip hediye dünyasını ezmesin; sıfırlama yordamı bunu açık yazar.

### Task 5.4: Admin yeterliliği

**Files:** `hub/web/admin.js`, `hub/live_scheduler.py` `admin_overview`

- [x] 7 slot, yaşayan sayısı, çevrimiçi cihaz, bütçe kullanılan/tavan, son tick hatası görünür.
- [x] PIN/token ekran görüntüsüne veya sohbete dökülmez.
- [x] Kullanıcı panelden “bu kart eski yazılımda” diyebilir (Faz 2 `Yazılım` alanı).

**Faz 5 bitti:** Bütçe yetiyor, eldeki kartlar birlikte yaşıyor, hub kalkıyor, admin 7 slotu gösteriyor. 7 fiziksel kart yoksa “7/7 cihaz kanıtı” açık kalır; hub’ın 7 slot kapasitesi yine de kapanmış olmalı.

---

## Faz 6 — Hediye yazılımını dondurma

Hedef: yılbaşına giden hub + firmware tek çift olsun.

### Task 6.1: Kararları koda işle

- [x] Faz 1’de kilitlenen 4 karar kodda / env’de durur.
- [x] Kilitlenmeyen karar için “hediye hali: mevcut davranış” yazılır; gizli pencere eklenmez.

### Task 6.2: Dar doğrulama

Sıra, paralel tam paket yok:

1. `free -h`
2. İlgili dar testler: OTA, gift reset, setup, firmware agenda
3. `pio run -e esp32c3`
4. Kullanıcı tam paket isterse `./scripts/verify_software.sh` tek başına

- [x] Kırmızı testin beklenen sonucunu değiştirerek yeşil yapılmaz.

### Task 6.3: Canlıya alma (yalnız kullanıcı “canlıya al” derse)

- [x] Hub dağıtımı dünya dosyasını silmez.
- [x] Canlı admin + site Faz 1 adresinde açılır.
- [x] Eski tek yuvalı kartlar hâlâ sync 200 alır (OTA alanı yok diye ölmez).

### Task 6.4: Son USB turu (yalnız kullanıcı kart taktıkça)

Her hediye kartı için:

1. by-id Espressif
2. Gerekirse NVS/erase (Faz 3.2)
3. OTA’lı son firmware USB
4. Açılışta kurulum ağı
5. İsteğe bağlı: bir kez OTA denemesi, sonra yeniden bağsız hediye hali

Kullanıcı 4 kart hazır dedi. Kalan kartlar geldikçe aynı imaj.

- [x] Hediye imajının `DESP_FW_VERSION` değeri kayıtlı: `2026.12.29-1`.
- [ ] Bu sürümden sonraki cihaz düzeltmesi OTA ile çıkar; USB istenmez.

### Task 6.5: Yılbaşı canlı sıfırlama (ayrı açık onay)

Kullanıcı “dünyayı sıfırla” demeden yapılmaz.

1. Volume yedeği
2. `gift_reset --apply` veya onaylı eşdeğer
3. 7 boş slot, yaşam 0
4. Site giriş sayfası
5. Eski Haldun/Refik adı yok

**Faz 6 ve ürün yazılımı bitti sayılır ancak:**

- Faz 1 dört karar yazılı
- Faz 2 OTA bir kartta USB’siz ikinci güncelleme ile kanıtlı
- Faz 3 sıfırlama komutu + bağsız kart yordamı hazır
- Faz 4 resmi adres + kurulum kartı + telefon provası
- Faz 5 bütçe + çoklu yaşam + admin
- Faz 6 dondurulmuş hub/firmware, son USB turu, yılbaşı sıfırlaması kullanıcı onaylı

Biri eksikse yüzde yüz denmez.

---

## Bu belgede olmayanlar

- Kutu, lehim, OLED montaj, güç adaptörü, 7 kasa
- Eski notlardaki arşiv bug avı
- Push / PR / force
- CH340, `ttyUSB*`
- Sohbete secret, PIN, token

## Review Focus

- Tek yuvalı eski kart, OTA alanı gelince çökmemeli.
- Yanlış SHA-256 cihazı tuğla yapmamalı.
- Hediye sıfırlama kuru çalışmada canlı dosya değiştirmemeli.
- OLED adresi ölü `desp.pages.dev` olmamalı (karar A ise).
- İki Espressif kart aynı anda takılıysa flash hedefi serial kimlikle seçilmeli.
