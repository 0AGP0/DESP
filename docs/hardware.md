# DESP Donanım Notları

Son güncelleme: 2026-12-08 — **ürün: ESP32-C3 + tek OLED (K1)**

## Aktif ürün (C3)

| | |
|--|--|
| Çip | ESP32-C3 (QFN32, rev v0.4), tek çekirdek 160 MHz |
| Flash | 4 MB gömülü (XMC) |
| MAC | `48:f6:ee:13:d3:18` (fabrika; önceki `b8:1f:3f:fe:41:24`) |
| USB | Native USB-JTAG → by-id Espressif…`48:F6:EE:13:D3:18` |
| Ekran | **1×** SPI SSD1306 128×64 |
| Pin | SCK=4 MOSI=6 DC=7 CS=5 RST=3 (`include/pins.h`) |
| Yok | 2. OLED, buton, RGB, buzzer (K9) |
| Env | `pio run -e esp32c3` |

Sözleşme: [docs/contracts/device_wire.md](contracts/device_wire.md). SoftAP `DESP-AABBCC` / `desp-AABBCC`.

## USB ayırt (sert)

Bu PC’de monitör arkası kasaya bağlı klavye/mouse/LED/CH340 vardır. **DESP işlemci yalnız Espressif USB-JTAG:**

- Path: `/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_B8:1F:3F:FE:41:24-if00`
- `ttyUSB*` / `1a86` CH340 → **DESP değil**; esptool/pio ile dokunma

## Arşiv — eski WROOM (artık ürün değil)

| Özellik | Değer | Kaynak |
|---------|-------|--------|
| Kart | ESP32-WROOM-32 geliştirme kartı, 30 pin, USB Type-C | Beyan + test |
| USB-seri dönüştürücü | QinHeng CH340 (`1a86:7523`) | udev / kernel |
| Çip modeli | ESP32 (`ESP32-D0WDQ6`, revision v0.0 / chip revision 0) | esptool + firmware |
| Çekirdek | 2 | firmware |
| Özellikler | WiFi, BT, BLE | firmware |
| Kristal | 40 MHz | esptool |
| Flash | 4 MB (4194304 bytes) | firmware `esp_flash_get_size` |
| Free heap (Wi-Fi firmware) | ~286k / min ~255k | firmware |
| PSRAM | Bu aşamada özel ayar / doğrulama yok | — |
| Fabrika MAC | `00:00:00:00:00:00` (eFuse BLOCK0 boş) | espefuse + firmware |
| Yazılım base MAC | `72:98:63:79:92:1A` (NVS + secrets; eFuse yazılmadı) | Aşama 1.7 |
| Stub flasher | Proje-yerel **esptool 5.3.1** stub OK; PIO 5.4.0 kırık (yedek: `esp32dev_nostub`) | Aşama 1.7 |
| Yazılım Wi-Fi | Bağlantı + DHCP + DNS + HTTPS + reconnect + reboot OK | Aşama 1.7 |

## USB-seri portu — kesin

**ESP32 portu: `/dev/ttyUSB1`**

Doğrulama yöntemi (2026-11-05 ~01:05):

1. Kablo çıkarma/takma öncesi iki CH340 vardı: `ttyUSB0` (`usb1/1-10`) ve `ttyUSB1` (`usb1/1-3`).
2. Kernel günlüğü:
   - `01:05:40` — `usb 1-3: USB disconnect` → `ttyUSB1` koptu
   - `01:05:45` — `usb 1-3` yeniden bağlandı → `ch341-uart converter now attached to ttyUSB1`
3. `ttyUSB0` bu işlem sırasında değişmedi (Nov 4 11:33’ten beri bağlı; başka CH340 cihaz).

Stabil path referansları:

- `/dev/ttyUSB1`
- `/dev/serial/by-path/pci-0000:0d:00.0-usb-0:3:1.0-port0`

`by-id` (`usb-1a86_USB_Serial-...`) CH340’larda benzersiz seri numarası olmadığı için ayırt edici değildir.

