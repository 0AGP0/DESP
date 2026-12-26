# DESP — Sıfır Sürtünme Kurulum, Ücretsiz Domain ve Admin Paneli Tasarımı

**Tarih:** 26 Aralık 2026  
**Kapsam:** Yeni kullanıcı kurulum akışı (firmware + Hub + web), Cloudflare Pages ücretsiz `desp` domain proxy’si ve yerleşik `/admin` izleme & yönetim paneli.

---

## 1. Amaç ve Neden

DESP cihazını teknolojiye alışık olmayan bir kişiye **yalnızca cihazı eline vererek** (QR kartı, PIN kağıdı, `u01` kullanıcı adı veya teknik rehber olmadan) dakikalar içinde çalıştırabilmesi gerekiyor. Aynı zamanda:

- Kullanıcıların web’den giriş yaptığı adres uzun ve çirkin bir Railway adresi yerine ücretsiz, kısa, `desp` içeren temiz bir adres olmalı.
- Yönetici tüm kullanıcıların karakterlerini, canlı durumlarını, cihaz bağlantılarını ve sunucu sağlığını tek bir Türkçe panelden izleyip yeni kullanıcı / PIN / cihaz işlemlerini yapabilmeli.

### Hedefler
1. **Teknolojiye alışık olmayan kullanıcı için en kolay kurulum:** Şifresiz cihaz Wi-Fi’si, yalnız ev Wi-Fi seçimi, yanlış şifrede hızlı kurtarma, cihaz ekranında kocaman 4 haneli kurulum kodu, web’de tek seferde isim + kendi 4 haneli şifresini belirleyip doğrudan canlı ekrana geçme.
2. **Aynı evde birden fazla DESP cihazı desteği:** Her cihaz kendi donanım kimliğine (`DESP-AABBCC`) ve kendi benzersiz 4 haneli kurulum koduna sahip olur; aynı evdeki cihazlar asla karışmaz.
3. **Sınırsız otomatik slot büyümesi:** 7’den fazla cihaz veya kullanıcı geldiğinde sistem boş slot yoksa otomatik yeni slot oluşturur.
4. **Ücretsiz kısa `desp` domain’i:** Cloudflare Pages (`desp.pages.dev` / müsaitse `desp.pages.dev`) + Functions reverse proxy ile Railway Hub’a otomatik HTTPS’li yönlendirme.
5. **Yerleşik `/admin` paneli:** Ek sunucu/bağımlılık olmadan Hub içinde çalışan, tüm karakterleri ve kullanıcıları izleyen ve yöneten tam Türkçe yönetim arayüzü.

### Kapsam Dışı (Non-goals)
- K9 ürün kuralının bozulması: son kullanıcı web yüzeyi kurulumdaki isim/şifre adımı dışında salt okunur kalır; oyun müdahale/komut butonları eklenmez.
- Admin panelinden karakterin ihtiyaç/para/ruh hali/planına oyun içi hile veya müdahale yapmak (admin paneli izleme + kullanıcı/cihaz kurulum yönetimi yapar).
- Ücretli kök domain (`.com` / `.app`) satın alma (ileride istenirse Cloudflare Pages özel domain ayarıyla tek adımda eklenebilir).
- ESP32 OTA yazılım güncellemesi (v1’de USB üzerinden tek sefer flash).

### Anti-goals (Başarısızlık Sayılacak Durumlar)
- Kurulum sırasında kullanıcının OLED’den uzun Wi-Fi şifresi (`desp-13D318`) veya `u01` gibi teknik kimlik okuması/yazması.
- Yanlış ev Wi-Fi şifresi girilince cihazın 15 dakika boyunca yanıt vermemesi.
- Cloudflare proxy arkasında tüm kullanıcıların aynı IP görünüp rate-limit’e takılması.
- Mevcut sahiplenme/cihaz/portal testlerinin (`test_ownership`, `test_portal`, `test_device_e2e`, `test_hub`) veya aktif kullanıcıların (ör. `Haldun Fikret` / `u01`) bozulması.

---

## 2. Seçilen Yaklaşımlar ve Ödünleşimler

