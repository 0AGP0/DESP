# Hediye kartı bağını silme

Hediye kartı eski Wi-Fi, ajan kimliği ve cihaz sırrını taşımamalı. İlk açılışta kurulum ağı `DESP-XXXX` görünür.

Bu yordam USB ister. Kullanıcı kartı takıp açıkça söylemeden çalıştırılmaz. Çalışan arkadaş cihazında uzaktan NVS silinmez.

## Port

Yalnız:

`/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_<MAC>-if00`

Önce:

```bash
ls /dev/serial/by-id/
```

Espressif yoksa dur. CH340 ve `ttyUSB*` kullanılmaz. İki Espressif varsa serial kimlik okunur; yanlış karta yazılmaz.

Bilinen kartlar:

- Haldun: `...48:F6:EE:13:D3:18-if00`
- Refik: `...B8:1F:3F:FE:41:24-if00`

## Sıra (hediye öncesi son USB)

1. Kuru bakış:

```bash
python3 scripts/gift_nvs_erase.py --port /dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_<MAC>-if00
```

2. Kullanıcı onayından sonra silme (`erase_flash` tüm kartı siler; OTA yuvaları da gider, hediye öncesi kabul edilir):

```bash
python3 scripts/gift_nvs_erase.py --port /dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_<MAC>-if00 --apply --i-understand-gift-nvs
```

3. Aynı by-id ile OTA’lı firmware:

```bash
pio run -e esp32c3 -t upload --upload-port /dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_<MAC>-if00
```

4. Açılışta OLED kurulum ağı göstermeli. Eski karakter adı kalmamalı.

`platformio.ini` Haldun by-id taşır. Başka karta yüklerken `--upload-port` şarttır.
