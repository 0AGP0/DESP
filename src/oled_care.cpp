#include "oled_care.h"

#include <Arduino.h>

namespace {

// Gray-code 4 faz: her geçişte yalnız 1 eksende 1 piksel değişir (çapraz zıplama yok).
constexpr int8_t kShiftX[4] = {0, 1, 1, 0};
constexpr int8_t kShiftY[4] = {0, 0, 1, 1};

bool s_dim = false;
bool s_dimKnown = false;
uint8_t s_phase = 0;
uint32_t s_lastShiftMs = 0;

void advancePhase(uint32_t now) {
  s_lastShiftMs = now;
  s_phase = (s_phase + 1) & 3;
}

}  // namespace

void oledCareApplyContrast(Adafruit_SSD1306 &d) {
  s_lastShiftMs = millis();
  oledCareSetDim(d, false);
}

void oledCareSetDim(Adafruit_SSD1306 &d, bool dim) {
  if (s_dimKnown && s_dim == dim) return;
  const bool changed = s_dimKnown;
  s_dim = dim;
  s_dimKnown = true;
  d.ssd1306_command(SSD1306_SETCONTRAST);
  d.ssd1306_command(dim ? kOledContrastDim : kOledContrast);
  if (changed) oledCareOnSceneChange();
}

void oledCareOnSceneChange() {
  const uint32_t now = millis();
  if (s_lastShiftMs != 0 && (now - s_lastShiftMs) < kOledSceneCooldownMs) return;
  advancePhase(now);
}

void oledCareUpdate() {
  const uint32_t now = millis();
  if (s_lastShiftMs == 0) {
    s_lastShiftMs = now;
    return;
  }
  const uint32_t period = s_dim ? kOledDimShiftPeriodMs : kOledIdleShiftPeriodMs;
  if ((now - s_lastShiftMs) < period) return;
  advancePhase(now);
}

int8_t oledCareShiftX() { return kShiftX[s_phase]; }

int8_t oledCareShiftY() { return kShiftY[s_phase]; }
