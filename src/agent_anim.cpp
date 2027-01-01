#include "agent_anim.h"

#include <string.h>

#include "action_queue.h"
#include "room_view.h"
#include "spots.h"

namespace {

AgentState s{};
uint32_t s_nextRetargetMs = 0;
uint32_t s_lastMoveMs = 0;
uint32_t s_stepStartMs = 0;
bool s_stepStarted = false;
uint8_t s_seenEpoch = 0;
int8_t s_interactFacing = 0;
HandProp s_pendingProp = HandProp::None;
uint8_t s_pendingSeat = 0xFF;

constexpr int16_t kXMin = 6;
constexpr int16_t kXMax = 116;

void clampX() {
  if (s.x < kXMin) s.x = kXMin;
  if (s.x > kXMax) s.x = kXMax;
}

int16_t clampDest(int16_t dest) {
  if (dest < kXMin) return kXMin;
  if (dest > kXMax) return kXMax;
  return dest;
}

void beginWalk(int16_t dest, bool holdMode) {
  dest = clampDest(dest);
  s.targetX = dest;
  s.atTarget = (s.x == dest);
  if (holdMode) s.holding = true;
  s.yBias = 0;
  if (!s.atTarget) {
    s.pose = AgentPose::Walk;
    s.facing = (dest >= s.x) ? 1 : -1;
  } else {
    s.pose = AgentPose::Idle;
  }
}

void applySeat(int16_t arg, AgentPose pose) {
  s.pose = pose;
  s.atTarget = true;
  s.yBias = (int8_t)arg;
  s.prop = s_pendingProp;  // cisim oturunca / kullanınca görünür
  if (pose == AgentPose::Lie) {
    // Uyku / uzanma: önceki yatakta_tel cismi Lie üzerinde kalmasın
    s.prop = HandProp::None;
    s_pendingProp = HandProp::None;
  }
  if (s_interactFacing != 0) {
    s.facing = s_interactFacing;
    s_interactFacing = 0;
  }
  // Sit/Lie: pending spot varsa oturuyor say (Stand adımı bayrağı silmesin diye burada)
  if (s_pendingSeat != 0xFF &&
      (pose == AgentPose::SitFront || pose == AgentPose::SitCompact ||
       pose == AgentPose::SitSide || pose == AgentPose::SitEatFront ||
       pose == AgentPose::SitEatSide || pose == AgentPose::Lie)) {
    s.seated = true;
    s.seatSpot = s_pendingSeat;
  }
}

bool isBusyPose(AgentPose p) {
  return p == AgentPose::SitFront || p == AgentPose::SitCompact ||
         p == AgentPose::SitSide || p == AgentPose::SitEatFront ||
         p == AgentPose::SitEatSide || p == AgentPose::Lie ||
         p == AgentPose::Use || p == AgentPose::Wash ||
         p == AgentPose::Shower || p == AgentPose::Look;
}

void pickWaypoint(uint32_t now) {
  const DespRoom room = roomViewGet();
  const uint8_t n = spotCountInRoom(room);
  if (n == 0) {
    s_nextRetargetMs = now + 3000UL;
    return;
  }
  SpotId id = spotInRoomAt(room, esp_random() % n);
  if (n > 1) {
    SpotId alt = spotInRoomAt(room, (esp_random() + 1) % n);
    if (spotX(alt) != s.targetX) id = alt;
  }
  s.holding = false;
  s.prop = HandProp::None;
  s_pendingProp = HandProp::None;
  s.yBias = 0;
  beginWalk(spotX(id), false);
  s_nextRetargetMs = now + 4000UL + (esp_random() % 3001UL);
}

void startStep(const ActionStep &step, uint32_t now) {
  s_stepStartMs = now;
  s_stepStarted = true;

  switch (step.kind) {
    case ActionKind::Stand:
      s.pose = AgentPose::Idle;
      s.atTarget = true;
      s.yBias = 0;
      s.prop = HandProp::None;  // yürürken cisim yok; pending durur
      s.seated = false;
      break;
    case ActionKind::WalkTo:
      s.prop = HandProp::None;
      s.seated = false;
      beginWalk(step.arg, (step.flags & ActHold) != 0);
      break;
    case ActionKind::Sit: {
      AgentPose p = step.pose;
      if (p == AgentPose::Idle) p = AgentPose::SitFront;
      applySeat(step.arg, p);
      break;
    }
    case ActionKind::Lie: {
      AgentPose p = step.pose;
      if (p == AgentPose::Idle) p = AgentPose::Lie;
      applySeat(step.arg, p);
      break;
    }
    case ActionKind::Use: {
      AgentPose p = step.pose;
      if (p == AgentPose::Idle) p = AgentPose::Use;
      applySeat(step.arg, p);
      break;
    }
    case ActionKind::Wait:
      break;
    case ActionKind::PickUp:
      applySeat(0, AgentPose::Use);
      s.holding = true;
      break;
    case ActionKind::ChangeRoom: {
      // arg = room | (entryX << 8) — entryX 0 ise varsayılan 20
      const int16_t packed = step.arg;
      const auto room = static_cast<DespRoom>(packed & 0xFF);
      int16_t entry = (int16_t)((packed >> 8) & 0xFF);
      if (entry < kXMin || entry > kXMax) entry = 20;
      roomViewSet(room);
      s.x = entry;
      s.targetX = entry;
      s.pose = AgentPose::Idle;
      s.atTarget = true;
      s.yBias = 0;
      s.seated = false;
      break;
    }
  }
}

bool stepDone(const ActionStep &step, uint32_t now) {
  const uint32_t elapsed = now - s_stepStartMs;

  switch (step.kind) {
    case ActionKind::Stand:
      return elapsed >= 350UL;
    case ActionKind::WalkTo:
      // Güvenlik: hedef ulaşılamazsa (eski x=4 bug) sonsuz kilit yok
      if (s.atTarget) return true;
      if (elapsed >= 10000UL) {
        s.x = s.targetX;
        clampX();
        s.atTarget = true;
        s.pose = AgentPose::Idle;
        return true;
      }
      return false;
    case ActionKind::Sit:
    case ActionKind::Lie:
    case ActionKind::Use:
      return elapsed >= 500UL;
    case ActionKind::Wait:
      if (elapsed >= (uint32_t)(step.arg > 0 ? step.arg : 500)) {
        if (step.flags & ActDropHold) s.holding = false;
        return true;
      }
      return false;
    case ActionKind::PickUp:
      return elapsed >= 600UL;
    case ActionKind::ChangeRoom:
      return elapsed >= 250UL;
    default:
      return true;
  }
}

void tickWalk(uint32_t now) {
  if (s.atTarget) return;
  if (now - s_lastMoveMs < 40UL) return;
  s_lastMoveMs = now;
  if (s.x < s.targetX) {
    s.x++;
    s.facing = 1;
  } else if (s.x > s.targetX) {
    s.x--;
    s.facing = -1;
  }
  if (s.x == s.targetX) {
    s.atTarget = true;
    if (s.pose == AgentPose::Walk) s.pose = AgentPose::Idle;
  } else {
    s.pose = AgentPose::Walk;
  }
}

}  // namespace

