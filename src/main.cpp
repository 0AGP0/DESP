#include <Arduino.h>
#include <Preferences.h>
#include <esp_chip_info.h>
#include <esp_flash.h>
#include <esp_mac.h>
#include <WiFi.h>
#include <esp_system.h>
#include <esp_task_wdt.h>
#include <string.h>

#include "action_queue.h"
#include "agenda.h"
#include "agent_anim.h"
#include "events.h"
#include "game_clock.h"
#include "hub_device.h"
#include "ota_update.h"
#include "room_view.h"
#include "session.h"
#include "wire_rx.h"

#if !defined(DESP_BOARD_C3)
#include "device_mac.h"
static const char *NVS_NS = "desp";
static const char *NVS_MAC_KEY = "base_mac";
#endif

static bool isMacAllZero(const uint8_t mac[6]) {
  for (int i = 0; i < 6; i++) {
    if (mac[i] != 0) return false;
  }
  return true;
}

static void printMac(const char *label, const uint8_t mac[6]) {
  Serial.printf("%s: %02X:%02X:%02X:%02X:%02X:%02X\n", label, mac[0], mac[1],
                mac[2], mac[3], mac[4], mac[5]);
}

#if !defined(DESP_BOARD_C3)
static bool loadOrProvisionBaseMac(uint8_t out[6]) {
  Preferences prefs;
  if (!prefs.begin(NVS_NS, false)) {
    Serial.println("ERROR: NVS begin failed");
    return false;
  }
  size_t got = prefs.getBytes(NVS_MAC_KEY, out, 6);
  if (got == 6 && !isMacAllZero(out)) {
    Serial.println("Base MAC source: NVS (persistent)");
    printMac("NVS MAC", out);
    prefs.end();
    return true;
  }
  memcpy(out, DESP_BASE_MAC, 6);
  Serial.println("Base MAC source: secrets/device_mac.h (first provision)");
  printMac("Provision MAC", out);
  size_t written = prefs.putBytes(NVS_MAC_KEY, out, 6);
  prefs.end();
  return written == 6;
}
#endif

static bool setupIdentity() {
  Serial.println("----- DESP MAC / IDENTITY -----");
  uint8_t factoryMac[6] = {0};
  esp_err_t factoryErr = esp_efuse_mac_get_default(factoryMac);
  Serial.printf("Factory eFuse MAC esp_err_t: %d (%s)\n", (int)factoryErr,
                esp_err_to_name(factoryErr));
  printMac("Factory eFuse MAC", factoryMac);

#if defined(DESP_BOARD_C3)
  // C3: gercek fabrika MAC kullan (WROOM bos eFuse hack'i yok)
  if (isMacAllZero(factoryMac)) {
    Serial.println("FATAL: C3 factory MAC empty");
    return false;
  }
#else
  if (isMacAllZero(factoryMac)) {
    Serial.println("NOTE: Factory MAC all zeros — software base MAC");
    uint8_t baseMac[6] = {0};
    if (!loadOrProvisionBaseMac(baseMac)) return false;
    if (esp_base_mac_addr_set(baseMac) != ESP_OK) return false;
  }
#endif

  uint8_t staMac[6] = {0};
  esp_err_t readErr = esp_read_mac(staMac, ESP_MAC_WIFI_STA);
  printMac("Effective STA MAC", staMac);
  Serial.println("-------------------------------");
  return readErr == ESP_OK && !isMacAllZero(staMac);
}

static void printSystemInfo() {
  esp_chip_info_t chipInfo;
  esp_chip_info(&chipInfo);
  uint32_t flashSize = 0;
  if (esp_flash_get_size(NULL, &flashSize) != ESP_OK) flashSize = 0;
  Serial.println("----- DESP CHIP INFO -----");
#if defined(DESP_BOARD_C3)
  Serial.printf("Chip model   : ESP32-C3 rev %d, cores %d\n", chipInfo.revision,
                chipInfo.cores);
#else
  Serial.printf("Chip model   : ESP32 rev %d, cores %d\n", chipInfo.revision,
                chipInfo.cores);
#endif
  Serial.printf("Flash size   : %lu bytes\n", (unsigned long)flashSize);
  Serial.printf("Free heap    : %lu bytes\n", (unsigned long)ESP.getFreeHeap());
  Serial.println("--------------------------");
}

void boardBlueLedOff() {
  // SuperMini: mavi LED GPIO8, aktif LOW → HIGH = sönük. Kırmızı PWR yazılımla yok.
  pinMode(8, OUTPUT);
  digitalWrite(8, HIGH);
}

