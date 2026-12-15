#pragma once

#include <Arduino.h>
#include <stdint.h>

#include "agent_anim.h"

// Atomik adımlar — mobilyaya özel tür YOK.
// Görünüm (tuvalet/PC/yemek…) AgentPose ile taşınır; spot/fiil derler.

enum class ActionKind : uint8_t {
  Stand = 0,    // idle ayakta
  WalkTo,       // arg = X; ActHold ile taşırken yürü
  Sit,          // arg = seatLift; pose = oturma görünümü
  Lie,          // arg = seatLift; pose = Lie
  Use,          // arg = seatLift; pose = Use/Wash/Shower/Look
  Wait,         // arg = ms
  PickUp,       // eline al (holding=true); kısa Use jesti
  ChangeRoom,   // arg = DespRoom
};

enum ActionFlag : uint8_t {
  ActNone = 0,
  ActHold = 1 << 0,      // WalkTo: poşet/kutu taşı
  ActDropHold = 1 << 1,  // Wait bitince holding=false
};

struct ActionStep {
  ActionKind kind;
  int16_t arg;
  AgentPose pose;  // Sit/Lie/Use görünümü; diğerlerinde Idle
  uint8_t flags;
};

inline ActionStep act(ActionKind kind, int16_t arg = 0,
                      AgentPose pose = AgentPose::Idle, uint8_t flags = 0) {
  return ActionStep{kind, arg, pose, flags};
}

void actionQueueBegin();
void actionQueueClear();
void actionQueueInterrupt();

bool actionQueuePush(ActionStep step);
bool actionQueueEmpty();
uint8_t actionQueueSize();

const ActionStep *actionQueueCurrent();
void actionQueueAdvance();

const char *actionKindLabel(ActionKind kind);
const char *actionQueueLabel();

uint8_t actionQueueEpoch();
