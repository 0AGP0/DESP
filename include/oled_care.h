#pragma once

#include <Adafruit_SSD1306.h>
#include <stdint.h>

// DESP USB 7/24 OLED bakımı:
// - Düşük kontrast (yarı-ömür uzar)
// - 1px pixel-shift (sabit oda outline burn-in'i yayar)
// Ekranı kapatmıyoruz: ürün her zaman izlenebilir kalsın.

constexpr uint8_t kOledContrast = 0x2F;              // varsayılan ~0xCF
constexpr uint32_t kOledShiftPeriodMs = 8UL * 60UL * 1000UL;  // 8 dk

void oledCareApplyContrast(Adafruit_SSD1306 &d);
void oledCareUpdate();
int8_t oledCareShiftX();
int8_t oledCareShiftY();