### 2.1 Yeni Kullanıcı Kurulumu
- **Değerlendirilen Yaklaşım 1 (Tek ekranda Wi-Fi + İsim + Şifre):** Cihazın SoftAP sayfasında her şeyi almak. *Elendi:* iOS/Android captive portal penceresi oturumu normal Safari/Chrome’a taşımadığı için kullanıcı ev Wi-Fi’sine geçince tarayıcıyı açıp tekrar giriş yapmak zorunda kalıyor; ayrıca AP+STA kanal değişimi telefonu kurulum sırasında erken düşürebiliyor.
- **Seçilen — Yaklaşım 2 (Önce cihazda yalnız Wi-Fi, sonra OLED’deki 4 haneli kodla siteden isim + şifre):**
  - Cihaz kurulumu 10 saniyelik tek iş olur (yalnız ev Wi-Fi seç + şifre yaz).
  - Cihaz ev Wi-Fi’sine bağlanınca sunucudan kendine özel 4 haneli kurulum kodu alır ve OLED ekranında büyükçe gösterir.
  - Kullanıcı normal Safari/Chrome’dan kısa siteye girip ekrandaki 4 haneli kodu yazar, Desp’ine isim ve kendi 4 haneli şifresini verir ve **tekrar giriş yapmadan** anında canlı ekrana düşer (tarayıcı oturumu kalıcı hatırlar).
  - Aynı evde 2+ cihaz olsa bile her cihazın ekranında kendi ayrı kodu görünür; asla karışmaz.

### 2.2 Ücretsiz Domain
- **Değerlendirilen Yol A (Railway alt alanı `desp.up.railway.app`):** Sıfır ekstra servis ama URL uzun ve `.up.railway.app` uzantılı.
- **Seçilen — Yol B (Cloudflare Pages `desp.pages.dev` + Functions reverse proxy):** Ücretsiz, otomatik HTTPS, kısa ve temiz adres, günde 100.000 istek ücretsiz, ileride özel domain alınırsa tek tıkla bağlanır. ESP32-C3 cihazlar arka planda mevcut Railway TCP proxy (hafif HTTP) üzerinden konuşmaya devam eder; kullanıcı bunu görmez.

### 2.3 Slot Büyümesi
- **Değerlendirilen (Yalnız admin eklesin):** Yeni cihazı vermeden önce her seferinde admin panelinden slot açma zorunluluğu getirir.
- **Seçilen — Otomatik büyüme (`auto_grow`):** Yeni cihaz bağlandığında boş slot varsa ilk boş slotu alır; boş slot kalmamışsa Hub otomatik olarak yeni bir slot (`desp-cast-08`, `desp-cast-09`, …) oluşturur. Admin panelinden manuel slot ekleme de ayrıca desteklenir.

### 2.4 Admin Paneli
- **Değerlendirilen (Ayrı React/Next.js uygulaması):** Sıfır bağımlılıklı Python Hub mimarisine gereksiz build ve ikinci deploy maliyeti ekler.
- **Seçilen — Hub içine yerleşik `/admin`:** `hub/server.py` içinde `/admin` rotası, `hub/web/admin.html` + `admin.js` + `admin.css` ve `/api/admin/*` uç noktaları. Mevcut Railway deploy’una ve Cloudflare Pages proxy’sine kendiliğinden dahil olur.

---

## 3. Teknik Tasarım

### 3.1 Parça 1 — Cihaz Kurulumu ve Firmware (`src/hub_device.cpp`, `src/room_view.cpp`, `include/room_view.h`, `secrets/hub.h`)

#### A. Şifresiz SoftAP ve Captive Portal
- SoftAP şifresiz açılır: `WiFi.softAP(s_apSsid, nullptr, 1, 0, 2)` (SSID: `DESP-AABBCC`, MAC son 3 bayt — aynı evde çoklu cihazda benzersiz).
- Captive portal otomatik açılış uç noktaları `WebServer`’a eklenir:
  - `/generate_204`, `/gen_204` (Android)
  - `/hotspot-detect.html`, `/library/test/success.html` (iOS/macOS)
  - `/ncsi.txt`, `/connecttest.txt` (Windows)
  - Hepsi `302` ile `http://192.168.4.1/` adresine yönlendirir.
- SoftAP HTML sayfası (`handleRoot`) aşırı sadeleştirilir:
  - **1. Ev Wi-Fi ağını seç** (otomatik tarama + sinyal çubuğu + *Yenile* + *Başka ağ gir*).
  - **2. Wi-Fi şifresi** (*Göster/Gizle* düğmesi; açık ağ seçildiyse şifre zorunlu değil).
  - **Tek düğme:** `Bağlan`.
  - **Kaldırılanlar:** Eşleştirme kodu / PIN alanı, hub host/port görünür alanları. (Hub host/port `DESP_HUB_HOST` / `DESP_HUB_PORT` olarak firmware sabitinden gelir; NVS’de kayıtlı özel endpoint varsa korunur.)
- `/save` ekranı net Türkçe bilgi verir: *"Kaydedildi! Cihaz ev Wi-Fi’sine bağlanıyor. Birkaç saniye içinde cihazın ekranında 4 haneli kurulum kodu çıkacak."*

