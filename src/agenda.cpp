#include "agenda.h"

#include <Preferences.h>
#include <esp_random.h>
#include <stdlib.h>
#include <string.h>

#include "action_queue.h"
#include "agent_anim.h"
#include "events.h"
#include "game_clock.h"
#include "hub_device.h"
#include "room_view.h"
#include "spots.h"
#include "verbs.h"

namespace {

enum class AiSlot : uint8_t { None = 0, Surf, Chat };

struct Atom {
  Verb verb;
  SpotId spot;
  HandProp prop;
  const char *id;     // catalog id
  const char *label;  // HUD
  int16_t waitMs;
};

// SSOT: data/catalog_v1.json — id alanları birebir
static const Atom kAtoms[] = {
    {Verb::Sleep, SpotId::Bed, HandProp::None, "uyu", "uyu", 12000},
    {Verb::Sleep, SpotId::Sofa, HandProp::None, "kestir", "kestir", 9000},
    {Verb::SitUse, SpotId::Sofa, HandProp::None, "dinlen", "dinlen", 12000},
    {Verb::SitUse, SpotId::Sofa, HandProp::None, "dizi", "dizi", 18000},
    {Verb::SitUse, SpotId::Sofa, HandProp::None, "muzik", "muzik", 14000},
    {Verb::SitUse, SpotId::Sofa, HandProp::Phone, "tel_chat", "tel*", 9000},
    {Verb::SitUse, SpotId::Sofa, HandProp::Phone, "scroll", "scroll", 8000},
    {Verb::SitUse, SpotId::Sofa, HandProp::Book, "kitap", "kitap", 14000},
    {Verb::SitUse, SpotId::Bed, HandProp::Book, "yatakta_oku", "yatakta oku", 12000},
    {Verb::SitUse, SpotId::Bed, HandProp::Phone, "yatakta_tel", "yatakta tel", 9000},
    {Verb::SitUse, SpotId::Bed, HandProp::None, "yatakta_muzik", "yatakta muzik", 14000},
    {Verb::StandUse, SpotId::Closet, HandProp::None, "giyin", "giyin", 4000},
    {Verb::SitUse, SpotId::Desk, HandProp::None, "pc_surf", "pc*", 14000},
    {Verb::SitUse, SpotId::Desk, HandProp::None, "mail", "mail", 12000},
    {Verb::SitUse, SpotId::Desk, HandProp::Book, "ders", "ders", 14000},
    {Verb::Eat, SpotId::Desk, HandProp::Food, "ye_masa", "ye masa", 7000},
    {Verb::Eat, SpotId::Sofa, HandProp::Food, "atistir", "atistir", 5500},
    {Verb::StandUse, SpotId::Sink, HandProp::None, "yika", "yika", 2800},
    {Verb::StandUse, SpotId::Shower, HandProp::None, "dus", "dus", 7000},
    {Verb::SitUse, SpotId::Toilet, HandProp::None, "tuvalet", "tuvalet", 4500},
    {Verb::StandUse, SpotId::Window, HandProp::None, "pencere", "pencere", 4000},
    {Verb::StandUse, SpotId::SalonWindow, HandProp::None, "cam", "cam", 4000},
    {Verb::StandUse, SpotId::SalonWindow, HandProp::None, "egzersiz", "egzersiz", 5000},
    {Verb::StandUse, SpotId::Table, HandProp::None, "sehpa", "sehpa", 2800},
    {Verb::StandUse, SpotId::Table, HandProp::None, "kahve", "kahve", 3500},
    {Verb::StandUse, SpotId::Closet, HandProp::None, "dolap", "dolap", 3200},
    {Verb::StandUse, SpotId::Night, HandProp::None, "komodin", "komodin", 2500},
    {Verb::StandUse, SpotId::Lamp, HandProp::None, "lamba", "lamba", 2000},
    {Verb::SitUse, SpotId::Desk, HandProp::None, "cizim", "Cizim", 14000},
    {Verb::SitUse, SpotId::Desk, HandProp::None, "hikaye_yaz", "Hikaye", 15000},
    {Verb::SitUse, SpotId::Sofa, HandProp::Phone, "turnuva", "Turnuva", 16000},
    {Verb::SitUse, SpotId::Sofa, HandProp::Phone, "bilmece", "Bilmece", 13000},
    {Verb::SitUse, SpotId::Desk, HandProp::None, "urun_incele", "Urun bak", 10000},
    {Verb::StandUse, SpotId::Desk, HandProp::None, "masa_topla", "Masa topla", 6000},
    {Verb::SitUse, SpotId::Desk, HandProp::None, "goz_molasi", "Goz molasi", 7000},
    {Verb::StandUse, SpotId::Table, HandProp::None, "sehpa_sil", "Sehpa sil", 6000},
    {Verb::StandUse, SpotId::Bed, HandProp::None, "yatak_topla", "Yatak topla", 7000},
    {Verb::StandUse, SpotId::Closet, HandProp::None, "gardrop_ayikla", "Dolap ayik", 12000},
    {Verb::SitUse, SpotId::Bed, HandProp::Phone, "sudoku", "Sudoku", 15000},
    {Verb::SitUse, SpotId::Bed, HandProp::Phone, "gunluk", "Gunluk", 11000},
    {Verb::SitUse, SpotId::Bed, HandProp::Phone, "foto_arsiv", "Foto arsiv", 12000},
    {Verb::SitUse, SpotId::Bed, HandProp::Phone, "ortak_oyku", "Ortak oyku", 14000},
    {Verb::SitUse, SpotId::Bed, HandProp::None, "nefes", "Nefes", 7000},
    {Verb::StandUse, SpotId::Sink, HandProp::None, "dis_fircala", "Dis fircala", 5000},
    {Verb::StandUse, SpotId::Sink, HandProp::None, "cilt_bakim", "Cilt bakim", 7000},
    {Verb::StandUse, SpotId::Sink, HandProp::None, "tirnak_kes", "Tirnak kes", 7000},
    {Verb::StandUse, SpotId::Sink, HandProp::None, "lavabo_temizle", "Lavabo sil", 7000},
    {Verb::StandUse, SpotId::HolDis, HandProp::None, "out_market", "Market", 8000},
    {Verb::StandUse, SpotId::HolDis, HandProp::None, "out_yuruyus", "Yuruyus", 8000},
    {Verb::StandUse, SpotId::HolDis, HandProp::None, "out_kafe", "Kafe", 10000},
    {Verb::StandUse, SpotId::HolDis, HandProp::None, "out_park", "Park", 9000},
    {Verb::StandUse, SpotId::HolDis, HandProp::None, "out_eczane", "Eczane", 7000},
    {Verb::GoRoom, SpotId::HolSalon, HandProp::None, "salona", "salona", 400},
    {Verb::GoRoom, SpotId::HolBanyo, HandProp::None, "banyoya", "banyoya", 400},
    {Verb::GoRoom, SpotId::HolYatak, HandProp::None, "yataga", "yataga", 400},
    {Verb::GoRoom, SpotId::SalonDoor, HandProp::None, "hol_s", "hol", 400},
    {Verb::GoRoom, SpotId::Door, HandProp::None, "hol_y", "hol", 400},
    {Verb::GoRoom, SpotId::BanyoDoor, HandProp::None, "hol_b", "hol", 400},
    {Verb::Take, SpotId::HolDis, HandProp::None, "teslimat", "teslimat", 600},
};
constexpr uint8_t kAtomN = sizeof(kAtoms) / sizeof(kAtoms[0]);

constexpr uint8_t kMaxBlocks = 16;
constexpr uint8_t kMaxAtomsPer = 5;
constexpr uint8_t kIdLen = 16;
constexpr uint8_t kIntentLen = 24;

struct DynBlock {
  uint16_t startMin;
  uint16_t durMin;
  AiSlot ai;
  char intent[kIntentLen];
  char place[16];
  char atoms[kMaxAtomsPer][kIdLen];
  uint8_t atomN;
};

enum class IxMode : uint8_t {
  None = 0,
  BathGo,
  BathToilet,
  BathWash,
  BathLeave,
  Eat
};

struct State {
  bool on;
  bool usePush;
  DynBlock blocks[kMaxBlocks];
  uint8_t blockN;
  // RX staging (all-or-nothing)
  DynBlock rx[kMaxBlocks];
  uint8_t rxN;
  uint8_t rxExpect;
  bool rxActive;

