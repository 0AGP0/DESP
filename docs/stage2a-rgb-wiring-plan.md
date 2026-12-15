# Aşama 2A — RGB LED donanım bağlantı planı

**Durum:** Yalnızca plan. LED firmware yüklenmedi.  
**Korunan yapı:** yazılım MAC/NVS, `esptool` 5.3.1 stub (`esp32dev`), yedek `esp32dev_nostub`.  
**Firmware yedeği:** `backup/stage1.7/`

## 1. Önerilen GPIO planı (RGB)

Ortak kontrol: üç LED aynı renk kanallarını paylaşır (R birlikte, G birlikte, B birlikte).  
Her LED × her renk için **ayrı 330 Ω** direnç.

| İşlev | ESP32 GPIO | Not |
|-------|------------|-----|
| RED sink (aktif LOW) | **GPIO25** | DAC1 / ADC2_CH8 — dijital çıkış olarak uygun; strapping değil |
| GREEN sink (aktif LOW) | **GPIO26** | DAC2 / ADC2_CH9 — dijital çıkış uygun |
| BLUE sink (aktif LOW) | **GPIO27** | ADC2_CH7 — dijital çıkış uygun |
| Ortak anot besleme | **3V3** | Ortak anot → 3V3 (doğrudan GPIO’ya bağlama) |
| Ortak toprak | **GND** | Direnç/LED dönüşü GPIO üzerinden |

### GPIO25/26/27 uygunluk özeti

- Strapping pin değiller; boot’u bozmazlar.
- Flash (GPIO6–11) ile çakışmazlar.
- Wi-Fi açıkken ADC2 okunamaz; LED için yalnızca dijital çıkış kullanılacak → sorun yok.
- DAC özelliği LED PWM/dijital sürüşü engellemez (LED aşamasında gerekirse `ledc` veya `digitalWrite`).

**Sürücü mantığı (ortak anot):** GPIO **LOW** → renk yanar; GPIO **HIGH** veya yüksek-Z → renk sönük.  
Firmware yazılana kadar GPIO’lara rastgele çıkış verilmeyecek.

## 2. Elektriksel güvenlik

### Ortak anot + 3,3 V

- Anot(lar) → ESP32 **3V3** (USB üzerinden; harici 5 V anot önerilmez: GPIO HIGH=3,3 V iken LED kısmen iletebilir / GPIO streslenir).
- Her katot → **330 Ω** → ilgili GPIO (sink).

Yaklaşık akım (Vf tipik):

| Renk | Tipik Vf | I ≈ (3,3 − Vf) / 330 |
|------|----------|----------------------|
| Kırmızı | ~2,0 V | ~4 mA |
| Yeşil | ~2,8–3,1 V | ~0,6–1,5 mA (3,3 V’ta sönük kalabilir) |
| Mavi | ~2,9–3,2 V | ~0,3–1,2 mA (3,3 V’ta sönük/zor yanabilir) |

### ESP32 akım sınırları

- Pin başına önerilen sürekli çıkış/sink: pratikte **≤12–20 mA** (mutlak max ~40 mA — hedefleme).
- 3 LED ortak kontrol, kırmızı kanal hepsi yanık: ~3 × 4 mA ≈ **12 mA** → GPIO25 için kabul edilebilir.
- Üç kanal aynı anda: çip toplam sink yükü artar; yine de 330 Ω ile 3 LED için makul.
- **Transistör/MOSFET yok** bu aşamada; 330 Ω ile doğrudan sink planı yeterli görünüyor.

### Dikkat

- Ortak anot **asla** doğrudan GPIO’ya bağlanmaz.
- Katotlar **dirençsiz** GPIO’ya bağlanmaz.
- Breadboard’ta 3V3 rayına kısa devre kontrolü yapılmadan güç verilmez.

## 3. LCD (MPI3501) ve buzzer için ayrılacak hatlar

Ekran **henüz bağlanmayacak**; pinler RGB’den ayrı tutulacak.

### MPI3501 / XPT2046 — sinyal ihtiyacı (LCD wiki)

| Ekran sinyali | RPi header (referans) | ESP32’de ileride ayrılacak aday GPIO’lar |
|---------------|----------------------|------------------------------------------|
| LCD_SCK / TP_SCK | 23 | **GPIO18** (VSPI SCK) |
| LCD_SI / TP_SI (MOSI) | 19 | **GPIO23** (VSPI MOSI) |
| TP_SO (MISO) | 21 | **GPIO19** (VSPI MISO) |
| LCD_CS | 24 | **GPIO15** (strapping — dikkatli kullanım) |
| LCD_RS (DC) | 18 | **GPIO2** (strapping — dikkatli) |
| RST | 22 | **GPIO4** |
| TP_CS | 26 | **GPIO22** |
| TP_IRQ | 11 | **GPIO32** (aday) |
| 3V3 / 5V / GND | 1,2,4,… | VIN/5V + 3V3 + GND (ekran hem 3V3 hem 5V ister) |