#### B. Yanlış Wi-Fi Şifresinde Hızlı Kurtarma
- NVS (`desp_hub` namespace) içine `bool wifi_ok` alanı eklenir:
  - `/save` yeni Wi-Fi kaydettiğinde `wifi_ok = false` yazar ve yeniden başlar.
  - Boot sonrası `wifi_ok == false` iken cihaz **25 saniye** içinde ev Wi-Fi’sine bağlanamazsa 15 dakika beklemez; anında `startPortalWithNotice("WiFi baglanamadi")` ile SoftAP’ı geri açar ve OLED’de *"WiFi hata / Sifreyi kontrol et"* + `DESP-AABBCC` gösterir.
  - STA `WL_CONNECTED` olduğu an `wifi_ok = true` NVS’ye yazılır.
  - Daha önce bağlanmış (`wifi_ok == true`) bir cihazda geçici modem/elektrik kesintisi olursa mevcut ~15 dk kurtarma penceresi (`kSoftApReopenMs`) korunur; cihaz her kısa kesintide AP’ye düşmez.

#### C. OLED Kurulum ve Kod Ekranları (`src/room_view.cpp`)
- **SoftAP Kurulum Ekranı (`s_portal == true`):**
  - Satır 1: `DESP Kurulum` (hata varsa `WiFi baglanamadi`)
  - Satır 2: `Wi-Fi sec (sifresiz):`
  - Satır 3: `DESP-13D318`
  - Satır 4: `Telefondan baglan` (radyo dinlenmedeyse `Birazdan acilir`)
- **Kurulum Kodu Ekranı (`s_pendingName == true`):**
  - `roomViewSetSetupCode(const char *host, const char *code)` eklenir.
  - OLED çizimi:
    - Üst satır (`size=1`): `desp.pages.dev` (Hub’dan gelen `portal_host`, yoksa `DESP_PORTAL_HOST` fallback, yoksa `Siteye gir:`)
    - Orta satır (`size=1`): `Kurulum kodu:`
    - Alt satır (`size=2`, ortalanmış): `4821` (eğer kod henüz gelmediyse `Isim bekleniyor`)
  - `s_pendingName` durumu artık `s_setupCode` ve `s_portalHost` alanlarını `bind` ve `sync` yanıtlarından günceller.

#### D. Cihaz Firmware Sabiti (`secrets/hub.h`)
- İsteğe bağlı fallback `#ifndef DESP_PORTAL_HOST` (`""` varsayılan) tanımlanır; asıl adres Hub yanıtındaki `portal_host` alanından dinamik gelir (`DESP_PUBLIC_HOST` ortam değişkeni). Böylece domain değiştiğinde cihazı yeniden flash etmek gerekmez.

---

### 3.2 Parça 2 — Hub Sahiplenme, Otomatik Slot ve Aktivasyon API’leri (`hub/ownership.py`, `hub/live_scheduler.py`, `hub/server.py`, `hub/rate_limit.py`)

#### A. Slot Veri Modeli (`cast.json` — geriye uyumlu)
Mevcut alanlara yalnızca üç opsiyonel alan eklenir:
- `setup_code: str | None` — cihaz bağlı, henüz yaşamayan slotun OLED’de gösterilen 4 haneli tek seferlik kurulum kodu (varsayılan `None`).
- `reserved: bool` — admin tarafından belirli bir kişi için özel kullanıcı adı/PIN ile ayrılmış slot; tokensız otomatik cihaz eşleşmesi bu slotu kapmaz (varsayılan `False`).
- `pending_device_id: str | None` — admin tarafından bu slota aktarılması/bağlanması onaylanan `device_id` (cihaz bir sonraki bind/sync turunda bu slota otomatik bağlanır, sonra `None` olur).
- Eski `cast.json` dosyaları sorunsuz yüklenir; mevcut yaşayan karakterlerde (`life_started == True`) `setup_code` her zaman `None` olur.

