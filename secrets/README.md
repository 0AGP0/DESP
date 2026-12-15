# DESP secrets (yerel, Git dışı)

Commit edilmez.

## Hub / LLM

| Dosya | Açıklama |
|-------|----------|
| `llm.env` | `DESP_LLM_BASE_URL`, `DESP_LLM_API_KEY`, `DESP_LLM_MODEL`; opsiyonel `DESP_LLM_MODEL_FALLBACK` (günlük kota / uzun kesinti) |

Şablon yoksa `hub/server.py --offline` ile iskelet çalışır.

## Cihaz

Ürün yolu **SoftAP + NVS** (`desp_hub`): WiFi, hub host/port, claim/view, `agent_id`, `device_secret`.  
Derleme-zamanı `wifi.h` **gerekmez** (eski yol; SoftAP tercih).

| Dosya | Açıklama |
|-------|----------|
| `device_mac.h` / `device_mac.txt` | İsteğe bağlı sabit MAC |
| `wifi.example.h` | Eski derleme-zamanı şablon (opsiyonel) |
