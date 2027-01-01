#include "ota_update.h"

#include <HTTPClient.h>
#include <Update.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <esp_ota_ops.h>
#include <esp_task_wdt.h>
#include <mbedtls/md.h>
#include <stdio.h>
#include <string.h>

#include "hub_device.h"
#include "room_view.h"

#ifndef DESP_FW_VERSION
#define DESP_FW_VERSION "2027.01.01-1"
#endif

namespace {

bool s_pendingVerify = false;
bool s_busy = false;
bool s_haveJob = false;
char s_url[192] = "";
char s_sha256[65] = "";
char s_fw[32] = "";
int s_size = 0;
uint32_t s_failedAt = 0;
uint32_t s_retryDelay = 0;

void setBusy(bool on) {
  s_busy = on;
  roomViewSetUpdating(on);
}

bool hexEq(const char *a, const char *b) {
  if (!a || !b) return false;
  for (int i = 0; i < 64; i++) {
    char ca = a[i];
    char cb = b[i];
    if (ca >= 'A' && ca <= 'F') ca = (char)(ca - 'A' + 'a');
    if (cb >= 'A' && cb <= 'F') cb = (char)(cb - 'A' + 'a');
    if (ca != cb) return false;
    if (ca == 0 || cb == 0) return false;
  }
  return a[64] == 0 && b[64] == 0;
}

void toHex(const uint8_t hash[32], char out[65]) {
  static const char *kHex = "0123456789abcdef";
  for (int i = 0; i < 32; i++) {
    out[i * 2] = kHex[(hash[i] >> 4) & 0xF];
    out[i * 2 + 1] = kHex[hash[i] & 0xF];
  }
  out[64] = 0;
}

bool downloadAndFlash() {
  if (strncmp(s_url, "https://", 8) != 0) return false;
  if (s_size <= 0 || s_sha256[0] == 0) return false;

  WiFiClientSecure client;
  client.setInsecure();
  HTTPClient http;
  http.setFollowRedirects(HTTPC_STRICT_FOLLOW_REDIRECTS);
  http.setConnectTimeout(8000);
  http.setTimeout(15000);
  if (!http.begin(client, s_url)) return false;
  int code = http.GET();
  if (code != 200) {
    http.end();
    return false;
  }
  int contentLen = http.getSize();
  if (contentLen > 0 && contentLen != s_size) {
    http.end();
    return false;
  }
  if (!Update.begin((size_t)s_size)) {
    http.end();
    return false;
  }

  mbedtls_md_context_t ctx;
  mbedtls_md_init(&ctx);
  const mbedtls_md_info_t *info = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
  if (!info || mbedtls_md_setup(&ctx, info, 0) != 0 || mbedtls_md_starts(&ctx) != 0) {
    mbedtls_md_free(&ctx);
    Update.abort();
    http.end();
    return false;
  }

  WiFiClient *stream = http.getStreamPtr();
  uint8_t buf[1024];
  int written = 0;
  uint32_t lastData = millis();
  bool ok = true;
  while (written < s_size) {
    esp_task_wdt_reset();
    size_t avail = stream->available();
    if (avail == 0) {
      if (!http.connected() && written < s_size) {
        ok = false;
        break;
      }
      if (millis() - lastData > 20000UL) {
        ok = false;
        break;
      }
      delay(1);
      continue;
    }
    int n = stream->readBytes(buf, avail > sizeof(buf) ? sizeof(buf) : avail);
    if (n <= 0) continue;
    lastData = millis();
    if (written + n > s_size) {
      ok = false;
      break;
    }
    if (mbedtls_md_update(&ctx, buf, (size_t)n) != 0) {
      ok = false;
      break;
    }
    if (Update.write(buf, (size_t)n) != (size_t)n) {
      ok = false;
      break;
    }
    written += n;
  }

  uint8_t hash[32];
  char hex[65];
  if (ok && written == s_size && mbedtls_md_finish(&ctx, hash) == 0) {
    toHex(hash, hex);
    ok = hexEq(hex, s_sha256);
  } else {
    ok = false;
  }
  mbedtls_md_free(&ctx);
  http.end();

  if (!ok) {
    Update.abort();
    return false;
  }
  if (!Update.end(true)) {
    Update.abort();
    return false;
  }
  return true;
}

}  // namespace

const char *otaFirmwareVersion() { return DESP_FW_VERSION; }

void otaBegin() {
  s_pendingVerify = false;
  const esp_partition_t *running = esp_ota_get_running_partition();
  if (!running) return;
  esp_ota_img_states_t state = ESP_OTA_IMG_UNDEFINED;
  if (esp_ota_get_state_partition(running, &state) == ESP_OK &&
      state == ESP_OTA_IMG_PENDING_VERIFY) {
    s_pendingVerify = true;
    Serial.println("DESP ota: pending verify");
  }
}

void otaConfirmHealthySync() {
  if (!s_pendingVerify) return;
  if (esp_ota_mark_app_valid_cancel_rollback() == ESP_OK) {
    Serial.println("DESP ota: slot confirmed");
  }
  s_pendingVerify = false;
}

void otaOnSync(JsonObjectConst ota) {
  if (hubDevicePortal()) return;
  if (ota.isNull()) return;
  const char *fw = ota["fw"] | "";
  const char *url = ota["url"] | "";
  const char *sha256 = ota["sha256"] | "";
  int size = ota["size"] | 0;
  if (!fw[0] || strcmp(fw, otaFirmwareVersion()) == 0) return;
  if (!url[0] || !sha256[0] || size <= 0) return;
  if (strncmp(url, "https://", 8) != 0) return;
  if (strlen(sha256) != 64 || strlen(url) >= sizeof(s_url) || strlen(fw) >= sizeof(s_fw)) return;
  const esp_partition_t *slot = esp_ota_get_next_update_partition(nullptr);
  if (!slot || static_cast<size_t>(size) > slot->size) return;
  // Yeni sürüm beklemez. Aynı sürümde yeni indirme anahtarını sonraki sync'ten al.
  if (strcmp(fw, s_fw) != 0) s_retryDelay = 0;
  if (millis() - s_failedAt < s_retryDelay) return;
  strncpy(s_fw, fw, sizeof(s_fw) - 1);
  s_fw[sizeof(s_fw) - 1] = 0;
  strncpy(s_url, url, sizeof(s_url) - 1);
  s_url[sizeof(s_url) - 1] = 0;
  strncpy(s_sha256, sha256, sizeof(s_sha256) - 1);
  s_sha256[sizeof(s_sha256) - 1] = 0;
  s_size = size;
  s_haveJob = true;
}

bool otaBusy() { return s_busy; }

void otaUpdate() {
  if (!s_haveJob || s_busy) return;
  if (hubDevicePortal()) {
    s_haveJob = false;
    return;
  }
  if (WiFi.status() != WL_CONNECTED) return;
  s_haveJob = false;
  setBusy(true);
  Serial.printf("DESP ota: download %s\n", s_fw);
  bool ok = downloadAndFlash();
  setBusy(false);
  if (!ok) {
    s_failedAt = millis();
    s_retryDelay = s_retryDelay == 0 ? 60000UL : min(900000UL, 2UL * s_retryDelay);
    Serial.println("DESP ota: failed, keep old slot");
    return;
  }
  Serial.println("DESP ota: reboot");
  delay(200);
  ESP.restart();
}