  int8_t curBlock;
  uint8_t atomIdx;
  uint32_t holdUntilMs;
  const char *label;
  char intentBuf[kIntentLen];
  AiSlot ai;
  bool aiLogged;
  IxMode ix;
  bool wasBusy;
  uint32_t idleSince;
  bool fromNvs;
  uint32_t hubFp;
  bool nvsHasPlan;

};

State s = {};

constexpr uint32_t kDwellMs = 32000;
constexpr uint32_t kBriefDwellMs = 4500;
constexpr int16_t kBriefWaitMaxMs = 3500;
int8_t findAtom(const char *id) {
  if (!id) return -1;
  for (uint8_t i = 0; i < kAtomN; i++) {
    if (!strcmp(kAtoms[i].id, id)) return (int8_t)i;
  }
  return -1;
}

const char *holExitId() {
  switch (roomViewGet()) {
    case DespRoom::Salon:
      return "hol_s";
    case DespRoom::Yatak:
      return "hol_y";
    case DespRoom::Banyo:
      return "hol_b";
    default:
      return "hol_s";
  }
}

AiSlot parseAi(const char *p) {
  if (p && !strcmp(p, "surf")) return AiSlot::Surf;
  if (p && !strcmp(p, "chat")) return AiSlot::Chat;
  return AiSlot::None;
}

const char *aiName(AiSlot a) {
  if (a == AiSlot::Surf) return "surf";
  if (a == AiSlot::Chat) return "chat";
  return "none";
}

bool intentIsOut(const char *intent) {
  if (!intent) return false;
  if (!strcmp(intent, "out")) return true;
  return !strncmp(intent, "out_", 4);
}

const char *placeLabel(const char *place) {
  if (!place || !place[0]) return "";
  if (!strcmp(place, "market")) return "Market";
  if (!strcmp(place, "yuruyus") || !strcmp(place, "walk")) return "Yuruyus";
  if (!strcmp(place, "kafe") || !strcmp(place, "cafe")) return "Kafe";
  if (!strcmp(place, "park")) return "Park";
  if (!strcmp(place, "eczane")) return "Eczane";
  return place;
}

const char *outPlaceLabelFromAtom(const char *atom) {
  if (!atom) return "";
  if (!strcmp(atom, "out_market")) return "Market";
  if (!strcmp(atom, "out_yuruyus")) return "Yuruyus";
  if (!strcmp(atom, "out_kafe")) return "Kafe";
  if (!strcmp(atom, "out_park")) return "Park";
  if (!strcmp(atom, "out_eczane")) return "Eczane";
  return "";
}

const char *outPlaceLabel(const DynBlock &b) {
  if (b.place[0]) return placeLabel(b.place);
  const char *intent = b.intent;
  if (!intent) return "";
  if (!strcmp(intent, "out_market")) return "Market";
  if (!strcmp(intent, "out_yuruyus")) return "Yuruyus";
  if (!strcmp(intent, "out_kafe")) return "Kafe";
  if (!strcmp(intent, "out_park")) return "Park";
  if (!strcmp(intent, "out_eczane")) return "Eczane";
  if (!strncmp(intent, "out_", 4) && intent[4]) return intent + 4;
  if (b.atomN > 0) return outPlaceLabelFromAtom(b.atoms[0]);
  return "";
}

bool intentIsMeal(const char *intent) {
  return intent &&
         (!strcmp(intent, "meal") || !strcmp(intent, "kahvalti") ||
          !strcmp(intent, "oglen_yemegi") || !strcmp(intent, "aksam_yemegi"));
}

bool durationOk(const char *intent, int dur) {
  if (dur < 5) return false;
  if (intent && !strcmp(intent, "sleep")) return dur <= 1440;
  return dur <= 960;
}

int8_t blockAt(uint16_t gmin) {
  for (uint8_t i = 0; i < s.blockN; i++) {
    const DynBlock &b = s.blocks[i];
    const uint16_t end = (uint16_t)(b.startMin + b.durMin);
    if (end <= 1440) {
      if (gmin >= b.startMin && gmin < end) return (int8_t)i;
    } else {
      // Gece yarısını aşan blok (örn. 23:00 + 420 dk → 00:00..06:00)
      if (gmin >= b.startMin || gmin < (uint16_t)(end - 1440)) return (int8_t)i;
    }
  }
  return -1;
}

void clearToEmpty(const char *why) {
  s.blockN = 0;
  s.usePush = true;
  s.fromNvs = false;
  s.rxActive = false;
  s.curBlock = -2;
  s.ix = IxMode::None;
  s.holdUntilMs = 0;
  s.hubFp = 0;
  s.label = "ajanda:bos";
  strncpy(s.intentBuf, "-", kIntentLen - 1);
  Serial.printf("DESP AGENDA empty (%s)\n", why ? why : "?");
}

char s_hubDay[11] = "";

void clearAgendaNvs() {
  Preferences prefs;
  if (!prefs.begin("desp_agn", false)) return;
  prefs.remove("plan");
  prefs.remove("day");
  prefs.end();
}

bool saveAgendaNvs() {
  Preferences prefs;
  if (!prefs.begin("desp_agn", false)) return false;
  // Kompakt: n;start,dur,ai,intent,a1|a2;...
  static char buf[1600];
  size_t o = 0;
  int n = snprintf(buf + o, sizeof(buf) - o, "%u", (unsigned)s.blockN);
  if (n < 0) {
    prefs.end();
    return false;
  }
  o += (size_t)n;
  for (uint8_t i = 0; i < s.blockN; i++) {
    const DynBlock &d = s.blocks[i];
    n = snprintf(buf + o, sizeof(buf) - o, ";%u,%u,%u,%s,", (unsigned)d.startMin,
                 (unsigned)d.durMin, (unsigned)d.ai, d.intent);
    if (n < 0 || (size_t)n >= sizeof(buf) - o) {
      prefs.end();
      return false;
    }
    o += (size_t)n;
    for (uint8_t a = 0; a < d.atomN; a++) {
      n = snprintf(buf + o, sizeof(buf) - o, "%s%s", a ? "|" : "", d.atoms[a]);
      if (n < 0 || (size_t)n >= sizeof(buf) - o) {
        prefs.end();
        return false;
      }
      o += (size_t)n;
    }
  }
  prefs.putString("plan", buf);
  if (s_hubDay[0]) prefs.putString("day", s_hubDay);
  prefs.end();
  return true;
}

bool runAtomId(const char *id, int16_t waitOverride = 0);

bool ensureRoom(DespRoom need) {
  const DespRoom here = roomViewGet();
  if (here == need) return true;
  if (here != DespRoom::Hol) return runAtomId(holExitId());
  if (need == DespRoom::Salon) return runAtomId("salona");
  if (need == DespRoom::Yatak) return runAtomId("yataga");
  if (need == DespRoom::Banyo) return runAtomId("banyoya");
  return false;
}

bool runAtomId(const char *id, int16_t waitOverride) {
  const int8_t ix = findAtom(id);
  if (ix < 0) {
    Serial.printf("DESP AGENDA unknown atom %s\n", id ? id : "?");
    return false;
  }
  const Atom &a = kAtoms[ix];
  if (a.verb != Verb::GoRoom) {
    const DespRoom need = spotRoom(a.spot);
    if (roomViewGet() != need) return ensureRoom(need);
  }
  if (!verbAllows(a.verb, a.spot)) return false;
  agentSetHandProp(a.prop);
  // waitOverride: aynı atom dwell süresince tek Wait (gir-çık kesikliğini azaltır)
  int16_t waitMs = a.waitMs;
  if (waitOverride > waitMs) waitMs = waitOverride;
  if (!executeVerb(a.verb, a.spot, waitMs, a.label)) return false;
  s.label = a.label;
  return true;
}

bool runInterruptStep() {
  const DespRoom room = roomViewGet();
  switch (s.ix) {
    case IxMode::BathGo:
      if (room == DespRoom::Banyo) {
        s.ix = IxMode::BathToilet;
        return runAtomId("tuvalet");
      }
      if (room == DespRoom::Hol) return runAtomId("banyoya");
      return runAtomId(holExitId());
    case IxMode::BathToilet:
      s.ix = IxMode::BathWash;
      return runAtomId("yika");
    case IxMode::BathWash:
      s.ix = IxMode::BathLeave;
      return runAtomId("hol_b");
    case IxMode::BathLeave:
      s.ix = IxMode::None;
      s.holdUntilMs = 0;
      Serial.println("DESP AGENDA interrupt bath done → resume");
      return false;
    case IxMode::Eat:
      if (room == DespRoom::Salon) {
        s.ix = IxMode::None;
        s.holdUntilMs = 0;
        Serial.println("DESP AGENDA interrupt eat done → resume");
        return runAtomId("ye_masa");
      }
      if (room == DespRoom::Hol) return runAtomId("salona");
      return runAtomId(holExitId());
    default:
      return false;
  }
}

void pickBlockAtom(const DynBlock &b, uint32_t now) {
  // Hub SSOT: atoms[0] = primary_atom; [1..] = accent süs. Rastgele primary yok.
  if (b.atomN == 0) return;
  if (s.holdUntilMs == 0 || (int32_t)(now - s.holdUntilMs) >= 0) {
    uint8_t nextIdx = 0;  // primary
    if (b.atomN > 1 && s.atomIdx == 0) {
      // Primary dwell bitti → ara sıra tek accent turu
      if ((esp_random() % 5) == 0) {
        nextIdx = (uint8_t)(1 + (esp_random() % (b.atomN - 1)));
      }
    } else if (b.atomN > 1 && s.atomIdx != 0) {
      // Accent bitti → her zaman primary'ye dön
      nextIdx = 0;
    }
    s.atomIdx = nextIdx;
    int8_t chosenIx = findAtom(b.atoms[s.atomIdx]);
    const bool brief =
        chosenIx >= 0 && kAtoms[chosenIx].waitMs <= kBriefWaitMaxMs && s.atomIdx != 0;
    uint32_t dwell = brief ? kBriefDwellMs : kDwellMs;
    s.holdUntilMs = now + dwell;
    Serial.printf("DESP AGENDA dwell %s %lums primary=%s\n", b.atoms[s.atomIdx],
                  (unsigned long)dwell, b.atoms[0]);
  }
  if (s.atomIdx >= b.atomN) s.atomIdx = 0;
}

void enterBlock(int8_t bi, uint32_t now) {
  s.curBlock = bi;
  s.aiLogged = false;
  s.holdUntilMs = 0;
  s.atomIdx = 0;
  if (bi < 0) {
    strncpy(s.intentBuf, "gap", kIntentLen - 1);
    s.ai = AiSlot::None;
    s.label = "ajanda:bos";
    return;
  }
  const DynBlock &b = s.blocks[bi];
  strncpy(s.intentBuf, b.intent, kIntentLen - 1);
  s.ai = b.ai;
  // Dışarı bloğu bitti → (hub away değilse) agent tekrar görünsün
  if (!intentIsOut(b.intent) && !hubDeviceAway()) {
    roomViewSetAway(false, nullptr);
  }
  pickBlockAtom(b, now);
  Serial.printf("DESP AGENDA block %s %u+%umin ai=%s src=%s\n", b.intent,
                (unsigned)b.startMin, (unsigned)b.durMin, aiName(b.ai),
                agendaSource());
}

bool runBlockAtom(uint32_t now) {
  if (s.curBlock < 0) return false;
  const DynBlock &b = s.blocks[s.curBlock];
  if (!s.aiLogged && b.ai != AiSlot::None) {
    s.aiLogged = true;
    Serial.printf("DESP AI slot %s (Session Writer pending — M7)\n",
                  aiName(b.ai));
  }
  if (eventsAnyDoor()) {
    if (roomViewGet() != DespRoom::Hol) return runAtomId(holExitId());
    const bool food = eventsFoodWaiting();
    const bool parcel = eventsParcelWaiting();
    const bool ok = runAtomId("teslimat");
    // Agenda yolu: Take sonrası bayrağı temizle (eski bug: sonsuz teslimat)
    if (ok || roomViewGet() == DespRoom::Hol) {
      if (food) eventsClearFood();
      if (parcel) eventsClearParcel();
      // Hub'a ack heartbeat ile taşınır
      hubDeviceNoteDoorAck(food, parcel);
    }
    return ok;
  }
  if (intentIsOut(b.intent)) {
    // Dışarı: kapıya git → agent kaybolsun; blok bitene kadar boş ev
    if (roomViewAway() || hubDeviceAway()) {
      s.label = b.intent;
      return true;
    }
    if (roomViewGet() != DespRoom::Hol) return runAtomId(holExitId());
    if (b.atomN == 0) {
      roomViewSetAway(true, outPlaceLabel(b));
      return true;
    }
    const bool ok = runAtomId(b.atoms[0]);
    // Kapı eylemi kuyruğa girdiyse Hol'de hemen kaybolma; kuyruk bitsin
    if (roomViewGet() == DespRoom::Hol && actionQueueEmpty()) {
      roomViewSetAway(true, outPlaceLabel(b));
    }
    (void)ok;
    return ok;
  }
  if (intentIsMeal(b.intent)) {
    if (b.atomN == 0) return false;
    return runAtomId(b.atoms[0]);
  }
  pickBlockAtom(b, now);
  if (b.atomN == 0) return false;
  // Kalan dwell kadar bekle: duş/oturma her 7 sn'de yeniden başlamasın (wrap-safe)
  int16_t waitOver = 0;
  if (s.holdUntilMs != 0 && (int32_t)(s.holdUntilMs - now) > 0) {
    const uint32_t rem = s.holdUntilMs - now;
    if (rem >= 5000UL) {
      waitOver = (int16_t)((rem > 30000UL) ? 30000UL : rem);
    }
  }
  return runAtomId(b.atoms[s.atomIdx % b.atomN], waitOver);
}

void rxAbort(const char *reason) {
  s.rxActive = false;
  s.rxN = 0;
  s.rxExpect = 0;
  Serial.printf("DESP AGENDA_RX err %s\n", reason);
}

bool parseBlockLine(char *line) {
  // #AGN B start dur ai intent a,b,c
  char *tok = strtok(line, " ");
  if (!tok || strcmp(tok, "#AGN") != 0) return false;
  tok = strtok(nullptr, " ");
  if (!tok || strcmp(tok, "B") != 0) return false;

  tok = strtok(nullptr, " ");
  if (!tok) return false;
  const int start = atoi(tok);
  tok = strtok(nullptr, " ");
  if (!tok) return false;
  const int dur = atoi(tok);
  tok = strtok(nullptr, " ");
  if (!tok) return false;
  const AiSlot ai = parseAi(tok);
  tok = strtok(nullptr, " ");
  if (!tok) return false;
  const char *intent = tok;
  tok = strtok(nullptr, " ");
  if (!tok) return false;
  char *atomList = tok;

  if (start < 0 || start > 1439 || !durationOk(intent, dur)) return false;
  if (strlen(intent) >= kIntentLen) return false;
  if (s.rxN >= s.rxExpect || s.rxN >= kMaxBlocks) return false;

  DynBlock &d = s.rx[s.rxN];
  memset(&d, 0, sizeof(d));
  d.startMin = (uint16_t)start;
  d.durMin = (uint16_t)dur;
  d.ai = ai;
  strncpy(d.intent, intent, kIntentLen - 1);

  char *save = nullptr;
  char *a = strtok_r(atomList, ",", &save);
  while (a && d.atomN < kMaxAtomsPer) {
    if (findAtom(a) < 0) {
      Serial.printf("DESP AGENDA_RX err unknown_atom %s\n", a);
      return false;
    }
    strncpy(d.atoms[d.atomN], a, kIdLen - 1);
    d.atomN++;
    a = strtok_r(nullptr, ",", &save);
  }
  if (d.atomN == 0) return false;
  s.rxN++;
  Serial.printf("DESP AGENDA_RX block i=%u ok\n", (unsigned)(s.rxN - 1));
  return true;
}

void handleAgnLine(char *line) {
  if (!strncmp(line, "#AGN BEGIN ", 11)) {
    const int n = atoi(line + 11);
    if (n < 1 || n > kMaxBlocks) {
      rxAbort("bad_count");
      return;
    }
    s.rxActive = true;
    s.rxN = 0;
    s.rxExpect = (uint8_t)n;
    Serial.printf("DESP AGENDA_RX begin n=%u\n", (unsigned)n);
    return;
  }
  if (!strcmp(line, "#AGN CLEAR")) {
    clearToEmpty("wire");
    return;
  }
  if (!strcmp(line, "#AGN END")) {
    if (!s.rxActive) {
      Serial.println("DESP AGENDA_RX err no_begin");
      return;
    }
    if (s.rxN != s.rxExpect) {
      rxAbort("count_mismatch");
      return;
    }
    memcpy(s.blocks, s.rx, sizeof(DynBlock) * s.rxN);
    s.blockN = s.rxN;
    s.usePush = true;
    s.rxActive = false;
    s.curBlock = -2;
    s.ix = IxMode::None;
    s.holdUntilMs = 0;
    Serial.printf("DESP AGENDA_RX ok source=push blocks=%u\n",
                  (unsigned)s.blockN);
    return;
  }
  if (!strncmp(line, "#AGN B ", 7)) {
    if (!s.rxActive) {
      Serial.println("DESP AGENDA_RX err no_begin");
      return;
    }
    char tmp[160];
    strncpy(tmp, line, sizeof(tmp) - 1);
    tmp[sizeof(tmp) - 1] = 0;
    if (!parseBlockLine(tmp)) {
      if (s.rxActive) rxAbort("bad_block");
    }
    return;
  }
}

bool applyHubAgendaObject(JsonObjectConst agenda) {
  if (agenda.isNull()) return false;
  JsonArrayConst blocks = agenda["blocks"].as<JsonArrayConst>();
  if (blocks.isNull() || blocks.size() == 0) return false;

  static DynBlock tmp[kMaxBlocks];
  uint8_t n = 0;
  uint32_t fp = 2166136261u;

  for (JsonObjectConst bl : blocks) {
    if (n >= kMaxBlocks) break;
    int start = bl["start_min"] | -1;
    int dur = bl["dur_min"] | bl["duration_min"] | -1;
    const char *intent = bl["intent"] | "block";
    if (strlen(intent) >= kIntentLen) intent = "block";
    if (start < 0 || start > 1439 || !durationOk(intent, dur)) continue;
    const char *place = bl["place"] | "";
    if (strlen(place) >= sizeof(tmp[0].place)) place = "";
    const char *aiStr = bl["ai"] | "none";
    AiSlot ai = parseAi(aiStr);

    DynBlock &d = tmp[n];
    memset(&d, 0, sizeof(d));
    d.startMin = (uint16_t)start;
    d.durMin = (uint16_t)dur;
    d.ai = ai;
    strncpy(d.intent, intent, kIntentLen - 1);
    strncpy(d.place, place, sizeof(d.place) - 1);

    JsonArrayConst atoms = bl["atoms"].as<JsonArrayConst>();
    if (!atoms.isNull()) {
      for (JsonVariantConst v : atoms) {
        if (d.atomN >= kMaxAtomsPer) break;
        const char *a = v.as<const char *>();
        if (!a || !a[0] || findAtom(a) < 0) continue;
        strncpy(d.atoms[d.atomN], a, kIdLen - 1);
        d.atomN++;
      }
    }
    if (d.atomN == 0) continue;
    fp ^= ((uint32_t)d.startMin << 16) ^ d.durMin ^ ((uint32_t)d.ai << 8) ^ (uint32_t)d.atomN;
    for (const char *p = d.intent; *p; p++) fp = (fp * 16777619u) ^ (uint8_t)*p;
    for (const char *p = d.place; *p; p++) fp = (fp * 16777619u) ^ (uint8_t)*p;
    for (uint8_t i = 0; i < d.atomN; i++) {
      for (const char *p = d.atoms[i]; *p; p++) fp = (fp * 16777619u) ^ (uint8_t)*p;
    }
    n++;
  }
  if (n == 0) return false;

  if (s.usePush && s.hubFp == fp && s.blockN == n) return true;

  // Kayan pencere (16 blok) güncellenirken şu an süren blok yeni dizide de varsa
  // indeksini eşle ve dwell'i sıfırlama (her blok geçişinde animasyon kesilmesin).
  int8_t matchedBlock = -2;
  if (s.curBlock >= 0 && s.curBlock < (int8_t)s.blockN) {
    const DynBlock &cur = s.blocks[s.curBlock];
    for (uint8_t i = 0; i < n; i++) {
      if (tmp[i].startMin == cur.startMin && !strcmp(tmp[i].intent, cur.intent)) {
        matchedBlock = (int8_t)i;
        break;
      }
    }
  }

  memcpy(s.blocks, tmp, sizeof(DynBlock) * n);
  s.blockN = n;
  s.usePush = true;
  s.fromNvs = false;
  s.rxActive = false;
  if (matchedBlock >= 0) {
    s.curBlock = matchedBlock;
  } else {
    s.curBlock = -2;
    s.ix = IxMode::None;
    s.holdUntilMs = 0;
  }
  s.hubFp = fp;
  if (saveAgendaNvs()) s.nvsHasPlan = true;
  Serial.printf("DESP AGENDA hub push blocks=%u fp=%08lx\n", (unsigned)n,
                (unsigned long)fp);
  return true;
}

}  // namespace

