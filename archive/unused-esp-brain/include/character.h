#pragma once

#include <Arduino.h>
#include <stdint.h>

// Kalıcı agent kimliği + trait'ler. Her cihaz farklı Desp.
// Day Director / örnek ajanda seçimi bunun üstüne oturur.

enum class Archetype : uint8_t {
  NightOwl = 0,
  DeskBee = 1,
  Socialite = 2,
};

struct CharacterTraits {
  float lazy;
  float social;
  float spender;
  float risk;
  float chronotype;  // 0 erken, 1 gece kuşu
  float metabolism;
};

struct Character {
  char agentId[24];
  char name[20];
  char blurb[96];
  Archetype archetype;
  CharacterTraits traits;
};

void characterBegin();  // NVS load veya ilk doğum
const Character &characterGet();
const char *characterArchetypeName(Archetype a);
