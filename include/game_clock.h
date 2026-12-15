#pragma once

#include <Arduino.h>
#include <stdint.h>

// Oyun içi gün saati. timeScale ile ilerler (1 = gerçek zaman, K11).

enum class DayPart : uint8_t {
  Night = 0,    // 00–05
  Morning,      // 06–11
  Day,          // 12–17
  Evening,      // 18–21
  Late,         // 22–23
};

void gameClockBegin();
void gameClockUpdate();
void gameClockSetMinutes(uint16_t minutes);  // hub sync (0..1439)

/** DEV hızlandırma; ürün 1×. Eski needsSetTimeScale yerine. */
void gameClockSetTimeScale(uint8_t scale);
uint8_t gameClockGetTimeScale();

uint16_t gameClockMinutes();  // 0..1439
uint8_t gameClockHour();
uint8_t gameClockMinute();
DayPart gameClockPart();
const char *gameClockPartLabel();

void gameClockFormat(char *buf, size_t n);  // "19:42"
