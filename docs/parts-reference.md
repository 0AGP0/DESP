# Tüplü Pusat — Parça referansı (internet araştırması)

Son güncelleme: 2026-11-05  
Amaç: Elimizdeki parçaların web/üretici/sürücü kaynaklarından toplanan teknik özeti.  
Fiziksel PCB ile son çapraz kontrol hâlâ faydalıdır; aşağıda “güven” sütunu bunu gösterir.

---

## 1. ESP32-WROOM-32 USB-C geliştirme kartı (30 pin)

### Kesinleşen özellikler

| Özellik | Değer | Güven |
|---------|-------|-------|
| Modül | ESP32-WROOM-32 | Yüksek (önceki test: D0WDQ6 rev0) |
| Çekirdek | Dual-core LX6, Wi-Fi + BT/BLE | Yüksek |
| Mantık | **3.3 V** (GPIO 5 V toleranslı değil) | Yüksek |
| USB-UART | Genelde **CH340** (bizde `1a86:7523`) | Yüksek |
| Header | 2×15 = **30 pin** | Yüksek |
| Flash (önceki ölçüm) | 4 MB | Yüksek |
| Fabrika MAC (bu kart) | eFuse boş → yazılım MAC NVS | Doğrulandı |

### Tipik 30-pin DevKit V1 pin sırası

**USB-C alta bakacak şekilde üstten alta** (çoğu DOIT/klon USB-C kartı; ipek yazıya bakarak doğrula):

| Sol | İşlev | Sağ | İşlev |
|-----|-------|-----|-------|
| 3V3 | 3.3 V çıkış | VIN | 5 V (USB VBUS) |
| EN | Reset/enable | GND | GND |
| VP (36) | ADC1, yalnızca giriş | D23 | GPIO23 VSPI MOSI |
| VN (39) | ADC1, yalnızca giriş | D22 | GPIO22 |
| D34 | yalnızca giriş | TX0 | GPIO1 UART0 |
| D35 | yalnızca giriş | RX0 | GPIO3 UART0 |
| D32 | GPIO32 | D21 | GPIO21 |
| D33 | GPIO33 | D19 | GPIO19 VSPI MISO |
| D25 | GPIO25 DAC1 | D18 | GPIO18 VSPI SCK |
| D26 | GPIO26 DAC2 | D5 | GPIO5 |
| D27 | GPIO27 | TX2 | GPIO17 |
| D14 | GPIO14 | RX2 | GPIO16 |
| D12 | GPIO12 ⚠ strapping | D4 | GPIO4 |
| GND | GND | D2 | GPIO2 ⚠ strapping + LED |
| D13 | GPIO13 | D15 | GPIO15 ⚠ strapping |

