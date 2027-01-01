#pragma once

#include <Arduino.h>
#include <stdint.h>

#include "anim_clips.h"

// Oda agent gövdesi — ActionQueue tüketir; kuyruk boşken serbest idle.

// Görünüm atomları (mobilya adı yok) — fiil/spot bunları seçer.
enum class AgentPose : uint8_t {
  Idle = 0,
  Walk,
  SitFront,     // önden otur
  SitCompact,   // önden kompakt
  SitSide,      // yan L (klavye vb.)
  SitEatFront,  // önden + el ağza
  SitEatSide,   // yan L + el ağza
  Lie,
  Use,
  Wash,
  Shower,
  Look,
};

// Elde küçük cisim (detaysız silüet)
enum class HandProp : uint8_t {
  None = 0,
  Food,
  Book,
  Phone,
};

struct AgentState {
  int16_t x;
  int16_t targetX;
  int8_t facing;  // -1 sol +1 sag
  AgentPose pose;
  int8_t yBias;   // çizimde yukarı kaldırma (otur/uzan lift)
  bool atTarget;
  bool holding;  // kutu/poşet
  HandProp prop;
  bool seated;         // otur/uzan sürüyor (arka arkaya aynı koltuk)
  uint8_t seatSpot;    // SpotId; seated iken geçerli
  AnimClip clip;       // atom ailesinin onaylı karesi
};

void agentAnimBegin();
void agentAnimUpdate();
const AgentState &agentGet();
void agentSetFacing(int8_t facing);
void agentSetHandProp(HandProp prop);
void agentSetClipAtom(const char *atomId);
AnimClip agentClipForAtom(const char *atomId);
void agentMarkSeated(uint8_t spotId);
void agentClearSeated();
void agentSetPendingSeat(uint8_t spotId);  // Sit/Lie adımı bayrağı basar
bool agentIsSeatedAt(uint8_t spotId);
// Hub hint_pose (uyu/idle/…) — kuyruk boşken Presence pozu
void agentApplyHubPoseHint(const char *pose);
// OLED'de çizilen poz — kalp atışı hub ipucunu yankılamasın
const char *agentHeartbeatPose();

namespace RoomSpot {
constexpr int16_t kFloorY = 63;
}  // namespace RoomSpot
