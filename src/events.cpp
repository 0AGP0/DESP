#include "events.h"

namespace {

bool s_foodDoor = false;
bool s_parcelDoor = false;

}  // namespace

void eventsBegin() {
  s_foodDoor = false;
  s_parcelDoor = false;
  Serial.println("DESP EVENT boot");
}

void eventsUpdate() {
  // Kapı bayrakları hub ArriveNow ile set; yerel ETA yok (K12).
}

void eventsArriveFoodNow() {
  s_foodDoor = true;
  Serial.println("DESP EVENT FoodArrive NOW @ HolDis (hub)");
}

void eventsArriveParcelNow() {
  s_parcelDoor = true;
  Serial.println("DESP EVENT ParcelArrive NOW @ HolDis (hub)");
}

bool eventsFoodWaiting() { return s_foodDoor; }
bool eventsParcelWaiting() { return s_parcelDoor; }
bool eventsAnyDoor() { return s_foodDoor || s_parcelDoor; }

void eventsClearFood() {
  s_foodDoor = false;
  Serial.println("DESP EVENT food cleared");
}

void eventsClearParcel() {
  s_parcelDoor = false;
  Serial.println("DESP EVENT parcel cleared");
}

const char *eventsStatusLine() {
  if (s_foodDoor) return "yemek kapida";
  if (s_parcelDoor) return "kargo kapida";
  return nullptr;
}
