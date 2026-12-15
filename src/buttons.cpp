#include "buttons.h"

namespace {

struct Button {
  uint8_t pin;
  const char *name;
  bool stablePressed;
  bool lastRawPressed;
  uint32_t lastChangeMs;
  uint32_t pressStartMs;
  bool pendingShort;
  bool pendingLong;
};

// Yerlesim: A=D32 (L.i21), B=D13 (L.i28), C=D14 (L.i26)
static Button s_buttons[] = {
    {32, "A", false, false, 0, 0, false, false},
    {13, "B", false, false, 0, 0, false, false},
    {14, "C", false, false, 0, 0, false, false},
};

static const uint32_t kDebounceMs = 30;
static const uint32_t kLongMs = 800;

static Button *btnOf(BtnId id) {
  const uint8_t i = static_cast<uint8_t>(id);
  if (i >= 3) {
    return nullptr;
  }
  return &s_buttons[i];
}

}  // namespace

void buttonsBegin() {
  for (Button &b : s_buttons) {
    pinMode(b.pin, INPUT_PULLUP);
    bool pressed = digitalRead(b.pin) == LOW;
    b.stablePressed = pressed;
    b.lastRawPressed = pressed;
    b.lastChangeMs = millis();
    b.pressStartMs = 0;
    b.pendingShort = false;
    b.pendingLong = false;
  }
  Serial.println("DESP BUTTONS READY A=D32 B=D13 C=D14 (PULLUP, press=LOW)");
}

void buttonsUpdate() {
  const uint32_t now = millis();
  for (Button &b : s_buttons) {
    const bool rawPressed = digitalRead(b.pin) == LOW;
    if (rawPressed != b.lastRawPressed) {
      b.lastRawPressed = rawPressed;
      b.lastChangeMs = now;
      continue;
    }
    if ((now - b.lastChangeMs) < kDebounceMs) {
      continue;
    }
    if (rawPressed == b.stablePressed) {
      continue;
    }

    b.stablePressed = rawPressed;
    if (rawPressed) {
      b.pressStartMs = now;
      Serial.printf("DESP BTN %s DOWN gpio=%u\n", b.name, b.pin);
    } else {
      const uint32_t held = now - b.pressStartMs;
      if (held >= kLongMs) {
        b.pendingLong = true;
        Serial.printf("DESP BTN %s LONG %lu ms\n", b.name,
                      (unsigned long)held);
      } else {
        b.pendingShort = true;
        Serial.printf("DESP BTN %s SHORT %lu ms\n", b.name,
                      (unsigned long)held);
      }
    }
  }
}

bool buttonsTakeShort(BtnId id) {
  Button *b = btnOf(id);
  if (!b || !b->pendingShort) {
    return false;
  }
  b->pendingShort = false;
  return true;
}

bool buttonsTakeLong(BtnId id) {
  Button *b = btnOf(id);
  if (!b || !b->pendingLong) {
    return false;
  }
  b->pendingLong = false;
  return true;
}
