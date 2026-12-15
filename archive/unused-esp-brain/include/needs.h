#pragma once

#include <Arduino.h>
#include <stdint.h>

// 0 = rahat, 100 = kritik baskı (Sims ters skoru gibi baskı modeli)

enum class NeedId : uint8_t {
  Hunger = 0,
  Energy,
  Hygiene,
  Fun,
  Social,
  Bladder,
  Count,
};

struct NeedsState {
  uint8_t v[(uint8_t)NeedId::Count];
};

void needsBegin();
void needsUpdate();  // decay; zaman ölçeğiyle hızlanır
/** Hub online→offline: dt spike olmasın (s_lastMs=now). */
void needsMarkOnlineBreak();

const NeedsState &needsGet();
uint8_t needsGet(NeedId id);

// Baskıyı azalt (eylem bitince). amount 0–100.
void needsRelieve(NeedId id, uint8_t amount);

// 1 = gerçek zaman (1dk=1dk). Geliştirmede 20–60 ile hızlandır.
void needsSetTimeScale(uint8_t scale);
uint8_t needsGetTimeScale();

// Test / debug
void needsSet(NeedId id, uint8_t value);

const char *needLabel(NeedId id);
