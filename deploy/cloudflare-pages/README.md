# DESP Ücretsiz Kısa Domain Proxy (`desp.pages.dev`)

Bu klasör, Railway’de çalışan DESP Hub sunucusunu kısa ve akılda kalıcı bir adresle (`https://desp.pages.dev` veya bağlayacağın özel bir alan adı) son kullanıcılara sunmak için Cloudflare Pages + Functions ters proxy’sidir.

## Güvenlik notu

- `/api/device/*` yolları bu web proxy üzerinden `404` ile kapatılır.
- ESP32-C3 cihazlar arka planda doğrudan Railway TCP proxy adresi ile konuşmaya devam eder; son kullanıcı cihaz ayarlarında uzun Railway adresini hiç görmez.
- Web istemcilerinin gerçek IP’si `CF-Connecting-IP` / `X-Forwarded-For` ile Hub’a iletilir (Railway tarafında `DESP_TRUST_PROXY=1` açık olmalıdır).

## Kurulum adımları (tek seferlik, ~3 dakika)

### 1. Cloudflare Pages projesi oluştur

1. Cloudflare panelinde **Workers & Pages → Create → Pages → Connect to Git** (veya Direct Upload) seç.
2. Proje adı: **`desp`** (böylece ücretsiz adresin `https://desp.pages.dev` olur; doluysa ör. `desp-ev` seçebilirsin).
3. **Root directory**: `deploy/cloudflare-pages`
4. **Build command**: boş bırak.
5. **Build output directory**: `.`

### 2. Ortam değişkeni ekle

Cloudflare Pages → **Settings → Variables and Secrets** altına şu değişkeni ekle (Production + Preview):

- `DESP_ORIGIN`: Railway Hub’ının HTTPS adresi (sonunda `/` olmadan, ör. `https://desp-production.up.railway.app`).

Değişkeni ekledikten sonra bir kez **Retry deployment** yap.

### 3. Railway Hub ortam değişkenlerini güncelle

Railway projesinde şu ortam değişkenlerini ekle/güncelle:

- `DESP_PUBLIC_HOST=desp.pages.dev` (OLED ekranında ve admin paylaşım mesajında gösterilecek kısa adres)
- `DESP_TRUST_PROXY=1` (rate limit’in Cloudflare IP’si yerine gerçek kullanıcı IP’sini kullanması için)
- `DESP_PROVISION_KEY=<gizli-anahtar>` (isteğe bağlı ama önerilen: firmware’deki `DESP_PROVISION_KEY` / `DESP_DEVICE_SECRET` ile aynı olmalı)
- `DESP_MAX_PENDING_SLOTS=30` (isteğe bağlı; otomatik büyüyen bekleyen slot üst sınırı)

## İleride ücretsiz veya özel domain bağlamak istersen

Aynı Cloudflare Pages projesinde **Custom domains → Set up a custom domain** ekranından dilediğin zaman yeni bir alan adı ekleyebilirsin:

- Ücretsiz seçenekler: DigitalPlat (`desp.qzz.io`, `desp.dpdns.org`) veya `desp.pp.ua` (Cloudflare DNS’e yönlendirilir).
- Ücretli kısa seçenekler: `desp.app`, `desp.life`, `desp.com.tr`.

Domain bağlandıktan sonra Railway’de yalnızca `DESP_PUBLIC_HOST` değerini yeni alan adına güncellemen yeterlidir; cihazlara yeni firmware atmaya gerek yoktur.

## Yerel test

```bash
node --test deploy/cloudflare-pages/test_proxy.mjs
```