#### B. Cihaz Otomatik Eşleştirme (`POST /api/device/bind`) ve Güvenlik
`POST /api/device/bind` mevcut sözleşmeyi (**`claim_token`**, **`viewer_token`**, **`pair_pin`**, **`device_secret`**) %100 korur; ek olarak **`token` ve `pair_pin` boş geldiğinde** şu kurallarla çalışır:
1. **Provisioning koruması (kendi teknik kararım):** Hub’da `DESP_PROVISION_KEY` ortam değişkeni tanımlıysa, tokensız otomatik `bind` isteklerinde `X-Provision-Key` başlığı (`hmac.compare_digest`) zorunludur; eşleşmezse `403 provision_key_required`. Firmware (`src/hub_device.cpp`) `DESP_PROVISION_KEY` (varsayılan `secrets/hub.h` içindeki `DESP_DEVICE_SECRET`) değerini bu başlıkla gönderir. Ortam değişkeni boşsa (yerel dev/test) zorunlu değildir.
2. `device_id` zorunlu (boş/64 karakter üstü → `400 invalid_device`).
3. **Admin tarafından atanmış bekleyen cihaz eşleşmesi (`pending_device_id`):** Herhangi bir slotta `row["pending_device_id"] == device_id` varsa (yaşayan veya bekleyen fark etmez), cihaz doğrudan bu slota bağlanır, yeni `device_secret` üretilir ve `pending_device_id = None` yapılır. *(Donanım bozulduğunda / NVS sıfırlandığında mevcut yaşayan karaktere cihaz bağlamanın temiz yolu.)*
4. **Aynı `device_id` ile daha önce bağlanmış slot varsa:**
   - Eğer o slot henüz yaşamıyorsa (`not is_living(row)`): mevcut slot yeniden kullanılır, yeni `device_secret` üretilir ve `setup_code` korunur (yoksa yeni 4 haneli benzersiz `setup_code` atanır).
   - Eğer o slot zaten yaşıyorsa (`is_living(row)`): mevcut güvenlik kuralı aynen geçerlidir — geçerli `current_device_secret` verilmemişse `403 device_secret_required` döner (sahipli cihazın sırrı asla ezilmez).
5. **Aynı `device_id` yoksa:**
   - İlk boş ve rezervesiz slot (`not row.get("device_id") and not is_living(row) and not row.get("reborn_as") and not row.get("reserved")`) seçilir.
   - Boş slot kalmamışsa (`auto_grow`): bekleyen (yaşamayan) slot sayısı `DESP_MAX_PENDING_SLOTS` (varsayılan `30`) altındaysa bir sonraki sıra numarasıyla (`desp-cast-08`, `desp-cast-09`, …, `portal_user = u08`, …) yeni boş slot oluşturulup `self.cast` ve `self.by_id` içine eklenir. Tavan aşılmışsa `429 pending_slots_full` döner.
6. Seçilen/oluşturulan boş slota `device_id`, yeni `device_secret` ve tüm aktif/bekleyen slotlar arasında benzersiz 4 haneli `setup_code` atanır ve `cast.json` atomik kaydedilir. `setup_code` için zaman aşımı (TTL) uygulanmaz; kullanıcı cihazı ertesi gün bile kurabilir; aktivasyon tamamlandığı an `setup_code = None` olarak tüketilir.
7. Yanıt:
   ```json
   {
     "agent_id": "desp-cast-02",
     "device_secret": "...",
     "life_started": false,
     "setup_code": "4821",
     "portal_host": "desp.pages.dev"
   }
   ```
8. `GET /api/device/<aid>/sync`: slot henüz yaşamıyorsa (`not is_living`) yanıta `setup_code` (yoksa üretilip kaydedilir) ve `portal_host` eklenir. Yaşamaya başladığında (`life_started == true`) mevcut sync payload’ı döner (`setup_code` artık yoktur). Ayrıca admin bu cihazı başka bir yaşayan slota aktardıysa, cihaz `sync` sırasında `403` alıp yeniden `bind` attığında 3. kural (`pending_device_id`) sayesinde saniyeler içinde yeni atandığı yaşayan karaktere bağlanır.

#### C. Yeni Kurulum Kodu Uç Noktaları
- Rate limit: `rlim.SETUP_CODE` (IP başına 60 saniyede en fazla 10 istek — 4 haneli kod için brute-force koruması).
- **`GET /api/setup/<code>`** (herkese açık, rate-limited):
  - 4 haneli sayısal kod değilse → `400 {"error": "invalid_code", "message": "4 haneli kurulum kodunu gir."}`.
  - Eşleşen ve `not is_living(row)` slot yoksa → `404 {"error": "unknown_code", "message": "Bu kurulum kodu bulunamadı. Cihazının ekranındaki kodu kontrol et."}`.
  - Eşleşirse → `200 {"status": "ready", "agent_id": row["agent_id"], "device_id": row.get("device_id")}` (asla `claim_token` veya `device_secret` sızdırmaz!).
- **`POST /api/setup/<code>`** `{ "name": "Pamuk", "pin": "1234" }` (herkese açık, rate-limited):
  - Kodu doğrular (yoksa `404 unknown_code`; zaten yaşamışsa `409 already_active`).
  - İsmi doğrular (`own.validate_name` + büyük/küçük harf duyarsız benzersizlik — hata ise `400 invalid_name` veya `409 name_taken`).
  - PIN’i doğrular (tam 4 rakam `^\d{4}$` — hata ise `400 invalid_pin`, Türkçe mesaj: *"Şifre 4 rakamdan oluşmalı."*).
  - Ortak yaşam başlatma yardımcısını (`_activate_slot`) çağırır: RNG kişilik doğar (`ws.born_character`), `life_started = True`, `viewer_token` üretilir, `claim_token` rotate edilir, `portal_pin = pin`, `setup_code = None`, `claimed_at` yazılır, world ajanı oluşturulur, `self.engine = None` ile gün içine katılır.
  - Yanıt `200`:
    ```json
    {
      "status": "active",
      "agent_id": "desp-cast-02",
      "name": "Pamuk",
      "viewer_token": "...",
      "view_path": "/web/app.html?view=..."
    }
    ```

