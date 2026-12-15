#include "needs.h"

namespace {

NeedsState s{};
uint32_t s_lastMs = 0;

// Final: everyMs gerçek dakikalara yakın. Dev'de timeScale ile çarpılır.
struct Decay {
  NeedId id;
  uint16_t everyMs;  // scale=1 iken +1 baskı süresi
};

static const Decay kDecay[] = {
    {NeedId::Bladder, 22000},
    {NeedId::Hunger, 28000},
    {NeedId::Energy, 35000},
    {NeedId::Fun, 18000},
    {NeedId::Social, 40000},
    {NeedId::Hygiene, 45000},
};

uint32_t s_acc[(uint8_t)NeedId::Count] = {0};
uint8_t s_timeScale = 24;  // DEV: ~24x — final sürümde 1

}  // namespace

void needsBegin() {
  for (uint8_t i = 0; i < (uint8_t)NeedId::Count; i++) {
    s.v[i] = 28 + (uint8_t)(esp_random() % 18);
    s_acc[i] = 0;
  }
  s.v[(uint8_t)NeedId::Energy] = 22;
  s.v[(uint8_t)NeedId::Fun] = 48;
  s.v[(uint8_t)NeedId::Hunger] = 35;
  s.v[(uint8_t)NeedId::Bladder] = 30;
  s_lastMs = millis();
  Serial.printf("DESP NEED boot Ac=%u En=%u Hj=%u Fn=%u So=%u Ms=%u scale=%ux\n",
                (unsigned)s.v[0], (unsigned)s.v[1], (unsigned)s.v[2],
                (unsigned)s.v[3], (unsigned)s.v[4], (unsigned)s.v[5],
                (unsigned)s_timeScale);
}

void needsMarkOnlineBreak() {
  s_lastMs = millis();
  for (uint8_t i = 0; i < (uint8_t)NeedId::Count; i++) s_acc[i] = 0;
}

void needsUpdate() {
  const uint32_t now = millis();
  const uint32_t dt = now - s_lastMs;
  if (dt == 0) return;
  s_lastMs = now;

  const uint32_t scaled = dt * (uint32_t)s_timeScale;
  for (const Decay &d : kDecay) {
    const uint8_t i = (uint8_t)d.id;
    s_acc[i] += scaled;
    while (s_acc[i] >= d.everyMs) {
      s_acc[i] -= d.everyMs;
      if (s.v[i] < 100) s.v[i]++;
    }
  }
}

const NeedsState &needsGet() { return s; }

uint8_t needsGet(NeedId id) { return s.v[(uint8_t)id]; }

void needsRelieve(NeedId id, uint8_t amount) {
  uint8_t &x = s.v[(uint8_t)id];
  if (amount >= x)
    x = 0;
  else
    x = (uint8_t)(x - amount);
}

void needsSetTimeScale(uint8_t scale) {
  if (scale < 1) scale = 1;
  if (scale > 120) scale = 120;
  s_timeScale = scale;
  Serial.printf("DESP NEED timescale=%ux (1=final realtime)\n",
                (unsigned)s_timeScale);
}

uint8_t needsGetTimeScale() { return s_timeScale; }

void needsSet(NeedId id, uint8_t value) {
  if (value > 100) value = 100;
  s.v[(uint8_t)id] = value;
}

const char *needLabel(NeedId id) {
  switch (id) {
    case NeedId::Hunger:
      return "Ac";
    case NeedId::Energy:
      return "En";
    case NeedId::Hygiene:
      return "Hj";
    case NeedId::Fun:
      return "Fn";
    case NeedId::Social:
      return "So";
    case NeedId::Bladder:
      return "Ms";
    default:
      return "?";
  }
}
