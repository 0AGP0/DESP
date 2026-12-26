#include "game_clock.h"

#include "agenda.h"

namespace {

uint32_t s_lastMs = 0;
uint32_t s_gameMs = 0;  // gece yarısından itibaren oyun ms
uint16_t s_lastLoggedHour = 255;
uint8_t s_timeScale = 1;
uint16_t s_lastMin = 0;

constexpr uint32_t kDayMs = 24UL * 60UL * 60UL * 1000UL;

}  // namespace

void gameClockBegin() {
  // DEV: sabah 10:00 — hub sync gelince gameClockSetMinutes ile düzelir
  s_gameMs = (10UL * 60UL + 0UL) * 60UL * 1000UL;
  s_lastMs = millis();
  s_lastLoggedHour = 255;
  s_timeScale = 1;
  s_lastMin = gameClockMinutes();
  char buf[8];
  gameClockFormat(buf, sizeof(buf));
  Serial.printf("DESP CLOCK boot %s scale=%ux\n", buf, (unsigned)s_timeScale);
}

void gameClockSetMinutes(uint16_t minutes) {
  if (minutes >= 1440) minutes = (uint16_t)(minutes % 1440);
  s_gameMs = (uint32_t)minutes * 60UL * 1000UL;
  s_lastMs = millis();
  s_lastLoggedHour = 255;
  s_lastMin = minutes;
}

void gameClockSetTimeScale(uint8_t scale) {
  if (scale < 1) scale = 1;
  if (scale > 60) scale = 60;
  s_timeScale = scale;
}

uint8_t gameClockGetTimeScale() { return s_timeScale; }

void gameClockUpdate() {
  const uint32_t now = millis();
  const uint32_t dt = now - s_lastMs;
  if (dt == 0) return;
  s_lastMs = now;
  s_gameMs += dt * (uint32_t)s_timeScale;
  if (s_gameMs >= kDayMs) s_gameMs %= kDayMs;

  const uint16_t minNow = gameClockMinutes();
  if (minNow < s_lastMin && agendaHasPlan()) {
    agendaClearFromHub();
  }
  s_lastMin = minNow;

  const uint8_t h = gameClockHour();
  if (h != s_lastLoggedHour) {
    s_lastLoggedHour = h;
    char buf[8];
    gameClockFormat(buf, sizeof(buf));
    Serial.printf("DESP CLOCK %s %s\n", buf, gameClockPartLabel());
  }
}

uint16_t gameClockMinutes() {
  return (uint16_t)((s_gameMs / 60000UL) % 1440UL);
}

uint8_t gameClockHour() { return (uint8_t)(gameClockMinutes() / 60); }

uint8_t gameClockMinute() { return (uint8_t)(gameClockMinutes() % 60); }

DayPart gameClockPart() {
  const uint8_t h = gameClockHour();
  if (h < 6) return DayPart::Night;
  if (h < 12) return DayPart::Morning;
  if (h < 18) return DayPart::Day;
  if (h < 22) return DayPart::Evening;
  return DayPart::Late;
}

const char *gameClockPartLabel() {
  switch (gameClockPart()) {
    case DayPart::Night:
      return "gece";
    case DayPart::Morning:
      return "sabah";
    case DayPart::Day:
      return "gun";
    case DayPart::Evening:
      return "aksam";
    case DayPart::Late:
      return "gec";
  }
  return "?";
}

void gameClockFormat(char *buf, size_t n) {
  if (!buf || n < 6) return;
  snprintf(buf, n, "%02u:%02u", (unsigned)gameClockHour(),
           (unsigned)gameClockMinute());
}