void agentAnimBegin() {
  s.x = 64;
  s.targetX = s.x;
  s.facing = 1;
  s.pose = AgentPose::Idle;
  s.yBias = 0;
  s.atTarget = true;
  s.holding = false;
  s.prop = HandProp::None;
  s.seated = false;
  s.seatSpot = 0;
  s.clip = AnimClip::Idle;
  s_interactFacing = 0;
  s_lastMoveMs = millis();
  s_nextRetargetMs = millis() + 2000UL;
  s_stepStarted = false;
}

void agentAnimUpdate() {
  const uint32_t now = millis();

  if (!actionQueueEmpty()) {
    const ActionStep *cur = actionQueueCurrent();
    if (!cur) return;

    if (s_seenEpoch != actionQueueEpoch()) {
      s_seenEpoch = actionQueueEpoch();
      s_stepStarted = false;
    }

    if (!s_stepStarted) startStep(*cur, now);

    tickWalk(now);
    clampX();

    if (stepDone(*cur, now)) {
      actionQueueAdvance();
      s_stepStarted = false;
      if (actionQueueEmpty()) {
        s_nextRetargetMs = now + 1500UL + (esp_random() % 2001UL);
        if (s.pose == AgentPose::Walk) s.pose = AgentPose::Idle;
      }
    }
    return;
  }

  s_stepStarted = false;
  tickWalk(now);
  clampX();

  if (s.atTarget) {
    if (s.pose == AgentPose::Walk) s.pose = AgentPose::Idle;
    // Otururken/uzanırken serbest gezinme yok — kalkıp idle'a zorlama
    if (s.seated || isBusyPose(s.pose)) return;
    if ((int32_t)(now - s_nextRetargetMs) >= 0) pickWaypoint(now);
  }
}

const AgentState &agentGet() { return s; }

void agentSetFacing(int8_t facing) { s_interactFacing = facing; }

void agentSetHandProp(HandProp prop) {
  if (s.pose == AgentPose::Lie || s.clip == AnimClip::Uyu) {
    s_pendingProp = HandProp::None;
    s.prop = HandProp::None;
    return;
  }
  s_pendingProp = prop;
  // zaten oturuyorsa hemen göster
  if (isBusyPose(s.pose) || s.seated) s.prop = prop;
}

