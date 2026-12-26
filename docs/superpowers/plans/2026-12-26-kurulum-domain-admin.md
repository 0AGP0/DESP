# DESP — Sıfır Sürtünme Kurulum, Ücretsiz Domain ve Admin Paneli Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Teknolojiye alışık olmayan kullanıcıların yalnız cihazı fişe takıp ev Wi-Fi’sini girerek OLED ekrandaki 4 haneli kodla `desp.pages.dev` üzerinden karakterlerini başlatabilmesini, Hub’ın ücretsiz Cloudflare Pages proxy’siyle kısa domain’den yayınlanmasını ve tüm karakter/cihazların yerleşik `/admin` panelinden izlenip yönetilmesini sağlamak.

**Architecture:** ESP32-C3 şifresiz SoftAP ile yalnız ev Wi-Fi’sini alır, Hub’a tokensız otomatik bağlanır (`X-Provision-Key` destekli), 4 haneli tek seferlik `setup_code` ve `portal_host` alıp OLED’de gösterir. Hub (`hub/server.py`, `hub/live_scheduler.py`, `hub/ownership.py`) `/api/setup/<code>`, isimle girişli `/api/portal/login` ve `/api/admin/*` uç noktalarını sıfır dış bağımlılıkla sunar; Cloudflare Pages Functions (`deploy/cloudflare-pages/functions/[[path]].js`) `desp.pages.dev` → Railway Hub reverse proxy’si olur ve `/api/device/*` yollarını web’den kapatır.

**Tech Stack:** Python 3.11+ stdlib (`unittest`, `ThreadingHTTPServer`), vanilla HTML/CSS/JS (`desp-game-ui` koyu tasarım), Cloudflare Pages Functions (JS), ESP32-C3 Arduino/PlatformIO (`pio run -e esp32c3`).

**Spec:** `docs/superpowers/specs/2026-12-26-kurulum-domain-admin-design.md`

## Global Constraints

- Sıfır dış Python bağımlılığı (yalnız stdlib); web tarafında build/bundler yok (vanilla HTML/CSS/JS).
- Tüm kullanıcı ve admin UI metinleri salt Türkçe, kısaltma yok (`desp-game-ui` kuralları).
- K9 kuralı korunur: son kullanıcı web ekranında kurulum adımı dışında oyun müdahale butonu yok; admin paneli oyun içi hile/müdahale yapmaz (yalnız izleme + kullanıcı/cihaz kurulum yönetimi).
- Mevcut sahiplenme/portal/cihaz/hub testleri (`hub/test_ownership.py`, `hub/test_portal.py`, `hub/test_device_e2e.py`, `hub/test_hub.py`) ve mevcut canlı `u01` / `Haldun Fikret` kayıtları geriye uyumlu olarak çalışmaya devam eder.
- Kullanıcı açıkça istemedikçe `git commit` veya `git push` çalıştırılmaz.
- Fiziksel C3 flash yalnız kullanıcı istediğinde ve yalnız `/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_48:F6:EE:13:D3:18-if00` üzerinden yapılır (CH340 / `ttyUSB*` yasak).
- Ağır testten önce `free -h` kontrol edilir; testler sırayla çalıştırılır.

## Review Focus

- Türkçe büyük/küçük harf (`İ`/`i`, `I`/`ı`, `Ş`/`ş`, `Ö`/`ö`, `Ü`/`ü`, `Ç`/`ç`, `Ğ`/`ğ`) ile isimle giriş: `İpek` veya `Irmak` isimli Desp’e `ipek` / `IRMAK` yazılarak giriş yapılabilmeli.
- Aynı evde iki cihazın arka arkaya tokensız `bind` atması: farklı slotlara yerleşmeli, farklı 4 haneli `setup_code` almalı; biri aktive edilince diğeri etkilenmemeli.
- `setup_code` kötüye kullanım ve çift gönderim: IP başına dakikada 10 istek sonrası `429`; kod kullanıldığı an `setup_code = None` olup ikinci `POST /api/setup/<code>` `404` dönmeli.
- Cloudflare proxy sınırları: `/api/device/*` yolları proxy’de `404` ile reddedilmeli; `DESP_TRUST_PROXY=1` iken iki farklı `CF-Connecting-IP` birbirinin hız sınırını tüketmemeli.
- Donanım aktarımı (`assign-device`) güvenliği: başka bir yaşayan karaktere bağlı cihaz `409 device_in_use` ile korunmalı; yaşamayan geçici slottaki cihaz yaşayan karaktere aktarılınca cihaz bir sonraki `bind` turunda o yaşayan karaktere bağlanabilmeli.

---

## File Map