#### D. İsimle Portal Girişi (`POST /api/portal/login` — geriye uyumlu)
- Kullanıcı `user` alanına **Desp’inin adını** (ör. `"Pamuk"`, `"pamuk"`, `"Haldun Fikret"`, Türkçe büyük/küçük harf duyarsız, fazla boşluk kırpılmış) **veya** eski `portal_user` değerini (ör. `"u01"`) yazabilir.
- `pin` eşleşmesi `hmac.compare_digest` ile yapılır.
- Önce `portal_user` eşleşmesine, bulunamazsa yaşayan karakterlerin normalize edilmiş `name` eşleşmesine bakılır. (İsimler zaten benzersiz olduğu için çakışma olmaz.)
- Mevcut `portal_login` yanıt formatı birebir korunur.

#### E. Proxy Arkasında Gerçek İstemci IP’si (`hub/server.py`)
- Ortam değişkeni `DESP_TRUST_PROXY=1` (Cloudflare Pages / Railway arkasında açık; yerel testlerde varsayılan kapalı) ayarlıysa `_client_key()` sırayla `CF-Connecting-IP`, sonra `X-Forwarded-For` ilk IP’si, yoksa `client_address[0]` döner.
- Ortam değişkeni `DESP_PUBLIC_HOST` (ör. `desp.pages.dev`) tanımlıysa `bind` ve `sync` yanıtlarındaki `portal_host` buradan döner; boşsa `""` döner.

---

### 3.3 Parça 3 — Web Giriş & Yeni Kurulum Ekranı + PWA (`hub/web/index.html`, `hub/web/manifest.json`, `hub/web/app.html`)

- **Giriş sayfası (`/`, `hub/web/index.html`):**
  - Aynı koyu DESP tasarımı (`auth.css`), tek temiz kart:
    - **Varsayılan görünüm ("Giriş"):**
      - Başlık: `Desp’ini aç`
      - Alan 1: `Desp’inin adı` (placeholder: `ör. Pamuk`; eski `u01` de kabul edilir)
      - Alan 2: `4 haneli şifre` (sayısal klavye, göz ikonuyla göster/gizle)
      - Ana buton: `Giriş yap`
      - Ayırıcı + ikincil buton: `Yeni DESP cihazı kur`
    - **"Yeni DESP cihazı kur" görünümü (aynı sayfada geçişli):**
      - Başlık: `Yeni DESP kur`
      - Kısa rehber satırı: *"Cihazını ev Wi-Fi’sine bağladıktan sonra ekranında çıkan 4 haneli kodu yaz."*
      - **Adım 1:** Büyük 4 haneli kod girişi (`inputmode="numeric"`, `maxlength="4"`) → `Devam et` (`GET /api/setup/<code>`).
      - **Adım 2 (kod onaylanınca aynı kartta açılır):**
        - `Desp’ine isim ver` (2–16 harf)
        - `4 haneli giriş şifresi seç` (istediği 4 rakam, açık görünür veya göster/gizle)
        - Buton: `Hayatı başlat` (`POST /api/setup/<code>`)
      - Başarıda `localStorage.desp_viewer_token` kaydedilir ve doğrudan `/web/app.html?view=...` açılır.
  - Eski `/?claim=...` bağlantıları `app.html`’de çalışmaya devam eder (geriye uyumlu).
- **PWA Temeli (`hub/web/manifest.json` + meta etiketleri):**
  - `name: "DESP"`, `short_name: "DESP"`, `display: "standalone"`, `theme_color: "#0c0c0e"`, `background_color: "#0c0c0e"`, `start_url: "/"` + sade SVG/PNG ikon.
  - Kullanıcı telefonundan "Ana Ekrana Ekle" dediğinde adres çubuğu olmadan uygulama gibi açılır.
- **Canlı Takip Ekranı (`hub/web/app.html` + `hub/web/api-map.js`):**
  - Admin modunda (`hubToken()` mevcutsa) URL’deki `?agent=<agent_id>` parametresi `loadBundle(preferredId)`’ye geçilir. Böylece admin panelinden tıklanan herhangi bir karakterin tam canlı ekranı doğrudan açılır.

---

### 3.4 Parça 4 — Ücretsiz Domain: Cloudflare Pages Proxy (`deploy/cloudflare-pages/`)

