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
#include "room_bitmaps.h"
#include "room_view.h"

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
  s_prefs.end();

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

void markWifiOk() {
  if (s_wifiOk) return;
  s_wifiOk = true;
  if (s_prefs.begin("desp_hub", false)) {
    s_prefs.putBool("wifi_ok", true);
    s_prefs.end();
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
  };
  Net nets[20];
  int count = 0;
  for (int i = 0; i < n && count < 20; ++i) {
    String s = WiFi.SSID(i);
    if (!s.length()) continue;
    int r = WiFi.RSSI(i);
    bool op = (WiFi.encryptionType(i) == WIFI_AUTH_OPEN);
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
      nets[count++] = {s, r, op};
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
  }
  String out;
  serializeJson(doc, out);
  s_srv->send(200, "application/json; charset=utf-8", out);
}

void handleRoot() {
  String page;
  page.reserve(4800);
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
  page +=
      "</div></div>"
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
      "Yukaridan ev Wi-Fi agini sec</div>"
      "<div id=pwWrap><label>Wi-Fi sifresi</label>"
      "<div class=pw><input name=pass id=pass type=password placeholder='Wi-Fi sifresini yaz'>"
      "<button type=button class=eye id=eye>Goster</button></div></div>"
      "<button type=submit class=go id=go disabled>Baglan</button>"
      "<input type=hidden name=host value='";
  page += DESP_HUB_HOST;
  page += "'><input type=hidden name=port value='";
  page += String(DESP_HUB_PORT);
  page +=
      "'></form>"
      "<div class=muted>Yalniz 2.4 GHz ev Wi-Fi agi desteklenir.</div></div>"
      "<script>"
      "const list=document.getElementById('list'),ssid=document.getElementById('ssid'),"
      "pass=document.getElementById('pass'),go=document.getElementById('go'),"
      "chosen=document.getElementById('chosen'),sw=document.getElementById('ssidWrap'),"
      "pw=document.getElementById('pwWrap');"
      "function bars(r){const lvl=r>-55?4:r>-68?3:r>-78?2:1;let h='<span class=bars>';"
      "for(let i=1;i<=4;i++)h+='<i style=height:'+(i*3)+'px class='+(i<=lvl?'on':'')+'></i>';"
      "return h+'</span>';}"
      "function pick(name,isOpen,el){ssid.value=name;sw.style.display='none';"
      "chosen.textContent='Secilen ag: '+name;go.disabled=false;"
      "pw.style.display=isOpen?'none':'block';if(isOpen)pass.value='';"
      "document.querySelectorAll('.net').forEach(x=>x.classList.remove('sel'));"
      "if(el)el.classList.add('sel');if(!isOpen)pass.focus();}"
      "async function scan(){list.innerHTML='<div class=muted>Taraniyor...</div>';"
      "try{const r=await fetch('/scan');const arr=await r.json();"
      "if(!arr.length){list.innerHTML='<div class=muted>Ag bulunamadi. Yenile veya elle gir.</div>';return;}"
      "list.innerHTML='';arr.forEach(n=>{const b=document.createElement('button');"
      "b.type='button';b.className='net';"
      "b.innerHTML='<span class=nm></span><span class=meta>'+(n.open?'Acik':'Kilitli')+bars(n.rssi)+'</span>';"
      "b.querySelector('.nm').textContent=n.ssid;b.onclick=()=>pick(n.ssid,!!n.open,b);list.appendChild(b);});"
      "}catch(e){list.innerHTML='<div class=muted>Tarama basarisiz. Baska ag gir.</div>';}}"
      "document.getElementById('rf').onclick=scan;"
      "document.getElementById('man').onclick=()=>{sw.style.display='block';pw.style.display='block';chosen.textContent='';"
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
  if (!host.length()) host = DESP_HUB_HOST;
  uint16_t port = (uint16_t)portS.toInt();
  if (port == 0) port = DESP_HUB_PORT;
  saveWifiHub(ssid.c_str(), pass.c_str(), host.c_str(), port, claim.c_str());
  s_srv->send(
      200, "text/html; charset=utf-8",
      "<!doctype html><html lang=tr><head><meta charset=utf-8>"
      "<meta name=viewport content='width=device-width,initial-scale=1'>"
      "<style>body{margin:0;font:16px system-ui;background:#0d0e12;color:#f4f1ea;"
      "display:grid;place-items:center;min-height:100vh;padding:24px;text-align:center}"
      ".c{max-width:340px;background:#161820;border:1px solid #262936;border-radius:16px;padding:24px}"
      "h1{margin:0 0 8px;color:#e8b84a;font-size:20px}p{margin:0;color:#b4bacb;line-height:1.5}</style>"
      "</head><body><div class=c><h1>Ev agi kaydedildi</h1>"
      "<p>DESP simdi ev Wi-Fi agina baglaniyor. Birkaç saniye icinde cihaz ekraninda 4 haneli kurulum kodu cikacak. Bu sayfayi kapatabilirsin.</p>"
      "</div></body></html>");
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
  if (s_wifiSsid[0]) {
    // Kayıtlı ev Wi-Fi'si varsa AP açıkken arka planda otomatik geri bağlanmayı dene
    WiFi.begin(s_wifiSsid, s_wifiPass);
    s_lastWifiTryMs = millis();
  }
  snprintf(s_status, sizeof(s_status), "AP %s", s_apSsid);
  Serial.printf("DESP SoftAP ON %s (open) tx=8.5dBm window=%lus\n", s_apSsid,
                (unsigned long)((s_apFirstWindow ? kApFirstOnMs : kApOnMs) / 1000UL));
}

