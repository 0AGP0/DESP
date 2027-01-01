#include "hub_device.h"

#include <ArduinoJson.h>
#include <DNSServer.h>
#include <HTTPClient.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>
#include <esp_mac.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/task.h>
#include <stdio.h>
#include <string.h>

#include "action_queue.h"
#include "agenda.h"
#include "agent_anim.h"
#include "events.h"
#include "game_clock.h"
#include "ota_update.h"
#include "room_bitmaps.h"
#include "room_view.h"
#include "wifi_book.h"

#if __has_include("hub.h")
#include "hub.h"
#endif
#ifndef DESP_HUB_HOST
#define DESP_HUB_HOST "192.168.1.114"
#endif
#ifndef DESP_HUB_PORT
#define DESP_HUB_PORT 8080
#endif
#ifndef DESP_PORTAL_HOST
#define DESP_PORTAL_HOST "desptv.vercel.app"
#endif
#ifndef DESP_PROVISION_KEY
#ifdef DESP_DEVICE_SECRET
#define DESP_PROVISION_KEY DESP_DEVICE_SECRET
#else
#define DESP_PROVISION_KEY ""
#endif
#endif

namespace {

Preferences s_prefs;
WebServer *s_srv = nullptr;
DNSServer *s_dns = nullptr;

char s_wifiSsid[33] = "";
char s_wifiPass[65] = "";
char s_hubHost[64] = "";
uint16_t s_hubPort = 8765;
char s_claimOrView[96] = "";
char s_agentId[48] = "";
char s_deviceSecret[96] = "";
char s_deviceId[24] = "esp-c3";
char s_status[40] = "hub: init";
uint32_t s_httpMaxMs = 0;  // teşhis: pencere içi en uzun HTTP süresi
char s_apSsid[20] = "";
char s_apPass[16] = "";

bool s_bound = false;
bool s_wifiOk = false;
wifibook::Book s_book;
wifibook::Roam s_roam;
wifibook::Outage s_outage;
// Kurulum sayfasından yeni girilen ağ: sunucuya ulaşana kadar adaydır.
wifibook::Net s_candidate;
bool s_hasCandidate = false;
enum class RoamStep : uint8_t { Trying, Scanning, Resting };
RoamStep s_roamStep = RoamStep::Trying;
bool s_roamRound = false;
bool s_linked = false;
uint32_t s_scanStartMs = 0;
uint32_t s_offlineSince = 0;
// Kurulum ekranında arka plan denemesi
enum class PortalStep : uint8_t { Idle, Connecting, Checking };
PortalStep s_portalStep = PortalStep::Idle;
wifibook::Net s_tryList[wifibook::kMaxNets + 1];
int s_tryCount = 0;
int s_tryIdx = 0;
bool s_portalNeedHub = false;
bool s_portalProbeDue = false;
bool s_portalProbeFailed = false;
char s_portalWhy[24] = "";
bool s_pendingName = false;
bool s_hubAway = false;
bool s_portal = false;
bool s_apRadio = false;
bool s_apFirstWindow = true;
bool s_apClientActive = false;
uint32_t s_lastSyncMs = 0;
uint32_t s_lastHbMs = 0;
uint32_t s_lastWifiTryMs = 0;
uint32_t s_apWindowStartMs = 0;
uint32_t s_apCoolUntilMs = 0;
DespRoom s_wantRoom = DespRoom::Hol;
bool s_wantRoomSet = false;
char s_hbPose[12] = "idle";
char s_pendingPose[12] = "";
DespRoom s_pendingPoseRoom = DespRoom::Hol;
bool s_pendingPoseRoomSet = false;
char s_awayLabel[24] = "";
bool s_doorAckFood = false;
bool s_doorAckParcel = false;
const uint32_t kSyncMs = 4000;
const uint32_t kHbMs = 8000;
const uint32_t kWifiRetryMs = 30000;  // STA retry; arada radyo yükü
const uint32_t kFirstWifiFailMs = 25UL * 1000UL;  // Yeni Wi-Fi bilgisi yanlışsa 25 sn'de SoftAP kurtarma
const uint32_t kSoftApReopenMs = 3UL * 60UL * 1000UL;  // 3 dk STA yok → SoftAP kurtarma (yeni eve geçiş hızlı; eski ağ gelince otomatik çıkar)
const uint32_t kPortalWifiProbeMs = 60UL * 1000UL;  // portaldayken kayıtlı Wi-Fi'yi her 60 sn dene
const uint32_t kNetWifiResetMs = 5UL * 60UL * 1000UL;  // Wi-Fi bağlı ama 5 dk 0 HTTP OK → Wi-Fi stack reset
const uint32_t kNetRebootMs = 15UL * 60UL * 1000UL;  // Wi-Fi bağlı ama 15 dk 0 HTTP OK → temiz restart (NVS korunur)
uint32_t s_lastHttpOkMs = 0;
uint32_t s_lastNetResetMs = 0;
// 7/24 USB: SoftAP sürekli yayın = ısınma. Kısa pencere + WIFI_OFF dinlenme (kullanıcı 10 dk beklemez).
const uint32_t kApFirstOnMs = 300UL * 1000UL;  // boot: 5 dk kurulum
const uint32_t kApOnMs = 120UL * 1000UL;       // sonraki: 2 dk
const uint32_t kApOffMs = 120UL * 1000UL;      // 2 dk radyo kapalı (ısı koruma)

void dropHubJob();
bool dispatchHubProbe(bool checkNet);

void refreshDeviceId() {
  uint8_t mac[6] = {0};
  if (esp_read_mac(mac, ESP_MAC_WIFI_STA) == ESP_OK) {
    snprintf(s_deviceId, sizeof(s_deviceId), "esp-%02X%02X%02X", mac[3], mac[4],
             mac[5]);
  }
}

void clearBindAuth() {
  s_bound = false;
  s_agentId[0] = 0;
  s_deviceSecret[0] = 0;
  s_claimOrView[0] = 0;
  if (s_prefs.begin("desp_hub", false)) {
    s_prefs.remove("agent_id");
    s_prefs.remove("dev_secret");
    s_prefs.remove("claim");
    s_prefs.remove("bound");
    s_prefs.end();
  }
}

bool loadNvs() {
  if (!s_prefs.begin("desp_hub", true)) return false;
  s_prefs.getString("wifi_ssid", s_wifiSsid, sizeof(s_wifiSsid));
  s_prefs.getString("wifi_pass", s_wifiPass, sizeof(s_wifiPass));
  s_prefs.getString("hub_host", s_hubHost, sizeof(s_hubHost));
  s_hubPort = (uint16_t)s_prefs.getUShort("hub_port", 8765);
  s_prefs.getString("claim", s_claimOrView, sizeof(s_claimOrView));
  s_prefs.getString("agent_id", s_agentId, sizeof(s_agentId));
  s_prefs.getString("dev_secret", s_deviceSecret, sizeof(s_deviceSecret));
  s_bound = s_agentId[0] && s_deviceSecret[0];
  s_wifiOk = s_prefs.getBool("wifi_ok", s_bound);
  s_book.clear();
  if (s_prefs.getBytesLength("wifi_book") == sizeof(s_book)) {
    s_prefs.getBytes("wifi_book", &s_book, sizeof(s_book));
    if (!s_book.sane()) s_book.clear();
  }
  s_prefs.end();
  // Eski tek ağ kaydı, sunucuya ulaşmışsa deftere alınır. Aday ağ deftere yazılmaz.
  if (s_wifiOk && s_wifiSsid[0]) {
    if (s_book.promote(s_wifiSsid, s_wifiPass) && s_prefs.begin("desp_hub", false)) {
      s_prefs.putBytes("wifi_book", &s_book, sizeof(s_book));
      s_prefs.end();
    }
  } else if (s_wifiSsid[0]) {
    s_candidate = wifibook::makeNet(s_wifiSsid, s_wifiPass);
    s_hasCandidate = true;
  }

  // Firmware üretim hub adresiyle derlendiyse ve NVS eski hub'ta kaldıysa otomatik hizala (Wi-Fi korunur).
  const bool compiledRemote =
      DESP_HUB_HOST[0] != 0 && strcmp(DESP_HUB_HOST, "192.168.1.114") != 0;
  if (compiledRemote && s_wifiSsid[0] &&
      (strcmp(s_hubHost, DESP_HUB_HOST) != 0 || s_hubPort != (uint16_t)DESP_HUB_PORT)) {
    Serial.printf("DESP hub NVS migrate %s:%u -> %s:%u\n", s_hubHost,
                  (unsigned)s_hubPort, DESP_HUB_HOST, (unsigned)DESP_HUB_PORT);
    strncpy(s_hubHost, DESP_HUB_HOST, sizeof(s_hubHost) - 1);
    s_hubHost[sizeof(s_hubHost) - 1] = 0;
    s_hubPort = (uint16_t)DESP_HUB_PORT;
    if (s_prefs.begin("desp_hub", false)) {
      s_prefs.putString("hub_host", s_hubHost);
      s_prefs.putUShort("hub_port", s_hubPort);
      s_prefs.end();
    }
    clearBindAuth();
  }
  return s_wifiSsid[0] && s_hubHost[0];
}

bool multiRoam() { return !s_hasCandidate && s_book.count > 1; }

void useNet(const wifibook::Net &n) {
  wifibook::copyStr(s_wifiSsid, n.ssid, sizeof(s_wifiSsid));
  wifibook::copyStr(s_wifiPass, n.pass, sizeof(s_wifiPass));
}

// Sunucu yanıt verdi: bu ağ artık güvenilir, bir sonraki açılışta ilk o denenir.
void noteHubReached() {
  s_outage.clear();
  const bool bookChanged = s_book.promote(s_wifiSsid, s_wifiPass);
  s_hasCandidate = false;
  if (!bookChanged && s_wifiOk) return;
  s_wifiOk = true;
  s_roam.reset();
  if (!s_prefs.begin("desp_hub", false)) return;
  if (bookChanged) s_prefs.putBytes("wifi_book", &s_book, sizeof(s_book));
  s_prefs.putString("wifi_ssid", s_wifiSsid);
  s_prefs.putString("wifi_pass", s_wifiPass);
  s_prefs.putBool("wifi_ok", true);
  s_prefs.end();
}

void readBookRssi(int found, int *rssi) {
  for (int i = 0; i < wifibook::kMaxNets; i++) rssi[i] = wifibook::kUnseen;
  for (int i = 0; i < found; i++) {
    const int at = s_book.find(WiFi.SSID(i).c_str());
    if (at < 0) continue;
    const int r = WiFi.RSSI(i);
    if (r > rssi[at]) rssi[at] = r;
  }
}

void saveWifiHub(const char *ssid, const char *pass, const char *host,
                 uint16_t port, const char *claim) {
  if (!s_prefs.begin("desp_hub", false)) return;
  s_prefs.putString("wifi_ssid", ssid);
  s_prefs.putString("wifi_pass", pass);
  s_prefs.putString("hub_host", host);
  s_prefs.putUShort("hub_port", port);
  s_prefs.putString("claim", claim);
  s_prefs.putBool("wifi_ok", false);
  s_prefs.end();
  s_wifiOk = false;
  strncpy(s_wifiSsid, ssid, sizeof(s_wifiSsid) - 1);
  s_wifiSsid[sizeof(s_wifiSsid) - 1] = 0;
  strncpy(s_wifiPass, pass, sizeof(s_wifiPass) - 1);
  s_wifiPass[sizeof(s_wifiPass) - 1] = 0;
  strncpy(s_hubHost, host, sizeof(s_hubHost) - 1);
  s_hubHost[sizeof(s_hubHost) - 1] = 0;
  s_hubPort = port;
  strncpy(s_claimOrView, claim, sizeof(s_claimOrView) - 1);
  s_claimOrView[sizeof(s_claimOrView) - 1] = 0;
}

void saveBind(const char *agentId, const char *secret) {
  if (!s_prefs.begin("desp_hub", false)) return;
  s_prefs.putString("agent_id", agentId);
  s_prefs.putString("dev_secret", secret);
  s_prefs.end();
  strncpy(s_agentId, agentId, sizeof(s_agentId) - 1);
  s_agentId[sizeof(s_agentId) - 1] = 0;
  strncpy(s_deviceSecret, secret, sizeof(s_deviceSecret) - 1);
  s_deviceSecret[sizeof(s_deviceSecret) - 1] = 0;
  s_bound = true;
}

void stopPortalServers() {
  if (s_dns) {
    s_dns->stop();
    delete s_dns;
    s_dns = nullptr;
  }
  if (s_srv) {
    s_srv->stop();
    delete s_srv;
    s_srv = nullptr;
  }
}

void pausePortalRadio() {
  stopPortalServers();
  dropHubJob();
  s_portalStep = PortalStep::Idle;
  WiFi.softAPdisconnect(true);
  WiFi.mode(WIFI_OFF);
  delay(20);
  s_apRadio = false;
  s_apCoolUntilMs = millis() + kApOffMs;
  roomViewSetPortalRadio(false);
  snprintf(s_status, sizeof(s_status), "AP dinlen");
  Serial.println("DESP SoftAP WIFI_OFF (heat duty-cycle)");
}

void stopPortal() {
  stopPortalServers();
  WiFi.softAPdisconnect(true);
  WiFi.mode(WIFI_OFF);
  s_apRadio = false;
  s_portal = false;
  roomViewClearPortal();
}

void fillApCreds() {
  refreshDeviceId();
  // Şifresiz kurulum ağı: DESP-AABBCC (MAC son 3 bayt)
  snprintf(s_apSsid, sizeof(s_apSsid), "DESP-%s", s_deviceId + 4);
  s_apPass[0] = 0;
}

void handleCaptiveRedirect() {
  s_srv->sendHeader("Location", "http://192.168.4.1/", true);
  s_srv->send(302, "text/plain", "");
}

void handleScan() {
  int n = WiFi.scanNetworks(false, false);
  // Aynı SSID'leri en güçlü RSSI ile tekilleştir + sırala
  struct Net {
    String ssid;
    int rssi;
    bool open;
    bool saved;
    bool enterprise;
  };
  Net nets[20];
  int count = 0;
  for (int i = 0; i < n && count < 20; ++i) {
    String s = WiFi.SSID(i);
    if (!s.length()) continue;
    int r = WiFi.RSSI(i);
    const wifi_auth_mode_t auth = WiFi.encryptionType(i);
    bool op = (auth == WIFI_AUTH_OPEN);
    const bool ent = auth == WIFI_AUTH_WPA2_ENTERPRISE || auth == WIFI_AUTH_WPA_ENTERPRISE ||
                     auth == WIFI_AUTH_WPA3_ENTERPRISE || auth == WIFI_AUTH_WPA2_WPA3_ENTERPRISE ||
                     auth == WIFI_AUTH_WPA3_ENT_192;
    const bool saved = s_book.find(s.c_str()) >= 0;
    int dup = -1;
    for (int j = 0; j < count; ++j) {
      if (nets[j].ssid == s) {
        dup = j;
        break;
      }
    }
    if (dup >= 0) {
      if (r > nets[dup].rssi) nets[dup].rssi = r;
    } else {
      nets[count++] = {s, r, op, saved, ent};
    }
  }
  WiFi.scanDelete();
  for (int i = 0; i < count; ++i) {
    for (int j = i + 1; j < count; ++j) {
      if (nets[j].rssi > nets[i].rssi) {
        Net tmp = nets[i];
        nets[i] = nets[j];
        nets[j] = tmp;
      }
    }
  }
  JsonDocument doc;
  JsonArray arr = doc.to<JsonArray>();
  for (int i = 0; i < count; ++i) {
    JsonObject o = arr.add<JsonObject>();
    o["ssid"] = nets[i].ssid;
    o["rssi"] = nets[i].rssi;
    o["open"] = nets[i].open;
    o["saved"] = nets[i].saved;
    o["enterprise"] = nets[i].enterprise;
  }
  String out;
  serializeJson(doc, out);
  s_srv->send(200, "application/json; charset=utf-8", out);
}

void handleRoot() {
  String page;
  page.reserve(7200);
  page +=
      "<!doctype html><html lang=tr><head><meta charset=utf-8>"
      "<meta name=viewport content=\"width=device-width,initial-scale=1\">"
      "<title>DESP Kurulum</title><style>"
      "*{box-sizing:border-box}"
      "body{margin:0;font:15px/1.45 -apple-system,system-ui,sans-serif;"
      "background:#0d0e12;color:#f4f1ea;padding:20px 16px 40px}"
      ".wrap{max-width:420px;margin:0 auto}"
      ".top{display:flex;align-items:center;justify-content:space-between;margin-bottom:18px}"
      ".brand{font-size:20px;font-weight:700;letter-spacing:.04em}"
      ".pill{font-size:12px;color:#e8b84a;background:#1d1a12;border:1px solid #4a3b18;"
      "padding:4px 10px;border-radius:999px}"
      ".card{background:#161820;border:1px solid #262936;border-radius:16px;padding:16px;margin-bottom:14px}"
      ".h{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px}"
      ".h b{font-size:14px;color:#d6d9e4}"
      ".btn-sm{background:#232736;color:#d6d9e4;border:1px solid #34394d;border-radius:8px;"
      "padding:5px 10px;font-size:12px;cursor:pointer}"
      ".list{display:flex;flex-direction:column;gap:8px;max-height:240px;overflow:auto}"
      ".net{display:flex;align-items:center;justify-content:space-between;padding:11px 12px;"
      "background:#1d202b;border:1.5px solid #2b2f40;border-radius:12px;cursor:pointer;"
      "transition:.15s;text-align:left;width:100%;color:#f4f1ea;font:inherit}"
      ".net.sel{border-color:#e8b84a;background:#242117}"
      ".net .nm{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:72%}"
      ".meta{display:flex;align-items:center;gap:8px;font-size:12px;color:#98a0b5}"
      ".bars{display:inline-flex;align-items:flex-end;gap:2px;height:12px}"
      ".bars i{display:block;width:3px;border-radius:1px;background:#3a4054}"
      ".bars i.on{background:#e8b84a}"
      "label{display:block;font-size:12px;color:#98a0b5;margin:10px 0 4px}"
      ".pw{position:relative}"
      "input{width:100%;padding:12px 13px;border-radius:10px;border:1.5px solid #2d3142;"
      "background:#101218;color:#f4f1ea;font-size:15px;outline:none}"
      "input:focus{border-color:#e8b84a}"
      ".eye{position:absolute;right:10px;top:50%;transform:translateY(-50%);"
      "background:none;border:0;color:#98a0b5;font-size:13px;cursor:pointer;padding:4px}"
      ".go{width:100%;margin-top:14px;padding:14px;border-radius:12px;border:0;"
      "background:#e8b84a;color:#111;font-size:16px;font-weight:700;cursor:pointer}"
      ".go:disabled{opacity:.45}"
      "details{margin-top:6px;font-size:13px;color:#98a0b5}"
      "summary{cursor:pointer;padding:6px 2px;user-select:none}"
      ".muted{font-size:12px;color:#828aa0;text-align:center;margin-top:8px}"
      "</style></head><body><div class=wrap>"
      "<div class=top><div class=brand>DESP</div><div class=pill>";
  page += s_apSsid;
  page += "</div></div>";
  if (s_portalWhy[0] || s_bound) {
    page += "<div class=card>";
    if (!strcmp(s_portalWhy, "Internet yok")) {
      page += "<b>Bu ag internete cikmiyor.</b> Baska bir Wi-Fi agi sec.";
    } else if (!strcmp(s_portalWhy, "Sunucu yok")) {
      page += "<b>Bu agda DESP sunucusuna ulasilamadi.</b> Baska bir ag dene.";
    } else if (!strcmp(s_portalWhy, "WiFi baglanamadi")) {
      page += "<b>Aga baglanilamadi.</b> Ag adini ve sifreyi kontrol et.";
    }
    if (s_bound) {
      page += s_portalWhy[0] ? "<div class=muted style='text-align:left'>" : "<div>";
      page += "Baglanti kurulunca karakterin kaldigi yerden devam eder.</div>";
    }
    page += "</div>";
  }
  page +=
      "<div class=card><div class=h><b>1. Wi-Fi agini sec</b>"
      "<button type=button class=btn-sm id=rf>Yenile</button></div>"
      "<div class=list id=list><div class=muted>Aglar taraniyor...</div></div>"
      "<div style='margin-top:10px;text-align:right'>"
      "<button type=button class=btn-sm id=man>Baska ag gir</button></div></div>"
      "<form class=card method=POST action=/save id=fm>"
      "<div class=h><b>2. Baglan</b></div>"
      "<div id=ssidWrap style='display:none'><label>Wi-Fi adi</label>"
      "<input name=ssid id=ssid required autocomplete=off></div>"
      "<div id=chosen style='font-size:14px;color:#e8b84a;font-weight:600;margin-bottom:4px'>"
      "Yukaridan Wi-Fi agini sec</div>"
      "<div id=pwWrap><label>Wi-Fi sifresi</label>"
      "<div class=pw><input name=pass id=pass type=password placeholder='Wi-Fi sifresini yaz'>"
      "<button type=button class=eye id=eye>Goster</button></div></div>"
      "<button type=submit class=go id=go disabled>Baglan</button>"
      "<input type=hidden name=host value='";
  page += DESP_HUB_HOST;
  page += "'><input type=hidden name=port value='";
  page += String(DESP_HUB_PORT);
  page +=
      "'></form>";
  if (s_book.count) page += "<div class=muted>DESP son 4 agi hatirlar, aralarinda kendisi gecer.</div>";
  page +=
      "<div class=muted>Yalniz 2.4 GHz Wi-Fi agi desteklenir.</div></div>"
      "<script>"
      "const list=document.getElementById('list'),ssid=document.getElementById('ssid'),"
      "pass=document.getElementById('pass'),go=document.getElementById('go'),"
      "chosen=document.getElementById('chosen'),sw=document.getElementById('ssidWrap'),"
      "pw=document.getElementById('pwWrap');"
      "function bars(r){const lvl=r>-55?4:r>-68?3:r>-78?2:1;let h='<span class=bars>';"
      "for(let i=1;i<=4;i++)h+='<i style=height:'+(i*3)+'px class='+(i<=lvl?'on':'')+'></i>';"
      "return h+'</span>';}"
      "function pick(name,isOpen,saved,el){ssid.value=name;sw.style.display='none';"
      "chosen.textContent='Secilen ag: '+name;go.disabled=false;"
      "pw.style.display=isOpen?'none':'block';pass.value='';"
      "pass.placeholder=saved?'Kayitli sifre kullanilacak':'Wi-Fi sifresini yaz';"
      "document.querySelectorAll('.net').forEach(x=>x.classList.remove('sel'));"
      "if(el)el.classList.add('sel');if(!isOpen&&!saved)pass.focus();}"
      "async function scan(){list.innerHTML='<div class=muted>Taraniyor...</div>';"
      "try{const r=await fetch('/scan');const arr=await r.json();"
      "if(!arr.length){list.innerHTML='<div class=muted>Ag bulunamadi. Yenile veya elle gir.</div>';return;}"
      "list.innerHTML='';arr.forEach(n=>{const b=document.createElement('button');"
      "b.type='button';b.className='net';"
      "const tag=n.enterprise?'Kurumsal':(n.saved?'Kayitli':(n.open?'Acik':'Kilitli'));"
      "b.innerHTML='<span class=nm></span><span class=meta>'+tag+bars(n.rssi)+'</span>';"
      "b.querySelector('.nm').textContent=n.ssid;"
      "b.onclick=()=>{if(n.enterprise){chosen.textContent='Kullanici adi isteyen kurumsal aglar desteklenmiyor';go.disabled=true;return;}"
      "pick(n.ssid,!!n.open,!!n.saved,b);};list.appendChild(b);});"
      "}catch(e){list.innerHTML='<div class=muted>Tarama basarisiz. Baska ag gir.</div>';}}"
      "document.getElementById('rf').onclick=scan;"
      "document.getElementById('man').onclick=()=>{sw.style.display='block';pw.style.display='block';chosen.textContent='';pass.placeholder='Wi-Fi sifresini yaz';"
      "ssid.focus();go.disabled=!ssid.value.trim();};"
      "ssid.oninput=()=>{go.disabled=!ssid.value.trim();};"
      "document.getElementById('eye').onclick=()=>{const t=pass.type==='password';pass.type=t?'text':'password';"
      "document.getElementById('eye').textContent=t?'Gizle':'Goster';};"
      "document.getElementById('fm').onsubmit=()=>{go.disabled=true;go.textContent='Baglaniyor...';};"
      "scan();</script></body></html>";
  s_srv->send(200, "text/html; charset=utf-8", page);
}

void handleSave() {
  String ssid = s_srv->arg("ssid");
  String pass = s_srv->arg("pass");
  String host = s_srv->arg("host");
  String portS = s_srv->arg("port");
  String claim = s_srv->arg("claim");
  ssid.trim();
  host.trim();
  claim.trim();
  if (!ssid.length()) {
    s_srv->send(400, "text/plain; charset=utf-8", "Wi-Fi adi bos olamaz.");
    return;
  }
  // Kayitli ag ve bos sifre: defterdeki sifre kullanilir. Yanlis yeni sifre eski kaydi silmez.
  const int savedAt = s_book.find(ssid.c_str());
  if (!pass.length() && savedAt >= 0) pass = s_book.nets[savedAt].pass;
  if (!host.length()) host = DESP_HUB_HOST;
  uint16_t port = (uint16_t)portS.toInt();
  if (port == 0) port = DESP_HUB_PORT;
  saveWifiHub(ssid.c_str(), pass.c_str(), host.c_str(), port, claim.c_str());
  const char *doneMsg = s_bound
      ? "<p>DESP yeni aga baglaniyor. Baglanti kurulunca karakterin kaldigi yerden devam eder. Bu sayfayi kapatabilirsin.</p>"
      : "<p>DESP simdi ev Wi-Fi agina baglaniyor. Birkaç saniye icinde cihaz ekraninda 4 haneli kurulum kodu cikacak. Bu sayfayi kapatabilirsin.</p>";
  String done =
      "<!doctype html><html lang=tr><head><meta charset=utf-8>"
      "<meta name=viewport content='width=device-width,initial-scale=1'>"
      "<style>body{margin:0;font:16px system-ui;background:#0d0e12;color:#f4f1ea;"
      "display:grid;place-items:center;min-height:100vh;padding:24px;text-align:center}"
      ".c{max-width:340px;background:#161820;border:1px solid #262936;border-radius:16px;padding:24px}"
      "h1{margin:0 0 8px;color:#e8b84a;font-size:20px}p{margin:0;color:#b4bacb;line-height:1.5}</style>"
      "</head><body><div class=c><h1>";
  done += s_bound ? "Wi-Fi agi kaydedildi" : "Ev agi kaydedildi";
  done += "</h1>";
  done += doneMsg;
  done += "</div></body></html>";
  s_srv->send(200, "text/html; charset=utf-8", done);
  delay(600);
  stopPortal();
  ESP.restart();
}

void applyWifiHeatLimits(bool softAp) {
  // Ev içi menzil; 7/24 USB için PA ısıyı düşür.
  WiFi.setTxPower(WIFI_POWER_8_5dBm);
  WiFi.setSleep(WIFI_PS_MAX_MODEM);
  (void)softAp;
}

void startPortalRadio() {
  stopPortalServers();
  fillApCreds();
  WiFi.persistent(false);
  WiFi.setAutoReconnect(false);  // AP+STA'da sürekli 13-kanal arka plan taraması telefonu AP'den düşürmesin
  WiFi.mode(WIFI_AP_STA);
  // Şifresiz SoftAP (max bağlantı 2; TX 8.5 dBm)
  WiFi.softAP(s_apSsid, nullptr, 1, 0, 2);
  applyWifiHeatLimits(true);
  delay(150);
  s_apClientActive = false;
  s_dns = new DNSServer();
  s_dns->start(53, "*", WiFi.softAPIP());
  s_srv = new WebServer(80);
  s_srv->on("/", HTTP_GET, handleRoot);
  s_srv->on("/scan", HTTP_GET, handleScan);
  s_srv->on("/save", HTTP_POST, handleSave);
  s_srv->on("/generate_204", HTTP_GET, handleCaptiveRedirect);
  s_srv->on("/gen_204", HTTP_GET, handleCaptiveRedirect);
  s_srv->on("/hotspot-detect.html", HTTP_GET, handleCaptiveRedirect);
  s_srv->on("/library/test/success.html", HTTP_GET, handleCaptiveRedirect);
  s_srv->on("/ncsi.txt", HTTP_GET, handleCaptiveRedirect);
  s_srv->on("/connecttest.txt", HTTP_GET, handleCaptiveRedirect);
  s_srv->onNotFound(handleCaptiveRedirect);
  s_srv->begin();
  s_apRadio = true;
  s_apWindowStartMs = millis();
  roomViewSetPortalRadio(true);
  // Kayıtlı ağlar arka planda denenir. Hatalı girişten sonra kullanıcıya süre tanınır.
  s_portalStep = PortalStep::Idle;
  s_lastWifiTryMs = millis();
  s_portalProbeDue = !(s_portalNeedHub && s_apFirstWindow);
  snprintf(s_status, sizeof(s_status), "AP %s", s_apSsid);
  Serial.printf("DESP SoftAP ON %s (open) tx=8.5dBm window=%lus\n", s_apSsid,
                (unsigned long)((s_apFirstWindow ? kApFirstOnMs : kApOnMs) / 1000UL));
}

void startPortalWithNotice(const char *notice) {
  stopPortal();
  dropHubJob();
  fillApCreds();
  s_portal = true;
  s_apFirstWindow = true;
  s_linked = false;
  s_offlineSince = 0;
  s_outage.clear();
  s_roam.reset();
  s_roamStep = RoamStep::Trying;
  s_roamRound = false;
  // Yalnız ağ kaybolduysa bağlantı gelince çıkılır; diğer hatalarda sunucu yanıtı aranır.
  s_portalNeedHub = notice != nullptr || s_hasCandidate;
  wifibook::copyStr(s_portalWhy, notice, sizeof(s_portalWhy));
  s_tryCount = 0;
  for (int i = 0; i < s_book.count; i++) s_tryList[s_tryCount++] = s_book.nets[i];
  if (s_hasCandidate) {
    const int at = s_book.find(s_candidate.ssid);
    if (at < 0 || strcmp(s_book.nets[at].pass, s_candidate.pass) != 0)
      s_tryList[s_tryCount++] = s_candidate;
  }
  roomViewSetPortal(s_apSsid, s_apPass, notice);
  startPortalRadio();
}

void startPortal() {
  startPortalWithNotice(nullptr);
}

void exitPortalToConnectedSta() {
  stopPortalServers();
  WiFi.softAPdisconnect(true);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  applyWifiHeatLimits(false);
  s_apRadio = false;
  s_apClientActive = false;
  s_portal = false;
  s_portalWhy[0] = 0;
  s_portalStep = PortalStep::Idle;
  roomViewClearPortal();
  s_lastSyncMs = 0;  // hemen hub senkronu başlat
  s_lastHttpOkMs = millis();
  s_lastNetResetMs = s_lastHttpOkMs;
  snprintf(s_status, sizeof(s_status), "wifi: ok");
  Serial.println("DESP portal auto-exit: kayitli WiFi geri geldi");
}

void portalTryNext() {
  s_lastWifiTryMs = millis();
  if (s_tryIdx >= s_tryCount) {
    s_portalStep = PortalStep::Idle;
    s_portalProbeDue = false;
    return;
  }
  useNet(s_tryList[s_tryIdx++]);
  WiFi.begin(s_wifiSsid, s_wifiPass);
  s_portalStep = PortalStep::Connecting;
}

void portalGiveUp() {
  dropHubJob();
  WiFi.disconnect(false);
  portalTryNext();
}

void updatePortalProbe() {
  if (s_tryCount == 0) return;
  const uint32_t spent = millis() - s_lastWifiTryMs;
  const bool up = WiFi.status() == WL_CONNECTED;
  switch (s_portalStep) {
    case PortalStep::Idle:
      if (s_portalProbeDue || spent >= kPortalWifiProbeMs) {
        s_tryIdx = 0;
        portalTryNext();
      }
      break;
    case PortalStep::Connecting:
      if (up) {
        if (!s_portalNeedHub) {
          exitPortalToConnectedSta();
        } else if (dispatchHubProbe(false)) {
          s_portalProbeFailed = false;
          s_portalStep = PortalStep::Checking;
          s_lastWifiTryMs = millis();
        } else if (spent >= 2 * wifibook::kTryMs) {
          portalGiveUp();
        }
      } else if (spent >= wifibook::kTryMs) {
        portalGiveUp();
      }
      break;
    case PortalStep::Checking:
      if (s_portalProbeFailed || !up || spent >= 40000) portalGiveUp();
      break;
  }
}

void updatePortalDuty() {
  if (!s_apRadio) {
    if ((int32_t)(millis() - s_apCoolUntilMs) >= 0) {
      startPortalRadio();
    }
    return;
  }
  if (s_dns) s_dns->processNextRequest();
  if (s_srv) s_srv->handleClient();
  // Telefon bağlıysa pencereyi uzat (form doldururken kapanmasın) ve STA kanal taramasını sustur
  if (WiFi.softAPgetStationNum() > 0) {
    if (!s_apClientActive) {
      s_apClientActive = true;
      dropHubJob();
      WiFi.disconnect(false);  // AP kanalını kilitle: telefon kopmasın
      s_portalStep = PortalStep::Idle;
      s_portalProbeDue = false;
    }
    if (s_portalNeedHub) s_lastWifiTryMs = millis();
    s_apWindowStartMs = millis();
    return;
  }
  s_apClientActive = false;
  // Kayıtlı Wi-Fi geri geldiyse kurulum modundan otomatik çık (sonsuza kadar takılmasın)
  updatePortalProbe();
  if (!s_portal) return;
  const uint32_t onLimit = s_apFirstWindow ? kApFirstOnMs : kApOnMs;
  const uint32_t onFor = millis() - s_apWindowStartMs;
  // Süren denemeye en çok bir dakika ek süre; ısı koruması yine devreye girer.
  if (onFor >= onLimit && (s_portalStep == PortalStep::Idle || onFor >= onLimit + 60000)) {
    s_apFirstWindow = false;
    pausePortalRadio();
  }
}

void roamTry(int idx) {
  dropHubJob();
  WiFi.disconnect(false);
  useNet(s_book.nets[idx]);
  WiFi.setAutoReconnect(true);
  WiFi.begin(s_wifiSsid, s_wifiPass);
  applyWifiHeatLimits(false);
  s_roamStep = RoamStep::Trying;
  s_lastWifiTryMs = millis();
  strncpy(s_status, "wifi: try", sizeof(s_status) - 1);
  Serial.printf("DESP wifi STA begin (kayit %d/%d)\n", idx + 1, (int)s_book.count);
}

void roamScan() {
  dropHubJob();
  // Bağlanmaya çalışırken tarama başlamaz.
  WiFi.setAutoReconnect(false);
  WiFi.disconnect(false);
  delay(50);
  s_linked = false;
  s_roam.reset();
  s_roamStep = RoamStep::Scanning;
  s_scanStartMs = millis();
  WiFi.scanNetworks(true, false);
  strncpy(s_status, "wifi: scan", sizeof(s_status) - 1);
}

void updateRoam(uint32_t now) {
  switch (s_roamStep) {
    case RoamStep::Trying:
      if (now - s_lastWifiTryMs < wifibook::kTryMs) return;
      if (s_roam.pending()) {
        roamTry(s_roam.next());
      } else if (s_roamRound) {
        s_roamStep = RoamStep::Resting;
        s_lastWifiTryMs = now;
      } else {
        roamScan();
      }
      return;
    case RoamStep::Scanning: {
      const int found = WiFi.scanComplete();
      if (found == WIFI_SCAN_RUNNING && now - s_scanStartMs < 10000) return;
      int rssi[wifibook::kMaxNets];
      readBookRssi(found, rssi);
      WiFi.scanDelete();
      s_roam.plan(rssi, s_book.count, s_book.find(s_wifiSsid));
      s_roamRound = true;
      roamTry(s_roam.next());
      return;
    }
    case RoamStep::Resting:
      if (now - s_lastWifiTryMs >= wifibook::kRoundGapMs) roamScan();
      return;
  }
}

bool ensureWifiSta() {
  if (WiFi.status() == WL_CONNECTED) {
    if (!s_linked) {
      s_linked = true;
      if (s_roamStep == RoamStep::Scanning) WiFi.scanDelete();
      s_roam.reset();
      s_roamStep = RoamStep::Trying;
      s_roamRound = false;
    }
    return true;
  }
  const uint32_t now = millis();
  if (multiRoam()) {
    // Kısa kopmada aynı ağa toparlanma süresi ver.
    if (s_linked) s_lastWifiTryMs = now;
    s_linked = false;
    updateRoam(now);
    return false;
  }
  s_linked = false;
  if (now - s_lastWifiTryMs < kWifiRetryMs) return false;
  s_lastWifiTryMs = now;
  if (!s_wifiSsid[0]) return false;
  // Denemeler arası WIFI_OFF: sürekli scan ısısı yok
  WiFi.disconnect(true);
  WiFi.mode(WIFI_OFF);
  delay(30);
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(s_wifiSsid, s_wifiPass);
  applyWifiHeatLimits(false);
  strncpy(s_status, "wifi: try", sizeof(s_status) - 1);
  Serial.println("DESP wifi STA begin");
  return false;
}

bool bodyFromHub(int code, JsonDocument &out, const String &resp) {
  if (code < 200 || code >= 500 || (code >= 300 && code < 400)) return false;
  if (code >= 400 && resp.length() > 2048) return false;
  const DeserializationError err = deserializeJson(out, resp);
  const bool jsonObject = !err && out.is<JsonObject>();
  const bool hasError = jsonObject && out["error"].is<const char *>();
  return wifibook::fromHub(code, jsonObject, hasError);
}

bool httpJson(const char *method, const String &path, const String &body,
              JsonDocument &out, int *httpCodeOut, bool *fromHubOut) {
  if (fromHubOut) *fromHubOut = false;
  if (WiFi.status() != WL_CONNECTED) return false;
  const uint32_t t0 = millis();
  HTTPClient http;
  String url = String("http://") + s_hubHost + ":" + String(s_hubPort) + path;
  http.begin(url);
  http.setConnectTimeout(5000);
  http.setTimeout(6000);
  http.setFollowRedirects(HTTPC_DISABLE_FOLLOW_REDIRECTS);
  if (s_deviceSecret[0]) http.addHeader("X-Device-Secret", s_deviceSecret);
  if (DESP_PROVISION_KEY[0]) http.addHeader("X-Provision-Key", DESP_PROVISION_KEY);
  http.addHeader("Content-Type", "application/json");
  int code = -1;
  if (strcmp(method, "POST") == 0) code = http.POST(body);
  else code = http.GET();
  if (httpCodeOut) *httpCodeOut = code;
  String resp = http.getString();
  http.end();
  const uint32_t dt = millis() - t0;
  if (dt > s_httpMaxMs) s_httpMaxMs = dt;
  if (dt >= 200) {
    Serial.printf("DESP http %s %s %lums -> %d\n", method, path.c_str(),
                  (unsigned long)dt, code);
  }
  const bool hub = bodyFromHub(code, out, resp);
  if (fromHubOut) *fromHubOut = hub;
  if (code < 200 || code >= 300) {
    Serial.printf("DESP hub %s %s -> %d\n", method, path.c_str(), code);
    return false;
  }
  return hub;
}

int httpGetCode(const char *url) {
  HTTPClient http;
  http.begin(url);
  http.setConnectTimeout(4000);
  http.setTimeout(4000);
  http.setFollowRedirects(HTTPC_DISABLE_FOLLOW_REDIRECTS);
  const int code = http.GET();
  http.end();
  return code;
}

bool checkInternet() {
  if (httpGetCode("http://connectivitycheck.gstatic.com/generate_204") == 204) return true;
  return httpGetCode("http://cp.cloudflare.com/generate_204") == 204;
}

// --- Ağ işleri arka plan görevinde: ana döngü HTTP beklemez (animasyon donmaz) ---
// Kural: worker yalnız HTTP + JSON parse yapar; durum değişikliği ana döngüde olur.
enum class JobKind : uint8_t { Bind, Sync, Heartbeat, Probe };

struct HubJob {
  uint32_t seq;
  JobKind kind;
  char method[5];
  char path[96];
  char body[256];
};

struct HubDone {
  uint32_t seq;
  JobKind kind;
  int code;
  bool ok;
  bool fromHub;
  bool internet;
};

QueueHandle_t s_jobQ = nullptr;
QueueHandle_t s_doneQ = nullptr;
// Yalnız tek iş uçuşta iken worker yazar; ana döngü done gelince okur.
JsonDocument s_resDoc;
bool s_jobInFlight = false;
volatile bool s_workerBusy = false;
uint32_t s_jobSeq = 0;
uint32_t s_jobStartMs = 0;
uint32_t s_lastBindTryMs = 0;
const uint32_t kBindRetryMs = 5000;
const uint32_t kJobStuckMs = 30000;

void hubWorkerTask(void *) {
  HubJob job;
  for (;;) {
    if (xQueueReceive(s_jobQ, &job, portMAX_DELAY) != pdTRUE) continue;
    s_workerBusy = true;
    s_resDoc.clear();
    int code = -1;
    bool fromHub = false;
    bool internet = false;
    bool ok = false;
    if (job.kind == JobKind::Probe) {
      // 401 JSON da sunucunun kendisidir.
      httpJson("GET", "/api/health", "", s_resDoc, &code, &fromHub);
      ok = fromHub;
      internet = fromHub || (job.body[0] && checkInternet());
    } else {
      ok = httpJson(job.method, String(job.path), String(job.body), s_resDoc, &code, &fromHub);
    }
    s_workerBusy = false;
    HubDone done{job.seq, job.kind, code, ok, fromHub, internet};
    xQueueSend(s_doneQ, &done, portMAX_DELAY);
  }
}

bool dispatchJob(JobKind kind, const char *method, const String &path,
                 const String &body) {
  if (s_jobInFlight || s_workerBusy || !s_jobQ) return false;
  HubJob job{};
  job.seq = ++s_jobSeq;
  job.kind = kind;
  strncpy(job.method, method, sizeof(job.method) - 1);
  strncpy(job.path, path.c_str(), sizeof(job.path) - 1);
  strncpy(job.body, body.c_str(), sizeof(job.body) - 1);
  if (xQueueSend(s_jobQ, &job, 0) != pdTRUE) return false;
  s_jobInFlight = true;
  s_jobStartMs = millis();
  return true;
}

bool dispatchHubProbe(bool checkNet) {
  return dispatchJob(JobKind::Probe, "GET", "/api/health", checkNet ? "net" : "");
}

// Ağ değişince eski ağdan gelen sonuç yeni ağa yazılmasın.
void dropHubJob() {
  s_jobInFlight = false;
}

void dispatchBind(uint32_t now) {
  if (now - s_lastBindTryMs < kBindRetryMs) return;
  s_lastBindTryMs = now;
  JsonDocument doc;
  doc["device_id"] = s_deviceId;
  // Boşsa hub ilk müsait slotla otomatik eşleştirir
  doc["claim_token"] = s_claimOrView;
  String body;
  serializeJson(doc, body);
  dispatchJob(JobKind::Bind, "POST", "/api/device/bind", body);
}

void applyBindResult(const HubDone &d) {
  if (!d.ok) {
    if (!d.fromHub) return;
    if (d.code == 409) {
      s_pendingName = true;
      roomViewSetPendingName(true);
      strncpy(s_status, "isim bekliyor", sizeof(s_status) - 1);
    } else if (d.code == 403 || d.code == 404) {
      // Bayat claim tokenı kilit yaratmasın: temizleyip bir sonraki denemede boş tokenla dene
      if (s_claimOrView[0]) {
        s_claimOrView[0] = 0;
        if (s_prefs.begin("desp_hub", false)) {
          s_prefs.remove("claim");
          s_prefs.end();
        }
      }
      snprintf(s_status, sizeof(s_status), "bind err %d", (int)d.code);
      Serial.printf("DESP bind failed code=%d\n", (int)d.code);
    }
    return;
  }
  const char *aid = s_resDoc["agent_id"] | "";
  const char *sec = s_resDoc["device_secret"] | "";
  const char *setupCode = s_resDoc["setup_code"] | "";
  const char *portalHost = s_resDoc["portal_host"] | DESP_PORTAL_HOST;
  bool life = s_resDoc["life_started"] | false;
  if (!aid[0] || !sec[0]) return;
  saveBind(aid, sec);
  s_pendingName = !life;
  if (s_pendingName) {
    roomViewSetSetupCode(portalHost[0] ? portalHost : DESP_PORTAL_HOST, setupCode);
  } else {
    roomViewSetSetupCode("", "");
  }
  roomViewSetPendingName(s_pendingName);
  snprintf(s_status, sizeof(s_status), "bound %s", aid);
  Serial.printf("DESP bound agent=%s life=%d code=%s\n", aid, (int)life, setupCode);
}

DespRoom roomFromName(const char *name) {
  if (!name) return DespRoom::Hol;
  if (!strcmp(name, "Yatak")) return DespRoom::Yatak;
  if (!strcmp(name, "Salon")) return DespRoom::Salon;
  if (!strcmp(name, "Banyo")) return DespRoom::Banyo;
  return DespRoom::Hol;
}

void requestRoom(DespRoom r) {
  s_wantRoom = r;
  s_wantRoomSet = true;
}

void stepRoomTransit() {
  if (!s_wantRoomSet) return;
  DespRoom cur = roomViewGet();
  if (cur == s_wantRoom) {
    s_wantRoomSet = false;
    return;
  }
  // Ölüm sahnesi anında; canlı geçiş Hol üzerinden yürür
  if (roomViewDeadFloor()) {
    if (cur != DespRoom::Hol && s_wantRoom != DespRoom::Hol) {
      roomViewSet(DespRoom::Hol);
      return;
    }
    roomViewSet(s_wantRoom);
    s_wantRoomSet = false;
    return;
  }
  if (!actionQueueEmpty()) return;
  if (agendaInterruptActive()) return;
  agendaWalkTowardRoom((uint8_t)s_wantRoom);
}

void applyPendingPose() {
  if (!s_pendingPose[0]) return;
  const bool sleepHint =
      !strcmp(s_pendingPose, "uyu") || !strcmp(s_pendingPose, "sleep");
  if (!actionQueueEmpty()) {
    // yatakta_tel Wait kuyruğu doluyken uyku ipucu uygulanamıyordu
    if (!sleepHint) return;
    const ActionStep *cur = actionQueueCurrent();
    if (!cur || cur->kind != ActionKind::Wait) return;
    if (roomViewGet() != DespRoom::Yatak) return;
    // Zaten uyuyorsa 12 sn'lik uyu Wait'ini her sync'te kesme
    if (agentGet().pose == AgentPose::Lie && agentGet().prop == HandProp::None) return;
    actionQueueInterrupt();
  }
  if (s_wantRoomSet && roomViewGet() != s_wantRoom) return;
  if (s_pendingPoseRoomSet && roomViewGet() != s_pendingPoseRoom) return;
  const DespRoom here = roomViewGet();
  if ((!strcmp(s_pendingPose, "uyu") || !strcmp(s_pendingPose, "sleep")) &&
      here != DespRoom::Yatak) {
    return;
  }
  if ((!strcmp(s_pendingPose, "pc_surf") || !strcmp(s_pendingPose, "tel_chat")) &&
      here != DespRoom::Salon) {
    return;
  }
  agentApplyHubPoseHint(s_pendingPose);
  s_pendingPose[0] = 0;
  s_pendingPoseRoomSet = false;
}

void notePendingPose(const char *pose, DespRoom room, bool roomSet) {
  if (!pose || !pose[0]) {
    s_pendingPose[0] = 0;
    s_pendingPoseRoomSet = false;
    return;
  }
  strncpy(s_pendingPose, pose, sizeof(s_pendingPose) - 1);
  s_pendingPose[sizeof(s_pendingPose) - 1] = 0;
  s_pendingPoseRoom = room;
  s_pendingPoseRoomSet = roomSet;
}

void applySync(JsonDocument &doc) {
  otaConfirmHealthySync();
  JsonObjectConst ota = doc["ota"].as<JsonObjectConst>();
  if (!ota.isNull()) otaOnSync(ota);

  const char *st = doc["status"] | "";
  JsonVariantConst lifeVar = doc["life_started"];
  const bool pending =
      (!strcmp(st, "pending_name")) ||
      (lifeVar.is<bool>() && lifeVar.as<bool>() == false);
  if (pending) {
    const char *setupCode = doc["setup_code"] | "";
    const char *portalHost = doc["portal_host"] | DESP_PORTAL_HOST;
    s_pendingName = true;
    s_hubAway = false;
    roomViewSetSetupCode(portalHost[0] ? portalHost : DESP_PORTAL_HOST, setupCode);
    roomViewSetPendingName(true);
    roomViewSetDeadFloor(false);
    roomViewSetAway(false, nullptr);
    strncpy(s_hbPose, "idle", sizeof(s_hbPose) - 1);
    strncpy(s_status, "isim bekliyor", sizeof(s_status) - 1);
    return;
  }

  JsonVariantConst aliveVar = doc["alive"];
  if (aliveVar.is<bool>() && aliveVar.as<bool>() == false) {
    JsonObject suc = doc["successor"].as<JsonObject>();
    if (!suc.isNull()) {
      const char *na = suc["agent_id"] | "";
      const char *ns = suc["device_secret"] | "";
      if (na[0] && ns[0]) {
        saveBind(na, ns);
        agendaClearFromHub();
        s_hubAway = false;
        roomViewSetAway(false, nullptr);
        roomViewSetDeadFloor(false);
        s_pendingName = false;
        roomViewSetPendingName(false);
        strncpy(s_hbPose, "idle", sizeof(s_hbPose) - 1);
        Serial.printf("DESP successor -> %s\n", na);
        return;
      }
    }
    const char *dr = doc["death_room"] | "Hol";
    const char *cause = doc["death_cause"] | "";
    requestRoom(roomFromName(dr));
    roomViewSet(roomFromName(dr));
    roomViewSetEndLife(!strcmp(cause, "crisis_decision"));
    roomViewSetDeadFloor(true);
    strncpy(s_hbPose, "dead", sizeof(s_hbPose) - 1);
    strncpy(s_status, "DeadFloor", sizeof(s_status) - 1);
    return;
  }

  roomViewSetDeadFloor(false);
  s_pendingName = false;
  roomViewSetSetupCode("", "");
  roomViewSetPendingName(false);

  const char *gday = doc["game_day"] | "";
  if (gday[0]) agendaSetHubDay(gday);

  JsonVariantConst gminVar = doc["game_minute"];
  int minute = gminVar.isNull() ? (int)gameClockMinutes() : gminVar.as<int>();
  if (!gminVar.isNull() && minute >= 0 && minute < 1440) {
    gameClockSetMinutes((uint16_t)minute);
  }

  // Ajanda: null / boş blocks → bayat planı temizle (NVS dahil)
  if (!doc["agenda"].isNull()) {
    JsonObject agenda = doc["agenda"].as<JsonObject>();
    if (agenda.isNull()) {
      agendaClearFromHub();
    } else {
      JsonArray blocks = agenda["blocks"].as<JsonArray>();
      if (blocks.isNull() || blocks.size() == 0) {
        agendaClearFromHub();
      } else if (!agendaApplyHubJson(agenda)) {
        agendaClearFromHub();
      }
    }
  } else {
    agendaClearFromHub();
  }

  // M5 body_events (hub SSOT)
  JsonArray bevs = doc["body_events"].as<JsonArray>();
  if (!bevs.isNull()) {
    for (JsonObject ev : bevs) {
      const char *kind = ev["kind"] | "";
      if (!strcmp(kind, "bladder_hard")) {
        agendaRequestBathFromHub();
      } else if (!strcmp(kind, "hunger_hard")) {
        agendaRequestEatFromHub();
      } else if (!strcmp(kind, "FoodArrive")) {
        eventsArriveFoodNow();
      } else if (!strcmp(kind, "ParcelArrive")) {
        eventsArriveParcelNow();
      }
    }
  }

  DespRoom chosen = DespRoom::Hol;
  bool haveRoom = false;
  const char *hintRoom = doc["hint_room"] | "";
  if (hintRoom[0]) {
    chosen = roomFromName(hintRoom);
    haveRoom = true;
  }

  bool haveTlPose = false;
  JsonArray tl = doc["timeline"].as<JsonArray>();
  if (!tl.isNull()) {
    for (JsonObject item : tl) {
      int a = item["start_min"] | 0;
      int b = item["end_min"] | 1440;
      if (minute >= a && minute < b) {
        const char *room = item["room"] | item["pose_room"] | "";
        if (room[0]) {
          chosen = roomFromName(room);
          haveRoom = true;
        }
        const char *pose = item["pose"] | "";
        if (pose[0]) {
          strncpy(s_hbPose, pose, sizeof(s_hbPose) - 1);
          s_hbPose[sizeof(s_hbPose) - 1] = 0;
          notePendingPose(pose, chosen, haveRoom);
          haveTlPose = true;
        }
        break;
      }
    }
  }

  if (!haveRoom) {
    JsonObject agenda = doc["agenda"].as<JsonObject>();
    if (!agenda.isNull()) {
      JsonArray blocks = agenda["blocks"].as<JsonArray>();
      for (JsonObject bl : blocks) {
        int a = bl["start_min"] | 0;
        int d = bl["dur_min"] | bl["duration_min"] | 0;
        if (minute >= a && minute < a + d) {
          const char *room = bl["room"] | "";
          if (room[0]) {
            chosen = roomFromName(room);
            haveRoom = true;
          }
          break;
        }
      }
    }
  }

  const char *presence = doc["presence"] | "home";
  const bool away = !strcmp(presence, "away");
  s_hubAway = away;
  const char *place = doc["away_place"] | "";
  if (away) {
    chosen = DespRoom::Hol;
    haveRoom = true;
    strncpy(s_hbPose, "away", sizeof(s_hbPose) - 1);
    s_hbPose[sizeof(s_hbPose) - 1] = 0;
    notePendingPose(nullptr, DespRoom::Hol, false);
    // Türkçe yer etiketi (OLED)
    const char *lab = place[0] ? place : "";
    strncpy(s_awayLabel, lab, sizeof(s_awayLabel) - 1);
    s_awayLabel[sizeof(s_awayLabel) - 1] = 0;
    // Hol'e yürüyene kadar karakter görünsün; kapıda kaybolsun
    if (roomViewGet() == DespRoom::Hol && actionQueueEmpty()) {
      roomViewSetAway(true, s_awayLabel);
    }
    if (place[0]) {
      snprintf(s_status, sizeof(s_status), "disari:%s", place);
    } else {
      strncpy(s_status, "disari", sizeof(s_status) - 1);
    }
  } else {
    s_awayLabel[0] = 0;
    roomViewSetAway(false, nullptr);
  }

  const char *hintPose = doc["hint_pose"] | "";
  if (!away && hintPose[0]) {
    strncpy(s_hbPose, hintPose, sizeof(s_hbPose) - 1);
    s_hbPose[sizeof(s_hbPose) - 1] = 0;
    if (!haveRoom && !strcmp(hintPose, "uyu")) {
      chosen = DespRoom::Yatak;
      haveRoom = true;
    }
    notePendingPose(hintPose, chosen, haveRoom);
  } else if (!away && !hintPose[0] && !haveTlPose && strcmp(s_hbPose, "dead") != 0) {
    // Gündüz ipucu yok: bekleyen pozu bırak; kalp atışı çizilen pozu söyler
    notePendingPose(nullptr, DespRoom::Hol, false);
  }

  if (haveRoom && !agendaInterruptActive()) requestRoom(chosen);
  if (!away) {
    strncpy(s_status, "sync ok", sizeof(s_status) - 1);
  }
}

void applySyncResult(const HubDone &d) {
  if (!d.ok) {
    if (!d.fromHub) return;
    if (d.code == 409) {
      s_pendingName = true;
      roomViewSetPendingName(true);
      strncpy(s_status, "isim bekliyor", sizeof(s_status) - 1);
    } else if (d.code == 403 || d.code == 404) {
      // Kimlik geçersiz — sessiz döngü yok; bayat kimliği temizle ve yeniden bind (!s_bound → dispatchBind)
      clearBindAuth();
      strncpy(s_status, "yeniden baglan", sizeof(s_status) - 1);
      Serial.printf("DESP hub sync %d -> clear auth & rebind\n", (int)d.code);
    }
    return;
  }
  applySync(s_resDoc);
}

bool dispatchSync() {
  if (!s_bound) return false;
  String path = String("/api/device/") + s_agentId + "/sync";
  return dispatchJob(JobKind::Sync, "GET", path, "");
}

bool dispatchHeartbeat() {
  if (!s_bound || s_pendingName) return false;
  // Needs gönderme — hub SSOT (K12)
  static const char *kRooms[] = {"Yatak", "Salon", "Banyo", "Hol"};
  DespRoom r = roomViewGet();
  uint8_t ri = (uint8_t)r;
  if (ri >= 4) ri = 3;
  JsonDocument doc;
  doc["room"] = kRooms[ri];
  const char *pose = "idle";
  if (roomViewDeadFloor()) pose = "dead";
  else if (roomViewAway()) pose = "away";
  else pose = agentHeartbeatPose();
  doc["pose"] = pose;
  doc["fw"] = otaFirmwareVersion();
  if (s_doorAckFood || s_doorAckParcel) {
    JsonObject ack = doc["event_ack"].to<JsonObject>();
    if (s_doorAckFood) ack["FoodArrive"] = true;
    if (s_doorAckParcel) ack["ParcelArrive"] = true;
    s_doorAckFood = false;
    s_doorAckParcel = false;
  }
  String body;
  serializeJson(doc, body);
  String path = String("/api/device/") + s_agentId + "/heartbeat";
  return dispatchJob(JobKind::Heartbeat, "POST", path, body);
}

// Ana döngü: biten işin sonucunu uygula. Bayat (seq uyuşmayan) sonuçlar atılır.
void pollHubDone() {
  if (!s_doneQ) return;
  HubDone d;
  while (xQueueReceive(s_doneQ, &d, 0) == pdTRUE) {
    if (!s_jobInFlight || d.seq != s_jobSeq) continue;
    s_jobInFlight = false;
    if (d.fromHub) {
      noteHubReached();
    } else if (!s_portal) {
      s_outage.start(millis());
    }
    if (d.ok) {
      s_lastHttpOkMs = millis();
      s_lastNetResetMs = s_lastHttpOkMs;
    }
    switch (d.kind) {
      case JobKind::Bind:
        applyBindResult(d);
        break;
      case JobKind::Sync:
        applySyncResult(d);
        break;
      case JobKind::Heartbeat:
        if (!d.ok && d.fromHub && (d.code == 403 || d.code == 404)) {
          clearBindAuth();
          strncpy(s_status, "yeniden baglan", sizeof(s_status) - 1);
          Serial.printf("DESP hub hb %d -> clear auth & rebind\n", (int)d.code);
        }
        break;
      case JobKind::Probe:
        if (s_portal) {
          if (d.fromHub && WiFi.status() == WL_CONNECTED) exitPortalToConnectedSta();
          else s_portalProbeFailed = true;
        } else if (!d.fromHub && s_outage.active) {
          s_outage.onCheck(millis(), d.internet);
          Serial.printf("DESP net check internet=%d\n", (int)d.internet);
        }
        break;
    }
  }
}

void checkJobStuck(uint32_t now) {
  if (s_jobInFlight && now - s_jobStartMs > kJobStuckMs) {
    Serial.println("DESP hub is zaman asimi (ag takildi)");
    // Worker hâlâ s_resDoc üstündeyse yeni job basılmaz (s_workerBusy korur)
    if (!s_workerBusy) s_jobInFlight = false;
  }
}

void checkNetHealth(uint32_t now) {
  if (s_lastHttpOkMs == 0) {
    s_lastHttpOkMs = now;
    s_lastNetResetMs = now;
    return;
  }
  const uint32_t sinceOk = now - s_lastHttpOkMs;
  // İnternet kontrolü sürüyorsa kararını bekle (en çok 5 dk).
  if (sinceOk >= kNetRebootMs && s_outage.active && !s_outage.internet &&
      sinceOk < kNetRebootMs + kNetWifiResetMs) return;
  if (sinceOk >= kNetRebootMs) {
    Serial.println("DESP net watchdog: 15 dk HTTP yok -> temiz restart");
    delay(100);
    ESP.restart();
  }
  if (sinceOk >= kNetWifiResetMs && (now - s_lastNetResetMs) >= kNetWifiResetMs) {
    s_lastNetResetMs = now;
    Serial.println("DESP net watchdog: 5 dk HTTP yok -> Wi-Fi stack reset");
    WiFi.disconnect(true);
    WiFi.mode(WIFI_OFF);
    delay(30);
    WiFi.persistent(false);
    WiFi.mode(WIFI_STA);
    WiFi.begin(s_wifiSsid, s_wifiPass);
    applyWifiHeatLimits(false);
    strncpy(s_status, "wifi: reset", sizeof(s_status) - 1);
  }
}

// true: bağlantı bırakıldı, bu turda başka iş yapılmaz.
bool updateOutage(uint32_t now) {
  switch (s_outage.decide(now, !s_hasCandidate, s_book.count > 1)) {
    case wifibook::Verdict::Wait:
      return false;
    case wifibook::Verdict::Check:
      dispatchHubProbe(true);
      return false;
    case wifibook::Verdict::Failover:
      s_outage.failedOver = true;
      Serial.println("DESP wifi failover: baska kayitli ag araniyor");
      roamScan();
      return true;
    case wifibook::Verdict::PortalNoNet:
      startPortalWithNotice("Internet yok");
      return true;
    case wifibook::Verdict::PortalNoHub:
      startPortalWithNotice("Sunucu yok");
      return true;
  }
  return false;
}

}  // namespace

