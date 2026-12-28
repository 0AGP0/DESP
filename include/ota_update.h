#pragma once

#include <Arduino.h>
#include <ArduinoJson.h>

// Cihaz OTA istemcisi. SoftAP kurulumundayken indirme yok.

void otaBegin();
void otaUpdate();
void otaOnSync(JsonObjectConst ota);
void otaConfirmHealthySync();
bool otaBusy();
const char *otaFirmwareVersion();
