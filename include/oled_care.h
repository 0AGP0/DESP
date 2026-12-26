#pragma once

#include <Adafruit_SSD1306.h>
#include <stdint.h>

// DESP USB 7/24 OLED bakımı:
// - Düşük kontrast (yarı-ömür uzar)
// - Uyku ve dışarıda daha kısık
// Ekranı kapatmıyoruz: ürün her zaman izlenebilir kalsın.
// 1px kaydırma yok: oda çizimi yerinde kalsın.

constexpr uint8_t kOledContrast = 0x2F;     // varsayılan ~0xCF
constexpr uint8_t kOledContrastDim = 0x08;  // uyku / dışarı

void oledCareApplyContrast(Adafruit_SSD1306 &d);
void oledCareSetDim(Adafruit_SSD1306 &d, bool dim);
void oledCareUpdate();
int8_t oledCareShiftX();
int8_t oledCareShiftY();
