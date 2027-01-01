#include "room_view.h"

#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <SPI.h>

#include "agent_anim.h"
#include "agent_sprites.h"
#include "events.h"
#include "oled_care.h"
#include "pins.h"
#include "spots.h"

namespace {

constexpr int kW = 128;
constexpr int kH = 64;

Adafruit_SSD1306 s_room(kW, kH, &SPI, DESP_OLED_DC, DESP_OLED_RST, DESP_OLED_CS);
bool s_ok = false;
uint8_t s_walkBob = 0;
uint32_t s_lastMs = 0;
uint32_t s_frames = 0;  // teşhis: toplam çizilen kare
DespRoom s_roomId = DespRoom::Hol;
bool s_deadFloor = false;
bool s_endLife = false;
uint8_t s_deadTick = 0;
bool s_pendingName = false;
bool s_away = false;
char s_awayPlace[24] = "";
bool s_updating = false;
bool s_portal = false;
bool s_portalRadio = false;
char s_portalSsid[20] = "";
char s_portalPass[20] = "";
char s_portalNotice[24] = "";
char s_setupHost[24] = "";
char s_setupCode[8] = "";

bool agentPixelOn(const uint8_t *src, int x, int y) {
  if (x < 0 || y < 0 || x >= kAgentW || y >= kAgentH) return false;
  const int byteIndex = y * kAgentRowBytes + (x >> 3);
  const uint8_t bit = 0x80 >> (x & 7);
  return (pgm_read_byte(&src[byteIndex]) & bit) != 0;
}

void blitAgentFrame(Adafruit_SSD1306 &d, int left, int top, const uint8_t *src,
                    bool flip) {
  for (int y = 0; y < kAgentH; y++) {
    for (int x = 0; x < kAgentW; x++) {
      if (!agentPixelOn(src, x, y)) continue;
      const int bx = flip ? (left + (kAgentW - 1 - x)) : (left + x);
      const int by = top + y;
      for (int oy = -1; oy <= 1; oy++) {
        for (int ox = -1; ox <= 1; ox++) {
          const int dx = bx + ox;
          const int dy = by + oy;
          if (dx < 0 || dy < 0 || dx >= kW || dy >= kH) continue;
          d.drawPixel(dx, dy, SSD1306_BLACK);
        }
      }
    }
  }
  for (int y = 0; y < kAgentH; y++) {
    for (int x = 0; x < kAgentW; x++) {
      if (!agentPixelOn(src, x, y)) continue;
      const int dx = flip ? (left + (kAgentW - 1 - x)) : (left + x);
      const int dy = top + y;
      if (dx < 0 || dy < 0 || dx >= kW || dy >= kH) continue;
      d.drawPixel(dx, dy, SSD1306_WHITE);
    }
  }
}

void drawShowerFx(Adafruit_SSD1306 &d, int ox, int oy) {
  // Duş başlığı civarı (banyo bitmap) — karakter yok, su + köpük
  const int hx = spotX(SpotId::Shower) + ox;
  const int hy = 24 + oy;

  for (uint8_t i = 0; i < 14; i++) {
    const int x = hx - 4 + (int)((s_walkBob * 3 + i * 5) % 16);
    const int y = hy + (int)((s_walkBob * 2 + i * 7) % 28);
    if (x < 0 || y < 0 || x >= kW || y >= kH) continue;
    d.drawPixel(x, y, SSD1306_WHITE);
    if (((i + s_walkBob) & 1) && x + 1 < kW) d.drawPixel(x + 1, y, SSD1306_WHITE);
  }

  for (uint8_t i = 0; i < 6; i++) {
    const int x = hx - 6 + (int)((s_walkBob + i * 11) % 18);
    const int y = hy + 8 + (int)((s_walkBob / 2 + i * 6) % 20);
    if (x < 1 || y < 1 || x + 1 >= kW || y + 1 >= kH) continue;
    // küçük köpük (elmas)
    d.drawPixel(x, y - 1, SSD1306_WHITE);
    d.drawPixel(x - 1, y, SSD1306_WHITE);
    d.drawPixel(x + 1, y, SSD1306_WHITE);
    d.drawPixel(x, y + 1, SSD1306_WHITE);
  }
}

void pxW(Adafruit_SSD1306 &d, int x, int y) {
  if (x < 0 || y < 0 || x >= kW || y >= kH) return;
  d.drawPixel(x, y, SSD1306_WHITE);
}

void pxK(Adafruit_SSD1306 &d, int x, int y) {
  if (x < 0 || y < 0 || x >= kW || y >= kH) return;
  d.drawPixel(x, y, SSD1306_BLACK);
}

// Beyaz mobilyada görünsün diye siyah halo + beyaz dolgu
void blob(Adafruit_SSD1306 &d, int x0, int y0, int w, int h) {
  for (int y = y0 - 1; y <= y0 + h; y++)
    for (int x = x0 - 1; x <= x0 + w; x++) pxK(d, x, y);
  for (int y = y0; y < y0 + h; y++)
    for (int x = x0; x < x0 + w; x++) pxW(d, x, y);
}

void drawMaskProp(Adafruit_SSD1306 &d, int left, int top, bool flip, int ox,
                  int oy, const char *const *rows, int h, int w) {
  auto bx = [&](int lx) {
    return flip ? (left + (kAgentW - 1 - lx)) : (left + lx);
  };
  for (int y = 0; y < h; y++) {
    for (int x = 0; x < w; x++) {
      if (rows[y][x] != '#') continue;
      const int dx = bx(ox + x);
      const int dy = top + oy + y;
      for (int hy = -1; hy <= 1; hy++)
        for (int hx = -1; hx <= 1; hx++) pxK(d, dx + hx, dy + hy);
    }
  }
  for (int y = 0; y < h; y++) {
    for (int x = 0; x < w; x++) {
      const int dx = bx(ox + x);
      const int dy = top + oy + y;
      if (rows[y][x] == '#') pxW(d, dx, dy);
      else pxK(d, dx, dy);
    }
  }
}

// El cisimleri — gövdenin DIŞINDA + kontur (yoksa OLED’de kaybolur)
void drawHandProp(Adafruit_SSD1306 &d, const AgentState &a, int left, int top,
                  bool flip) {
  auto sx = [&](int lx) {
    return flip ? (left + (kAgentW - 1 - lx)) : (left + lx);
  };

  if (a.holding) blob(d, sx(16), top + 11, 5, 6);

  HandProp prop = a.prop;
  if (a.pose == AgentPose::Lie || a.clip == AnimClip::Uyu) {
    // Uzanırken telefon/kitap çizilmez; uyku sahnesi boş el ister
    prop = HandProp::None;
  }
  if (prop == HandProp::None) {
    if (a.pose == AgentPose::SitEatFront || a.pose == AgentPose::SitEatSide)
      prop = HandProp::Food;
  }
  const bool acting =
      a.pose != AgentPose::Walk && a.pose != AgentPose::Idle &&
      a.pose != AgentPose::Lie;
  if (acting && a.clip == AnimClip::Kahve) {
    blob(d, sx(15), top + 6, 3, 3);
  }
  if (acting && a.clip == AnimClip::Enstruman) {
    static const char *kG[10] = {
        "..................", "..###.............", ".#####.###........",
        "###.#######.......", "###.####.##.......", "###.##.#.#########",
        "###.####.#########", "###.#######.....##", ".#####.###........",
        "..###.............",
    };
    const int gx = left + 4;
    const int gy = top + 13;
    for (int y = 0; y < 10; y++) {
      for (int x = 0; x < 18; x++) {
        if (kG[y][x] != '#') continue;
        for (int oy = -1; oy <= 1; oy++)
          for (int ox = -1; ox <= 1; ox++) pxK(d, gx + x + ox, gy + y + oy);
      }
    }
    for (int y = 0; y < 10; y++) {
      for (int x = 0; x < 18; x++) {
        if (kG[y][x] == '#') pxW(d, gx + x, gy + y);
      }
    }
  }

  if (prop == HandProp::None) return;

  if (prop == HandProp::Food) {
    const bool side =
        (a.pose == AgentPose::SitEatSide || a.pose == AgentPose::SitSide);
    // sağ el / ağız dışı
    const int fx = sx(side ? 16 : 15);
    const int fy = top + 5 + ((s_walkBob / 14) & 1);
    blob(d, fx, fy, 4, 3);
  } else if (prop == HandProp::Book) {
    static const char *kBookProp[8] = {
        ".##......##.",
        "#.########.#",
        "#.########.#",
        "#.########.#",
        "#.##.##.##.#",
        "####.##.####",
        "..##....##..",
        "....####....",
    };
    drawMaskProp(d, left, top, flip, 4, 13, kBookProp, 8, 12);
  } else if (prop == HandProp::Phone) {
    static const char *kPhoneProp[6] = {
        "####",
        "#..#",
        "#..#",
        "#..#",
        "#..#",
        "####",
    };
    drawMaskProp(d, left, top, flip, 8, 12, kPhoneProp, 6, 4);
  }
}

void drawAgentSide(Adafruit_SSD1306 &d, const AgentState &a, int ox, int oy) {
  if (a.pose == AgentPose::Shower) {
    drawShowerFx(d, ox, oy);
    return;
  }

  const int feet = RoomSpot::kFloorY + oy;
  // önden oturma / yemek: flip yok
  const bool flip =
      (a.pose != AgentPose::SitFront && a.pose != AgentPose::SitCompact &&
       a.pose != AgentPose::SitEatFront && a.pose != AgentPose::SitEatSide &&
       a.pose != AgentPose::Look) &&
      (a.facing < 0);
  int top = feet - kAgentH + 1 - a.yBias;
  if (top < 0) top = 0;

  const uint8_t *src = animClipFrame(AnimClip::Idle, s_walkBob);
  if (a.pose == AgentPose::Walk) {
    src = animClipFrame(AnimClip::Walk, s_walkBob);
  } else if (a.pose == AgentPose::Idle) {
    src = animClipFrame(AnimClip::Idle, s_walkBob);
  } else if (a.pose == AgentPose::Lie) {
    src = animClipFrame(AnimClip::Uyu, s_walkBob);
  } else {
    src = animClipFrame(a.clip, s_walkBob);
  }

  int left = a.x - kAgentW / 2 + ox;
  if (left < 1) left = 1;
  if (left > kW - kAgentW - 1) left = kW - kAgentW - 1;

  blitAgentFrame(d, left, top, src, flip);
  drawHandProp(d, a, left, top, flip);
}

// Kasa montajı 180° ters → tamponu yazılımda döndür (SSD1306 komutu yok).
// 128x64 tampon sayfa-sıralı: tüm diziyi ters çevirip her baytın bitlerini
// çevirmek tam 180° rotasyondur.
uint8_t rev8(uint8_t v) {
  v = static_cast<uint8_t>((v >> 4) | (v << 4));
  v = static_cast<uint8_t>(((v & 0xCC) >> 2) | ((v & 0x33) << 2));
  v = static_cast<uint8_t>(((v & 0xAA) >> 1) | ((v & 0x55) << 1));
  return v;
}

void rotate180(uint8_t *buf, size_t n) {
  for (size_t i = 0, j = n - 1; i < j; i++, j--) {
    const uint8_t a = buf[i];
    buf[i] = rev8(buf[j]);
    buf[j] = rev8(a);
  }
  if (n & 1) buf[n / 2] = rev8(buf[n / 2]);
}

void drawHolDoorHandle(int ox, int oy) {
  // Hol dış kapı: havada duran kapı çerçevesi yok, sol kenarda yalnızca kapı kolu
  s_room.fillRect(0 + ox, 37 + oy, 2, 4, SSD1306_WHITE);
  s_room.drawFastHLine(2 + ox, 38 + oy, 3, SSD1306_WHITE);
}

void drawFrame() {
  const int ox = oledCareShiftX();
  const int oy = oledCareShiftY();
  s_room.clearDisplay();
  s_room.drawBitmap(ox, oy, despRoomBitmap(s_roomId), kW, kH, SSD1306_WHITE);

  if (s_updating) {
    s_room.fillRect(0 + ox, 0 + oy, kW, kH, SSD1306_BLACK);
    s_room.setTextSize(1);
    s_room.setTextColor(SSD1306_WHITE);
    s_room.setCursor(16 + ox, 28 + oy);
    s_room.print("Guncelleniyor");
  } else if (s_portal) {
    s_room.fillRect(0 + ox, 0 + oy, kW, kH, SSD1306_BLACK);
    s_room.setTextSize(1);
    s_room.setTextColor(SSD1306_WHITE);
    s_room.setCursor(4 + ox, 6 + oy);
    s_room.print(s_portalNotice[0] ? s_portalNotice : "DESP Kurulum");
    s_room.setCursor(4 + ox, 20 + oy);
    s_room.print("Wi-Fi agina baglan:");
    s_room.setCursor(4 + ox, 34 + oy);
    s_room.print(s_portalSsid);
    s_room.setCursor(4 + ox, 50 + oy);
    // Radyo kapalıyken ısınmasın diye SoftAP duty-cycle; OLED hâlâ SSID gösterir
    if (!s_portalRadio) {
      s_room.print("Birazdan acilir");
    } else if (s_portalPass[0]) {
      s_room.print(s_portalPass);
    } else {
      s_room.print("(Sifresiz)");
    }
  } else if (s_pendingName) {
    if (s_setupCode[0]) {
      s_room.fillRect(0 + ox, 0 + oy, kW, kH, SSD1306_BLACK);
      s_room.setTextColor(SSD1306_WHITE);
      s_room.setTextSize(1);
      s_room.setCursor(4 + ox, 6 + oy);
      s_room.print(s_setupHost[0] ? s_setupHost : "Siteye gir:");
      s_room.setCursor(4 + ox, 22 + oy);
      s_room.print("Kurulum kodu:");
      s_room.setTextSize(2);
      const int cw = (int)strlen(s_setupCode) * 12;
      int cx = (kW - cw) / 2;
      if (cx < 4) cx = 4;
      s_room.setCursor(cx + ox, 38 + oy);
      s_room.print(s_setupCode);
      s_room.setTextSize(1);
    } else {
      s_room.fillRect(8 + ox, 22 + oy, 112, 20, SSD1306_BLACK);
      s_room.drawRect(8 + ox, 22 + oy, 112, 20, SSD1306_WHITE);
      s_room.setTextSize(1);
      s_room.setTextColor(SSD1306_WHITE);
      s_room.setCursor(18 + ox, 28 + oy);
      s_room.print("Isim bekleniyor");
    }
  } else if (s_deadFloor) {
    // K6: ölüm odasında sahne. crisis_decision = asılı EndLife; diğerleri düşüş.
    if (s_endLife) {
      int left = 40;
      if (s_roomId == DespRoom::Hol || s_roomId == DespRoom::Banyo) left = 54;
      const int top = 6;
      const int cordX = left + 10 + ox;
      for (int y = 0; y <= top; y++) {
        s_room.drawPixel(cordX, y + oy, SSD1306_WHITE);
      }
      s_room.drawPixel(cordX - 1, oy, SSD1306_WHITE);
      s_room.drawPixel(cordX + 1, oy, SSD1306_WHITE);
      blitAgentFrame(s_room, left + ox, top + oy,
                     animClipFrame(AnimClip::Endl, 0), false);
    } else {
      const AnimClipDef &d = animClipDef(AnimClip::Olum);
      const uint8_t intro = 4;
      uint8_t fi = 0;
      if (d.n) {
        if (s_deadTick < intro * d.ticks) {
          fi = (uint8_t)(s_deadTick / d.ticks);
          if (fi >= intro) fi = intro - 1;
        } else {
          fi = (uint8_t)(intro + ((s_deadTick / d.ticks) % (d.n - intro)));
        }
      }
      int left = 36;
      if (s_roomId == DespRoom::Yatak) left = 28;
      else if (s_roomId == DespRoom::Hol) left = 48;
      else if (s_roomId == DespRoom::Banyo) left = 42;
      const int top = RoomSpot::kFloorY - kAgentH + 1;
      blitAgentFrame(s_room, left + ox, top + oy, d.frames + fi * 72, false);
    }
  } else if (s_away) {
    // Dışarıda: ev boş — agent yok; Hol kapı kolu + kısa yer etiketi
    if (s_roomId == DespRoom::Hol) {
      drawHolDoorHandle(ox, oy);
    }
    s_room.fillRect(18 + ox, 22 + oy, 92, 24, SSD1306_BLACK);
    s_room.drawRect(18 + ox, 22 + oy, 92, 24, SSD1306_WHITE);
    s_room.setTextSize(1);
    s_room.setTextColor(SSD1306_WHITE);
    s_room.setCursor(28 + ox, 26 + oy);
    s_room.print("Disarida");
    if (s_awayPlace[0]) {
      s_room.setCursor(28 + ox, 36 + oy);
      s_room.print(s_awayPlace);
    }
  } else {
    drawAgentSide(s_room, agentGet(), ox, oy);
    // Hol: sol duvar kapı kolu + teslimat kutusu (K1)
    if (s_roomId == DespRoom::Hol) {
      drawHolDoorHandle(ox, oy);
      if (eventsAnyDoor()) {
        s_room.fillRect(12 + ox, 44 + oy, 10, 8, SSD1306_WHITE);
        s_room.drawRect(12 + ox, 44 + oy, 10, 8, SSD1306_BLACK);
        s_room.drawLine(12 + ox, 48 + oy, 21 + ox, 48 + oy, SSD1306_BLACK);
      }
    }
  }
  rotate180(s_room.getBuffer(), kW * kH / 8);
  s_room.display();
  s_frames++;
}

}  // namespace