- Modify: `hub/ownership.py` — `setup_code`, `reserved`, `pending_device_id` alanları, `new_setup_code`, `normalize_setup_code`, `normalize_login_key` (Türkçe uyumlu).
- Modify: `hub/rate_limit.py` — `SETUP_CODE = RateLimiter(10, 60.0)`.
- Modify: `hub/live_scheduler.py` — ortak `_activate_slot`, otomatik slot/auto_grow + `pending_device_id` + `reserved` uyumlu `bind_device`, `setup_status`, `setup_activate`, isimle `portal_login`, `admin_overview`, `admin_create_slot`, `admin_update_credentials`, `admin_unbind_device`, `admin_assign_device`, `admin_rotate_viewer`, `admin_delete_slot`.
- Modify: `hub/server.py` — `/api/setup/<code>` (GET/POST), `X-Provision-Key` kapısı, `DESP_PUBLIC_HOST`, `DESP_TRUST_PROXY`, `/api/admin/overview` + `/api/admin/slots*`, `/admin` rotası, `.json` MIME.
- Create: `hub/test_setup_flow.py` — yeni kurulum akışı, `auto_grow`, Türkçe isimle giriş, `X-Provision-Key`, rate limit ve `DESP_TRUST_PROXY` testleri.
- Create: `hub/test_admin.py` — tüm `/api/admin/*` uç noktaları, yetki koruması ve `/admin` HTML testleri.
- Modify: `hub/web/index.html`, `hub/web/auth.css` — Desp adıyla giriş + 2 adımlı "Yeni DESP cihazı kur" akışı + PWA meta etiketleri.
- Create: `hub/web/manifest.json`, `hub/web/icon.svg` — PWA manifest ve sade koyu/amber DESP ikonu.
- Modify: `hub/web/app.html` — admin modunda `?agent=<agent_id>` desteği.
- Create: `hub/web/admin.html`, `hub/web/admin.css`, `hub/web/admin.js` — yerleşik Türkçe yönetim ve izleme paneli.
- Create: `deploy/cloudflare-pages/functions/[[path]].js`, `deploy/cloudflare-pages/index.html`, `deploy/cloudflare-pages/README.md`, `deploy/cloudflare-pages/test_proxy.mjs` — `desp.pages.dev` reverse proxy, kurulum rehberi ve Node testi.
- Modify: `include/room_view.h`, `src/room_view.cpp`, `src/hub_device.cpp`, `secrets/hub.h` — şifresiz SoftAP, captive portal redirect’leri, 25 sn hızlı Wi-Fi kurtarma, `X-Provision-Key` başlığı ve OLED’de `desp.pages.dev` + büyük `4821` kurulum kodu.

---

### Task 1: Hub Kurulum Kodu, Otomatik Slot (`auto_grow`), Provisioning Koruması ve İsimle Giriş

**Files:**
- Modify: `hub/ownership.py`
- Modify: `hub/rate_limit.py`
- Modify: `hub/live_scheduler.py`
- Modify: `hub/server.py`
- Create: `hub/test_setup_flow.py`

**Interfaces:**
- Produces (`hub/ownership.py`):
  - `new_setup_code(used: set[str] | None = None) -> str` (4 haneli sayısal kod `"1000"`–`"9999"`, `used` içindekilerle çakışmaz)
  - `normalize_setup_code(raw: str) -> str`
  - `normalize_login_key(raw: str) -> str` (Türkçe `İ`→`i`, `I`→`ı` + `casefold()` + fazla boşluk tek boşluğa)
  - `empty_slot(..., reserved: bool = False)` içinde `setup_code: None`, `reserved: bool`, `pending_device_id: None`
  - `ensure_member_fields(...)` bu 3 alanı geriye uyumlu varsayılanlarla tamamlar (yaşayan satırda `setup_code = None`)
- Produces (`hub/rate_limit.py`):
  - `SETUP_CODE = RateLimiter(10, 60.0)`
- Produces (`hub/live_scheduler.py`):
  - `LiveScheduler.setup_status(code: str) -> tuple[str | None, dict]`
  - `LiveScheduler.setup_activate(code: str, raw_name: str, raw_pin: str) -> tuple[str | None, dict]`
  - `LiveScheduler.ensure_setup_code(row: dict) -> str`
  - `LiveScheduler.bind_device(..., auto_grow: bool = True, max_pending_slots: int = 30)` — `token` ve `pair_pin` boşsa: `pending_device_id` → aynı `device_id` → ilk rezervesiz boş slot → yeni slot (`auto_grow`); dönüşte yaşamıyorsa `setup_code` içerir
  - `LiveScheduler.portal_login(user: str, pin: str)` — `portal_user` veya yaşayan karakterin `name` değeriyle (Türkçe büyük/küçük duyarsız) giriş
- Produces (`hub/server.py`):
  - `GET /api/setup/<code>`, `POST /api/setup/<code>`
  - `POST /api/device/bind` (opsiyonel `DESP_PROVISION_KEY` / `X-Provision-Key` doğrulaması, yanıtta `portal_host` = `DESP_PUBLIC_HOST`)
  - `GET /api/device/<aid>/sync` (yaşamıyorsa `setup_code` + `portal_host`)
  - `_client_key()` (`DESP_TRUST_PROXY=1` iken `CF-Connecting-IP` → `X-Forwarded-For` → `client_address[0]`)

- [ ] **Step 1: `hub/test_setup_flow.py` içinde failing testleri yaz**

