# LLM hata / kesinti dayanıklılığı — plan

Amaç: Kullanıcı LLM/kota/ağ sorununu **arıza** olarak görmesin; yaşam K10 ile “Bekliyor / sessiz / son plan” olarak aksın. Sahte içerik yok.

Mevcut omurga: `pending` + `retry_pending` (5→15→45→120→360→720 dk), günlük bütçe 400, fail→içerik yazılmaz.

## Araştırma özeti (Gemini / ücretsiz katman)

| Bulgu | Kaynak pratik |
|-------|----------------|
| Limitler RPM / TPM / **RPD** (günlük; gece yarısı **Pasifik**) | Google AI Studio rate limits |
| Aynı 429: transient (dakika) ≠ daily exhausted | Circuit breaker blogları / OmniRoute |
| Günlük kota bitince backoff işe yaramaz → model cooldown + atla | Isaac / free-router |
| Retry-After / jitter’lı üstel backoff; 4xx (400/403) retry etme | Gemini troubleshooting |
| Kota proje başına; key rotasyonu RPD’yi çoğaltmaz | Google docs |
| Tek katmanda retry (SDK + uygulama çift retry = fırtına) | SDK varsayılanı + biz |

## Faz 0 — Şimdi (davranış kilidi) ✅ UX

- Web/OLED: kesinti → “Sessiz”, LLM boşluk → “Bekliyor”; teknik HTTP yok.
- Cihaz: son NVS planı veya boş Presence.
- Bu faz ürün hissini korur; LLM’i engellemez, **görünürlüğü** engeller.

## Faz 1 — Sınıflandır + akıllı beklet (P0, hub)

`tools/director` istemci katmanı:

1. Hata türü: `transient_429` | `daily_quota` | `5xx` | `timeout` | `auth` | `bad_request`.
2. `transient` / `5xx` / `timeout` → jitter’lı backoff (1–60 sn, max 2–3 deneme), `Retry-After` varsa ona uy.
3. `daily_quota` → o model için **Pasifik gece yarısına** cooldown; o gün yeni LLM çağrısı yok; pending kuyruk normale devam.
4. `auth` / `bad_request` → retry yok; hub.log + admin (kullanıcıya yansımaz).
5. Çift retry yok: ya SDK retry kapat / sınırla, ya yalnız bizim katman.

Çıktı: daha az boşuna 429, bütçe israfı düşer; UI aynı “Bekliyor”.

## Faz 2 — Öncelikli kuyruk (P0)

Günlük 400 RPD / 7 Desp için sıra:

1. Director ajanda (vücut SSOT)  
2. Kriz `struggle`/`end_life`  
3. Session / DM  
4. Feed yorum / haber / anıt metni  

Bütçe bitince düşük öncelik atlanır → pending; yüksek öncelik sabaha kalır.  
Kullanıcı: ajanda/Presence sürer; chat/haber “Bekliyor” — doğal.

## Faz 3 — Sağlayıcı esnekliği (P1, bilinçli)

Ürün kararı: ücretsiz Gemini. İsteğe bağlı:

- Aynı OpenAI-uyumlu istemci ile **yedek model** (`DESP_LLM_MODEL_FALLBACK`) — yalnız `daily_quota` / uzun 5xx.
- Circuit breaker: cooldown’daki modeli atla.
- Key rotasyonu RPD artırmaz; **ayrı GCP projesi** gerekir (operasyon kararı).

K10: yedek de fail → pending; şablon yok.

## Faz 4 — Gözlem (P1)

- `hub.log` / budget snapshot: `llm_ok`, `llm_429_transient`, `llm_quota_day`, `pending_by_kind`.
- Admin-only health alanı (kullanıcı web’ine sızmaz).
- Soak: 7 Desp × 1 gün, kota bitince Presence + web “Bekliyor” kanıtı.

## Yapılmayacaklar

- Sahte digest / sahte DM / arketip ajanda ile “doldurma”.
- Kullanıcıya “API kotası / 429 / Gemini” metni.
- Sınırsız retry fırtınası.

## Uygulama sırası

1. Faz 1 sınıflandırıcı + cooldown — ✅ `llm_resilience.py` + `OpenAICompatClient`  
2. Faz 2 öncelik (Director > kriz > session) — ✅ kategori + bütçe rezervi  
3. Faz 4 metrik — ✅ `client.resilience_snapshot()` → `/api/health` `llm`  
4. Faz 3 yedek model — ✅ `DESP_LLM_MODEL_FALLBACK` (opsiyonel env)

Tahmini etki: kısa kesintiler sessizce toparlanır; günlük kota bitince yaşam fizik + son plan ile devam eder, metin yüzeyleri “Bekliyor” kalır.

## Kod

| Parça | Dosya |
|-------|--------|
| Sınıflandır / backoff / cooldown / öncelik | `tools/director/llm_resilience.py` |
| İstemci | `tools/director/run_director.py` `OpenAICompatClient` |
| Bütçe rezervi | `tools/director/budget.py` |
| Kategori etiketleri | `rd.llm_complete(..., category)` çağrıları |
| Test | `tools/director/test_llm_resilience.py` |