void hubDeviceNoteDoorAck(bool foodAck, bool parcelAck) {
  if (foodAck) s_doorAckFood = true;
  if (parcelAck) s_doorAckParcel = true;
}

void hubDeviceBegin() {
  refreshDeviceId();
  s_jobQ = xQueueCreate(1, sizeof(HubJob));
  s_doneQ = xQueueCreate(4, sizeof(HubDone));
  xTaskCreate(hubWorkerTask, "hub_io", 10240, nullptr, 1, nullptr);
  bool hasWifi = loadNvs();
  if (!hasWifi) {
    startPortal();
    return;
  }
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(s_wifiSsid, s_wifiPass);
  if (multiRoam()) s_lastWifiTryMs = millis();
  applyWifiHeatLimits(false);
  strncpy(s_status, "wifi: boot", sizeof(s_status) - 1);
  Serial.printf("DESP hub target %s:%u device=%s bound=%d\n", s_hubHost,
                (unsigned)s_hubPort, s_deviceId, (int)s_bound);
}

void hubDeviceUpdate() {
  pollHubDone();
  checkJobStuck(millis());
  if (s_portal) {
    updatePortalDuty();
    return;
  }

  if (!ensureWifiSta()) {
    if (s_offlineSince == 0) s_offlineSince = millis();
    const uint32_t offline = millis() - s_offlineSince;
    // Uzun kopmadan sonra sayaç sıfırdan başlar: modem açılırken internet geç gelebilir.
    if (offline > 60000) s_outage.clear();
    const uint32_t reopenLimit = s_hasCandidate ? kFirstWifiFailMs : kSoftApReopenMs;
    if (offline > reopenLimit) {
      if (s_hasCandidate) startPortalWithNotice("WiFi baglanamadi");
      else startPortal();
    }
    return;
  }
  s_offlineSince = 0;

  const uint32_t now = millis();
  if (updateOutage(now)) return;
  checkNetHealth(now);

  if (!s_bound) {
    dispatchBind(now);
    return;
  }

  stepRoomTransit();
  applyPendingPose();
  if (s_hubAway && roomViewGet() == DespRoom::Hol && actionQueueEmpty() &&
      !roomViewAway()) {
    roomViewSetAway(true, s_awayLabel);
  }

  if (!s_jobInFlight) {
    if (now - s_lastSyncMs >= kSyncMs) {
      if (dispatchSync()) s_lastSyncMs = now;
    } else if (now - s_lastHbMs >= kHbMs) {
      if (dispatchHeartbeat()) s_lastHbMs = now;
    }
  }
}

