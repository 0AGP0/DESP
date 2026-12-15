# MPI3501 — sıfırlanmış ekran planı

Tarih: 2026-11-06. Ekran denemesi silindi. Bu dosya birincil kaynaklardan kurulan tek plandır.

## Kaynaklar

| Kaynak | Ne için | Güven |
|--------|---------|-------|
| [LCD wiki, 3.5inch RPi Display](https://www.lcdwiki.com/3.5inch_RPi_Display) | Güncel pin tablosu, SKU MPI3501, ILI9486, XPT2046 | Yüksek |
| Aynı sayfanın Çince tablosu | Pin 18 = LCD_RS, düşük = komut, yüksek = veri | Yüksek |
| [goodtft/LCD-show#200](https://github.com/goodtft/LCD-show/issues/200) | Üretici: MPI3501’de ışık ayar devresi yok | Yüksek |
| Eski PDF V1.0 | Pin 18/22 etiketleri wiki ile çelişir | Kullanma |
| Köşedeki +/− çubuklar | Hiçbir kılavuzda yok. Önceki denemede kısa devre yaptı | Bağlama |

Işık, pin 2 veya pin 4’teki 5V ile pin 6’daki toprak durunca kendiliğinden yanar. Ayrı bir ışık kablosu yok.

## Sayım

Yazı okunacak şekilde tut. Saymaya yazıdan uzak uçtan başla. İç sıra çiplerin yanı (çift pinler). Dış sıra çiplerden uzak (tek pinler). Her sırada 13 delik.

Güç testi (2026-11-06): üç kabloyla ışık yandı.

## İlk tur — yalnız güç

Sinyal kablosu yok. Dokunmatik yok.

| ESP | Ekran |
|-----|--------|
| GND | iç 3 |
| 3V3 | dış 1 |
| VIN | iç 1 |

İç 2 boş kalır. O delik de 5V’tur. GND oraya girerse kısa devre olur.

Bu üç kabloyla ışık yanmalı. Yanmazsa sinyal kablosuna geçilmez.

## Sonraki tur — görüntü

ESP32’de D2 ve D15 açılış pinidir. Ekran takılıyken program yüklenemez. Bu yüzden Setup11’deki D2/D15 kullanılmaz.

| ESP | Ekran | Sinyal |
|-----|--------|--------|
| D23 | dış 10 | MOSI, pin 19 |
| D19 | dış 11 | MISO, pin 21 |
| D18 | dış 12 | SCLK, pin 23 |
| D21 | iç 12 | LCD_CS, pin 24 |
| RX2 (GPIO16) | iç 9 | LCD_RS, pin 18 |
| D4 | iç 11 | RST, pin 22 |

D25, D26, D27 RGB için durur. Dokunmatik (iç 13 = pin 26, dış 6 = pin 11) görüntü geldikten sonra.

Protokol: RPi tipi ILI9486. Her bayt 16 saat darbesi, veri üst 8 bitte. TFT_eSPI’de `RPI_DISPLAY_TYPE` + `ILI9486_DRIVER`.
