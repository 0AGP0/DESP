#pragma once

#include <Arduino.h>
#include <ArduinoJson.h>

// AgendaPlayer (M4) + serial load (M12 USB).
// Girdi: hub /sync JSON veya NVS son onaylı plan. Arketip şablon yok (K10).
// SSOT atom id: data/catalog_v1.json

void agendaBegin();
void agendaUpdate();
void agendaOnWireLine(char *line);  // #AGN — wire_rx demux
// Hub device_sync agenda → push + NVS (K10 son onaylı plan)
bool agendaApplyHubJson(JsonObjectConst agenda);
// Hub agenda null/boş → RAM temizle (bayat plan yasak)
void agendaClearFromHub();
// Hub M5: mesane/açlık sert → interrupt (yalnız body_events)
void agendaRequestBathFromHub();
void agendaRequestEatFromHub();
// K10: boş pozisyon; NVS'ten son planı yüklemeyi dene
void agendaLoadLastOrEmpty();
bool agendaHasPlan();
void agendaAckDoorTake(bool food, bool parcel);

bool agendaEnabled();
void agendaSetEnabled(bool on);

const char *agendaLastLabel();
const char *agendaIntent();
const char *agendaAiSlot();
const char *agendaSource();  // "empty" | "push" | "nvs"
