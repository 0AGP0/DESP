#pragma once

#include <Arduino.h>
#include <stdint.h>

// ChatGPT odaları → 128×64 1-bit (Adafruit drawBitmap)
enum class DespRoom : uint8_t {
  Yatak = 0,
  Salon = 1,
  Banyo = 2,
  Hol = 3,
  Count = 4,
};

const uint8_t *despRoomBitmap(DespRoom r);
