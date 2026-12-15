# Aşama 1.7 — sonuç özeti

## Yazılım MAC

| | |
|--|--|
| Fabrika eFuse | `00:00:00:00:00:00` (yazılmadı) |
| Etkin yazılım MAC | `72:98:63:79:92:1A` |
| NVS kalıcılığı | Boot#1 = Boot#2 doğrulandı |

## Wi-Fi

| Test | Sonuç |
|------|--------|
| Bağlantı | OK |
| DHCP IP | `192.168.1.105` |
| Gateway / DNS | `192.168.1.1` |
| DNS `example.com` | OK |
| HTTPS `example.com` | 200 |
| Disconnect/reconnect | OK |
| Reboot sonrası bağlanma | OK |
| Reboot sonrası MAC | `72:98:63:79:92:1A` (değişmedi) |
| Çökme/reset | Gözlenmedi |

SSID/şifre raporlanmadı.

## Stub / esptool

| Sürüm | Stub |
|-------|------|
| ≤5.3.1 | OK |
| 5.4.0 (PIO tool-esptool) | FAIL |
| Proje-yerel 5.3.1 + `esp32dev` | Stub upload SUCCESS (sabitlendi) |
| Yedek `esp32dev_nostub` | `--no-stub` |