Kullanıcı `uucp` grubunda; port izinleri uygun (`crw-rw---- root uucp`).

## Aşama 1.6 — MAC / eFuse kök nedeni

### Bağımsız salt-okunur ölçümler

`espefuse v5.4.0 summary` (`/dev/ttyUSB1`, 115200):

```text
MAC (BLOCK0) = 00:00:00:00:00:00 (CRC 0x00 OK) R/W
MAC_CRC      = 0 (0x00)
CUSTOM_MAC   = 00:00:00:00:00:00 (CRC 0x00 OK)
MAC_VERSION  = 0
CHIP_VER_REV1/REV2 = False / False  → wafer major 0 (ECO0 ile uyumlu)
```

`espefuse dump`:

```text
BLOCK0: 00000000 00000000 00000000 00000000 00000000 00000000 00000000
BLOCK1..3: tamamen sıfır
```

`espefuse check-error`: No errors detected.  
`get-custom-mac`: Custom MAC Address is not set.

CRC8(00:00:00:00:00:00) = `0x00` → CRC “OK” ifadesi boş alanın matematiksel tutarlılığını gösterir; geçerli bir fabrika kimliği olduğunu göstermez.

### `ESP_OK` ne anlama geliyor?

Espressif `esp_efuse_mac_get_default()` / `get_efuse_factory_mac()` alanı okur ve (ESP32’de) CRC eşleşmesini kontrol eder. Başarı kodu **okuma/CRC tutarlılığı** içindir; MAC’in Espressif OUI’si taşıdığını veya üretimde programlandığını garanti etmez.

Kaynaklar:

