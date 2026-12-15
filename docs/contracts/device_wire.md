# Cihaz ↔ Hub sözleşmesi (ESP32-C3)

Kaynak: `hub/server.py` + `hub/live_scheduler.py`. Metin yok (K12).

## Kimlik

| Alan | Anlam |
|------|--------|
| `device_id` | Cihaz üretir (`esp-AABBCC`) |
| `claim_token` / `viewer_token` | SoftAP formundan; sahiplenme veya izleme |
| `agent_id` | Bind sonrası NVS |
| `device_secret` | Bind sonrası NVS; `X-Device-Secret` |

## Uçlar

### `POST /api/device/bind`

Gövde: `{ "claim_token"|"viewer_token": "...", "device_id": "esp-..." }`

Yanıt: `{ "agent_id", "device_secret", "life_started" }`

- `life_started=false` → ekran “Isim bekleniyor”; web’de isim kapısı.
- Hayat başladıktan sonra **yalnız `viewer_token`** ile bind (claim → 403 `use_viewer` veya rotate sonrası 404).
- 404 `unknown_token`, 400 `invalid_device`, 429 `rate_limited`, 413 `body_too_large`.

### `GET /api/device/<agent_id>/sync`

Header: `X-Device-Secret: …`

Yanıt (özet):

```json
{
  "game_day": "YYYY-MM-DD",
  "game_minute": 0,
  "alive": true,
  "death_room": null,
  "agenda": { "blocks": [] },
  "timeline": [],
  "sleep": { "bedtime_min": 0, "wake_min": 0 },
  "hint_pose": null,
  "hint_room": null,
  "successor": null
}
```

- `alive=false` + `successor:{agent_id,device_secret}` → NVS güncelle, DeadFloor kapat.
- `alive=false` + successor yok → `death_room` + DeadFloor.
- `game_minute` → cihaz saati; `agenda.blocks` → ajanda push (catalog atom id); `hint_pose`/`timeline` → Presence poz.
- Oda değişimi Hol üzerinden (T9).

### `POST /api/device/<agent_id>/heartbeat`

Header: `X-Device-Secret`

Gövde: `{ "room": "Hol"|"Yatak"|"Salon"|"Banyo", "pose": "idle"|"uyu"|… }`

**Needs gönderme** — hub SSOT. `needs` alanı ürün yolunda yok.

409 `pending_name` → isim henüz yok.

## SoftAP

1. WiFi yok / NVS boş → AP `DESP-AABBCC`; şifre `desp-AABBCC` (MAC son 3 bayt; OLED + etiket).
2. Form: ev WiFi, hub host/port, claim/view kodu → NVS → restart STA.
3. ~15 dk STA yoksa SoftAP kurtarma penceresi (heat duty-cycle: kısa yayın + WIFI_OFF dinlenme).
4. Ajanda: hub planı NVS; plan yoksa boş pozisyon (K10, arketip şablon yok).

## USB (dev)

Yalnız `/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_B8:1F:3F:FE:41:24-if00`.
