# DESP Cihaz 1 — Breadboard yerleşim planı v1

**Durum:** Fiziksel yerleştirme yok. Bu dosya onay için.
**Kart yönü:** USB-C **aşağı**. Sol header → sol board sütun **i**. Sağ header → sağ board sütun **b**.

## Parça ölçüleri (tipik; elindekiyle ±2 mm sapabilir)

| Parça | Tipik ölçü (mm) | Breadboard izi |
|-------|-----------------|----------------|
| Half breadboard 400 | ~82 × 55 × 10 | 30 satır × (a–e \| f–j) |
| ESP32 30-pin DevKit | ~51–55 × ~28 | 15 satır × 2 board (ortada köprü) |
| OLED 0.96" 7-pin | PCB ~27 × 27 | 7 ardışık satır, 1 sütun |
| KY-016 | ~15–19 × 10–15 | 4 pin tek sıra |
| KY-012 | ~15 × 25 | 3 pin tek sıra |
| 6×6 buton | 6 × 6 | 2×2 bacak (2 satır × 2 sütun) |
| Kısa U jumper | 5–15 mm | Aynı board içi |

İki board yan yana, ESP ortada: toplam genişlik kabaca **~170–180 mm**, derinlik **~55 mm**.

## Izgara dili

- **L** = sol board (VIN / D13 tarafı)
- **R** = sağ board (3V3 / D15 tarafı)
- Satırlar **1–30** (1 = USB’den uzak / üst)
- Sütunlar **a–e** | hendek | **f–j**
- ESP: **L.i** ve **R.b**, satır **8–22** (15 pin)

### ESP satır kilidi (kullanıcı ölçümü)

**Sol (L.i)**

| GPIO | Satır |
|------|------:|
| D32 | **21** |
| D25 | **23** |
| D26 | **24** |
| D27 | **25** |
| D14 | **26** |
| D13 | **28** |
| GND | **29** |

**Sağ (R.b)**

| GPIO / güç | Satır |
|------------|------:|
| D23 | **16** |
| D18 | **22** |
| D5 | **23** |
| D17 | **24** |
| D16 | **25** |
| D4 | **26** |
| GND | **29** |
| 3V3 | **30** |

### OLED1 kabloları (takılı)

| OLED j | Sinyal | ESP |
|--------|--------|-----|
| j1 | GND | b29 |
| j2 | VCC | b30 |
| j3 | SCK | b22 (D18) |
| j4 | SDA | b16 (D23) |
| j5 | RES | b26 (D4) |
| j6 | DC | b25 (D16) |
| j7 | CS | b23 (D5) |

### OLED2 kabloları (takılı)

| OLED j | Sinyal | ESP / paylasim |
|--------|--------|----------------|
| j23 | GND | b29 veya OLED1 h1 |
| j24 | VCC | b30 veya OLED1 h2 |
| j25 | SCK | b22 veya OLED1 h3 |
| j26 | SDA | b16 veya OLED1 h4 |
| j27 | RES | b26 veya OLED1 h5 |
| j28 | DC | b25 veya OLED1 h6 |
| j29 | CS | **b24 (D17)** |

## GPIO → parça (Cihaz 1)

| Parça | GPIO / güç | Board |
|-------|------------|-------|
| Buton A | D32 ↔ GND | L |
| Buton B | D13 ↔ GND | L |
| Buton C | D14 ↔ GND | L |
| KY-016 `-` | GND | L |
| KY-016 R/G/B | D25 / D26 / D27 | L |
| KY-012 `-` | GND | L |
| KY-012 `S` | D33 | L |
| KY-012 `+` | boş (Joy-IT) veya ipeğe göre 3V3 | L |
| OLED1+2 VCC | 3V3 | R |
| OLED1+2 GND | GND | R |
| OLED SCK (ortak) | D18 | R |
| OLED SDA/MOSI (ortak) | D23 | R* |
| OLED RES (ortak) | D4 | R |
| OLED DC (ortak) | D16 | R |
| OLED1 CS | D5 | R |
| OLED2 CS | D17 | R |

## Fiziksel bölgeler

```text
        ÜST (satır 1)
┌────────────── L ──────────────┐  ┌────────────── R ──────────────┐
│  BUTONLAR (a–e, satır 2–5)   │  │  OLED1 (j, satır 1–7)         │
│                              │  │  OLED2 (j, satır 23–29)       │
│         ESP sol (i, 8–22)    │──│  ESP sağ (b, 8–22)            │
│                              │  │  SPI jumper’lar (c–h, 8–22)   │
│  KY-016 (a–d, 24–27)         │  │                               │
│  KY-012 (f–j, 24–27)         │  │                               │
└──────────────────────────────┘  └──────────────────────────────┘
        ALT (satır 30, USB-C bu yöne)
```

