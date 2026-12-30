#pragma once

#include <Arduino.h>
#include <ArduinoJson.h>

// AgendaPlayer (M4) + serial load (M12 USB).
// Girdi: hub /sync JSON. Boot NVS yüklemez. Arketip şablon yok (K10).
// SSOT atom id: data/catalog_v1.json

void agendaBegin();
void agendaUpdate();
void agendaOnWireLine(char *line);  // #AGN — wire_rx demux
// Hub device_sync agenda → push + NVS (plan + game_day)
bool agendaApplyHubJson(JsonObjectConst agenda);
// Hub sync game_day — NVS day anahtarı
void agendaSetHubDay(const char *day);
// Hub agenda null/boş veya gece yarısı → RAM + NVS temizle
void agendaClearFromHub();
// Hub M5: mesane/açlık sert → interrupt (yalnız body_events)
void agendaRequestBathFromHub();
void agendaRequestEatFromHub();
bool agendaInterruptActive();
// Boot: NVS yüklemez; boş pozisyon
void agendaLoadLastOrEmpty();
bool agendaHasPlan();
void agendaAckDoorTake(bool food, bool parcel);

bool agendaEnabled();
void agendaSetEnabled(bool on);

const char *agendaLastLabel();
const char *agendaIntent();
const char *agendaAiSlot();
const char *agendaSource();  // "empty" | "push" | "nvs"
// Hol üzerinden yürüyerek oda iste (ışın yok). Kuyruk doluysa sonraki turda sürer.
void agendaWalkTowardRoom(uint8_t room);
