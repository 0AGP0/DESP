#include "oled_care.h"

#include <Arduino.h>

namespace {

uint8_t s_phase = 0;  // 0..3 → (0,0)(1,0)(0,1)(1,1)
uint32_t s_lastShiftMs = 0;

}  // namespace

void oledCareApplyContrast(Adafruit_SSD1306 &d) {
  d.ssd1306_command(SSD1306_SETCONTRAST);
  d.ssd1306_command(kOledContrast);
}

void oledCareUpdate() {
  const uint32_t now = millis();
  if (s_lastShiftMs == 0) {
    s_lastShiftMs = now;
    return;
  }
  if (now - s_lastShiftMs < kOledShiftPeriodMs) return;
  s_lastShiftMs = now;
  s_phase = (s_phase + 1) & 3;
}

int8_t oledCareShiftX() { return (s_phase & 1) ? 1 : 0; }

int8_t oledCareShiftY() { return (s_phase & 2) ? 1 : 0; }