bool roomViewBegin() {
  SPI.begin(DESP_OLED_SCK, -1, DESP_OLED_MOSI, -1);
  if (!s_room.begin(SSD1306_SWITCHCAPVCC)) {
    s_ok = false;
    return false;
  }
  // Donanım 180° komutları (0xA0/0xC0) ekranı boşaltıyordu → kaldırıldı.
  oledCareApplyContrast(s_room);
  s_room.clearDisplay();
  s_room.display();
  s_ok = true;
  s_lastMs = 0;
  s_roomId = DespRoom::Hol;
  s_deadFloor = false;
  s_endLife = false;
  s_deadTick = 0;
  s_pendingName = false;
  s_away = false;
  s_awayPlace[0] = 0;
  s_updating = false;
  s_portal = false;
  s_portalRadio = false;
  s_portalSsid[0] = 0;
  s_portalPass[0] = 0;
  s_portalNotice[0] = 0;
  s_setupHost[0] = 0;
  s_setupCode[0] = 0;
  return true;
}

void roomViewUpdate() {
  if (!s_ok) return;
  oledCareUpdate();
  const bool sleeping = !s_away && agentGet().pose == AgentPose::Lie;
  oledCareSetDim(s_room, s_away || sleeping);
  const uint32_t now = millis();
  // Portal / statik ekranlar nadir çiz; Presence ~20 FPS (akıcı yürüme/idle)
  const uint32_t minFrameMs =
      (s_updating || s_portal || s_pendingName || s_away) ? 2000UL : 50UL;
  if (now - s_lastMs < minFrameMs) return;
  s_lastMs = now;
  s_walkBob++;
  if (s_deadFloor) s_deadTick++;
  drawFrame();
}