void agendaOnWireLine(char *line) {
  if (!line || !line[0]) return;
  if (!strncmp(line, "#AGN", 4)) handleAgnLine(line);
}

bool agendaApplyHubJson(JsonObjectConst agenda) {
  return applyHubAgendaObject(agenda);
}

void agendaSetHubDay(const char *day) {
  if (!day || !day[0]) return;
  strncpy(s_hubDay, day, sizeof(s_hubDay) - 1);
  s_hubDay[sizeof(s_hubDay) - 1] = '\0';
}

void agendaClearFromHub() {
  // Zaten boş ve NVS temizse her 4 sn sync'te flash'a tekrar yazma (wear-out koruması)
  if (s.blockN == 0 && !s.fromNvs && !s.nvsHasPlan) return;
  clearToEmpty("hub_null");
  clearAgendaNvs();
  s.nvsHasPlan = false;
  Serial.println("DESP AGENDA cleared from hub (null/empty)");
}

void agendaRequestBathFromHub() {
  if (s.ix != IxMode::None) return;
  s.ix = IxMode::BathGo;
  Serial.println("DESP AGENDA interrupt → bath (hub bladder_hard)");
}

void agendaRequestEatFromHub() {
  if (s.ix != IxMode::None) return;
  s.ix = IxMode::Eat;
  Serial.println("DESP AGENDA interrupt → eat (hub hunger_hard)");
}