Aşağıdaki senaryoları kapsayan `unittest` test sınıfını yaz:
- `test_two_devices_auto_bind_get_distinct_slots_and_setup_codes`: İki farklı `device_id` (`esp-111111`, `esp-222222`) tokensız `POST /api/device/bind` yapar → ikisi de `200`, farklı `agent_id`, farklı 4 haneli `setup_code`, `portal_host == "desp.pages.dev"`. `GET /api/device/<aid>/sync` de aynı `setup_code` ve `portal_host` döner.
- `test_same_pending_device_rebind_reuses_slot_without_duplicating`: Aynı `esp-111111` tekrar tokensız `bind` atınca aynı slota döner ve aynı `setup_code` korunur.
- `test_auto_grow_creates_8th_slot_and_respects_pending_cap`: 7 genesis slotu dolunca 8. cihaz `desp-cast-08` slotunu otomatik oluşturur; `DESP_MAX_PENDING_SLOTS` tavana ulaşınca `429 pending_slots_full` döner.
- `test_reserved_slot_skipped_by_auto_bind`: `reserved=True` boş slot tokensız `bind` tarafından atlanır.
- `test_setup_code_lookup_and_activation_starts_life_and_consumes_code`: `GET /api/setup/<code>` → `200 {"status": "ready", ...}` (`claim_token` ve `device_secret` yok). `POST /api/setup/<code>` `{"name": "İpek", "pin": "1357"}` → `200`, `viewer_token` dolu, `life_started=True`, `setup_code=None`. Aynı kodla ikinci `POST /api/setup/<code>` → `404`.
- `test_portal_login_by_turkish_name_and_legacy_portal_user`: `"İpek"` adıyla doğan karakter için `portal_login("ipek", "1357")`, `portal_login("İPEK", "1357")` ve eski `portal_login("u01", "1357")` hepsi `200 active` döner; `"Irmak"` için `portal_login("ırmak", ...)` ve `portal_login("IRMAK", ...)` çalışır.
- `test_provision_key_required_when_env_set`: `DESP_PROVISION_KEY="gizli-anahtar"` varken başlıksız tokensız `bind` → `403 provision_key_required`, doğru `X-Provision-Key` ile → `200`. Token’lı (`claim_token` / `viewer_token`) `bind` etkilenmez.
- `test_setup_code_rate_limit_and_trust_proxy_ips`: `DESP_TRUST_PROXY=1` ile `CF-Connecting-IP: 1.1.1.1` üzerinden 10 geçersiz `GET /api/setup/0000` sonrası 11. istek `429 rate_limited`; aynı anda `CF-Connecting-IP: 2.2.2.2` isteği `404` (engellenmez).

- [ ] **Step 2: Testi çalıştır ve kırmızı olduğunu doğrula**

Run: `python3 -m unittest hub.test_setup_flow -v`
Expected: FAIL (`AttributeError` / `404` — yeni API ve fonksiyonlar henüz yok).

- [ ] **Step 3: `hub/ownership.py` ve `hub/rate_limit.py` güncelle**

- `hub/ownership.py`: `normalize_setup_code(raw)`, `new_setup_code(used=None)`, `normalize_login_key(raw)` (önce `İ`→`i`, `I`→`ı` değişimi, ardından `unicodedata.normalize("NFC", ...)` + `casefold()` + boşluk sıkıştırma) ekle; `empty_slot` ve `ensure_member_fields` içine `setup_code`, `reserved`, `pending_device_id` ekle.
- `hub/rate_limit.py`: `SETUP_CODE = RateLimiter(10, 60.0)` ekle.

- [ ] **Step 4: `hub/live_scheduler.py` içine kurulum kodu, `auto_grow`, `_activate_slot` ve isimle `portal_login` ekle**

- `claim(...)` ve `setup_activate(...)` ortak `_activate_slot(row, name, portal_pin=None)` yardımcısını kullansın (kişilik doğumu, `viewer_token`, `claim_token` rotate, `setup_code=None`, `world.get_agent`, `engine=None`, `_save_cast`, `world.save`).
- `next_slot_index()` yardımcısıyla `desp-cast-NN` ve `uNN` (mevcut max numaradan +1) üretimini güvenli yap.
- `bind_device(...)` içinde tokensız çağrı akışını Spec §3.2.B sırasıyla uygula (`pending_device_id` → aynı `device_id` → ilk rezervesiz boş slot → `auto_grow` + `max_pending_slots` sınırı).
- `portal_login(...)` içinde önce `portal_user` eşleşmesi, yoksa yaşayan satırlarda `own.normalize_login_key(c["name"]) == own.normalize_login_key(user)` eşleşmesi yap.

- [ ] **Step 5: `hub/server.py` içine `/api/setup/<code>`, `X-Provision-Key`, `DESP_PUBLIC_HOST` ve `DESP_TRUST_PROXY` ekle**

