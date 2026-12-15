# Room slate — ESP32-C3 tek ekran (K1)

Firmware: **tek OLED Presence** + hub SoftAP/bind/sync. İkinci ekran, buton, RGB, buzzer **ürün dışı**.

## Aktif

| Dosya | Rol |
|-------|-----|
| `src/main.cpp` | boot; hub + Presence |
| `src/room_view.*` | Tek OLED: oda + agent; DeadFloor; isim bekler; hol kapı ipucu |
| `src/hub_device.*` | SoftAP kurulum, bind, `/sync`, heartbeat |
| `include/pins.h` | C3 SPI OLED pinleri (SCK4 MOSI6 DC7 CS5 RST3) |
| ajanda / anim / needs | Gövde; hub online iken needs SSOT hub |

## Build

```bash
pio run -e esp32c3 -t upload
pio device monitor -e esp32c3
```

Port: Espressif by-id (CH340 yasak).

`build_src_filter` hariç: `hud_placeholder`, `buttons`, `rgb_led`, `buzzer`.

## Başarı

- Tek OLED: oda + agent (veya DeadFloor / isim bekler)
- Serial: `ESP32-C3`, gerçek MAC
- SoftAP `DESP-XXXX` → hub bağlanınca Presence hub planına uyar