Repo içinde küçük, kendi kendine yeten bir klasör eklenir:
- `deploy/cloudflare-pages/functions/[[path]].js`
  - Cloudflare Pages Functions yakalayıcısı (`onRequest(context)`).
  - `context.env.DESP_ORIGIN` ortam değişkeninden Railway Hub adresini alır (ör. `https://desp-production-xxxx.up.railway.app`).
  - **Güvenlik (kendi teknik kararım):** `/api/device/*` yolları Cloudflare web proxy’sinden `404` ile kapatılır (ESP32-C3 cihazlar Railway TCP proxy üzerinden bağlanır; web domain’inden cihaz uç noktalarına erişim gerekmez).
  - Diğer tüm yolların query string, HTTP metodu, gövde ve gerekli başlıklarını (`Authorization`, `Content-Type`, `Accept`, `Cookie`, `CF-Connecting-IP`) hedef Hub’a iletir.
  - Yanıt başlıklarında `Cache-Control: no-store` korunur (canlı veriler önbelleklenmez); `Location` yönlendirmesi varsa origin’i proxy domain’ine göre korur.
  - `DESP_ORIGIN` tanımlı değilse anlaşılır `503` mesajı döner.
- `deploy/cloudflare-pages/index.html` (fallback boş yer tutucu — tüm istekler `[[path]].js` üzerinden Hub’a gider).
- `deploy/cloudflare-pages/README.md` — 3 dakikalık kurulum kılavuzu:
  1. Ücretsiz Cloudflare hesabı aç → Workers & Pages → Create → Pages → Git repo’yu bağla (veya `wrangler pages deploy`).
  2. Proje adı: `desp-ev` (veya müsaitse `desp`) → adres `https://desp.pages.dev`.
  3. Root directory: `deploy/cloudflare-pages`, build command boş, build output `.`.
  4. Environment variable: `DESP_ORIGIN = https://<railway-url>`.
  5. Railway servisinde ortam değişkenleri ekle: `DESP_PUBLIC_HOST = desp.pages.dev`, `DESP_TRUST_PROXY = 1`.

---

### 3.5 Parça 5 — Admin Paneli (`/admin`, `hub/web/admin.html`, `hub/web/admin.js`, `hub/web/admin.css`, `hub/server.py`)

#### A. Admin API Uç Noktaları (Tümü `access == "admin"` zorunlu)
1. **`GET /api/admin/overview`**
   - Döner:
     - `health`: `scheduler.health_snapshot()` (oyun günü, saati, tick zamanı, hata, uptime, arka plan durumu, offline bayrağı)
     - `budget`: günlük LLM bütçe özeti (`used`, `limit`, `remaining`, `day`)
     - `public_host`: `DESP_PUBLIC_HOST` (giriş mesajı/link oluşturma için)
     - `summary`: `{ total_slots, living_count, alive_count, pending_count, empty_count, dead_count, online_devices, bound_devices }`
     - `slots`: her slot (yalnız aktif zincir uçları + istenirse `reborn_as` geçmişi işaretli) için:
       - Kimlik & durum: `agent_id`, `name`, `status` (`active` | `dead` | `pending_setup` | `empty` | `reborn`), `alive`, `life_started`, `claimed_at`, `predecessor`, `reborn_as`
       - Giriş & kurulum: `portal_user`, `portal_pin`, `setup_code`, `viewer_token`, `view_path`, `claim_path`
       - Cihaz: `device_id`, `device_online`, `device_last_seen`, `device_room`, `device_pose`
       - Canlı karakter özeti (yaşıyorsa): `archetype`, `age`, `life_stage`, `career_title`, `current_room`, `presence`, `away_place`, `now_doing`, `health`, `mood`, `vitality`, `depression`, `depression_stage`, `money`, `debt`, `invested`, `rent_due_in_days`, `needs`, `critical_needs` (35 altı veya 50 altı olanlar), `alerts_count`, `death_cause`, `death_room`
2. **`POST /api/admin/slots`** `{ "portal_user"?: "...", "portal_pin"?: "1234", "reserved"?: true }`
   - Yeni boş slot oluşturur (sıradaki `desp-cast-NN`), `cast.json` kaydeder, yeni slot özetini döner (`201`).
   - Özel `portal_user` veya `portal_pin` verildiyse varsayılan `reserved = True` (tokensız cihazların bu özel hesabı kapmasını önler); hiçbiri verilmediyse `reserved = False`.
   - `portal_user` verilmişse çakışma kontrolü yapar (`409 user_taken`); `portal_pin` verilmişse 4 rakam doğrular (`400 invalid_pin`).
