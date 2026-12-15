# Ürün kapanış — 8 Ara 2026

## Yazılım: KAPALI

Donanım hariç tüm ürün kapıları kapatıldı. Bir sonraki fiziksel adım yalnız lehim/montaj doğrulaması.

| ID | Konu | Durum |
|----|------|--------|
| C1 | Hub↔cihaz E2E | ✅ `hub/test_device_e2e.py` |
| C2 | Claim/bind rate-limit | ✅ `hub/rate_limit.py` |
| C3 | POST gövde 64 KiB | ✅ server |
| C4 | Claim rotate + `use_viewer` | ✅ |
| C5 | DeadFloor / hol kapı Presence | ✅ firmware |
| C6 | Deploy checklist | ✅ `deploy/README.md` |
| C7 | Sync → saat + ajanda push + poz + Hol transit | ✅ `hub_device` / `agenda` / `game_clock` |
| C8 | Needs cihazdan yazılamaz (K12) | ✅ heartbeat yok sayar |
| C9 | Doküman / README / ttyUSB tuzağı | ✅ |
| C10 | K10: boot şablon yok; son hub planı NVS / yoksa boş | ✅ |
| C11 | K12: hub online → yerel needs interrupt/relief yok | ✅ |
| C12 | SoftAP şifresi MAC etiket (`desp-AABBCC`) + OLED | ✅ |
| C13 | Anon API kilidi (token’sız yalnız health; view/admin şart) | ✅ |

**Doğrulama:** `./scripts/verify_software.sh` (hub testleri + C3 derleme + offline hub smoke).

## Kuruluşa hazır (yazılım)

1. Hub systemd / `deploy/`  
2. Claim linkleri admin API  
3. SoftAP → bind → isim → Presence (OLED lehim sonrası)  
4. Test + firmware build yeşil  

## Yalnız donanım / bilinçli dışı

| | |
|--|--|
| OLED lehim + pin doğrulama | Fiziksel |
| 7× cihaz kutusu | Üretim |
| OTA | v1: SoftAP + yeniden flash |
| Katalog 32→60→100 | İçerik ölçeği |
