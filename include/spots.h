#pragma once

#include <Arduino.h>
#include <stdint.h>

#include "room_bitmaps.h"

// Eşya noktaları + affordance bayrakları (Sims smart-object modeli).

enum class SpotId : uint8_t {
  Bed = 0,
  Night,
  Desk,
  Closet,
  Door,        // Yatak kapısı → Hol
  Window,      // Yatak pencere
  Lamp,
  Sofa,
  Table,
  Sink,
  Shower,
  Toilet,
  SalonDoor,   // Salon → Hol
  SalonWindow,
  BanyoDoor,   // Banyo → Hol
  HolYatak,    // Hol → Yatak
  HolBanyo,    // Hol → Banyo
  HolSalon,    // Hol → Salon
  HolDis,      // Hol dış kapı (sipariş/kargo — ev çıkışı)
  Count,
};

enum SpotFlag : uint8_t {
  AffNone = 0,
  AffSleep = 1 << 0,
  AffSitUse = 1 << 1,
  AffStandUse = 1 << 2,
  AffEat = 1 << 3,
  AffGoRoom = 1 << 4,
  AffTake = 1 << 5,  // kapıdan paket al
};

struct SpotDef {
  SpotId id;
  DespRoom room;
  int16_t x;
  int8_t seatDrop;  // Sit/Lie çizimde aşağı kaydır (mobilyaya otur)
  int8_t facing;    // etkileşimde bakış: -1 sol, +1 sağ, 0 = değiştirme
  uint8_t flags;
  const char *name;
};

const SpotDef &spotGet(SpotId id);
int16_t spotX(SpotId id);
int8_t spotSeatDrop(SpotId id);
int8_t spotFacing(SpotId id);
DespRoom spotRoom(SpotId id);
uint8_t spotFlags(SpotId id);
const char *spotName(SpotId id);
bool spotHas(SpotId id, uint8_t flag);

uint8_t spotCountInRoom(DespRoom room);
SpotId spotInRoomAt(DespRoom room, uint8_t index);