3. **`POST /api/admin/slots/<agent_id>/credentials`** `{ "portal_user"?: "...", "portal_pin"?: "1234", "regenerate_pin"?: true }`
   - Kullanıcının giriş adını ve/veya 4 haneli PIN’ini günceller (veya rastgele yeni 4 haneli PIN üretir).
   - Validasyon: kullanıcı adı benzersizlik (`409`), PIN 4 rakam (`400`).
4. **`POST /api/admin/slots/<agent_id>/unbind-device`** `{}`
   - Slottaki `device_id`, `device_secret`, `pending_device_id` (ve slot henüz yaşamıyorsa `setup_code`) alanlarını temizler; in-memory `device_heartbeats` kaydını siler; `cast.json` kaydeder.
   - Bir cihaz başka birine verilirken veya yeniden kurulurken temiz sıfırlama sağlar.
5. **`POST /api/admin/slots/<agent_id>/assign-device`** `{ "device_id": "esp-13D318" }`
   - Yaşayan (veya rezerve) bir slota donanım değiştirme / yeniden flash sonrası belirli bir cihazı bağlar.
   - Eğer `device_id` hâlihazırda henüz yaşamayan geçici bir slota bağlıysa o geçici slotun `device_id`/`device_secret`/`setup_code` bağlantısını çözer; hedef slotta `pending_device_id = device_id` yazar ve hedef slotun eski `device_secret`’ını sıfırlar. Cihaz bir sonraki `sync`/`bind` turunda (~4–10 sn) hedef karaktere otomatik bağlanır. (Başka bir **yaşayan** karaktere bağlı cihaz önce `unbind-device` yapılmadan çalınamaz → `409 device_in_use`.)
6. **`POST /api/admin/slots/<agent_id>/rotate-viewer`** `{}`
   - Yaşayan slotun `viewer_token` değerini yeniler; eski izleme bağlantısını geçersiz kılar.
7. **`POST /api/admin/slots/<agent_id>/delete`** `{}`
   - Yalnız henüz yaşamamış (`not life_started`) boş/bekleyen bir slotu `cast.json`’dan kaldırır (yaşayan veya vefat etmiş karakter asla silinmez → `409 cannot_delete_living`).
8. Mevcut `GET /api/admin/claims`, `GET /api/home?agent=<aid>`, `GET /api/agents/<aid>`, `GET /api/threads?agent=<aid>` uç noktaları bozulmadan çalışır.

#### B. Admin Arayüzü (`/admin` → `hub/web/admin.html`)
- **Rota:** `GET /admin` → `WEB_DIR / "admin.html"` (ayrıca `/web/admin.html` de çalışır).
- **Görsel dil (`desp-game-ui` + "Warm Nocturnal Hardware"):**
  - Zemin `#0c0c0e`, kart/panel `#1a1a1f`, kenarlık `#2d2d36`, vurgu amber `#e8b84a`, sağlıklı teal `#4cc9b0`, kritik mercan `#ef7a6b`, kemik yazı `#faf8f4`.
  - **Salt Türkçe etiketler, kısaltma yok** (`Canlılık`, `Sağlık`, `Ruh hali`, `Yapay zekâ bütçesi`, `Çevrimiçi`, `Kurulum kodu`, `İzleme bağlantısı`).
- **Admin Giriş Ekranı:**
  - Token yoksa yalnız temiz bir "Yönetici Girişi" kartı görünür (şifre alanı + "Bu tarayıcıda hatırla" kutusu + "Giriş yap").
  - Token `/api/admin/overview` ile doğrulanır; 401 ise *"Yönetici anahtarı geçersiz."* yazar.