uint32_t roomViewFrames() { return s_frames; }

DespRoom roomViewGet() { return s_roomId; }

void roomViewSet(DespRoom room) {
  if (room >= DespRoom::Count) room = DespRoom::Hol;
  if (room != s_roomId) oledCareOnSceneChange();
  s_roomId = room;
}

void roomViewNext() {
  uint8_t n = static_cast<uint8_t>(s_roomId) + 1;
  if (n >= static_cast<uint8_t>(DespRoom::Count)) n = 0;
  oledCareOnSceneChange();
  s_roomId = static_cast<DespRoom>(n);
  static const char *kNames[] = {"Yatak", "Salon", "Banyo", "Hol"};
  Serial.printf("DESP room: %s\n", kNames[n]);
}

void roomViewSetDeadFloor(bool on) {
  if (on && !s_deadFloor) s_deadTick = 0;
  s_deadFloor = on;
  if (!on) {
    s_endLife = false;
    s_deadTick = 0;
  }
  s_lastMs = 0;
}

bool roomViewDeadFloor() { return s_deadFloor; }

void roomViewSetEndLife(bool on) { s_endLife = on; }

bool roomViewEndLife() { return s_endLife; }

void roomViewSetPendingName(bool on) { s_pendingName = on; }

bool roomViewPendingName() { return s_pendingName; }

