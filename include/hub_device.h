#pragma once

#include <Arduino.h>

// SoftAP kurulum + bind + /sync + heartbeat (K5/K12). Metin yok.

void hubDeviceBegin();
void hubDeviceUpdate();

bool hubDeviceConfigured();   // WiFi + bind tamam
bool hubDevicePendingName();  // claim henüz isim vermedi
bool hubDeviceOnline();
bool hubDeviceAway();         // hub presence=away (son sync)
bool hubDevicePortal();       // SoftAP kurulum UI (radyo kapalı olsa da)
bool hubDeviceApRadio();      // SoftAP RF şu an yayında
const char *hubDeviceStatus();
uint32_t hubDeviceHttpMaxMs(bool reset);  // teşhis: en uzun HTTP (ms)
void hubDeviceSetEndpoint(const char *host, uint16_t port);  // seri #HUB komutu
void hubDeviceSetClaimToken(const char *token);  // seri #CLAIM — claim veya viewer
const char *hubDeviceApSsid();
const char *hubDeviceApPass();  // cihaz etiketindeki şifre (MAC türev)

/** Agenda Take sonrası: bir sonraki heartbeat'te hub'a event_ack. */
void hubDeviceNoteDoorAck(bool foodAck, bool parcelAck);