// Seri komut #HUB host port: hub adresini NVS'e yazar, senkronu hemen tetikler.
void hubDeviceSetEndpoint(const char *host, uint16_t port) {
  if (!host || !host[0] || port == 0) return;
  if (s_prefs.begin("desp_hub", false)) {
    s_prefs.putString("hub_host", host);
    s_prefs.putUShort("hub_port", port);
    s_prefs.end();
  }
  strncpy(s_hubHost, host, sizeof(s_hubHost) - 1);
  s_hubHost[sizeof(s_hubHost) - 1] = 0;
  s_hubPort = port;
  s_lastSyncMs = 0;  // bir sonraki döngüde yeni hub'a senkron
  s_lastBindTryMs = 0;
  Serial.printf("DESP hub endpoint -> %s:%u\n", s_hubHost, (unsigned)s_hubPort);
}

// Seri #CLAIM <token>: SoftAP claim/viewer alanını NVS'e yazar (hayat sonrası viewer).
void hubDeviceSetClaimToken(const char *token) {
  if (!token || !token[0]) return;
  if (s_prefs.begin("desp_hub", false)) {
    s_prefs.putString("claim", token);
    s_prefs.end();
  }
  strncpy(s_claimOrView, token, sizeof(s_claimOrView) - 1);
  s_claimOrView[sizeof(s_claimOrView) - 1] = 0;
  // Eski bind bayat olabilir — yeniden dene
  s_bound = false;
  s_deviceSecret[0] = 0;
  s_agentId[0] = 0;
  if (s_prefs.begin("desp_hub", false)) {
    s_prefs.remove("agent_id");
    s_prefs.remove("dev_secret");
    s_prefs.end();
  }
  s_lastBindTryMs = 0;
  strncpy(s_status, "claim: set", sizeof(s_status) - 1);
  Serial.printf("DESP claim/viewer set (%u kr)\n", (unsigned)strlen(token));
}

uint32_t hubDeviceHttpMaxMs(bool reset) {
  const uint32_t v = s_httpMaxMs;
  if (reset) s_httpMaxMs = 0;
  return v;
}

bool hubDeviceConfigured() { return s_bound && !s_pendingName; }
bool hubDevicePendingName() { return s_pendingName; }
bool hubDeviceOnline() { return WiFi.status() == WL_CONNECTED && s_bound; }
bool hubDeviceAway() { return s_hubAway; }
bool hubDevicePortal() { return s_portal; }
bool hubDeviceApRadio() { return s_apRadio; }
const char *hubDeviceStatus() { return s_status; }
const char *hubDeviceApSsid() {
  if (!s_apSsid[0]) fillApCreds();
  return s_apSsid;
}
const char *hubDeviceApPass() {
  if (!s_apPass[0]) fillApCreds();
  return s_apPass;
}