void roomViewSetAway(bool on, const char *place) {
  const bool was = s_away;
  s_away = on;
  if (on) {
    if (place && place[0]) {
      strncpy(s_awayPlace, place, sizeof(s_awayPlace) - 1);
      s_awayPlace[sizeof(s_awayPlace) - 1] = 0;
    } else {
      s_awayPlace[0] = 0;
    }
  } else {
    s_awayPlace[0] = 0;
  }
  if (was != on) {
    oledCareOnSceneChange();
    s_lastMs = 0;  // hemen çiz
  }
}

bool roomViewAway() { return s_away; }

void roomViewSetPortal(const char *ssid, const char *pass, const char *notice) {
  s_portal = true;
  strncpy(s_portalSsid, ssid ? ssid : "", sizeof(s_portalSsid) - 1);
  s_portalSsid[sizeof(s_portalSsid) - 1] = 0;
  strncpy(s_portalPass, pass ? pass : "", sizeof(s_portalPass) - 1);
  s_portalPass[sizeof(s_portalPass) - 1] = 0;
  strncpy(s_portalNotice, notice ? notice : "", sizeof(s_portalNotice) - 1);
  s_portalNotice[sizeof(s_portalNotice) - 1] = 0;
  s_lastMs = 0;
}

void roomViewSetPortalRadio(bool radioOn) {
  if (s_portalRadio == radioOn) return;
  s_portalRadio = radioOn;
  s_lastMs = 0;  // satırı hemen güncelle
}

void roomViewClearPortal() {
  s_portal = false;
  s_portalRadio = false;
  s_portalSsid[0] = 0;
  s_portalPass[0] = 0;
  s_portalNotice[0] = 0;
}

void roomViewSetSetupCode(const char *host, const char *code) {
  const char *h = host ? host : "";
  const char *c = code ? code : "";
  const bool changed = (strncmp(s_setupHost, h, sizeof(s_setupHost) - 1) != 0) ||
                       (strncmp(s_setupCode, c, sizeof(s_setupCode) - 1) != 0);
  strncpy(s_setupHost, h, sizeof(s_setupHost) - 1);
  s_setupHost[sizeof(s_setupHost) - 1] = 0;
  strncpy(s_setupCode, c, sizeof(s_setupCode) - 1);
  s_setupCode[sizeof(s_setupCode) - 1] = 0;
  if (changed) s_lastMs = 0;
}

void roomViewSetUpdating(bool on) {
  if (s_updating == on) return;
  s_updating = on;
  s_lastMs = 0;
}