void agendaAckDoorTake(bool food, bool parcel) {
  if (food) eventsClearFood();
  if (parcel) eventsClearParcel();
}

void agendaLoadLastOrEmpty() {
  clearToEmpty("boot");
}

bool agendaHasPlan() { return s.blockN > 0; }

void agendaBegin() {
  memset(&s, 0, sizeof(s));
  s.on = true;
  // Boot: NVS son planı yükleme — hub sync gelene kadar boş pozisyon
  clearToEmpty("boot");
  s.curBlock = -2;
  s.label = "ajanda:bos";
  strncpy(s.intentBuf, "-", kIntentLen - 1);
  s.ai = AiSlot::None;
  s.idleSince = millis();
  Serial.printf("DESP AGENDA begin blocks=%u src=%s\n", (unsigned)s.blockN,
                agendaSource());
}

void agendaUpdate() {
  if (!s.on) return;
  const uint32_t now = millis();
  const bool busy = !actionQueueEmpty();
  if (busy) {
    s.wasBusy = true;
    return;
  }
  if (s.wasBusy) {
    s.wasBusy = false;
    s.idleSince = now;
    return;
  }
  // Süreğen iş pozundayken (duş/oturma/…) uzun boşluk kesiklik gibi görünür
  {
    const AgentPose p = agentGet().pose;
    const bool busyPose =
        p == AgentPose::SitFront || p == AgentPose::SitCompact ||
        p == AgentPose::SitSide || p == AgentPose::SitEatFront ||
        p == AgentPose::SitEatSide || p == AgentPose::Lie ||
        p == AgentPose::Use || p == AgentPose::Wash ||
        p == AgentPose::Shower || p == AgentPose::Look;
    const uint32_t gap = busyPose ? 200UL : 1100UL;
    if ((now - s.idleSince) < gap) return;
  }

  const uint16_t gmin = gameClockMinutes();

  // Interrupt yalnız hub body_events (agendaRequestBath/EatFromHub).
  if (s.ix != IxMode::None) {
    runInterruptStep();
    s.idleSince = now;
    return;
  }

  const int8_t bi = blockAt(gmin);
  if (bi != s.curBlock) enterBlock(bi, now);

  if (bi < 0) {
    s.label = "ajanda:bos";
    if (!hubDeviceAway()) roomViewSetAway(false, nullptr);
    s.idleSince = now;
    return;
  }

  runBlockAtom(now);
  s.idleSince = now;
}

bool agendaEnabled() { return s.on; }

void agendaSetEnabled(bool on) { s.on = on; }

const char *agendaLastLabel() { return s.label ? s.label : "ajanda:?"; }

const char *agendaIntent() { return s.intentBuf; }

const char *agendaAiSlot() { return aiName(s.ai); }

const char *agendaSource() {
  if (s.blockN == 0) return "empty";
  if (s.fromNvs) return "nvs";
  return s.usePush ? "push" : "empty";
}

void agendaWalkTowardRoom(uint8_t room) {
  if (room >= (uint8_t)DespRoom::Count) return;
  if (!actionQueueEmpty()) return;
  ensureRoom(static_cast<DespRoom>(room));
}
