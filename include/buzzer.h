#pragma once

#include <Arduino.h>

// KY-012 aktif buzzer: PWM duty ile ses kismi. GPIO33.
void buzzerBegin();
void buzzerSet(bool on);
void buzzerSetVolume(uint8_t percent);  // 0..100
void buzzerBeep(uint32_t ms);
void buzzerTestUpdate();