- **Ana Yönetim Ekranı:**
  1. **Üst çubuk:** `DESP · Yönetim`, oyun günü ve saati, otomatik yenileme (30 sn) göstergesi, `Yenile`, `+ Yeni kullanıcı`, `Çıkış`.
  2. **4 Özet Kartı:**
     - **Sunucu:** Canlı / Hata + son döngü zamanı + çalışma süresi.
     - **Yapay zekâ bütçesi:** İlerleme çubuğu + `kullanılan / toplam`.
     - **Karakterler:** Yaşayan, kurulum bekleyen, boş ve vefat sayıları.
     - **Cihazlar:** Çevrimiçi / toplam bağlı cihaz.
  3. **Filtre ve Arama Çubuğu:** `Tümü`, `Yaşayanlar`, `Kurulum bekleyenler`, `Boş slotlar`, `Çevrimdışı cihazlar` + isim/cihaz/kod arama.
  4. **Karakter & Kullanıcı Listesi (masaüstünde düzenli tablo, mobilde kart):**
     - Sütunlar: **Karakter** (isim, yaş/evre, meslek, durum rozeti), **Cihaz** (çevrimiçi nokta, `esp-…`, son görülme veya aktif `Kurulum kodu: 4821`), **Şimdi** (oda/yer + eylem), **Durum** (sağlık, ruh hali, canlılık çubukları + kritik ihtiyaç rozetleri), **Ekonomi** (para, borç, kira günü), **Giriş** (Desp adı / kullanıcı + maskeli PIN + göster), **İşlemler** (`İncele`, `Canlı ekran`, `Bilgiyi kopyala`).
  5. **Sağ Detay ve Yönetim Çekmecesi (`İncele`ye tıklayınca):**
     - **Özet sekmesi:** `/api/home?agent=<aid>` ve `/api/threads?agent=<aid>` verisiyle 6 ihtiyaç çubuğu, aktif uyarılar, son düşünceler, uyku, evcil hayvan, siparişler, ilişkiler, son 10 günlük olayı, son mesajlaşmalar + `Tam canlı ekranda aç` bağlantısı (`/web/app.html?agent=<aid>` — admin token `sessionStorage` ile paylaşılır).
     - **Yönetim sekmesi:**
       - Kullanıcı adı ve 4 haneli PIN güncelleme formu + `Yeni PIN üret` düğmesi.
       - Hazır WhatsApp/SMS giriş mesajı önizlemesi ve tek tık `Kopyala` (domain + Desp adı + PIN + tek-tık izleme linki).
       - Cihaz bağla / değiştir (`assign-device`: bekleyen cihazlar listesinden seç veya `device_id` yaz) ve cihaz bağlantısını kaldır (`unbind-device`, onaylı).
       - İzleme bağlantısını yenile (`rotate-viewer`, onay kutusuyla).
       - Yaşamamış boş/bekleyen slot için `Slotu sil` (`delete`, onaylı).
  6. **"+ Yeni kullanıcı" penceresi:** Tek tıkla (boş bırakılırsa otomatik kullanıcı/PIN) veya özel kullanıcı/PIN girerek yeni slot açar.

---

## 4. Kurulum Sonrası Uçtan Uca Kullanıcı Akışı

1. **Sen (admin):** Cihazı kutudan çıkarıp arkadaşının eline veriyorsun (hiçbir kağıt/QR/PIN vermeden).
2. **Kullanıcı — 1. Adım (10 sn):** Cihazı fişe takar → OLED’de `DESP-13D318 (sifresiz)` yazar → telefondan o Wi-Fi’ye dokunur → açılan tek ekranda ev Wi-Fi’sini seçip şifresini girer. *(Şifre yanlışsa 25 sn içinde cihaz bunu OLED’de söyleyip ağı geri açar.)*
3. **Kullanıcı — 2. Adım (20 sn):** Cihaz ev Wi-Fi’sine bağlanır, OLED’de `desp.pages.dev` ve kocaman `4821` çıkar. Kullanıcı normal tarayıcısından `desp.pages.dev` açar → `Yeni DESP cihazı kur` → `4821` yazar → Desp’ine adını (*Pamuk*) ve 4 haneli kolay şifresini (*1234*) koyar → `Hayatı başlat`.
4. **Bitti:** Tarayıcı doğrudan Pamuk’un canlı sayfasını açar ve oturumu hatırlar (isterse *Ana Ekrana Ekle*). OLED ekranda Pamuk evinde yürümeye başlar.
5. **Aynı evde 2. cihaz:** İkinci cihazı fişe takınca ayrı `DESP-A2B4C6` ağı ve ayrı kurulum kodu (ör. `9173`) çıkar; ikinci kişi kendi telefonundan aynı adımları yapar, hiçbir şey karışmaz.
6. **Yönetim:** Sen `/admin` sayfasına girip Pamuk, Limon ve tüm diğer karakterlerin canlı sağlığını, parasını, günlüğünü, çevrimiçi cihazlarını görür; PIN unutan olursa tek tıkla giriş mesajını kopyalayıp atarsın.

---

## 5. Geliştiriciye (Planlayıcıya) Bırakılan Ayrıntılar

- `admin.css` ve `admin.js` içindeki kesin grid kırılım noktaları, animasyon süreleri ve SVG ikon çizimleri (`desp-game-ui` token’larına sadık kalmak şartıyla).
- `setup_code` üretiminde kaçınılacak zayıf desen olup olmayacağı (ör. `0000` hariç rastgele 1000–9999 yeterlidir).
- Birim ve entegrasyon test dosya yerleşimi (`hub/test_setup_flow.py`, `hub/test_admin.py` veya mevcut `test_portal.py` / `test_ownership.py` genişletmesi) — tüm mevcut testlerin kırmızıya düşmemesi zorunludur.
- Cloudflare Pages proxy’de `index.html` yer tutucu içeriği ve `wrangler.toml` eklenip eklenmeyeceği.
