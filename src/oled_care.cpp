#include "oled_care.h"

#include <Arduino.h>

namespace {

bool s_dim = false;
bool s_dimKnown = false;

}  // namespace

void oledCareApplyContrast(Adafruit_SSD1306 &d) {
  oledCareSetDim(d, false);
}

void oledCareSetDim(Adafruit_SSD1306 &d, bool dim) {
  if (s_dimKnown && s_dim == dim) return;
  s_dim = dim;
  s_dimKnown = true;
  d.ssd1306_command(SSD1306_SETCONTRAST);
  d.ssd1306_command(dim ? kOledContrastDim : kOledContrast);
}

void oledCareUpdate() {}

int8_t oledCareShiftX() { return 0; }

int8_t oledCareShiftY() { return 0; }