void setup() {
  Serial.begin(115200);
  // USB CDC: host seri portu okumuyorsa (monitör kapalı, kart tek başına USB'de)
  // her yazım 100 ms × 20 kez bekleyip döngüyü ~2 sn bloklar → animasyon donar.
  // Timeout 0: okuyucu yokken log sessizce düşer, döngü asla beklemez.
  Serial.setTxTimeoutMs(0);
  delay(800);
  boardBlueLedOff();
  // SoftAP + OLED için 160 MHz gerekmez; ısıyı düşür
  setCpuFrequencyMhz(80);
  Serial.println();
  Serial.println("DESP SYSTEM STARTED");
  Serial.println("DESP C3 TEK EKRAN (K1) — body only (K12)");
  Serial.printf("DESP CPU %u MHz (heat)\n", (unsigned)getCpuFrequencyMhz());
  printSystemInfo();

  if (!setupIdentity()) {
    Serial.println("FATAL: identity failed");
  }

  actionQueueBegin();
  agentAnimBegin();
  gameClockBegin();
  gameClockSetTimeScale(1);  // K11 1x
  eventsBegin();
  sessionBegin();
  agendaBegin();

  if (!roomViewBegin()) {
    Serial.println("FATAL: OLED init failed");
  } else {
    Serial.println("DESP: tek OLED Presence");
  }

  hubDeviceBegin();
  otaBegin();
  boardBlueLedOff();  // WiFi init sonrası GPIO8 tekrar
  // Saha dayanıklılığı (USB'siz 7/24): loop() 30 sn donarsa donanım WDT temiz reboot atar
  esp_task_wdt_config_t wdtCfg{};
  wdtCfg.timeout_ms = 30000;
  wdtCfg.idle_core_mask = 0;
  wdtCfg.trigger_panic = true;
  if (esp_task_wdt_reconfigure(&wdtCfg) != ESP_OK) {
    esp_task_wdt_init(&wdtCfg);
  }
  esp_task_wdt_add(nullptr);
  Serial.printf("DESP hub status: %s\n", hubDeviceStatus());
  Serial.println("DESP OLED care: low contrast, sleep/away dim, scene 1px shift");
}

// --- Teşhis telemetrisi: döngü boşlukları + 10 sn'lik DESP perf satırı ---
static uint32_t s_lastIterMs = 0;
static uint32_t s_perfStartMs = 0;
static uint32_t s_perfFrames0 = 0;
static uint32_t s_loopMaxMs = 0;
static uint32_t s_hubMaxMs = 0;
static uint32_t s_stalls = 0;
static uint32_t s_heapMin = 0xFFFFFFFFu;

static void perfReport(uint32_t now) {
  if (s_perfStartMs == 0) {
    s_perfStartMs = now;
    s_perfFrames0 = roomViewFrames();
    return;
  }
  const uint32_t dt = now - s_perfStartMs;
  if (dt < 10000UL) return;
  const uint32_t frames = roomViewFrames();
  const float fps = (float)(frames - s_perfFrames0) * 1000.0f / (float)dt;
  const uint32_t heap = ESP.getFreeHeap();
  if (heap < s_heapMin) s_heapMin = heap;
  const bool up = WiFi.status() == WL_CONNECTED;
  Serial.printf(
      "DESP perf up=%lus fps=%.1f loopMax=%lums hubMax=%lums httpMax=%lums "
      "stalls=%lu heap=%lu heapMin=%lu rssi=%d hub=%s\n",
      (unsigned long)(now / 1000UL), fps, (unsigned long)s_loopMaxMs,
      (unsigned long)s_hubMaxMs, (unsigned long)hubDeviceHttpMaxMs(true),
      (unsigned long)s_stalls, (unsigned long)heap, (unsigned long)s_heapMin,
      up ? (int)WiFi.RSSI() : 0, hubDeviceStatus());
  s_perfStartMs = now;
  s_perfFrames0 = frames;
  s_loopMaxMs = 0;
  s_hubMaxMs = 0;
}

void loop() {
  esp_task_wdt_reset();
  const uint32_t tStart = millis();
  if (s_lastIterMs != 0) {
    const uint32_t gap = tStart - s_lastIterMs;
    if (gap > s_loopMaxMs) s_loopMaxMs = gap;
    if (gap > 250UL) {
      s_stalls++;
      Serial.printf("DESP STALL gap=%lums\n", (unsigned long)gap);
    }
  }
  s_lastIterMs = tStart;

  const uint32_t tHub = millis();
  hubDeviceUpdate();
  otaUpdate();
  const uint32_t hubMs = millis() - tHub;
  if (hubMs > s_hubMaxMs) s_hubMaxMs = hubMs;
  boardBlueLedOff();
  wireRxPoll();
  gameClockUpdate();
  eventsUpdate();
  // K6: DeadFloor / isim / portal / dışarı iken ajanda oda değiştirmesin
  if (!roomViewDeadFloor() && !roomViewPendingName() && !hubDevicePortal() &&
      !roomViewAway()) {
    if (agendaEnabled()) agendaUpdate();
    agentAnimUpdate();
  } else if (!roomViewDeadFloor() && !roomViewPendingName() && !hubDevicePortal() &&
             roomViewAway()) {
    // Dışarıda: ajanda saat ilerlesin (blok bitsin) ama agent animasyonu yok
    if (agendaEnabled()) agendaUpdate();
  }
  roomViewUpdate();
  perfReport(tStart);
  // 7/24 USB: radyo kapalı portal / Presence'da daha uzun yield
  if (hubDevicePortal() && !hubDeviceApRadio())
    delay(80);
  else if (hubDevicePortal())
    delay(40);
  else
    delay(20);
}