void startPortalWithNotice(const char *notice) {
  stopPortal();
  fillApCreds();
  s_portal = true;
  s_apFirstWindow = true;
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
  roomViewClearPortal();
  s_lastSyncMs = 0;  // hemen hub senkronu başlat
  s_lastHttpOkMs = millis();
  s_lastNetResetMs = s_lastHttpOkMs;
  snprintf(s_status, sizeof(s_status), "wifi: ok");
  Serial.println("DESP portal auto-exit: kayitli WiFi geri geldi");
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
      WiFi.disconnect(false);  // AP kanalını kilitle: telefon kopmasın
    }
    s_apWindowStartMs = millis();
    return;
  }
  s_apClientActive = false;
  // Kayıtlı ev Wi-Fi'si geri geldiyse kurulum modundan otomatik çık (sonsuza kadar takılmasın)
  if (s_wifiSsid[0]) {
    if (WiFi.status() == WL_CONNECTED) {
      exitPortalToConnectedSta();
      return;
    }
    if (millis() - s_lastWifiTryMs >= kPortalWifiProbeMs) {
      s_lastWifiTryMs = millis();
      WiFi.begin(s_wifiSsid, s_wifiPass);
    }
  }
  const uint32_t onLimit = s_apFirstWindow ? kApFirstOnMs : kApOnMs;
  if (millis() - s_apWindowStartMs >= onLimit) {
    s_apFirstWindow = false;
    pausePortalRadio();
  }
}

