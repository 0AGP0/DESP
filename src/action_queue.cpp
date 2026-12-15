#include "action_queue.h"

namespace {

constexpr uint8_t kCap = 24;
ActionStep s_q[kCap];
uint8_t s_head = 0;
uint8_t s_count = 0;
uint8_t s_epoch = 0;

}  // namespace

void actionQueueBegin() {
  s_head = 0;
  s_count = 0;
  s_epoch = 0;
}

void actionQueueClear() {
  s_head = 0;
  s_count = 0;
  s_epoch++;
}

void actionQueueInterrupt() { actionQueueClear(); }

bool actionQueuePush(ActionStep step) {
  if (s_count >= kCap) return false;
  const uint8_t i = (uint8_t)((s_head + s_count) % kCap);
  s_q[i] = step;
  s_count++;
  return true;
}

bool actionQueueEmpty() { return s_count == 0; }

uint8_t actionQueueSize() { return s_count; }

const ActionStep *actionQueueCurrent() {
  if (s_count == 0) return nullptr;
  return &s_q[s_head];
}

void actionQueueAdvance() {
  if (s_count == 0) return;
  s_head = (uint8_t)((s_head + 1) % kCap);
  s_count--;
}

const char *actionKindLabel(ActionKind kind) {
  switch (kind) {
    case ActionKind::Stand:
      return "ayakta";
    case ActionKind::WalkTo:
      return "yuru";
    case ActionKind::Sit:
      return "otur";
    case ActionKind::Lie:
      return "uzan";
    case ActionKind::Use:
      return "kullan";
    case ActionKind::Wait:
      return "bekle";
    case ActionKind::PickUp:
      return "al";
    case ActionKind::ChangeRoom:
      return "oda";
    default:
      return "?";
  }
}

const char *actionQueueLabel() {
  const ActionStep *c = actionQueueCurrent();
  if (!c) return "idle";
  return actionKindLabel(c->kind);
}

uint8_t actionQueueEpoch() { return s_epoch; }