- `create_server(...)` ve `make_handler(...)` opsiyonel parametreler (`public_host`, `provision_key`, `trust_proxy`, `max_pending_slots`) kabul etsin (varsayılan `None` iken ortam değişkenlerinden `DESP_PUBLIC_HOST`, `DESP_PROVISION_KEY`, `DESP_TRUST_PROXY`, `DESP_MAX_PENDING_SLOTS` okunsun — testlerde kolayca geçilebilir).
- `GET /api/setup/<code>` ve `POST /api/setup/<code>` için `rlim.SETUP_CODE.allow(f"setup:{self._client_key()}")` uygula.
- `POST /api/device/bind`: `tok` ve `pair_pin` boşken `provision_key` varsa `X-Provision-Key` (`hmac.compare_digest`) kontrol et; `bind_device` çağrısına doğrudan boş `tok` geçir (eski "ilk boş slotun claim_token'ını alma" kısa yolunu `bind_device` içine taşı) ve yanıta `portal_host` ekle.
- `GET /api/device/<aid>/sync`: `not living` yanıtına `setup_code` (`scheduler.ensure_setup_code(...)`) ve `portal_host` ekle.

- [ ] **Step 6: Yeni ve mevcut tüm hub testlerini çalıştır**

Run: `python3 -m unittest hub.test_setup_flow hub.test_ownership hub.test_portal hub.test_device_e2e -v`
Expected: PASS (0 failure, 0 error).

---

### Task 2: Admin API Uç Noktaları

**Files:**
- Modify: `hub/live_scheduler.py`
- Modify: `hub/server.py`
- Create: `hub/test_admin.py`

**Interfaces:**
- Consumes: Task 1’in `setup_code`, `reserved`, `pending_device_id`, `next_slot_index`, `bind_device` (`pending_device_id` önceliği).
- Produces (`hub/live_scheduler.py`):
  - `admin_overview(public_host: str = "") -> dict` (`health`, `budget`, `public_host`, `summary`, `slots`)
  - `admin_create_slot(portal_user: str | None = None, portal_pin: str | None = None, reserved: bool | None = None) -> tuple[str | None, dict]`
  - `admin_update_credentials(agent_id: str, portal_user: str | None = None, portal_pin: str | None = None, regenerate_pin: bool = False) -> tuple[str | None, dict]`
  - `admin_unbind_device(agent_id: str) -> tuple[str | None, dict]`
  - `admin_assign_device(agent_id: str, device_id: str) -> tuple[str | None, dict]`
  - `admin_rotate_viewer(agent_id: str) -> tuple[str | None, dict]`
  - `admin_delete_slot(agent_id: str) -> tuple[str | None, dict]`
- Produces (`hub/server.py` — tümü `access == "admin"` zorunlu):
  - `GET /api/admin/overview`
  - `POST /api/admin/slots`
  - `POST /api/admin/slots/<agent_id>/credentials`
  - `POST /api/admin/slots/<agent_id>/unbind-device`
  - `POST /api/admin/slots/<agent_id>/assign-device`
  - `POST /api/admin/slots/<agent_id>/rotate-viewer`
  - `POST /api/admin/slots/<agent_id>/delete`

- [ ] **Step 1: `hub/test_admin.py` içinde failing testleri yaz**

Testler:
- `test_admin_endpoints_require_admin_token`: Anonim ve normal izleyici (`?view=...`) istekleri `/api/admin/overview` ve tüm `/api/admin/slots*` uçlarından `401` alır.
- `test_admin_overview_returns_summary_and_all_slot_states`: 1 yaşayan karakter, 1 cihaz bağlı kurulum bekleyen (`setup_code` dolu), 1 boş slot → `summary` sayıları ve `slots` içinde `health`, `mood`, `vitality`, `needs`, `critical_needs`, `money`, `device_online`, `portal_pin`, `setup_code`, `view_path` alanları doğrulanır.
- `test_admin_create_slot_reserved_and_duplicate_check`: Özel `portal_user="ali"`, `portal_pin="2468"` ile oluşturulan slot `201`, `reserved=True`; aynı `portal_user` tekrar → `409 user_taken`; geçersiz PIN `"12"` → `400 invalid_pin`.
- `test_admin_update_credentials_and_regenerate_pin`: Kullanıcı adı ve PIN değiştirme + `regenerate_pin: true` ile yeni 4 haneli PIN üretme + yeni bilgilerle `portal_login` başarısı.
- `test_admin_unbind_and_assign_device_transfer`: Geçici bekleyen slota bağlı `esp-new-01` cihazı yaşayan karaktere `assign-device` ile atanır → geçici slottan düşer, hedef slotta `pending_device_id == "esp-new-01"` olur, cihaz tokensız `POST /api/device/bind` attığında doğrudan yaşayan karaktere bağlanır (`life_started=True`). Başka bir **yaşayan** karaktere bağlı cihazı çalmaya çalışmak → `409 device_in_use`. `unbind-device` cihazı ve heartbeat kaydını temizler.
- `test_admin_rotate_viewer_invalidates_old_link`: `rotate-viewer` sonrası eski `viewer_token` ile `/api/home` `401`, yeni token ile `200`.
- `test_admin_delete_slot_only_unstarted`: Boş/bekleyen slot silinir (`200`, `cast` ve `by_id`’den kalkar); yaşayan veya vefat etmiş slot silinmeye çalışılınca `409 cannot_delete_living`.