- [ESP-IDF Miscellaneous System APIs — MAC](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/system/misc_system_api.html)
- [ESP-IDF eFuse Manager](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/system/efuse.html)
- [esp-idf `mac_addr.c`](https://github.com/espressif/esp-idf/blob/master/components/esp_hw_support/mac_addr.c)
- Espressif: bazı çipler MAC’siz tedarik edilebilir; modül üreticisinin benzersizlikten sorumlu olduğu belirtilir ([esp-idf#2249](https://github.com/espressif/esp-idf/issues/2249))

### Seçenek değerlendirmesi

| Seçenek | Anlam | Durum |
|---------|-------|-------|
| A. Yazılım/okuma hatası | Araçlar yanlış okuyor | **Çürütüldü** — firmware, esptool, espefuse summary/dump aynı sonucu veriyor; BLOCK0 ham veri sıfır |
| B. Geçici yazılım MAC | `esp_base_mac_addr_set` / NVS; eFuse’a yazılmaz | **Mitigasyon** — fabrika MAC’i onarmaz; henüz uygulanmadı |
| C. Kart değiştirme | Fabrika programlı MAC’li kart | **Kalıcı fabrika kimliği** için gereken yol |

eFuse’a yazılmadı. Rastgele MAC atanmadı.

## Aşama 1.6 — Stub flasher kök nedeni

### Orijinal hata

```text
ERROR: A fatal error occurred: Failed to start stub flasher. There was no response.
```

### Ortam

- PlatformIO Core 6.2.0
- platform `espressif32` 8.0.0
- `tool-esptool` 2.50400.0 → **esptool v5.4.0**
- Port: yalnızca `/dev/ttyUSB1` (ttyUSB0’a dokunulmadı)

### Testler

| Test | Sonuç |
|------|--------|
| Stub @ 115200 `chip-id` | ROM bağlanır → stub yüklenir → **OHAI yok** |
| Stub @ 57600 | Aynı hata |
| Stub @ 9600 | ROM sync bile başarısız (`No serial data received`) |
| Stub + artırılmış timeout (`timeout=30`) | Aynı hata |
| `--no-stub` @ 115200 | **Başarılı** (chip-id / flash yazma) |

### Trace kanıtı

ROM `MEM_BEGIN` / `MEM_DATA` / `MEM_END` komutlarına ACK veriyor (stub RAM’e yazılıyor).  
`MEM_END` sonrası beklenen `OHAI` yerine geçersiz baytlar geliyor:

```text
Read invalid data: d8
Remaining data in serial buffer: 03 40 83   (veya 03 48 81)
```

Yorum: Bağlantı/baud kaynaklı “hiç konuşamama” değil; stub başlatıldıktan sonra geçerli yanıt üretilemiyor (çökme / ROM-stub uyumsuzluğu / bozuk yürütme). CH340 ile ROM flash yolu kararlı.

Kaynaklar:

- [esptool Flasher Stub](https://docs.espressif.com/projects/esptool/en/latest/esp32/esptool/flasher-stub.html)
- [esptool Advanced Options — `--no-stub`](https://docs.espressif.com/projects/esptool/en/latest/esp32/esptool/advanced-options.html)
- [esptool loader `run_stub` OHAI kontrolü](https://github.com/espressif/esptool/blob/master/esptool/loader.py)

### Sınıflandırma (Aşama 1.7 güncellemesi)

İzole PyPI karşılaştırması (PlatformIO ortamına dokunulmadan):

| esptool | Stub `chip-id` |
|---------|----------------|
| 4.8.1 … 5.3.1 | Stub running / OK |
| **5.4.0** (PIO `tool-esptool` 2.50400.0) | Failed to start stub / no OHAI |

Bu, **donanım arızası kanıtı değil**; esptool **5.4.0** stub regresyonu.  
Çözüm (Aşama 1.7): `scripts/bootstrap_esptool531.sh` + `post:scripts/use_esptool_531.py` ile proje-yerel **esptool 5.3.1**; varsayılan `esp32dev` stub ile yükler.  
Yedek: `esp32dev_nostub` (`--no-stub`, paket 5.4.0). `~/.platformio` global kurulumu değiştirilmedi.

## Wi-Fi bağlantı doğrulaması — Aşama 1.7

Gizli SSID/şifre çıktıya yazılmadı. Kanıtlar:

- CONNECT OK; DHCP IP alındı; gateway/DNS OK
- `example.com` DNS + HTTPS 200 OK
- Disconnect → reconnect OK; reboot sonrası aynı MAC + yeniden bağlanma OK
- Etkin MAC: `72:98:63:79:92:1A` (fabrika eFuse hâlâ `00:00:00:00:00:00`)

## Wi-Fi

- Tarama: başarı (21–24 ağ). Bağlantı (association/DHCP) henüz test edilmedi.
- Sıfır MAC ile tarama çalışıyor; üretim/çoklu cihaz senaryosunda benzersizlik riski sürüyor.

## Yedek

Aşama 1.5 çalışan yapı: `backup/stage1.5/` (`main.cpp`, `platformio.ini`, `hardware.md`, `firmware-stage1.5.bin`).

## Çevre birimleri / Aşama 2A

RGB LED bağlantı planı: [stage2a-rgb-wiring-plan.md](stage2a-rgb-wiring-plan.md)

| Birim | Durum |
|-------|--------|
| RGB LED | Plan: GPIO25/26/27 sink; ilk test 1 LED — fiziksel doğrulama bekleniyor |
| MPI3501 LCD + XPT2046 | Bağlı değil; SPI aday pinler 18/19/23/15/2/4/22/32 ayrıldı |
| HW-508 buzzer | Bağlı değil; aday GPIO33 |
| Breadboard | ESP32 yerleşimi kullanıcı doğrulaması bekleniyor |

LED firmware yüklenmedi. GPIO çıkışı verilmedi.

## Mimari uyarı (sonraki aşamalar)

Ekranın SPI hatları ile RGB LED GPIO ihtiyaçları **çakışmamalı**. Pin planı fiziksel bağlantıdan önce tek tabloda doğrulanacak.

## Güç

Bilgisayar USB-C üzerinden. Kart PWR LED’i yanıyor. PWR LED yazılımdan kontrol edilebilir varsayılmamalı.