AnimClip agentClipForAtom(const char *atomId) {
  if (!atomId || !atomId[0]) return AnimClip::Idle;
  if (!strcmp(atomId, "uyu") || !strcmp(atomId, "kestir")) return AnimClip::Uyu;
  if (!strcmp(atomId, "dinlen") || !strcmp(atomId, "dizi") ||
      !strcmp(atomId, "muzik") || !strcmp(atomId, "yatakta_muzik") ||
      !strcmp(atomId, "nefes"))
    return AnimClip::Dinlen;
  if (!strcmp(atomId, "tel_chat") || !strcmp(atomId, "scroll") ||
      !strcmp(atomId, "yatakta_tel") || !strcmp(atomId, "turnuva") ||
      !strcmp(atomId, "bilmece") || !strcmp(atomId, "sudoku") ||
      !strcmp(atomId, "gunluk") || !strcmp(atomId, "foto_arsiv") ||
      !strcmp(atomId, "ortak_oyku"))
    return AnimClip::Telefon;
  if (!strcmp(atomId, "kitap") || !strcmp(atomId, "yatakta_oku") ||
      !strcmp(atomId, "ders"))
    return AnimClip::Kitap;
  if (!strcmp(atomId, "pc_surf") || !strcmp(atomId, "mail") ||
      !strcmp(atomId, "hikaye_yaz") || !strcmp(atomId, "urun_incele") ||
      !strcmp(atomId, "goz_molasi"))
    return AnimClip::Goz;
  if (!strcmp(atomId, "cizim")) return AnimClip::Cizim;
  if (!strcmp(atomId, "ye_masa")) return AnimClip::YeMasa;
  if (!strcmp(atomId, "atistir")) return AnimClip::Atistir;
  if (!strcmp(atomId, "tuvalet")) return AnimClip::Tuvalet;
  if (!strcmp(atomId, "yika")) return AnimClip::Yika;
  if (!strcmp(atomId, "dis_fircala")) return AnimClip::Dis;
  if (!strcmp(atomId, "cilt_bakim")) return AnimClip::Cilt;
  if (!strcmp(atomId, "tirnak_kes")) return AnimClip::Tirnak;
  if (!strcmp(atomId, "lavabo_temizle")) return AnimClip::LavaboSil;
  if (!strcmp(atomId, "pencere") || !strcmp(atomId, "cam")) return AnimClip::Look;
  if (!strcmp(atomId, "egzersiz")) return AnimClip::Exercise;
  if (!strcmp(atomId, "giyin")) return AnimClip::Giyin;
  if (!strcmp(atomId, "dolap") || !strcmp(atomId, "gardrop_ayikla"))
    return AnimClip::Dolap;
  if (!strcmp(atomId, "kahve")) return AnimClip::Kahve;
  if (!strcmp(atomId, "sehpa_sil") || !strcmp(atomId, "yatak_topla") ||
      !strcmp(atomId, "masa_topla"))
    return AnimClip::Silme;
  if (!strcmp(atomId, "sehpa") || !strcmp(atomId, "komodin") ||
      !strcmp(atomId, "lamba"))
    return AnimClip::Lamba;
  if (!strcmp(atomId, "salona") || !strcmp(atomId, "banyoya") ||
      !strcmp(atomId, "yataga") || !strcmp(atomId, "hol_s") ||
      !strcmp(atomId, "hol_y") || !strcmp(atomId, "hol_b"))
    return AnimClip::Kapi;
  if (!strcmp(atomId, "teslimat")) return AnimClip::Teslimat;
  if (!strcmp(atomId, "disari")) return AnimClip::Disari;
  if (!strcmp(atomId, "dans")) return AnimClip::Dans;
  if (!strcmp(atomId, "yoga")) return AnimClip::Yoga;
  if (!strcmp(atomId, "enstruman")) return AnimClip::Enstruman;
  return AnimClip::Idle;
}

void agentSetClipAtom(const char *atomId) {
  s.clip = agentClipForAtom(atomId);
  if (s.clip == AnimClip::Uyu) {
    s.prop = HandProp::None;
    s_pendingProp = HandProp::None;
  }
}

void agentMarkSeated(uint8_t spotId) {
  s.seated = true;
  s.seatSpot = spotId;
  s_pendingSeat = spotId;
}

void agentClearSeated() {
  s.seated = false;
  s_pendingSeat = 0xFF;
}

void agentSetPendingSeat(uint8_t spotId) { s_pendingSeat = spotId; }

