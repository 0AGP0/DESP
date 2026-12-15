#include "hud_placeholder.h"

#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <SPI.h>
#include <string.h>

#include "action_queue.h"
#include "agenda.h"
#include "autonomy.h"
#include "character.h"
#include "events.h"
#include "game_clock.h"
#include "interactions.h"
#include "needs.h"
#include "oled_care.h"

namespace {

constexpr int kW = 128;
constexpr int kH = 64;
constexpr int kDc = 16;
constexpr int kCs2 = 17;

Adafruit_SSD1306 s_hud(kW, kH, &SPI, kDc, -1, kCs2);
bool s_ok = false;
uint32_t s_lastMs = 0;

void drawNeed(Adafruit_SSD1306 &d, int x, int y, NeedId id) {
  const uint8_t v = needsGet(id);
  d.setCursor(x, y);
  d.print(needLabel(id));
  const int barX = x + 14;
  const int w = 20;
  const int fill = (int)v * w / 100;
  d.drawRect(barX, y, w, 6, SSD1306_WHITE);
  if (fill > 0) d.fillRect(barX, y, fill, 6, SSD1306_WHITE);
}

}  // namespace

bool hudPlaceholderBegin() {
  if (!s_hud.begin(SSD1306_SWITCHCAPVCC)) {
    s_ok = false;
    return false;
  }
  oledCareApplyContrast(s_hud);
  s_hud.clearDisplay();
  s_hud.display();
  s_ok = true;
  s_lastMs = 0;
  return true;
}

void hudPlaceholderUpdate() {
  if (!s_ok) return;
  const uint32_t now = millis();
  if (now - s_lastMs < 100UL) return;
  s_lastMs = now;

  const int ox = oledCareShiftX();
  const int oy = oledCareShiftY();

  s_hud.clearDisplay();
  s_hud.setTextColor(SSD1306_WHITE);
  s_hud.setTextSize(1);

  char tbuf[8];
  gameClockFormat(tbuf, sizeof(tbuf));
  s_hud.setCursor(ox, oy);
  s_hud.print(characterGet().name);
  s_hud.print(' ');
  s_hud.print(tbuf);

  drawNeed(s_hud, ox, 10 + oy, NeedId::Hunger);
  drawNeed(s_hud, ox + 42, 10 + oy, NeedId::Energy);
  drawNeed(s_hud, ox + 84, 10 + oy, NeedId::Bladder);
  drawNeed(s_hud, ox, 20 + oy, NeedId::Fun);
  drawNeed(s_hud, ox + 42, 20 + oy, NeedId::Hygiene);
  drawNeed(s_hud, ox + 84, 20 + oy, NeedId::Social);

  s_hud.setCursor(ox, 32 + oy);
  const char *ev = eventsStatusLine();
  if (ev) {
    s_hud.print(ev);
  } else if (interactionsDemoActive()) {
    s_hud.print(interactionsStatusLine());
  } else if (agendaEnabled()) {
    // Cihaz = pencere; chat/surf metni web'de (K2). OLED'de balon yok.
    s_hud.print(agendaIntent());
    const char *ai = agendaAiSlot();
    if (ai && strcmp(ai, "none") != 0) {
      s_hud.print(' ');
      s_hud.print(ai);
    }
  } else {
    s_hud.print(autonomyLastLabel());
  }

  s_hud.setCursor(ox, 44 + oy);
  if (agendaEnabled()) {
    s_hud.print(agendaLastLabel());
    s_hud.print(' ');
  }
  s_hud.print(">");
  s_hud.print(actionQueueLabel());

  s_hud.display();
}
