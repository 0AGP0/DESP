#pragma once

#include <Arduino.h>

// KY-016 ortak katot: HIGH = yanar, LOW = soner
static const uint8_t DESP_RGB_PIN_R = 25;
static const uint8_t DESP_RGB_PIN_G = 26;
static const uint8_t DESP_RGB_PIN_B = 27;

enum class RgbColor : uint8_t {
  Off = 0,
  Red,
  Green,
  Blue,
};

void rgbLedBegin();
void rgbLedSet(RgbColor color);
void rgbLedTestUpdate();  // non-blocking R / off / G / off / B / off