void agentApplyHubPoseHint(const char *pose) {
  if (!pose || !pose[0]) return;
  // Hub yalnız ipucu; aksiyon kuyruğu doluysa dokunma
  if (!actionQueueEmpty()) return;
  if (!strcmp(pose, "uyu") || !strcmp(pose, "sleep") || !strcmp(pose, "lie")) {
    if (roomViewGet() != DespRoom::Yatak && roomViewGet() != DespRoom::Salon) return;
    const SpotId sp =
        (roomViewGet() == DespRoom::Salon) ? SpotId::Sofa : SpotId::Bed;
    s.x = spotX(sp);
    s.targetX = s.x;
    s.facing = spotFacing(sp);
    s.yBias = spotSeatDrop(sp);
    s.pose = AgentPose::Lie;
    s.seated = true;
    s.seatSpot = static_cast<uint8_t>(sp);
    s.prop = HandProp::None;
    s_pendingProp = HandProp::None;
    s.clip = AnimClip::Uyu;
    s.atTarget = true;
    return;
  }
  if (!strcmp(pose, "idle") || !strcmp(pose, "stand")) {
    s.pose = AgentPose::Idle;
    s.seated = false;
    s.yBias = 0;
    s.clip = AnimClip::Idle;
    return;
  }
  if (!strcmp(pose, "pc_surf")) {
    if (roomViewGet() != DespRoom::Salon) return;
    s.x = spotX(SpotId::Desk);
    s.targetX = s.x;
    s.facing = spotFacing(SpotId::Desk);
    s.yBias = spotSeatDrop(SpotId::Desk);
    s.pose = AgentPose::SitSide;
    s.seated = true;
    s.seatSpot = static_cast<uint8_t>(SpotId::Desk);
    s.prop = HandProp::None;
    s.clip = AnimClip::Goz;
    s.atTarget = true;
    return;
  }
  if (!strcmp(pose, "tel_chat")) {
    if (roomViewGet() != DespRoom::Salon) return;
    s.x = spotX(SpotId::Sofa);
    s.targetX = s.x;
    s.facing = spotFacing(SpotId::Sofa);
    s.yBias = spotSeatDrop(SpotId::Sofa);
    s.pose = AgentPose::SitFront;
    s.seated = true;
    s.seatSpot = static_cast<uint8_t>(SpotId::Sofa);
    s.prop = HandProp::Phone;
    s.clip = AnimClip::Telefon;
    s.atTarget = true;
    return;
  }
  if (!strcmp(pose, "sit")) {
    const SpotId sp =
        (roomViewGet() == DespRoom::Yatak) ? SpotId::Bed : SpotId::Sofa;
    s.x = spotX(sp);
    s.targetX = s.x;
    s.facing = spotFacing(sp);
    s.yBias = spotSeatDrop(sp);
    s.pose = AgentPose::SitFront;
    s.seated = true;
    s.seatSpot = static_cast<uint8_t>(sp);
    s.clip = AnimClip::Dinlen;
    s.atTarget = true;
    return;
  }
  if (!strcmp(pose, "dead")) {
    s.pose = AgentPose::Idle;
    s.seated = false;
    s.yBias = 0;
    s.clip = AnimClip::Idle;
  }
}

const char *agentHeartbeatPose() {
  if (s.pose == AgentPose::Lie) return "uyu";
  if (s.prop == HandProp::Phone) {
    if (roomViewGet() == DespRoom::Yatak) return "yatakta_tel";
    return "tel_chat";
  }
  if (s.pose == AgentPose::SitSide) return "pc_surf";
  if (s.seated || isBusyPose(s.pose)) return "sit";
  return "idle";
}

bool agentIsSeatedAt(uint8_t spotId) {
  if (s.seatSpot != spotId && s_pendingSeat != spotId) {
    // x yakın + oturma pozu = recovery (bayrak Stand ile silinmiş olabilir)
    const int16_t dx = s.x - spotX(static_cast<SpotId>(spotId));
    if (dx < -3 || dx > 3) return false;
    return isBusyPose(s.pose) &&
           (s.pose == AgentPose::SitFront || s.pose == AgentPose::SitCompact ||
            s.pose == AgentPose::SitSide || s.pose == AgentPose::SitEatFront ||
            s.pose == AgentPose::SitEatSide || s.pose == AgentPose::Lie);
  }
  if (s.seated && isBusyPose(s.pose)) return true;
  if (isBusyPose(s.pose) &&
      (s.pose == AgentPose::SitFront || s.pose == AgentPose::SitCompact ||
       s.pose == AgentPose::SitSide || s.pose == AgentPose::SitEatFront ||
       s.pose == AgentPose::SitEatSide || s.pose == AgentPose::Lie)) {
    return true;
  }
  return false;
}