- [ ] **Step 2: Testi çalıştır ve kırmızı olduğunu doğrula**

Run: `python3 -m unittest hub.test_admin -v`
Expected: FAIL (`404` / `AttributeError`).

- [ ] **Step 3: `hub/live_scheduler.py` içine 7 admin metodunu ekle**

- `admin_overview` içinde `critical_needs` listesi `ws.NEED_ALERT_LABELS` ve `ws.NEED_BANDS` (`bad` < 35, `warn` < 50) SSOT’undan üretilsin; `now_doing` özetini mevcut oda/ajanda mantığıyla doldur; `reborn_as` dolu eski satırlar `status: "reborn"` olarak işaretlensin.
- Tüm yazıcı metodlar `with self.lock:` altında çalışsın ve `self._save_cast()` çağırsın.

- [ ] **Step 4: `hub/server.py` içine 7 admin rotasını ekle**

- `do_GET` içine `/api/admin/overview`.
- `do_POST` içine `/api/admin/slots` ve `/api/admin/slots/<aid>/(credentials|unbind-device|assign-device|rotate-viewer|delete)`.
- Hata kodlarını uygun HTTP durumlarıyla (`400`, `401`, `404`, `409`) Türkçe `message` alanı ile dön.

- [ ] **Step 5: Admin testlerini ve geriye uyumluluğu çalıştır**

Run: `python3 -m unittest hub.test_admin hub.test_setup_flow hub.test_ownership hub.test_hub -v`
Expected: PASS.

---

### Task 3: Web Giriş, Yeni Cihaz Kurulum Akışı, PWA ve Admin `?agent=` Desteği

**Files:**
- Modify: `hub/server.py` (`.json` MIME tipi)
- Modify: `hub/web/index.html`
- Modify: `hub/web/auth.css`
- Create: `hub/web/manifest.json`
- Create: `hub/web/icon.svg`
- Modify: `hub/web/app.html`
- Modify: `hub/test_setup_flow.py`

**Interfaces:**
- Consumes: Task 1 `GET /api/setup/<code>`, `POST /api/setup/<code>`, isimle `POST /api/portal/login`.
- Produces:
  - `/` (`hub/web/index.html`): "Desp’ini aç" (Desp adı veya eski kullanıcı adı + 4 haneli şifre + göster/gizle) + "Yeni DESP cihazı kur" (kod doğrula → isim + 4 haneli şifre → `/web/app.html?view=...` yönlendirme).
  - `/web/manifest.json` + `/web/icon.svg` (PWA desteği).
  - `/web/app.html?agent=<agent_id>` (admin token mevcutken `DESP_API.loadBundle(preferredId)`).

- [ ] **Step 1: `hub/test_setup_flow.py` içine web/PWA/MIME testlerini ekle**

- `GET /` `200`, içinde `"Yeni DESP cihazı kur"` ve `manifest.json` bağlantısı var, `"SoftAP"` veya `"u01"` gibi kullanıcıyı yoran jargondan arındırılmış (`ör. Pamuk`).
- `GET /web/manifest.json` `200` ve geçerli JSON (`"display": "standalone"`, `"short_name": "DESP"`), `Content-Type` `json` içerir.
- `GET /web/icon.svg` `200`, `image/svg+xml`.
- `GET /web/app.html` içinde `params.get("agent")` ile `loadBundle(...)` geçişi mevcut.

- [ ] **Step 2: Yeni web testlerinin kırmızı olduğunu doğrula**

Run: `python3 -m unittest hub.test_setup_flow -v`
Expected: FAIL (manifest 404, yeni kurulum metinleri yok).

- [ ] **Step 3: `hub/server.py`, `hub/web/manifest.json`, `hub/web/icon.svg`, `hub/web/auth.css`, `hub/web/index.html` ve `hub/web/app.html` dosyalarını uygula**

- `hub/server.py` `MIME` sözlüğüne `".json": "application/json; charset=utf-8"` ekle.
- `hub/web/icon.svg`: `#0c0c0e` koyu zemin, yuvarlatılmış kare çerçeve ve `#e8b84a` amber geometrik `DESP` amblemi.
- `hub/web/manifest.json`: `name: "DESP"`, `short_name: "DESP"`, `start_url: "/"`, `display: "standalone"`, `background_color: "#0c0c0e"`, `theme_color: "#0c0c0e"`, `icons: [{"src": "/web/icon.svg", "sizes": "any", "type": "image/svg+xml"}]`.
- `hub/web/auth.css`: şifre göster/gizle düğmesi, ikincil buton (`.auth-secondary`), ayırıcı (`.auth-sep`), büyük 4 haneli kurulum kodu girişi (`.auth-code`), küçük adım etiketi (`.auth-step`) stillerini mevcut tasarım token’larıyla ekle.
- `hub/web/index.html`:
  - Giriş kartı: `Desp’inin adı` + `4 haneli şifre` (göster/gizle) + `Giriş yap` + ayırıcı + `Yeni DESP cihazı kur`.
  - Kurulum kartı (tek sayfada görünüm değişimi, `Geri dön` bağlantılı):
    - Adım 1: Cihaz ekranındaki 4 haneli kod → `GET /api/setup/<code>` → onaylanınca Adım 2’ye geçer.
    - Adım 2: `Desp’ine isim ver` (2–16 karakter) + `4 haneli giriş şifresi seç` → `POST /api/setup/<code>` → `localStorage.desp_viewer_token` kaydedip `/web/app.html?view=...` açar.
  - Meta etiketleri: `manifest.json`, `theme-color`, `apple-mobile-web-app-capable`.