Bu liste **nihai pin eşlemesi değil**; yalnızca RGB (25/26/27) ile çakışmama rezervasyonudur.

### RGB ile çakışma kontrolü

| RGB GPIO | LCD aday setinde var mı? |
|----------|--------------------------|
| 25, 26, 27 | Hayır → **çakışma yok** |

### HW-508 buzzer (sonra)

| Aday | Neden |
|------|--------|
| **GPIO33** (birincil aday) | RGB ve SPI LCD adaylarından uzak |
| Alternatif: GPIO13 / GPIO14 | JTAG ile paylaşır; debug yoksa kullanılabilir |

Buzzer VCC/GND ayrı; sinyal tek GPIO. Bu aşamada bağlanmayacak.

## 4. Üç LED’lik nihai topoloji (şimdilik çizim; fiziki kurulum 1 LED ile)

```text
ESP32 3V3 ──┬── LED1 ortak anot
            ├── LED2 ortak anot
            └── LED3 ortak anot

LED1 R-katot ── 330Ω ──┐
LED2 R-katot ── 330Ω ──┼── GPIO25
LED3 R-katot ── 330Ω ──┘

LED1 G-katot ── 330Ω ──┐
LED2 G-katot ── 330Ω ──┼── GPIO26
LED3 G-katot ── 330Ω ──┘

LED1 B-katot ── 330Ω ──┐
LED2 B-katot ── 330Ω ──┼── GPIO27
LED3 B-katot ── 330Ω ──┘
```

İlk fiziksel testte yalnızca **LED1 + 3×330 Ω** kurulacak.

## 5. İlk LED testi — bağlantı şeması (1 LED)

Kesin breadboard delik numarası **verilmedi** (ESP32’nin 400 pin üzerindeki konumu doğrulanmadı).

### Mantıksal bağlantı

```text
[ESP32 3V3] ──────► [RGB LED ortak anot (doğrulanacak bacak)]

[RGB LED R katot] ── 330Ω ──► [GPIO25]
[RGB LED G katot] ── 330Ω ──► [GPIO26]
[RGB LED B katot] ── 330Ω ──► [GPIO27]

[ESP32 GND] ────── (ortak referans; LED anot 3V3’te, dönüş GPIO sink)
```

### Kurulum sırası (güvenli)

1. USB’yi çıkar / güç kes.
2. LED pin dizilimini doğrula (aşağıdaki sorular).
3. Yalnızca 1 LED + 3 direnç bağla.
4. Kısa devre yok diye gözle kontrol et.
5. Güç ver; **firmware yükleme yok** — bu aşamada LED’ler yanmayabilir (GPIO yüksek/float). Yanma beklenmiyor.
6. Pinler ve elektrik onaylandıktan sonra Aşama 2B’de test firmware’i yazılacak.

## 6. Kullanıcıdan doğrulanması gereken fiziksel ayrıntılar

Lütfen yanıtlayın / doğrulayın; bunlar olmadan delik numarası ve LED bacak eşlemesi kesinleştirilmez:

1. **LED tipi:** Ortak anot olduğunu etiket/ölçümle doğruladınız mı? (Ortak katot ise plan değişir.)
2. **Dört bacak sırası:** Ürün verisi veya multimetre ile hangi bacak anot, hangileri R/G/B?  
   - Uzun bacak = anot varsayımı **kullanılmayacak**; sizin doğrulamanız şart.
3. **ESP32 breadboard yerleşimi:** Kart breadboard’un hangi bölgesinde (ör. sol/orta), USB hangi yöne bakıyor? Fotoğraf veya “sol üst pin = …” tarifi yeterli.
4. **3V3 ve GND** jumper’ları için hangi rayları kullanmayı planlıyorsunuz?
5. **Dirençler:** Eldeki 330 Ω (turuncu-turuncu-kahve veya 330 işaretli) olduğunu doğrulayın.
6. Ekran/buzzer bu aşamada **takılmayacak** — onay.

## 7. Bilinçli sınırlar

- LED firmware yazılmadı / yüklenmedi.
- Ekran, buzzer, 2. ve 3. LED bağlanmayacak.
- eFuse / MAC / esptool ayarlarına dokunulmadı.
- Aşama 2B (yazılım + tek LED yakma testi) için hazırız; sizin pin/yerleşim doğrulamanızdan sonra.
