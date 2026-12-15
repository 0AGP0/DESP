#pragma once

#include <Arduino.h>
#include <stdint.h>

#include "spots.h"

// Az fiil × spot affordance → ActionQueue atomları.
// Pose (tuvalet/PC/…) burada derlenir; ActionKind mobilya bilmez.

enum class Verb : uint8_t {
  Sleep = 0,  // Lie
  SitUse,     // Sit + spot pose
  StandUse,   // Use + spot pose
  Eat,        // Sit + yemek pose
  Take,       // Use + PickUp (teslimat)
  GoRoom,     // kapıdan oda değiş
};

bool verbAllows(Verb verb, SpotId spot);
const char *verbLabel(Verb verb);

// Kuyruğu keser, primitifleri push eder.
bool executeVerb(Verb verb, SpotId spot, int16_t waitMs = 0,
                 const char *label = nullptr);

const char *verbActiveLabel();
