# DESP Hub — sunucu kurulum

## Önkoşul

- Python 3.11+
- `secrets/llm.env` (canlı LLM) veya `--offline` (iskelet)
- Boş veya temiz `state/` (ürün genesis: 7 claim slot)

## Kurulum

```bash
cd /home/AGP/Projects/DESP
# opsiyonel token
export DESP_HUB_TOKEN='uzun-gizli'
export DESP_DATA_ROOT=/home/AGP/Projects/DESP/state

sudo cp deploy/desp-hub.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now desp-hub
sudo systemctl status desp-hub
```

`desp-hub.service` içindeki `WorkingDirectory`, `DESP_DATA_ROOT`, `ExecStart` yollarını makineye göre düzenle. Token için:
`Environment=DESP_HUB_TOKEN=...`

## Doğrulama

```bash
curl -s http://127.0.0.1:8765/api/health
curl -s "http://127.0.0.1:8765/api/admin/claims?token=$DESP_HUB_TOKEN"
```

Claim linkleri: `/web/app.html?claim=…`  
İzleme: `/web/app.html?view=…` (token’sız anon API kapalı).  
Cihaz SoftAP: `DESP-AABBCC` / `desp-AABBCC` (OLED + seri) → hub IP + claim/view.

## Cihaz (C3)

```bash
pio run -e esp32c3 -t upload
# Port: Espressif by-id (CH340 yasak)
```

OLED pin: SCK4 MOSI6 DC7 CS5 RST3 — [docs/hardware.md](../docs/hardware.md)

## Checklist

- [ ] systemd aktif, health 200
- [ ] 7 claim linki alındı / yazdırıldı
- [ ] LLM env (veya bilinçli offline)
- [ ] C3 SoftAP → bind → web isim → Presence
- [ ] `python3 -m unittest hub.test_device_e2e hub.test_ownership` yeşil
