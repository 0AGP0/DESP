#include "verbs.h"

#include <string.h>

#include "action_queue.h"
#include "agent_anim.h"
#include "room_view.h"

namespace {

const char *s_label = "idle";
char s_labelBuf[24];

int16_t defaultWait(Verb verb) {
  switch (verb) {
    case Verb::Sleep:
      return 8000;
    case Verb::SitUse:
      return 6000;
    case Verb::StandUse:
      return 4000;
    case Verb::Eat:
      return 5000;
    case Verb::Take:
      return 400;
    case Verb::GoRoom:
      return 400;
  }
  return 2000;
}

uint8_t flagFor(Verb verb) {
  switch (verb) {
    case Verb::Sleep:
      return AffSleep;
    case Verb::SitUse:
      return AffSitUse;
    case Verb::StandUse:
      return AffStandUse;
    case Verb::Eat:
      return AffEat;
    case Verb::Take:
      return AffTake;
    case Verb::GoRoom:
      return AffGoRoom;
  }
  return AffNone;
}

DespRoom goRoomTarget(SpotId spot) {
  switch (spot) {
    case SpotId::HolYatak:
      return DespRoom::Yatak;
    case SpotId::HolBanyo:
      return DespRoom::Banyo;
    case SpotId::HolSalon:
      return DespRoom::Salon;
    case SpotId::Door:
    case SpotId::SalonDoor:
    case SpotId::BanyoDoor:
      return DespRoom::Hol;
    default:
      return spotRoom(spot);
  }
}

// Kapıdan girince durak yok — hemen oda içi X (sonraki fiil hedefe yürür)
int16_t entryXFor(DespRoom want, SpotId fromSpot) {
  switch (want) {
    case DespRoom::Hol:
      if (fromSpot == SpotId::SalonDoor) return 100;
      if (fromSpot == SpotId::BanyoDoor) return 64;
      if (fromSpot == SpotId::Door) return 28;
      return 64;
    case DespRoom::Yatak:
    case DespRoom::Salon:
    case DespRoom::Banyo:
      return 18;  // sol kapıdan içeri
    default:
      return 40;
  }
}

int16_t packChangeRoom(DespRoom room, int16_t entryX) {
  if (entryX < 6) entryX = 6;
  if (entryX > 116) entryX = 116;
  return (int16_t)((entryX << 8) | (uint8_t)room);
}

void setLabel(const char *label, Verb verb) {
  if (label && label[0]) {
    strncpy(s_labelBuf, label, sizeof(s_labelBuf) - 1);
    s_labelBuf[sizeof(s_labelBuf) - 1] = '\0';
    s_label = s_labelBuf;
  } else {
    s_label = verbLabel(verb);
  }
}

void ensureRoom(DespRoom want) {
  if (roomViewGet() != want) roomViewSet(want);
}

AgentPose sitPoseFor(SpotId spot) {
  if (spot == SpotId::Desk) return AgentPose::SitSide;
  if (spot == SpotId::Toilet) return AgentPose::SitCompact;
  return AgentPose::SitFront;
}

AgentPose eatPoseFor(SpotId spot) {
  if (spot == SpotId::Desk) return AgentPose::SitEatSide;
  return AgentPose::SitEatFront;
}

AgentPose usePoseFor(SpotId spot) {
  if (spot == SpotId::Shower) return AgentPose::Shower;
  if (spot == SpotId::Sink) return AgentPose::Wash;
  if (spot == SpotId::Window || spot == SpotId::SalonWindow)
    return AgentPose::Look;
  return AgentPose::Use;
}

bool isSeatVerb(Verb verb) {
  return verb == Verb::SitUse || verb == Verb::Eat || verb == Verb::Sleep;
}

}  // namespace

bool verbAllows(Verb verb, SpotId spot) {
  if (spotRoom(spot) != roomViewGet()) return false;
  return spotHas(spot, flagFor(verb));
}

const char *verbLabel(Verb verb) {
  switch (verb) {
    case Verb::Sleep:
      return "uyu";
    case Verb::SitUse:
      return "otur-kullan";
    case Verb::StandUse:
      return "ayakta-kullan";
    case Verb::Eat:
      return "ye";
    case Verb::Take:
      return "al";
    case Verb::GoRoom:
      return "oda-gec";
  }
  return "?";
}

