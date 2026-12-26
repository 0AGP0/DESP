#pragma once

#include <Adafruit_SSD1306.h>
#include <stdint.h>

// DESP USB 7/24 OLED bakımı:
// - Düşük kontrast (yarı-ömür uzar)
// - Uyku ve dışarıda daha kısık
// - Gözle fark edilmeyen 1px kaydırma: yalnız sahne/oda geçişinde (Gray-code tek eksen),
//   çok uzun sabit kalışta emniyet zamanlayıcısı (uyku/dışarı 45 dk, gündüz 90 dk).
// Ekranı kapatmıyoruz: ürün her zaman izlenebilir kalsın.

constexpr uint8_t kOledContrast = 0x2F;                    // varsayılan ~0xCF
constexpr uint8_t kOledContrastDim = 0x08;                 // uyku / dışarı
constexpr uint32_t kOledSceneCooldownMs = 60UL * 1000UL;   // ardışık geçişte tek adım
constexpr uint32_t kOledDimShiftPeriodMs = 45UL * 60UL * 1000UL;   // uyku/dışarı emniyeti
constexpr uint32_t kOledIdleShiftPeriodMs = 90UL * 60UL * 1000UL;  // uzun sabit oda emniyeti

void oledCareApplyContrast(Adafruit_SSD1306 &d);
void oledCareSetDim(Adafruit_SSD1306 &d, bool dim);
void oledCareOnSceneChange();
void oledCareUpdate();
int8_t oledCareShiftX();
int8_t oledCareShiftY();