Kaynak örneği: [tinkertailor 30-pin USB-C PDF](https://www.tinkertailor.ca/cdn/shop/files/esp32-30pin-usbc-pinout.pdf), ElectricalFlux / Lonely Binary DevKit V1 rehberleri.

### Kullanım uyarıları

- **GPIO6–11** header’da yok (flash).
- **GPIO12 HIGH** boot’ta → flash 1.8 V seçimi → boot loop.
- **GPIO34/35/36/39** çıkış olamaz.
- **TX0/RX0** USB seri ile paylaşılır; LCD için kullanma.
- Ekran için Setup11: GPIO **23/19/18/15/2/4** (+ dokunmatik 22).

---

## 2. MPI3501 — 3.5″ RPi Display

### Üretici parametreleri (LCD wiki / WHTCLCD)

| Özellik | Değer |
|---------|-------|
| SKU | MPI3501 |
| Panel | TFT, 320×480 |
| Kontrolcü | **ILI9486** |
| Dokunmatik | Dirençsel, **XPT2046** |
| Arayüz | SPI, Fmax ~32 MHz |
| Renk | 65536 |
| Arka ışık | LED, ~**120 mA** |
| Güç | ~**0.13 A @ 5 V** (+ mantık **3.3 V**) |
| Konnektör | 26 pin (2×13), 2.54 mm, RPi GPIO HAT |
| Boyut | ~85.42 × 55.60 mm |

Kaynak: [lcdwiki.com/3.5inch_RPi_Display](https://www.lcdwiki.com/3.5inch_RPi_Display), üretici WHTCLCD ürün sayfası.

### Yazılım / protokol

- Standart “8-bit SPI ILI9486 breakout” ile **aynı değil**.
- RPi tipi panellerde SPI üzerinde **16-bit genişlikli** yazım kullanılır.
- TFT_eSPI: `#define RPI_DISPLAY_TYPE` + `#define ILI9486_DRIVER`
- Hazır setup: `User_Setups/Setup11_RPi_touch_ILI9486.h`
- LVGL sürücü notu: “ILI9486 + custom circuit 3-line SPI → 16-bit parallel” ([lv_esp_idf#90](https://github.com/lvgl/lv_esp_idf/issues/90))
- Sık görülen beyaz ekran nedeni: **yalnızca 3.3 V** (5 V unutulmuş) — [TFT_eSPI discussion #3682](https://github.com/Bodmer/TFT_eSPI/discussions/3682)

### 26 pin sinyal tablosu (kesinleştirilen)

**Birincil kaynak:** LCD wiki + WHTCLCD (aynı tablo).  
**Çapraz doğrulama:** Waveshare/goodtft `waveshare35a.dts`:

- `dc-gpios = BCM GPIO24` → RPi **fiziksel pin 18**
- `reset-gpios = BCM GPIO25` → RPi **fiziksel pin 22**
- Touch IRQ: BCM GPIO17 → RPi **fiziksel pin 11**

Bu, wiki tablosuyla birebir örtüşür. Eski PDF’deki “P5 / IRQ” etiketleri **yanlış/eksik**; ianlunam’ın “pin 18 = LCD_RST” etiketi de yanlış — pratikte GPIO2’yi pin 18’e bağlayarak aslında **DC/RS** hattını sürmüş (Setup11 ile uyumlu kablo, yanlış isim).

| Fiziksel pin | Sinyal | Açıklama |
|--------------|--------|----------|
| 1, 17 | **3.3V** | Mantık beslemesi |
| 2, 4 | **5V** | Ana besleme / arka ışık |
| 6, 9, 14, 20, 25 | **GND** | Toprak |
| 3, 5, 7, 8, 10, 12, 13, 15, 16 | NC | Bağlama |
| **11** | **TP_IRQ** | Dokunma kesmesi (aktif LOW) |
| **18** | **LCD_RS (DC)** | Komut/veri seçimi |
| **19** | **LCD_SI / TP_SI (MOSI)** | SPI veri (ekran + dokunmatik giriş) |
| **21** | **TP_SO (MISO)** | SPI dokunmatik çıkış |
| **22** | **RST** | Panel reset |
| **23** | **LCD_SCK / TP_SCK** | SPI saat |
| **24** | **LCD_CS** | Ekran chip select (aktif LOW) |
| **26** | **TP_CS** | Dokunmatik chip select (aktif LOW) |

### Pin 1 fiziksel konum (RPi HAT kuralı)

- Ekran, Raspberry Pi GPIO’ya **doğrudan oturacak** şekilde tasarlanmış.
- **Pin 1 = 3.3V**, RPi header’daki pin 1 ile hizalanır.
- RPi’de pin 1: GPIO header’ın **köşe 3.3V** pini (tek sıra: tek numaralar / çift numaralar).
- Sokette pin 1 tarafı genelde **kare pad**, “1” ipek yazı veya çentik ile işaretlenir.
- Kablo bağlarken: ekranın 26 pin dişi soketine erkek jumper — pin 1’i soketin işaretli köşesinden say.

### ESP32 kablo

D2 ve D15 açılış pinidir. Ekran onlara bağlıyken program yüklenemez. CS ve DC bu pinlere gitmez. D25, D26, D27 RGB için ayrılmıştır. Köşedeki +/− çubuklar kılavuzda yoktur, bağlanmaz.

| Ekran delik | Sinyal | ESP |
|-------------|--------|-----|
| iç 3 | GND | GND |
| dış 1 | 3.3V | 3V3 |
| iç 1 | 5V | VIN |
| dış 10 | MOSI | D23 |
| dış 11 | MISO | D19 |
| dış 12 | SCLK | D18 |
| iç 12 | LCD_CS | D21 |
| iç 9 | LCD_RS | RX2 (GPIO16) |
| iç 11 | RST | D4 |

İç 2 boş kalır (o da 5V). Dokunmatik sonra: iç 13 → D22, dış 6 → D32.

### SPI frekansı

- Setup11 varsayılan: **20 MHz**
- Sorun olursa: **16 MHz** (Bodmer issue #605)
- Dokunmatik SPI: ~2.5 MHz

---

## 3. KY-016 RGB LED modülü (siparişte)

| Özellik | Değer | Güven |
|---------|-------|-------|
| Tip | **Ortak katot** | Yüksek (Joy-IT) |
| LED | 5 mm RGB | Yüksek |
| Pinler | 4: **GND, R, G, B** | Yüksek |
| Joy-IT sıra | Pin1=GND, 2=R, 3=G, 4=B | Yüksek |
| Dahili direnç | Çoğu klonda **3×150 Ω** (üreticiye göre değişebilir) | Orta |
| Çalışma | Genelde 3.3–5 V mantık; PWM renk karışımı | Yüksek |
| Vf (tipik) | R ~1.8 V; G/B ~2.8 V @ ~20 mA | Orta |

Kaynak: [Joy-IT KY-016](https://joy-it.net/en/products/COM-KY016RGBLED), Joy-IT PDF.

**Not:** Ortak katot → GPIO **HIGH = yanar** (çıplak ortak anot LED testinin tersi). Gelince pin sırasını ipek yazı/`-` işareti ile doğrula; bazı klonlar sıra değiştirebilir.

Çıplak ortak anot LED + 330 Ω: envanterde var, **yeni tasarımda öncelik KY-016**; şimdilik LCD odaklıyız.

---

## 4. HW-508 buzzer (V0.2 / V0.2.0)

| Özellik | Değer | Güven |
|---------|-------|-------|
| Pinler | 3: **VCC, GND, I/O (S)** | Yüksek |
| Gerilim | ~3.3–5.5 V | Yüksek |
| Akım | tipik &lt; 25–30 mA | Orta |
| Sürücü | Sıkça **S8550** transistor’lü PCB | Orta |

**Aktif mi pasif mi?** İnternette **aynı “HW-508” adı hem aktif hem pasif** olarak satılıyor. Çoğu V0.2 listing **pasif** (kare dalga / `tone()` gerekir). Bazı satıcılar “aktif 5V” diyor.

**Doğrulama (bağlamadan önce, 10 sn):**

1. PCB’de yeşil/siyah buzzer altı görünsün mü? (pasif ipucu)
2. VCC+GND verip I/O’ya sabit HIGH → ses varsa büyük olasılık **aktif**; yoksa **pasif**.
3. Silkscreen: `VCC / GND / I/O` veya `S`.

Şimdilik bağlamıyoruz; LCD’den sonra.

---

## 5. Breadboard 400 nokta

- Standart 400 pin half-size: 2 güç rayı + orta kanal.
- ESP32 30-pin çoğu half-size’a sığmaz yan yana; kart **breadboard dışında** Dupont ile bağlanabilir (önceki kurulumunuz böyleydi).
- İkinci 400’lük gelince yan yana / 3D taban.

---

## 6. Kablolar

- Erkek–erkek: breadboard–breadboard / ESP32 erkek header.
- Dişi–erkek: ekranın **dişi 26 pin** soketine erkek uç.
- 26 pin’in hepsi gerekmez; tablodaki minimum set yeterli.

---

## 7. Özet: neyi “bildik”, neyi “kartta doğrula”

| Madde | Durum |
|-------|--------|
| MPI3501 pin 18=DC, 22=RST, 11=IRQ | Wiki + RPi overlay ile **yüksek güven** |
| Eski PDF pin etiketleri | **Güvenilmez** |
| 5V+3.3V zorunlu | **Yüksek güven** |
| TFT_eSPI RPI_DISPLAY_TYPE | **Yüksek güven** |
| ESP32 30-pin GPIO sırası | Tipik DevKit; **ipek yazıyla doğrula** |
| KY-016 ortak katot | **Yüksek güven**; pin sırası gelince bak |
| HW-508 aktif/pasif | **Belirsiz** → basit HIGH testi |

---

## Kaynak listesi

- https://www.lcdwiki.com/3.5inch_RPi_Display  
- https://www.whtctech.com/products/mpi3501-3.5-raspberry-pi-gpio-display.html  
- https://github.com/Bodmer/TFT_eSPI (`Setup11_RPi_touch_ILI9486.h`)  
- https://github.com/swkim01/waveshare-dtoverlays/blob/master/waveshare35a.dts  
- https://github.com/goodtft/LCD-show  
- https://github.com/Bodmer/TFT_eSPI/discussions/3682  
- https://joy-it.net/en/products/COM-KY016RGBLED  
- ESP32 30-pin USB-C pinout PDF (tinkertailor)  