- `hub/web/app.html`: `const preferredAgent = DESP_API.hubToken() ? (params.get("agent") || undefined) : undefined;` → `DESP_API.loadBundle(preferredAgent)`.

- [ ] **Step 4: Testleri çalıştır ve geçmesini doğrula**

Run: `python3 -m unittest hub.test_setup_flow hub.test_web_adversarial -v`
Expected: PASS.

---

### Task 4: Yerleşik Admin Paneli UI (`/admin`)

**Files:**
- Modify: `hub/server.py` (`GET /admin` rotası)
- Create: `hub/web/admin.html`
- Create: `hub/web/admin.css`
- Create: `hub/web/admin.js`
- Modify: `hub/test_admin.py`

**Interfaces:**
- Consumes: Task 2 `/api/admin/overview`, `/api/admin/slots*`, mevcut `/api/home?agent=<aid>`, `/api/threads?agent=<aid>`, Task 3 `/web/app.html?agent=<aid>`.
- Produces: `GET /admin` ve `GET /web/admin.html` — tam Türkçe, koyu tema, masaüstü + mobil uyumlu izleme ve yönetim arayüzü.

- [ ] **Step 1: `hub/test_admin.py` içine `/admin` sayfa testi ekle**

- `GET /admin` ve `GET /web/admin.html` → `200`, `text/html`, içinde `"Yönetici girişi"`, `"/web/admin.js"` ve `"/web/admin.css"` var; hiçbir gizli token veya karakter verisi HTML’e gömülü değil.
- `GET /web/admin.js` ve `GET /web/admin.css` → `200`.

- [ ] **Step 2: Testi çalıştır ve kırmızı olduğunu doğrula**

Run: `python3 -m unittest hub.test_admin -v`
Expected: FAIL (`404` for `/admin`).

- [ ] **Step 3: `hub/server.py` içine `GET /admin` rotasını ekle**

`if path == "/admin": self._send_file(WEB_DIR / "admin.html"); return`

- [ ] **Step 4: `hub/web/admin.html`, `hub/web/admin.css` ve `hub/web/admin.js` dosyalarını yaz**

Tasarım kuralları (`desp-game-ui` + `auth.css` Warm Nocturnal Hardware token’ları):
- Renkler: `#0c0c0e` zemin, `#1a1a1f` kart/çekmece, `#2d2d36` kenarlık, `#e8b84a` amber vurgu, `#4cc9b0` sağlıklı teal, `#ef7a6b` kritik mercan, `#faf8f4` kemik metin.
- Salt Türkçe, sıfır kısaltma (`Sağlık`, `Ruh hali`, `Canlılık`, `Yapay zekâ bütçesi`, `Kurulum kodu`, `Çevrimiçi`, `Çevrimdışı`).
- **Giriş ekranı:** Yönetici anahtarı alanı + "Bu tarayıcıda hatırla" kutusu (`sessionStorage` / `localStorage` `desp_hub_token` — `app.html` ile ortak anahtar!) + `Giriş yap`.
- **Üst bar:** `DESP · Yönetim`, oyun günü ve saati, `Yenile`, `+ Yeni kullanıcı`, `Çıkış`.
- **4 özet kartı:** Sunucu (durum + son döngü + hata varsa uyarı), Yapay zekâ bütçesi (doluluk çubuğu + kullanılan/toplam), Karakterler (yaşayan/bekleyen/boş/vefat), Cihazlar (çevrimiçi/toplam bağlı).
- **Filtre & arama:** `Tümü`, `Yaşayanlar`, `Kurulum bekleyenler`, `Boş slotlar`, `Çevrimdışı cihazlar` + arama kutusu (isim, kullanıcı adı, cihaz, kurulum kodu).
- **Karakter listesi:** Masaüstünde tablo, `< 860px` mobilde düzenli kartlar. Her satırda: isim + durum rozeti + yaş/meslek, cihaz durumu + `device_id` + son görülme veya aktif `Kurulum kodu`, şu anki yer/eylem, sağlık/ruh hali/canlılık çubukları + kritik ihtiyaç rozetleri, para/borç/kira günü, giriş bilgisi (ad + maskeli PIN + göster), aksiyonlar (`İncele`, `Canlı ekran`, `Bilgiyi kopyala`).
- **Sağ detay & yönetim çekmecesi:**
  - `Özet` sekmesi: `/api/home?agent=...` + `/api/threads?agent=...` ile 6 ihtiyaç çubuğu, uyarılar, düşünceler, uyku, evcil hayvan, siparişler, ilişkiler, son 10 günlük olayı, son mesajlar + `Tam canlı ekranda aç` (`/web/app.html?agent=<id>`).
  - `Yönetim` sekmesi: kullanıcı adı/PIN düzenle + `Yeni PIN üret`, hazır WhatsApp/SMS giriş mesajı + `Kopyala`, `Cihaz bağla / aktar` (bekleyen cihazları seçenek olarak listeler + manuel `device_id`), `Cihaz bağlantısını kaldır` (onaylı), `İzleme bağlantısını yenile` (onaylı), yaşamamış slot için `Slotu sil` (onaylı).