### Sol board detay (buton ayak izi doğrulandı)

Fiziksel buton bacakları: örn. `a2, c2, a5, c5` (satır **Y** ve **Y+3**, sütun **X** ve **X+2**).  
Aynı satırdaki iki bacak breadboard’da zaten kısa; basınca **satır Y ↔ satır Y+3**.

Üstte (ESP üstü) LED/buzzer; altta (ESP altı) üç buton — dikey sığma için.

| Bölge | Konum (bacak delikleri) | Parça / net |
|-------|-------------------------|-------------|
| KY-016 | L **a2–a5** dikey (`- R G B` üst→alt) | `-`@a2→GND@i29; R@a3→D25@i23; G@a4→D26@i24; B@a5→D27@i25 |
| KY-012 | L **j2–j4** dikey (`- + S` üst→alt) | `-`@j2→GND@i29; `S`@j4→D33@i22; `+`@j3 boş |
| Buton B (D13) | Delikte yalnız **a23 + c26** (c23, a26 dışarıda) | satır 23 ↔ D13@i28; satır 26 ↔ GND |
| Buton C (D14) | Delikte yalnız **a19 + c22** (c19, a22 dışarıda) | satır 19 ↔ D14@i26; satır 22 ↔ GND |
| Buton A (D32) | Delikte yalnız **a27 + c30** (c27, a30 dışarıda) | satır 27 ↔ D32@i21; satır 30 ↔ GND |

Not: 4 bacaklı buton bu yönelimde aynı satıra iki bacak sokulursa sürekli kısa olur. **Çapraz iki bacak** kullan.

Butonlar ESP’nin **üstünde**; LED/buzzer ESP’nin **altında**. Sol sinyal hatları board dışına taşmaz.

### Sağ board detay

| Bölge | Konum | Parça |
|-------|-------|-------|
| OLED1 | R sütun **j**, satır **1–7** | Pin sırası üst→alt: GND, VCC, SCK, SDA, RES, DC, CS |
| OLED2 | R sütun **j**, satır **23–29** | Aynı pin sırası |
| Ortak SCK/SDA/RES/DC | R sütun **c–h**, ESP satırlarından yatay U | OLED sütun j’ye dikey dağıtım |
| CS ayrı | D5 → OLED1 CS; D17 → OLED2 CS | Kısa U |

OLED modülleri board **dış kenarına** bakar (ekran dışarı). 7 pin tek sütuna dikey oturur; a–e tarafı boş kalır (ileride kablo rahatlığı).

## Kablo kuralları

1. Aynı board içinde **kısa U** öncelik.
2. ESP pin satırında çıkış: L’de sütun **h** (i dolu), R’de sütun **c** (b dolu).
3. Sol ↔ sağ arası kablo **yok** (güç hariç gerekmez; her board kendi GND/3V3’ünü ESP’den alır).
4. Dupont uzun kablo yok.
5. Güç rayı (varsa): L ve R `+` rayına 3V3, `-` rayına GND — yalnızca kısa köprü.

## Kablo listesi (özet)

**Sol**

- D13.h → Buton B
- D14.h → Buton C
- D32.h → Buton A
- L.GND (satır 9).h → üç butonun ortak GND noktası (küçük GND bar)
- D25.h → KY-016 R
- D26.h → KY-016 G
- D27.h → KY-016 B
- D33.h → KY-012 S
- L.GND → KY-016 `-` ve KY-012 `-`

**Sağ**

- R.GND → OLED1 GND, OLED2 GND
- R.3V3 → OLED1 VCC, OLED2 VCC
- D18 → her iki SCK
- D23 → her iki SDA
- D4 → her iki RES
- D16 → her iki DC
- D5 → OLED1 CS
- D17 → OLED2 CS

## Yerleşim sırası (onay sonrası)

1. ESP + iki board (zaten var) — satır 8–22 ipek doğrulama  
2. Üç buton (sol üst)  
3. KY-016 (sol alt)  
4. KY-012 (sol alt)  
5. OLED1 (sağ üst)  
6. OLED2 (sağ alt)  
7. Yazılım testleri parça parça  

## Bilinçli belirsizlikler

- Sağ header’da D22/D23/RX/TX sırası klona göre kayabilir → **D23 ipeğini doğrula** (OLED MOSI).
- KY-012 ortadaki `+` Joy-IT’te çoğu zaman boş; ötmezse 3V3 deneriz.
- OLED PCB ~27 mm; satır 1–7 ve 23–29 sığar, komşu board’a taşmamalı.

## Dosyalar

- Görsel: [breadboard-layout-v1.svg](breadboard-layout-v1.svg)
