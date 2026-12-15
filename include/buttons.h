#pragma once

#include <Arduino.h>

// INPUT_PULLUP: basili = LOW. Kisa < 800 ms, uzun >= 800 ms.
enum class BtnId : uint8_t { A = 0, B = 1, C = 2 };

void buttonsBegin();
void buttonsUpdate();

// Edge consume: true ise bir kisa/uzun basim vardir (tek sefer).
bool buttonsTakeShort(BtnId id);
bool buttonsTakeLong(BtnId id);