- **`+ Yeni kullanıcı` penceresi:** İsteğe bağlı özel kullanıcı adı ve 4 haneli PIN + `Oluştur`.
- 30 saniyede bir otomatik yenileme (`document.hidden` iken durur), tüm dinamik metinler `escapeHtml` ile XSS korumalı.

- [ ] **Step 5: Birim testleri ve tarayıcıda masaüstü + mobil görsel kontrol yap**

1. Run: `python3 -m unittest hub.test_admin -v` → Expected: PASS.
2. Geçici offline hub başlatıp (`--token test-admin`) tarayıcı aracıyla (`/admin` ve `/`) hem masaüstü (1280×800) hem mobil (390×844) ekran görüntüsü al, konsol hatası olmadığını ve taşma/kesilme olmadığını doğrula (`ui-workflow.mdc` gereği).

---

### Task 5: Cloudflare Pages Ücretsiz Domain Proxy (`desp.pages.dev`)

**Files:**
- Create: `deploy/cloudflare-pages/functions/[[path]].js`
- Create: `deploy/cloudflare-pages/index.html`
- Create: `deploy/cloudflare-pages/README.md`
- Create: `deploy/cloudflare-pages/test_proxy.mjs`

**Interfaces:**
- Produces: `onRequest(context)` Cloudflare Pages Function (`export async function onRequest(context)`):
  - `env.DESP_ORIGIN` yoksa `503` Türkçe/JSON yanıt.
  - `/api/device/` ile başlayan tüm yollar → `404 {"error": "not_found"}`.
  - Diğer tüm yollar → `env.DESP_ORIGIN + pathname + search` adresine metod, gövde ve güvenli başlıklarla (`Authorization`, `Content-Type`, `Accept`, `Cookie`, `CF-Connecting-IP`) iletilir.
  - Yanıtta `Cache-Control: no-store` korunur; `Location` başlığı `DESP_ORIGIN` ile başlıyorsa gelen proxy origin’ine çevrilir.

- [ ] **Step 1: `deploy/cloudflare-pages/test_proxy.mjs` içinde Node failing testlerini yaz**

Node yerleşik `node:test` + `node:assert/strict` kullanarak (sahte `fetch` enjekte ederek veya `globalThis.fetch` mock’layarak):
- `DESP_ORIGIN` boşsa `503`.
- `/api/device/bind` ve `/api/device/desp-cast-01/sync` → `404` ve upstream `fetch` hiç çağrılmaz.
- `GET /api/home?view=abc` → `DESP_ORIGIN/api/home?view=abc` çağrılır, `Authorization` ve `CF-Connecting-IP` iletilir, yanıtta `Cache-Control: no-store` vardır.
- `POST /api/setup/4821` JSON gövdesi ve `Content-Type` eksiksiz iletilir.
- Upstream `302 Location: https://upstream.up.railway.app/web/app.html` yanıtı gelen `https://desp.pages.dev/web/app.html` olarak yeniden yazılır.

- [ ] **Step 2: Testi çalıştır ve kırmızı olduğunu doğrula**

Run: `node --test deploy/cloudflare-pages/test_proxy.mjs`
Expected: FAIL (modül henüz yok).

- [ ] **Step 3: `functions/[[path]].js`, `index.html` ve `README.md` dosyalarını oluştur**

- `functions/[[path]].js`: temiz, dış bağımlılıksız ESM Cloudflare Pages Function.
- `index.html`: yalın fallback sayfası (Pages build output boş olmasın diye).
- `README.md`: `desp.pages.dev` kurulumu (Cloudflare Pages proje oluşturma, Root directory `deploy/cloudflare-pages`, `DESP_ORIGIN` tanımlama, Railway’de `DESP_PUBLIC_HOST=desp.pages.dev` ve `DESP_TRUST_PROXY=1` ekleme) + ileride ücretsiz veya ücretli özel domain (`desp.qzz.io`, `desp.pp.ua`, `desp.app`, `desp.com.tr`) bağlama adımları.

- [ ] **Step 4: Proxy testini çalıştır**

Run: `node --test deploy/cloudflare-pages/test_proxy.mjs`
Expected: PASS.

---

### Task 6: ESP32-C3 Firmware — Şifresiz SoftAP, Captive Portal, Hızlı Wi-Fi Kurtarma ve OLED 4 Haneli Kod

