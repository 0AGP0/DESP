#include "character.h"

#include <Preferences.h>
#include <esp_random.h>
#include <stdio.h>
#include <string.h>

namespace {

Character s_ch = {};
bool s_ready = false;

const char *kNames[] = {"Desp", "Mira", "Kaan", "Lara", "Ege", "Nila",
                        "Aras", "Sena", "Deniz", "Pelin"};
constexpr uint8_t kNamesN = sizeof(kNames) / sizeof(kNames[0]);

float clamp01(float v) {
  if (v < 0.f) return 0.f;
  if (v > 1.f) return 1.f;
  return v;
}

float rand01() { return (esp_random() % 1001) / 1000.0f; }

Archetype pickArchetype(const CharacterTraits &t) {
  // Basit önyargı: gece / sosyal / masa
  if (t.chronotype >= 0.62f && t.lazy >= 0.45f) return Archetype::NightOwl;
  if (t.social >= 0.62f) return Archetype::Socialite;
  return Archetype::DeskBee;
}

void fillBlurb(Character &c) {
  switch (c.archetype) {
    case Archetype::NightOwl:
      snprintf(c.blurb, sizeof(c.blurb),
               "Geceleri acilir, sabahlari yavas. Ekran + dizi.");
      break;
    case Archetype::Socialite:
      snprintf(c.blurb, sizeof(c.blurb),
               "Mesajlar bitmez. Kanepe ve telefon merkez.");
      break;
    default:
      snprintf(c.blurb, sizeof(c.blurb),
               "Masa + ders. Duzenli ogun, az daginiklik.");
      break;
  }
}

void birth(Character &c) {
  memset(&c, 0, sizeof(c));
  const uint32_t r = esp_random();
  snprintf(c.agentId, sizeof(c.agentId), "desp-%08lx",
           (unsigned long)(r ^ (r >> 16)));
  strncpy(c.name, kNames[r % kNamesN], sizeof(c.name) - 1);
  c.traits.lazy = clamp01(rand01());
  c.traits.social = clamp01(rand01());
  c.traits.spender = clamp01(rand01());
  c.traits.risk = clamp01(rand01());
  c.traits.chronotype = clamp01(rand01());
  c.traits.metabolism = 0.55f + rand01() * 0.9f;
  c.archetype = pickArchetype(c.traits);
  fillBlurb(c);
}

void save(const Character &c) {
  Preferences prefs;
  if (!prefs.begin("desp_chr", false)) return;
  prefs.putString("id", c.agentId);
  prefs.putString("name", c.name);
  prefs.putString("blurb", c.blurb);
  prefs.putUChar("arch", (uint8_t)c.archetype);
  prefs.putUChar("tl", (uint8_t)(c.traits.lazy * 100));
  prefs.putUChar("ts", (uint8_t)(c.traits.social * 100));
  prefs.putUChar("tsp", (uint8_t)(c.traits.spender * 100));
  prefs.putUChar("tr", (uint8_t)(c.traits.risk * 100));
  prefs.putUChar("tc", (uint8_t)(c.traits.chronotype * 100));
  prefs.putUChar("tm", (uint8_t)(c.traits.metabolism * 100));
  prefs.end();
}

bool load(Character &c) {
  Preferences prefs;
  if (!prefs.begin("desp_chr", true)) return false;
  String id = prefs.getString("id", "");
  if (id.length() < 4) {
    prefs.end();
    return false;
  }
  memset(&c, 0, sizeof(c));
  strncpy(c.agentId, id.c_str(), sizeof(c.agentId) - 1);
  String nm = prefs.getString("name", "Desp");
  strncpy(c.name, nm.c_str(), sizeof(c.name) - 1);
  String bl = prefs.getString("blurb", "");
  strncpy(c.blurb, bl.c_str(), sizeof(c.blurb) - 1);
  c.archetype = (Archetype)prefs.getUChar("arch", (uint8_t)Archetype::DeskBee);
  c.traits.lazy = prefs.getUChar("tl", 50) / 100.f;
  c.traits.social = prefs.getUChar("ts", 50) / 100.f;
  c.traits.spender = prefs.getUChar("tsp", 50) / 100.f;
  c.traits.risk = prefs.getUChar("tr", 50) / 100.f;
  c.traits.chronotype = prefs.getUChar("tc", 50) / 100.f;
  c.traits.metabolism = prefs.getUChar("tm", 100) / 100.f;
  if (c.traits.metabolism < 0.5f) c.traits.metabolism = 0.5f;
  if (c.traits.metabolism > 1.5f) c.traits.metabolism = 1.5f;
  if (c.blurb[0] == '\0') fillBlurb(c);
  prefs.end();
  return true;
}

}  // namespace

const char *characterArchetypeName(Archetype a) {
  switch (a) {
    case Archetype::NightOwl:
      return "night_owl";
    case Archetype::Socialite:
      return "socialite";
    default:
      return "desk_bee";
  }
}

void characterBegin() {
  if (load(s_ch)) {
    Serial.printf("DESP CHAR load %s (%s) arch=%s\n", s_ch.name, s_ch.agentId,
                  characterArchetypeName(s_ch.archetype));
  } else {
    birth(s_ch);
    save(s_ch);
    Serial.printf("DESP CHAR birth %s (%s) arch=%s\n", s_ch.name, s_ch.agentId,
                  characterArchetypeName(s_ch.archetype));
  }
  Serial.printf(
      "DESP CHAR traits lazy=%.2f social=%.2f spend=%.2f risk=%.2f chrono=%.2f "
      "meta=%.2f\n",
      s_ch.traits.lazy, s_ch.traits.social, s_ch.traits.spender,
      s_ch.traits.risk, s_ch.traits.chronotype, s_ch.traits.metabolism);
  Serial.printf("DESP CHAR blurb: %s\n", s_ch.blurb);
  s_ready = true;
}

const Character &characterGet() { return s_ch; }
