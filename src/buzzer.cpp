#include "buzzer.h"

namespace {

static const uint8_t kPin = 33;
static const uint32_t kPwmHz = 2000;  // beslemeyi kirpar; ton modulun kendi ~2.5 kHz'i
static const uint8_t kPwmBits = 8;
static const uint32_t kPwmMax = (1u << kPwmBits) - 1;

static uint8_t s_volumePercent = 18;  // dusuk varsayilan
static uint32_t s_dutyOn = 0;

enum class Phase : uint8_t { Beep, Gap };

static Phase s_phase = Phase::Beep;
static uint32_t s_phaseStartMs = 0;
static bool s_started = false;

static void applyVolume() {
  if (s_volumePercent > 100) {
    s_volumePercent = 100;
  }
  s_dutyOn = (kPwmMax * s_volumePercent) / 100;
  if (s_volumePercent > 0 && s_dutyOn == 0) {
    s_dutyOn = 1;
  }
}

}  // namespace

void buzzerBegin() {
  applyVolume();
  ledcAttach(kPin, kPwmHz, kPwmBits);
  ledcWrite(kPin, 0);
  s_phase = Phase::Beep;
  s_phaseStartMs = 0;
  s_started = false;
  Serial.printf("DESP BUZZER KY-012 READY gpio=33 pwm=%luHz vol=%u%%\n",
                (unsigned long)kPwmHz, (unsigned)s_volumePercent);
}

void buzzerSetVolume(uint8_t percent) {
  s_volumePercent = percent;
  applyVolume();
}

void buzzerSet(bool on) { ledcWrite(kPin, on ? s_dutyOn : 0); }

void buzzerBeep(uint32_t ms) {
  buzzerSet(true);
  delay(ms);
  buzzerSet(false);
}

void buzzerTestUpdate() {
  const uint32_t now = millis();
  if (!s_started) {
    s_started = true;
    s_phase = Phase::Beep;
    s_phaseStartMs = now;
    buzzerSet(true);
    Serial.println("BUZZER: BEEP");
    return;
  }

  if (s_phase == Phase::Beep) {
    if ((now - s_phaseStartMs) >= 60) {
      buzzerSet(false);
      s_phase = Phase::Gap;
      s_phaseStartMs = now;
      Serial.println("BUZZER: GAP");
    }
    return;
  }

  if ((now - s_phaseStartMs) >= 4000) {
    buzzerSet(true);
    s_phase = Phase::Beep;
    s_phaseStartMs = now;
    Serial.println("BUZZER: BEEP");
  }
}