**Files:**
- Modify: `include/room_view.h`
- Modify: `src/room_view.cpp`
- Modify: `src/hub_device.cpp`
- Modify: `secrets/hub.h` (yalnız opsiyonel `DESP_PORTAL_HOST` fallback tanımı ekle; mevcut `DESP_HUB_HOST`, `DESP_HUB_PORT`, `DESP_DEVICE_SECRET` değerlerini koru)

**Interfaces:**
- Consumes: Task 1 `POST /api/device/bind` ve `GET /api/device/<aid>/sync` yanıtlarındaki `setup_code` ve `portal_host`, `X-Provision-Key` başlığı.
- Produces (`include/room_view.h`):
  - `void roomViewSetPortal(const char *ssid, const char *pass, const char *notice = nullptr);` (şifre boş/null ise OLED’de `(Sifresiz)` gösterir; `notice` varsa üst başlıkta ör. `WiFi baglanamadi` yazar)
  - `void roomViewSetSetupCode(const char *host, const char *code);` (OLED’de `pending_name` ekranında site adresi + `Kurulum kodu:` + `size=2` büyük 4 haneli kod çizer)

- [ ] **Step 1: `include/room_view.h` ve `src/room_view.cpp` OLED ekranlarını güncelle**

- `s_portalNotice[24]`, `s_setupHost[24]`, `s_setupCode[8]` tamponlarını ekle.
- `drawFrame()` içinde:
  - `s_portal`: başlık (`s_portalNotice` doluysa onu, yoksa `"DESP Kurulum"`), `"Wi-Fi agina baglan:"`, `s_portalSsid`, şifre yoksa `"(Sifresiz)"` (radyo dinlenmedeyse `"Birazdan acilir"`).
  - `s_pendingName`: `s_setupCode[0]` doluysa üstte `s_setupHost` (boşsa `"Siteye gir:"`), ortada `"Kurulum kodu:"`, altta `setTextSize(2)` ile ortalanmış 4 haneli kod (`4821`). Kod henüz gelmediyse mevcut `"Isim bekleniyor"` kutusu fallback olarak kalsın.

- [ ] **Step 2: `src/hub_device.cpp` SoftAP, captive portal, hızlı kurtarma ve `setup_code` akışını uygula**

- `DESP_PORTAL_HOST` ve `DESP_PROVISION_KEY` (varsayılan `DESP_DEVICE_SECRET` varsa o, yoksa `""`) `#ifndef` fallback’lerini ekle.
- `fillApCreds()`: `s_apSsid = "DESP-AABBCC"`, `s_apPass[0] = 0` (şifresiz SoftAP).
- `startPortalRadio()`: `WiFi.softAP(s_apSsid, nullptr, 1, 0, 2)`.
- Captive portal yönlendirme işleyicisi (`handleCaptiveRedirect` → `302 Location: http://192.168.4.1/`): `/generate_204`, `/gen_204`, `/hotspot-detect.html`, `/library/test/success.html`, `/ncsi.txt`, `/connecttest.txt`.
- `handleRoot()`: yalnız **1. Ev Wi-Fi ağını seç** + **2. Wi-Fi şifresi** (açık ağ seçilince şifre alanı gizli/opsiyonel) + tek büyük **`Bağlan`** düğmesi. PIN / eşleştirme kodu / hub alanları kaldırılır.
- `handleSave()`: `s_wifiOk = false` NVS’ye (`wifi_ok` bool) yazar; yeni sade Türkçe başarı ekranını gösterir ("Ev Wi-Fi’sine bağlanıyor, birazdan cihaz ekranında 4 haneli kurulum kodu çıkacak").
- Hızlı Wi-Fi kurtarma: `kFirstWifiFailMs = 25UL * 1000UL`. `hubDeviceUpdate()` içinde `!ensureWifiSta()` iken sınır `!s_wifiOk ? kFirstWifiFailMs : kSoftApReopenMs` olur; süre dolunca `!s_wifiOk` ise `startPortalWithNotice("WiFi baglanamadi")` açılır. STA `WL_CONNECTED` olduğunda `!s_wifiOk` ise `s_wifiOk = true` NVS’ye kaydedilir.
- `httpJson(...)`: `JobKind::Bind` veya `DESP_PROVISION_KEY` doluysa `X-Provision-Key` başlığı ekle.
- `applyBindResult(...)` ve `applySync(...)`: `setup_code` ve `portal_host` alanlarını okuyup `roomViewSetSetupCode(host, code)` çağır; `life_started == true` olduğunda `roomViewSetSetupCode("", "")` ile temizle.
- `dispatchBind(...)`: `s_claimOrView` boşken `claim_token` alanını boş gönderir; Hub otomatik slot + `setup_code` döner.

- [ ] **Step 3: Firmware derleme ve tam yazılım doğrulamasını çalıştır**

1. `free -h` kontrol et.
2. Run: `pio run -e esp32c3` → Expected: `SUCCESS` (0 error).
3. Run: `bash scripts/verify_software.sh` → Expected: `VERIFY SOFTWARE OK` (tüm hub `unittest` testleri + offline smoke + `esp32c3` build yeşil).
4. Run: `node --test deploy/cloudflare-pages/test_proxy.mjs` → Expected: PASS.
