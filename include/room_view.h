#pragma once

#include <Arduino.h>

#include "room_bitmaps.h"

// Tek OLED — oda bitmap + agent (K1). DeadFloor / isim bekler.
bool roomViewBegin();
void roomViewUpdate();
uint32_t roomViewFrames();  // teşhis: çizilen toplam kare sayısı

DespRoom roomViewGet();
void roomViewSet(DespRoom room);
void roomViewNext();  // Yatak→Salon→Banyo→Hol→…

void roomViewSetDeadFloor(bool on);
bool roomViewDeadFloor();
void roomViewSetEndLife(bool on);
bool roomViewEndLife();
void roomViewSetPendingName(bool on);
bool roomViewPendingName();
/** Dışarıda: agent çizilmez; boş oda + yer etiketi. */
void roomViewSetAway(bool on, const char *place);
bool roomViewAway();
void roomViewSetPortal(const char *ssid, const char *pass, const char *notice = nullptr);
void roomViewSetPortalRadio(bool radioOn);  // SoftAP yayın açık/kapalı (OLED satırı)
void roomViewClearPortal();
void roomViewSetSetupCode(const char *host, const char *code);
void roomViewSetUpdating(bool on);