bool executeVerb(Verb verb, SpotId spot, int16_t waitMs, const char *label) {
  if (!verbAllows(verb, spot)) {
    Serial.printf("DESP VERB deny %s @ %s (room=%u)\n", verbLabel(verb),
                  spotName(spot), (unsigned)roomViewGet());
    return false;
  }

  if (waitMs <= 0) waitMs = defaultWait(verb);
  setLabel(label, verb);
  actionQueueInterrupt();

  const int16_t x = spotX(spot);
  const int16_t lift = spotSeatDrop(spot);
  const int8_t face = spotFacing(spot);
  const uint8_t walkFlags = agentGet().holding ? (uint8_t)ActHold : 0;
  const uint8_t spotU = (uint8_t)spot;

  if (face != 0) agentSetFacing(face);

  if (verb == Verb::GoRoom) {
    const DespRoom want = goRoomTarget(spot);
    const int16_t entry = entryXFor(want, spot);
    ensureRoom(spotRoom(spot));
    agentClearSeated();
    actionQueuePush(act(ActionKind::Stand));
    actionQueuePush(act(ActionKind::WalkTo, x, AgentPose::Idle, walkFlags));
    actionQueuePush(act(ActionKind::Use, 0, AgentPose::Use));
    actionQueuePush(act(ActionKind::Wait, waitMs));
    actionQueuePush(
        act(ActionKind::ChangeRoom, packChangeRoom(want, entry)));
    // Ortaya sapma yok — kapıdan gir, sonraki fiil hedefe yürür
    actionQueuePush(act(ActionKind::Stand));
    Serial.printf("DESP VERB go %s -> room %u entry=%d label=%s\n",
                  spotName(spot), (unsigned)want, (int)entry, s_label);
    return true;
  }

  if (verb == Verb::Take) {
    ensureRoom(spotRoom(spot));
    agentClearSeated();
    actionQueuePush(act(ActionKind::Stand));
    actionQueuePush(act(ActionKind::WalkTo, x));
    actionQueuePush(act(ActionKind::Use, lift, usePoseFor(spot)));
    actionQueuePush(act(ActionKind::PickUp));
    if (waitMs > 0) actionQueuePush(act(ActionKind::Wait, waitMs));
    actionQueuePush(act(ActionKind::Stand));
    Serial.printf("DESP VERB take @ %s label=%s\n", spotName(spot), s_label);
    return true;
  }

  // Aynı koltukta devam: ayağa kalkmadan prop/bekleme
  const bool staySeated = isSeatVerb(verb) && agentIsSeatedAt(spotU);
  if (staySeated) {
    AgentPose pose = AgentPose::SitFront;
    if (verb == Verb::Sleep)
      pose = AgentPose::Lie;
    else if (verb == Verb::Eat)
      pose = eatPoseFor(spot);
    else
      pose = sitPoseFor(spot);
    actionQueuePush(act(ActionKind::Sit, lift, pose));  // prop uygular
    actionQueuePush(act(ActionKind::Wait, waitMs));
    // sonda Stand YOK — oturmaya devam
    agentMarkSeated(spotU);
    Serial.printf("DESP VERB stay-sit %s @ %s wait=%d label=%s\n",
                  verbLabel(verb), spotName(spot), (int)waitMs, s_label);
    return true;
  }

  ensureRoom(spotRoom(spot));
  agentSetPendingSeat(spotU);
  const bool atSpot = (agentGet().x >= x - 2 && agentGet().x <= x + 2);

  // StandUse (duş/lavabo/pencere…): ajanda aynı atomu tekrarlayınca
  // Walk→Use→Stand döngüsü "gir-çık" kesikliği yaratıyordu. Spot'taysa uzat.
  if (verb == Verb::StandUse && atSpot) {
    const AgentPose want = usePoseFor(spot);
    agentClearSeated();
    if (agentGet().pose != want) {
      actionQueuePush(act(ActionKind::Use, lift, want));
    }
    actionQueuePush(act(ActionKind::Wait, waitMs));
    // sonda Stand YOK — pozu koru (isBusyPose idle gezinmeyi engeller)
    Serial.printf("DESP VERB stay-use %s @ %s wait=%d label=%s\n",
                  verbLabel(verb), spotName(spot), (int)waitMs, s_label);
    return true;
  }

  // Yalnız hedefte değilse yürü (StandUse dahil; eskiden StandUse her tur yürüyordu)
  if (!atSpot) {
    actionQueuePush(act(ActionKind::Stand));
    actionQueuePush(act(ActionKind::WalkTo, x, AgentPose::Idle, walkFlags));
  }
  switch (verb) {
    case Verb::Sleep:
      actionQueuePush(act(ActionKind::Lie, lift, AgentPose::Lie));
      actionQueuePush(act(ActionKind::Wait, waitMs));
      break;
    case Verb::SitUse:
      actionQueuePush(act(ActionKind::Sit, lift, sitPoseFor(spot)));
      actionQueuePush(act(ActionKind::Wait, waitMs));
      break;
    case Verb::Eat:
      actionQueuePush(act(ActionKind::Sit, lift, eatPoseFor(spot)));
      actionQueuePush(act(ActionKind::Wait, waitMs, AgentPose::Idle,
                          ActDropHold));
      break;
    case Verb::StandUse:
      // İlk varış: Use + Wait; sonda Stand YOK (ajanda tekrarında stay-use)
      agentClearSeated();
      actionQueuePush(act(ActionKind::Use, lift, usePoseFor(spot)));
      actionQueuePush(act(ActionKind::Wait, waitMs));
      break;
    default:
      actionQueuePush(act(ActionKind::Stand));
      break;
  }
  // Take vb. tek-atış fiiller sonda ayağa kalkar; seat/StandUse pozda kalır
  if (!isSeatVerb(verb) && verb != Verb::StandUse) {
    actionQueuePush(act(ActionKind::Stand));
  }

  Serial.printf("DESP VERB %s @ %s x=%d wait=%d label=%s\n", verbLabel(verb),
                spotName(spot), (int)x, (int)waitMs, s_label);
  return true;
}

const char *verbActiveLabel() { return s_label; }
