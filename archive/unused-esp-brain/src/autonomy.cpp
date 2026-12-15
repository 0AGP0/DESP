#include "autonomy.h"

#include <string.h>

#include "action_queue.h"
#include "agent_anim.h"
#include "events.h"
#include "game_clock.h"
#include "needs.h"
#include "room_view.h"
#include "spots.h"
#include "verbs.h"

namespace {

struct Cand {
  Verb verb;
  SpotId spot;
  HandProp prop;
  const char *label;
  int16_t waitMs;
  uint8_t ambient;
  uint8_t family;
  TodRole tod;
  uint8_t relief[(uint8_t)NeedId::Count];
};

// family: 0=yok 1=kitap 2=oda 3=kanepe 4=pc 5=pencere 6=teslimat
static const Cand kAds[] = {
    {Verb::Sleep, SpotId::Bed, HandProp::None, "uyu", 12000, 0, 0, TodRole::Sleep,
     {/*H*/ 0, /*E*/ 70, /*Hy*/ 0, /*F*/ 5, /*S*/ 0, /*B*/ 0}},
    {Verb::Sleep, SpotId::Sofa, HandProp::None, "kestir", 9000, 0, 3,
     TodRole::Sleep, {0, 45, 0, 10, 0, 0}},
    {Verb::SitUse, SpotId::Sofa, HandProp::None, "dinlen", 12000, 14, 3,
     TodRole::Fun, {0, 15, 0, 35, 5, 0}},
    {Verb::SitUse, SpotId::Sofa, HandProp::None, "dizi", 18000, 12, 3,
     TodRole::Fun, {0, 5, 0, 55, 10, 0}},
    // PLACEHOLDER → AI (en sonda)
    {Verb::SitUse, SpotId::Sofa, HandProp::Phone, "tel*", 9000, 7, 3,
     TodRole::Social, {0, 0, 0, 20, 40, 0}},
    {Verb::SitUse, SpotId::Sofa, HandProp::Book, "kitap", 14000, 9, 1,
     TodRole::Fun, {0, 5, 0, 40, 5, 0}},
    {Verb::SitUse, SpotId::Bed, HandProp::Book, "yatakta oku", 12000, 6, 1,
     TodRole::Fun, {0, 10, 0, 35, 0, 0}},
    {Verb::SitUse, SpotId::Desk, HandProp::None, "pc*", 14000, 7, 4,
     TodRole::Work, {0, 5, 0, 22, 12, 0}},
    {Verb::SitUse, SpotId::Desk, HandProp::Book, "ders", 14000, 7, 1,
     TodRole::Work, {0, 5, 0, 25, 5, 0}},
    {Verb::Eat, SpotId::Desk, HandProp::Food, "ye masa", 7000, 0, 0,
     TodRole::Eat, {65, 0, 0, 5, 0, 0}},
    {Verb::Eat, SpotId::Sofa, HandProp::Food, "atistir", 5500, 0, 3,
     TodRole::Eat, {45, 0, 0, 10, 0, 0}},
    // Banyo: ziyaret makinesi (tuvalet→yika→çık). Duş seyrek.
    // tuvalette kitap/tel otonom YOK — gerçekçi değil, A-flavor'da kalır.
    {Verb::StandUse, SpotId::Sink, HandProp::None, "yika", 2800, 0, 7,
     TodRole::Hygiene, {0, 0, 40, 0, 0, 5}},
    {Verb::StandUse, SpotId::Shower, HandProp::None, "dus", 7000, 0, 7,
     TodRole::Hygiene, {0, 5, 75, 5, 0, 0}},
    {Verb::SitUse, SpotId::Toilet, HandProp::None, "tuvalet", 4500, 0, 7,
     TodRole::Hygiene, {0, 0, 5, 0, 0, 80}},
    {Verb::StandUse, SpotId::Window, HandProp::None, "pencere", 4000, 11, 5,
     TodRole::Fun, {0, 0, 0, 30, 0, 0}},
    {Verb::StandUse, SpotId::SalonWindow, HandProp::None, "cam", 4000, 11, 5,
     TodRole::Fun, {0, 0, 0, 30, 0, 0}},
    {Verb::StandUse, SpotId::Table, HandProp::None, "sehpa", 2800, 9, 0,
     TodRole::None, {0, 0, 15, 5, 0, 0}},
    {Verb::GoRoom, SpotId::HolSalon, HandProp::None, "salona", 400, 3, 2,
     TodRole::Transit, {0, 0, 0, 0, 0, 0}},
    {Verb::GoRoom, SpotId::HolBanyo, HandProp::None, "banyoya", 400, 3, 2,
     TodRole::Transit, {0, 0, 0, 0, 0, 0}},
    {Verb::GoRoom, SpotId::HolYatak, HandProp::None, "yataga", 400, 3, 2,
     TodRole::Transit, {0, 0, 0, 0, 0, 0}},
    {Verb::GoRoom, SpotId::SalonDoor, HandProp::None, "hol", 400, 2, 2,
     TodRole::Transit, {0, 0, 0, 0, 0, 0}},
    {Verb::GoRoom, SpotId::Door, HandProp::None, "hol", 400, 2, 2,
     TodRole::Transit, {0, 0, 0, 0, 0, 0}},
    {Verb::GoRoom, SpotId::BanyoDoor, HandProp::None, "hol", 400, 2, 2,
     TodRole::Transit, {0, 0, 0, 0, 0, 0}},
    // Kapı teslimatı — yalnız event varken skorlanır
    {Verb::Take, SpotId::HolDis, HandProp::None, "teslimat", 600, 0, 6,
     TodRole::None, {0, 0, 0, 5, 0, 0}},
};

constexpr uint8_t kAdsN = sizeof(kAds) / sizeof(kAds[0]);
constexpr uint8_t kTopN = 4;
constexpr uint32_t kIdleGapMs = 1400;
constexpr uint32_t kBosGapMs = 3200;
constexpr uint32_t kCooldownMs = 90000;
constexpr uint32_t kFamilyCdMs = 160000;
constexpr uint8_t kSoft = 38;
constexpr uint8_t kHard = 72;
constexpr uint8_t kEatMinHunger = 48;  // TOD tek başına öğün açmasın

bool s_on = true;
const char *s_label = "oto:idle";
uint32_t s_idleSinceMs = 0;
bool s_wasBusy = false;
bool s_lastBos = false;
uint32_t s_lastNeedsLogMs = 0;
bool s_pendingFoodClear = false;
bool s_pendingParcelClear = false;

// Commitment: dizi/pc/kitap bitene kadar yerinde kal (sert ihtiyaç bozar)
struct Commit {
  bool on;
  uint8_t spot;
  uint32_t untilMs;
  const char *label;
};
Commit s_cmt = {};

// Tek banyo ziyareti: tuvalet (gerekirse) → el yıka → çık. Duş ayrı/nadir.
struct BathVisit {
  bool didToilet;
  bool didWash;
  bool didShower;
  uint16_t lastShowerMin;  // gameClockMinutes
};
BathVisit s_bath = {};
uint16_t s_lastMealMin = 0xFFFF;  // yemek spam engeli (oyun dk)

struct Recent {
  uint8_t adIndex;
  uint8_t family;
  uint32_t atMs;
};
Recent s_recent[8] = {};
uint8_t s_recentN = 0;

uint8_t s_pendingRelief[(uint8_t)NeedId::Count] = {0};
bool s_pending = false;
bool s_pendingAmbient = false;

uint8_t urgency(uint8_t need) {
  if (need < kSoft) return 0;
  if (need >= kHard) {
    return (uint8_t)(40 + ((uint16_t)(need - kHard) * 60) / (100 - kHard));
  }
  return (uint8_t)(1 + ((uint16_t)(need - kSoft) * 38) / (kHard - kSoft));
}

uint32_t commitHoldMs(const Cand &c) {
  // Wall-ms oturum; scale’den bağımsız (ekranda hissedilen süre)
  if (!strcmp(c.label, "dizi")) return 48000;
  if (!strcmp(c.label, "dinlen")) return 28000;
  if (!strcmp(c.label, "pc*")) return 40000;
  if (!strcmp(c.label, "ders")) return 40000;
  if (!strcmp(c.label, "kitap")) return 36000;
  if (!strcmp(c.label, "yatakta oku")) return 30000;
  if (!strcmp(c.label, "tel*")) return 22000;
  if (!strcmp(c.label, "uyu")) return 45000;
  if (!strcmp(c.label, "kestir")) return 28000;
  return 0;
}

bool commitActive(uint32_t now) {
  if (!s_cmt.on) return false;
  if ((int32_t)(now - s_cmt.untilMs) >= 0) {
    Serial.printf("DESP COMMIT end %s\n", s_cmt.label ? s_cmt.label : "?");
    s_cmt.on = false;
    return false;
  }
  return true;
}

bool hardEscapeNeed() {
  // Yalnız sert baskı oturumu bozar — soft açlık/dizi kesmesin
  return urgency(needsGet(NeedId::Bladder)) >= 40 ||
         urgency(needsGet(NeedId::Hunger)) >= 50 ||
         urgency(needsGet(NeedId::Hygiene)) >= 50 ||
         urgency(needsGet(NeedId::Energy)) >= 55 ||
         eventsAnyDoor();
}

// Ajanda mealCooldownOk ile aynı boşluk (src/agenda.cpp kMealGapMin = 90)
constexpr uint16_t kMealGapMinShared = 90;

bool mealOk() {
  if (s_lastMealMin == 0xFFFF) return true;
  const uint16_t ago =
      (uint16_t)((gameClockMinutes() + 1440 - s_lastMealMin) % 1440);
  return ago >= kMealGapMinShared;
}

void beginCommit(const Cand &c, uint32_t now) {
  const uint32_t hold = commitHoldMs(c);
  if (hold == 0) return;
  s_cmt.on = true;
  s_cmt.spot = (uint8_t)c.spot;
  s_cmt.untilMs = now + hold;
  s_cmt.label = c.label;
  Serial.printf("DESP COMMIT %s %lums @spot %u\n", c.label, (unsigned long)hold,
                (unsigned)s_cmt.spot);
}

bool bathRitualDone() {
  if (s_bath.didToilet && s_bath.didWash) return true;
  if (!s_bath.didToilet && s_bath.didWash &&
      urgency(needsGet(NeedId::Bladder)) == 0)
    return true;
  if (s_bath.didShower && s_bath.didWash) return true;
  return false;
}

DespRoom goTargetRoom(SpotId spot) {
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

int16_t roomNeedPull(DespRoom room) {
  if (room == DespRoom::Banyo && bathRitualDone()) return 0;
  int32_t best = 0;
  for (uint8_t i = 0; i < kAdsN; i++) {
    const Cand &c = kAds[i];
    if (c.verb == Verb::GoRoom || c.verb == Verb::Take) continue;
    if (spotRoom(c.spot) != room) continue;
    // Banyo: yalnız gerçek ihtiyaç (tuvalet/duş koşulları)
    if (c.spot == SpotId::Toilet && urgency(needsGet(NeedId::Bladder)) < 20)
      continue;
    if (c.spot == SpotId::Shower && urgency(needsGet(NeedId::Hygiene)) < 28)
      continue;
    if (c.spot == SpotId::Sink && urgency(needsGet(NeedId::Hygiene)) == 0 &&
        urgency(needsGet(NeedId::Bladder)) == 0)
      continue;
    int32_t s = 0;
    for (uint8_t n = 0; n < (uint8_t)NeedId::Count; n++) {
      const uint8_t u = urgency(needsGet((NeedId)n));
      if (u == 0 || c.relief[n] == 0) continue;
      s += ((int32_t)c.relief[n] * (int32_t)u) / 20;
    }
    s += gameClockTodBonus(c.tod);
    if (s > best) best = s;
  }
  return (int16_t)best;
}

int16_t goRoomPull(SpotId spot) {
  const DespRoom dest = goTargetRoom(spot);
  const DespRoom here = roomViewGet();
  // Kapıda paket/yemek → Hol’e güçlü çekim
  if (dest == DespRoom::Hol && eventsAnyDoor()) return 220;
  if (dest != DespRoom::Hol) return roomNeedPull(dest);
  int16_t best = 0;
  for (uint8_t r = 0; r < (uint8_t)DespRoom::Count; r++) {
    if ((DespRoom)r == here || (DespRoom)r == DespRoom::Hol) continue;
    const int16_t p = roomNeedPull((DespRoom)r);
    if (p > best) best = p;
  }
  return best;
}

int16_t cooldownPenalty(uint8_t adIndex, uint8_t family, uint32_t now) {
  int16_t pen = 0;
  for (uint8_t i = 0; i < s_recentN; i++) {
    const Recent &r = s_recent[i];
    const uint32_t age = now - r.atMs;
    if (r.adIndex == adIndex && age < kCooldownMs) {
      int16_t p = (int16_t)(50 - (age / (kCooldownMs / 50)));
      if (p < 18) p = 18;
      if (p > pen) pen = p;
    }
    if (family != 0 && r.family == family && age < kFamilyCdMs) {
      int16_t p = (int16_t)(40 - (age / (kFamilyCdMs / 40)));
      if (p < 15) p = 15;
      if (p > pen) pen = p;
    }
  }
  return pen;
}

void remember(uint8_t adIndex, uint8_t family, uint32_t now) {
  if (s_recentN < 8) {
    s_recent[s_recentN++] = {adIndex, family, now};
  } else {
    for (uint8_t i = 0; i < 7; i++) s_recent[i] = s_recent[i + 1];
    s_recent[7] = {adIndex, family, now};
  }
}

void logNeeds(const char *tag) {
  char tbuf[8];
  gameClockFormat(tbuf, sizeof(tbuf));
  Serial.printf(
      "DESP NEED %s %s Ac=%u En=%u Hj=%u Fn=%u So=%u Ms=%u room=%u seated=%d\n",
      tag, tbuf, (unsigned)needsGet(NeedId::Hunger),
      (unsigned)needsGet(NeedId::Energy), (unsigned)needsGet(NeedId::Hygiene),
      (unsigned)needsGet(NeedId::Fun), (unsigned)needsGet(NeedId::Social),
      (unsigned)needsGet(NeedId::Bladder), (unsigned)roomViewGet(),
      agentGet().seated ? 1 : 0);
}

int16_t scoreAd(uint8_t adIndex, uint32_t now) {
  const Cand &c = kAds[adIndex];
  if (!verbAllows(c.verb, c.spot)) return -1;

  if (c.verb == Verb::Take) {
    if (!eventsAnyDoor()) return -1;
    return 180;
  }

  const bool locked = commitActive(now);
  const bool escape = hardEscapeNeed();
  const uint8_t uBladder = urgency(needsGet(NeedId::Bladder));
  const uint8_t uHygiene = urgency(needsGet(NeedId::Hygiene));
  const uint16_t gmin = gameClockMinutes();

  // Yemek: öğün aralığı + gerçek açlık (sabah TOD tek başına yedirmez)
  if (c.verb == Verb::Eat) {
    if (!mealOk()) return -1;
    if (needsGet(NeedId::Hunger) < kEatMinHunger) return -1;
  }

  if (c.spot == SpotId::Toilet) {
    if (s_bath.didToilet) return -1;
    if (uBladder < 20) return -1;
  }
  if (c.spot == SpotId::Sink) {
    if (s_bath.didWash) return -1;
    if (uBladder > 0 && !s_bath.didToilet) return -1;
  }
  if (c.spot == SpotId::Shower) {
    if (s_bath.didShower) return -1;
    if (uHygiene < 28) return -1;
    const uint16_t ago = (uint16_t)((gmin + 1440 - s_bath.lastShowerMin) % 1440);
    if (s_bath.lastShowerMin != 0xFFFF && ago < 210) return -1;
    if (uBladder > 0 && !s_bath.didToilet) return -1;
  }
  if (bathRitualDone() && spotRoom(c.spot) == DespRoom::Banyo &&
      c.verb != Verb::GoRoom) {
    return -1;
  }

  // Commit = tek aktivite; aynı spot’ta soft hop (dizi→tel→dinlen) yok
  if (locked && !escape) {
    if (c.verb == Verb::GoRoom) return 0;
    if ((uint8_t)c.spot != s_cmt.spot) return 0;
    if (c.verb == Verb::Eat) return 0;
    if (s_cmt.label && strcmp(c.label, s_cmt.label) != 0) return 0;
  }

  int32_t score = c.ambient;
  for (uint8_t n = 0; n < (uint8_t)NeedId::Count; n++) {
    const uint8_t u = urgency(needsGet((NeedId)n));
    if (u == 0 || c.relief[n] == 0) continue;
    score += ((int32_t)c.relief[n] * (int32_t)u) / 20;
  }
  score += gameClockTodBonus(c.tod);

  if (c.spot == SpotId::Sink && s_bath.didToilet && !s_bath.didWash)
    score += 70;
  if (c.verb == Verb::GoRoom && c.spot == SpotId::BanyoDoor && bathRitualDone())
    score += 90;

  // Yalnız commit’teki etiketi pekiştir (her SitUse değil)
  if (locked && s_cmt.label && !strcmp(c.label, s_cmt.label)) score += 55;

  if (c.verb == Verb::GoRoom) {
    if (locked && !escape) return 0;
    const DespRoom here = roomViewGet();
    const int16_t pull = goRoomPull(c.spot);
    const int16_t local = roomNeedPull(here);
    if (here != DespRoom::Hol) {
      // Banyo ritüeli bitince çıkışa izin (margin 0)
      int16_t need = 30;
      if (eventsAnyDoor()) need = 10;
      if (here == DespRoom::Banyo && bathRitualDone()) need = 0;
      if (pull < local + need && !(here == DespRoom::Banyo && bathRitualDone()))
        return 0;
      score = (int32_t)c.ambient + (pull - local) / 2;
      if (here == DespRoom::Banyo && bathRitualDone() &&
          c.spot == SpotId::BanyoDoor)
        score = 100;
    } else {
      if (eventsAnyDoor()) return 0;
      score = (int32_t)c.ambient + pull;
    }
    if (score < 0) score = 0;
  }

  if (agentIsSeatedAt((uint8_t)c.spot) &&
      (c.verb == Verb::SitUse || c.verb == Verb::Eat || c.verb == Verb::Sleep)) {
    score += 22;
  }

  if (score <= 0) return 0;

  const int16_t cd = cooldownPenalty(adIndex, c.family, now);
  if (!(locked && (uint8_t)c.spot == s_cmt.spot)) score -= cd;
  else score -= cd / 3;

  if (c.ambient > 0 && c.verb != Verb::GoRoom && cd < 28) {
    const int32_t floor = (cd == 0) ? 2 : 1;
    if (score < floor) score = floor;
  }
  if (score < 0) score = 0;
  return (int16_t)score;
}

bool pickAndRun(uint32_t now) {
  int16_t scores[kAdsN];
  uint8_t order[kAdsN];
  uint8_t alive = 0;

  for (uint8_t i = 0; i < kAdsN; i++) {
    scores[i] = scoreAd(i, now);
    if (scores[i] > 0) order[alive++] = i;
  }
  if (alive == 0) {
    for (uint8_t i = 0; i < kAdsN; i++) {
      const Cand &c = kAds[i];
      if (c.ambient == 0 || c.verb == Verb::GoRoom || c.verb == Verb::Take)
        continue;
      if (!verbAllows(c.verb, c.spot)) continue;
      const int16_t cd = cooldownPenalty(i, c.family, now);
      int16_t s = (int16_t)c.ambient - cd / 2;
      if (s < 1) s = 1;
      if (cd >= 28) s = 1;
      scores[i] = s;
      order[alive++] = i;
    }
    if (alive == 0) {
      for (uint8_t i = 0; i < kAdsN; i++) {
        const Cand &c = kAds[i];
        if (c.verb != Verb::GoRoom) continue;
        if (!verbAllows(c.verb, c.spot)) continue;
        int16_t s = goRoomPull(c.spot);
        if (s < 1) s = 1;
        scores[i] = s;
        order[alive++] = i;
      }
    }
    if (alive == 0) {
      s_label = "oto:bos";
      Serial.println("DESP AUTO bos (skor yok)");
      return false;
    }
    Serial.println("DESP AUTO fallback ambient");
  }

  for (uint8_t a = 1; a < alive; a++) {
    uint8_t x = order[a];
    int8_t j = (int8_t)a - 1;
    while (j >= 0 && scores[order[j]] < scores[x]) {
      order[j + 1] = order[j];
      j--;
    }
    order[j + 1] = x;
  }

  const uint8_t top = alive < kTopN ? alive : kTopN;
  uint32_t sum = 0;
  for (uint8_t i = 0; i < top; i++) sum += (uint32_t)scores[order[i]];
  if (sum == 0) return false;

  char tbuf[8];
  gameClockFormat(tbuf, sizeof(tbuf));
  Serial.printf("DESP AUTO %s top:", tbuf);
  for (uint8_t i = 0; i < top; i++) {
    Serial.printf(" %s=%d", kAds[order[i]].label, (int)scores[order[i]]);
  }
  Serial.println();

  uint32_t r = esp_random() % sum;
  uint8_t chosen = order[0];
  for (uint8_t i = 0; i < top; i++) {
    if (r < (uint32_t)scores[order[i]]) {
      chosen = order[i];
      break;
    }
    r -= (uint32_t)scores[order[i]];
  }

  const Cand &c = kAds[chosen];
  if (c.verb == Verb::Take && eventsFoodWaiting())
    agentSetHandProp(HandProp::Food);
  else
    agentSetHandProp(c.prop);

  if (!executeVerb(c.verb, c.spot, c.waitMs, c.label)) {
    s_label = "oto:deny";
    Serial.printf("DESP AUTO deny %s\n", c.label);
    return false;
  }

  for (uint8_t n = 0; n < (uint8_t)NeedId::Count; n++)
    s_pendingRelief[n] = c.relief[n];
  s_pending = true;
  s_pendingAmbient = (c.ambient > 0);
  s_pendingFoodClear = (c.verb == Verb::Take && eventsFoodWaiting());
  s_pendingParcelClear = (c.verb == Verb::Take && eventsParcelWaiting() &&
                          !s_pendingFoodClear);
  remember(chosen, c.family, now);
  s_label = c.label;

  // Banyo ziyaret durumu
  if (c.spot == SpotId::Toilet) s_bath.didToilet = true;
  if (c.spot == SpotId::Sink) s_bath.didWash = true;
  if (c.spot == SpotId::Shower) {
    s_bath.didShower = true;
    s_bath.lastShowerMin = gameClockMinutes();
  }
  if (c.verb == Verb::Eat) s_lastMealMin = gameClockMinutes();
  if (c.verb == Verb::GoRoom && spotRoom(c.spot) == DespRoom::Banyo) {
    // Banyodan çıkınca ziyareti sıfırla (duş zaman damgası kalır)
    Serial.printf("DESP BATH leave toilet=%u wash=%u shower=%u\n",
                  (unsigned)s_bath.didToilet, (unsigned)s_bath.didWash,
                  (unsigned)s_bath.didShower);
    s_bath.didToilet = false;
    s_bath.didWash = false;
    s_bath.didShower = false;
  }

  if (c.verb == Verb::GoRoom || c.verb == Verb::Take ||
      c.verb == Verb::StandUse) {
    if (s_cmt.on) {
      Serial.printf("DESP COMMIT break→%s\n", c.label);
      s_cmt.on = false;
    }
  } else if (!s_cmt.on || s_cmt.spot != (uint8_t)c.spot) {
    beginCommit(c, now);
  }
  Serial.printf("DESP AUTO pick #%u %s score=%d tod=%u cmt=%d bath=%u%u%u\n",
                (unsigned)chosen, c.label, (int)scores[chosen],
                (unsigned)c.tod, s_cmt.on ? 1 : 0,
                (unsigned)s_bath.didToilet, (unsigned)s_bath.didWash,
                (unsigned)s_bath.didShower);
  return true;
}

void applyPendingRelief() {
  if (!s_pending) return;
  if (s_pendingFoodClear) {
    eventsClearFood();
    s_pendingFoodClear = false;
  }
  if (s_pendingParcelClear) {
    eventsClearParcel();
    s_pendingParcelClear = false;
  }
  Serial.print("DESP RELIEF");
  for (uint8_t n = 0; n < (uint8_t)NeedId::Count; n++) {
    uint8_t amt = s_pendingRelief[n];
    if (!amt) {
      s_pendingRelief[n] = 0;
      continue;
    }
    if (urgency(needsGet((NeedId)n)) == 0) {
      amt = 0;
    } else if (s_pendingAmbient) {
      amt = (uint8_t)((amt * 2) / 3);
    }
    const uint8_t cur = needsGet((NeedId)n);
    if (amt >= cur && cur > 10) amt = (uint8_t)(cur - 10);
    if (amt >= cur && cur <= 10) amt = 0;
    if (amt) {
      needsRelieve((NeedId)n, amt);
      Serial.printf(" %s-%u", needLabel((NeedId)n), (unsigned)amt);
    }
    s_pendingRelief[n] = 0;
  }
  Serial.println();
  s_pending = false;
  s_pendingAmbient = false;
  logNeeds("after");
}

}  // namespace

void autonomyBegin() {
  s_on = true;
  s_label = "oto:idle";
  s_idleSinceMs = millis();
  s_wasBusy = false;
  s_recentN = 0;
  s_pending = false;
  s_pendingAmbient = false;
  s_pendingFoodClear = false;
  s_pendingParcelClear = false;
  s_cmt = {};
  s_bath = {};
  s_bath.lastShowerMin = 0xFFFF;
  s_lastMealMin = 0xFFFF;
  s_lastBos = false;
  s_lastNeedsLogMs = 0;
  logNeeds("boot");
}

void autonomyUpdate() {
  if (!s_on) return;

  const uint32_t now = millis();
  if (now - s_lastNeedsLogMs >= 15000UL) {
    s_lastNeedsLogMs = now;
    logNeeds("tick");
  }

  const bool busy = !actionQueueEmpty();
  if (busy) {
    s_wasBusy = true;
    return;
  }
  if (s_wasBusy) {
    s_wasBusy = false;
    applyPendingRelief();
    s_idleSinceMs = now;
    return;
  }

  const uint32_t gap = s_lastBos ? kBosGapMs : kIdleGapMs;
  if ((now - s_idleSinceMs) < gap) return;

  s_lastBos = !pickAndRun(now);
  s_idleSinceMs = now;
}

bool autonomyEnabled() { return s_on; }

void autonomySetEnabled(bool on) {
  s_on = on;
  if (!on) s_label = "oto:kapali";
}

const char *autonomyLastLabel() { return s_label; }
