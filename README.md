# DESP — tek ekran yaşam penceresi

ESP32-C3 ambient Presence + hub yaşam simülasyonu. Desp’ler hub’da yaşar; cihaz odanın penceresidir.

## Ürün durumu (yazılım)

**Donanım hariç yazılım kapalı** (claim → isim → bind → sync/ajanda/saat → Presence → successor).  
Kalan: OLED lehim / fiziksel doğrulama, 7× kutu, (bilinçli) OTA + katalog ölçeği.  
Ayrıntı: [docs/PRODUCT_CLOSEOUT.md](docs/PRODUCT_CLOSEOUT.md)

## Hub

```bash
# Geliştirme iskeleti
python3 hub/server.py --offline --host 127.0.0.1 --port 8765
# Canlı: secrets/llm.env + (örnek: secrets/*.example.h → secrets/*.h)
python3 hub/server.py --host 0.0.0.0 --port 8765 --data-root ./state --budget-limit 400
```

Panel: `http://127.0.0.1:8765/web/app.html`  
Kurulum: [deploy/README.md](deploy/README.md) · [hub/README.md](hub/README.md)

Doğrulama:

```bash
./scripts/verify_software.sh
```

## Cihaz (ESP32-C3)

Tek env: `esp32c3`. Upload/monitor **yalnız** Espressif USB-JTAG by-id (CH340/`ttyUSB*` değil):

`/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_48:F6:EE:13:D3:18-if00`

```bash
desp-yukle             # derle, takılı ESP32-C3'e yükle, test et (scripts/desp_yukle.py)
desp-yukle --sifirla   # kayıtlı Wi-Fi ve eşleşmeyi silip yükle
desp-yukle --test      # yalnız test
desp-yukle --izle      # canlı kayıt
```

`desp-yukle` takılı herhangi bir Espressif USB JTAG kartını bulur. Komut `~/.local/bin/desp-yukle` bağlantısıdır.

## Gizli dosyalar

`secrets/hub.h`, `wifi.h`, `llm.env`, `device_mac.*` git’e girmez; yalnızca `*.example.h` ve `secrets/README.md` commit edilir.

SoftAP: `DESP-AABBCC` / `desp-AABBCC` (OLED’de yazar) → WiFi + hub + claim/view.  
Pinler: [docs/hardware.md](docs/hardware.md) · sözleşme: [docs/contracts/device_wire.md](docs/contracts/device_wire.md)

**CH340 / `/dev/ttyUSB*` kullanma** — bu makinede kasa LED vb.; DESP C3 değil.
