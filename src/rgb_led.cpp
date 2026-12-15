#include "rgb_led.h"

namespace {

enum class Phase : uint8_t {
  Red = 0,
  OffAfterRed,
  Green,
  OffAfterGreen,
  Blue,
  OffAfterBlue,
};

struct PhaseSpec {
  Phase phase;
  RgbColor color;
  uint32_t durationMs;
  const char *serialLabel;
};

static const PhaseSpec kPhases[] = {
    {Phase::Red, RgbColor::Red, 2000, "RGB: RED"},
    {Phase::OffAfterRed, RgbColor::Off, 500, "RGB: OFF"},
    {Phase::Green, RgbColor::Green, 2000, "RGB: GREEN"},
    {Phase::OffAfterGreen, RgbColor::Off, 500, "RGB: OFF"},
    {Phase::Blue, RgbColor::Blue, 2000, "RGB: BLUE"},
    {Phase::OffAfterBlue, RgbColor::Off, 500, "RGB: OFF"},
};

static const size_t kPhaseCount = sizeof(kPhases) / sizeof(kPhases[0]);

static size_t s_index = 0;
static uint32_t s_phaseStartMs = 0;
static bool s_started = false;

static void drivePins(bool redOn, bool greenOn, bool blueOn) {
  // Common cathode KY-016: HIGH = on
  digitalWrite(DESP_RGB_PIN_R, redOn ? HIGH : LOW);
  digitalWrite(DESP_RGB_PIN_G, greenOn ? HIGH : LOW);
  digitalWrite(DESP_RGB_PIN_B, blueOn ? HIGH : LOW);
}

}  // namespace

void rgbLedBegin() {
  pinMode(DESP_RGB_PIN_R, OUTPUT);
  pinMode(DESP_RGB_PIN_G, OUTPUT);
  pinMode(DESP_RGB_PIN_B, OUTPUT);
  drivePins(false, false, false);
  s_index = 0;
  s_phaseStartMs = 0;
  s_started = false;
  Serial.println("DESP RGB KY-016 READY R=25 G=26 B=27 (common cathode)");
}

void rgbLedSet(RgbColor color) {
  switch (color) {
    case RgbColor::Red:
      drivePins(true, false, false);
      break;
    case RgbColor::Green:
      drivePins(false, true, false);
      break;
    case RgbColor::Blue:
      drivePins(false, false, true);
      break;
    case RgbColor::Off:
    default:
      drivePins(false, false, false);
      break;
  }
}

void rgbLedTestUpdate() {
  const uint32_t now = millis();

  if (!s_started) {
    s_started = true;
    s_index = 0;
    s_phaseStartMs = now;
    Serial.println("DESP RGB TEST STARTED");
    rgbLedSet(kPhases[0].color);
    Serial.println(kPhases[0].serialLabel);
    return;
  }

  const PhaseSpec &cur = kPhases[s_index];
  if ((now - s_phaseStartMs) < cur.durationMs) {
    return;
  }

  s_index = (s_index + 1) % kPhaseCount;
  s_phaseStartMs = now;
  rgbLedSet(kPhases[s_index].color);
  Serial.println(kPhases[s_index].serialLabel);
}
