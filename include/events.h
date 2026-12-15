#pragma once

#include <Arduino.h>
#include <stdint.h>

// Dünya olayları — kapı sinyali. ETA/sipariş hub'da; cihaz yalnız oynatır (K12).

enum class WorldEvent : uint8_t {
  None = 0,
  FoodArrive,
  ParcelArrive,
};

void eventsBegin();
void eventsUpdate();

/** Hub sync: kapıda hemen. */
void eventsArriveFoodNow();
void eventsArriveParcelNow();

bool eventsFoodWaiting();
bool eventsParcelWaiting();
bool eventsAnyDoor();

void eventsClearFood();
void eventsClearParcel();

const char *eventsStatusLine();