bool ensureWifiSta() {
  if (WiFi.status() == WL_CONNECTED) return true;
  const uint32_t now = millis();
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

bool httpJson(const char *method, const String &path, const String &body,
              JsonDocument &out, int *httpCodeOut) {
  if (WiFi.status() != WL_CONNECTED) return false;
  const uint32_t t0 = millis();
  HTTPClient http;
  String url = String("http://") + s_hubHost + ":" + String(s_hubPort) + path;
  http.begin(url);
  http.setConnectTimeout(5000);
  http.setTimeout(6000);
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
  if (code < 200 || code >= 300) {
    Serial.printf("DESP hub %s %s -> %d\n", method, path.c_str(), code);
    return false;
  }
  DeserializationError err = deserializeJson(out, resp);
  return !err;
}

// --- Ağ işleri arka plan görevinde: ana döngü HTTP beklemez (animasyon donmaz) ---
// Kural: worker yalnız HTTP + JSON parse yapar; durum değişikliği ana döngüde olur.
enum class JobKind : uint8_t { Bind, Sync, Heartbeat };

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
    const bool ok =
        httpJson(job.method, String(job.path), String(job.body), s_resDoc, &code);
    s_workerBusy = false;
    HubDone done{job.seq, job.kind, code, ok};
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
    requestRoom(roomFromName(dr));
    roomViewSet(roomFromName(dr));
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
        // Geçersiz bloklar → temizleme yok (kısmi); fingerprint eşleşmezse eski kalır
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
    const char *lab = place;
    if (!strcmp(place, "market")) lab = "Market";
    else if (!strcmp(place, "yuruyus") || !strcmp(place, "walk")) lab = "Yuruyus";
    else if (!strcmp(place, "kafe") || !strcmp(place, "cafe")) lab = "Kafe";
    else if (!strcmp(place, "park")) lab = "Park";
    else if (!strcmp(place, "eczane")) lab = "Eczane";
    else if (!place[0]) lab = "";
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

  if (haveRoom) requestRoom(chosen);
  if (!away) {
    strncpy(s_status, "sync ok", sizeof(s_status) - 1);
  }
}

void applySyncResult(const HubDone &d) {
  if (!d.ok) {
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
        if (!d.ok && (d.code == 403 || d.code == 404)) {
          clearBindAuth();
          strncpy(s_status, "yeniden baglan", sizeof(s_status) - 1);
          Serial.printf("DESP hub hb %d -> clear auth & rebind\n", (int)d.code);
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

}  // namespace

void hubDeviceNoteDoorAck(bool foodAck, bool parcelAck) {
  if (foodAck) s_doorAckFood = true;
  if (parcelAck) s_doorAckParcel = true;
}

void hubDeviceBegin() {
  refreshDeviceId();
  s_jobQ = xQueueCreate(1, sizeof(HubJob));
  s_doneQ = xQueueCreate(4, sizeof(HubDone));
  xTaskCreate(hubWorkerTask, "hub_io", 8192, nullptr, 1, nullptr);
  bool hasWifi = loadNvs();
  if (!hasWifi) {
    startPortal();
    return;
  }
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(s_wifiSsid, s_wifiPass);
  applyWifiHeatLimits(false);
  strncpy(s_status, "wifi: boot", sizeof(s_status) - 1);
  Serial.printf("DESP hub target %s:%u device=%s bound=%d\n", s_hubHost,
                (unsigned)s_hubPort, s_deviceId, (int)s_bound);
}

void hubDeviceUpdate() {
  if (s_portal) {
    updatePortalDuty();
    return;
  }
  pollHubDone();
  checkJobStuck(millis());

  static uint32_t s_offlineSince = 0;
  if (!ensureWifiSta()) {
    if (s_offlineSince == 0) s_offlineSince = millis();
    const uint32_t reopenLimit = s_wifiOk ? kSoftApReopenMs : kFirstWifiFailMs;
    if (millis() - s_offlineSince > reopenLimit) {
      if (!s_wifiOk) startPortalWithNotice("WiFi baglanamadi");
      else startPortal();
      s_offlineSince = 0;
    }
    return;
  }
  s_offlineSince = 0;
  markWifiOk();
  checkNetHealth(millis());

  if (!s_bound) {
    dispatchBind(millis());
    return;
  }

  stepRoomTransit();
  applyPendingPose();
  if (s_hubAway && roomViewGet() == DespRoom::Hol && actionQueueEmpty() &&
      !roomViewAway()) {
    roomViewSetAway(true, s_awayLabel);
  }

  const uint32_t now = millis();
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
