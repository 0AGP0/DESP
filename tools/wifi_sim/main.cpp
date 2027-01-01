// Kullanım: wifi_sim <senaryo>. Her senaryo ayrı süreçte çalışır.
#include "sim.h"
#include "hub_device.cpp"

void actionQueueInterrupt() {}
bool actionQueueEmpty() { return true; }
const ActionStep *actionQueueCurrent() { return nullptr; }
bool agendaApplyHubJson(JsonObjectConst) { return true; }
void agendaSetHubDay(const char *) {}
void agendaClearFromHub() {}
void agendaRequestBathFromHub() {}
void agendaRequestEatFromHub() {}
bool agendaInterruptActive() { return false; }
void agendaWalkTowardRoom(uint8_t) {}
const AgentState &agentGet() { static AgentState a{}; return a; }
void agentApplyHubPoseHint(const char *) {}
const char *agentHeartbeatPose() { return "idle"; }
void eventsArriveFoodNow() {}
void eventsArriveParcelNow() {}
void gameClockSetMinutes(uint16_t) {}
uint16_t gameClockMinutes() { return 600; }
void otaOnSync(JsonObjectConst) {}
void otaConfirmHealthySync() {}
const char *otaFirmwareVersion() { return "sim"; }
DespRoom roomViewGet() { return DespRoom::Hol; }
void roomViewSet(DespRoom) {}
void roomViewSetDeadFloor(bool) {}
bool roomViewDeadFloor() { return false; }
void roomViewSetEndLife(bool) {}
void roomViewSetPendingName(bool) {}
void roomViewSetAway(bool, const char *) {}
bool roomViewAway() { return false; }
void roomViewSetPortal(const char *, const char *, const char *n) { sim.notice = n ? n : ""; }
void roomViewSetPortalRadio(bool) {}
void roomViewClearPortal() { sim.notice = ""; }
void roomViewSetSetupCode(const char *, const char *) {}

#define CHECK(c) do { if (!(c)) { fprintf(stderr, "FAIL line %d: %s (t=%.0fs, net=%s, notice=%s)\n%s", __LINE__, #c, sim.now / 1000.0, sim.ssid.c_str(), sim.notice.c_str(), sim.log.substr(sim.log.size() > 1500 ? sim.log.size() - 1500 : 0).c_str()); _Exit(1); } } while (0)

const uint32_t S = 1000, M = 60000;
void run(uint32_t ms) {
  uint32_t end = sim.now + ms;
  while (sim.now < end) {
    sim.now += 50; sim.tick();
    if (hubDeviceApRadio()) sim.apOnMs += 50;
    hubDeviceUpdate();
  }
}
bool until(uint32_t ms, std::function<bool()> f) {
  uint32_t end = sim.now + ms;
  while (sim.now < end) { if (f()) return true; run(50); }
  return f();
}
SimNet &net(const char *s, int rssi = -50) { SimNet n; n.ssid = s; n.pass = "pw123456"; n.rssi = rssi; sim.nets.push_back(n); return sim.nets.back(); }
SimNet &N(const char *s) { return *sim.find(s); }
void saved(const char *s, bool ok = true, const char *pw = "pw123456") {
  sim.nvs["wifi_ssid"] = s; sim.nvs["wifi_pass"] = pw;
  sim.nvs["hub_host"] = DESP_HUB_HOST; sim.nvs["hub_port"] = std::to_string(DESP_HUB_PORT);
  sim.nvs["wifi_ok"] = ok ? "1" : "0";
  sim.nvs["agent_id"] = "a1"; sim.nvs["dev_secret"] = "s1";
}
void book(std::vector<const char *> v) {
  wifibook::Book b; b.clear();
  for (auto i = v.rbegin(); i != v.rend(); ++i) b.promote(*i, "pw123456");
  sim.nvs["wifi_book"] = std::string((const char *)&b, sizeof b);
}
wifibook::Book stored() { wifibook::Book b; b.clear(); if (sim.nvs.count("wifi_book")) memcpy(&b, sim.nvs["wifi_book"].data(), sizeof b); return b; }
bool online(const char *s) { return !hubDevicePortal() && sim.connected && sim.ssid == s && !strcmp(hubDeviceStatus(), "sync ok"); }
bool portal() { return hubDevicePortal(); }
void submit(const char *s, const char *p) {
  sim.clients = 1; run(200);
  sim.args = {{"ssid", s}, {"pass", p}};
  try { sim.routes.at("/save")(); } catch (SimRestart &) { return; }
  CHECK(!"restart bekleniyordu");
}

int main(int argc, char **argv) {
  std::string t = argc > 1 ? argv[1] : "";
  sim.verbose = getenv("SIM_VERBOSE") != nullptr;
  sim.nets.reserve(16);

  if (t == "legacy") {  // eski tek ağ kaydı korunur, flash her senkronda yazılmaz
    net("ev"); saved("ev"); hubDeviceBegin();
    CHECK(until(15 * S, [] { return online("ev"); }));
    CHECK(stored().find("ev") == 0);
    int w = sim.nvsWrites; run(5 * M);
    CHECK(sim.nvsWrites == w && sim.scans == 0 && sim.probes == 0);
  } else if (t == "roam") {
    net("ev").up = false; net("ofis"); book({"ev", "ofis"}); saved("ev"); hubDeviceBegin();
    CHECK(until(30 * S, [] { return online("ofis"); }));
    CHECK(sim.scanWhileTrying == 0);
    CHECK(sim.nvs["wifi_ssid"] == "ofis" && stored().find("ofis") == 0);
    N("ofis").up = false; run(3 * S); N("ofis").up = true;  // kısa kopma
    int sc = sim.scans; run(15 * S);
    CHECK(online("ofis") && sim.scans == sc);
    N("ofis").up = false; N("ev").up = true; run(1 * S);
    CHECK(until(40 * S, [] { return online("ev"); }));
  } else if (t == "typo") {  // yanlış şifre 25 sn'de bildirilir, eski kayıt durur
    net("ev"); net("ofis"); book({"ev"}); saved("ofis", false, "yanlis"); hubDeviceBegin();
    CHECK(until(30 * S, portal) && sim.notice == "WiFi baglanamadi");
    run(40 * S); CHECK(portal());
    CHECK(stored().count == 1);
    CHECK(until(3 * M, [] { return online("ev"); }));
    CHECK(sim.nvs["wifi_ssid"] == "ev" && sim.nvs["wifi_ok"] == "1");
  } else if (t == "full") {  // defter doluyken beşinci ağ
    for (auto s : {"a", "b", "c", "d", "e"}) net(s);
    N("e").internet = false;
    book({"a", "b", "c", "d"}); saved("e", false); hubDeviceBegin();
    CHECK(until(90 * S, portal) && sim.notice == "Internet yok");
    CHECK(until(4 * M, [] { return online("a"); }));
    CHECK(stored().count == 4 && stored().find("e") < 0);
  } else if (t == "new_nonet") {
    net("kafe").internet = false; saved("kafe", false); sim.nvs.erase("agent_id"); hubDeviceBegin();
    CHECK(until(90 * S, portal) && sim.notice == "Internet yok");
    CHECK(stored().count == 0);
    sim.routes.at("/")(); CHECK(sim.page.find("internete cikmiyor") != std::string::npos);
    sim.apOnMs = 0; int p = sim.probes; run(20 * M);
    CHECK(portal() && sim.apOnMs < 15 * M && sim.probes - p < 100);
    N("kafe").internet = true;
    CHECK(until(4 * M, [] { return online("kafe"); }));
    CHECK(stored().find("kafe") == 0 && sim.nvs["wifi_ok"] == "1");
  } else if (t == "new_nohub") {
    net("ofis").hubBlocked = true; saved("ofis", false); hubDeviceBegin();
    run(100 * S); CHECK(!portal());
    CHECK(until(60 * S, portal) && sim.notice == "Sunucu yok");
  } else if (t == "firewall") {  // güvenlik duvarı 403'ü eşleşmeyi silmez
    net("ofis").firewall = 403; saved("ofis", false); hubDeviceBegin();
    CHECK(until(3 * M, portal) && sim.notice == "Sunucu yok");
    CHECK(sim.nvs["agent_id"] == "a1");
  } else if (t == "hub403") {
    net("ev"); saved("ev"); sim.hubForce = 404; hubDeviceBegin(); run(20 * S);
    CHECK(sim.log.find("clear auth") != std::string::npos);
  } else if (t == "known_nonet") {
    net("ev"); saved("ev"); hubDeviceBegin(); run(20 * S);
    N("ev").internet = false; run(9 * M); CHECK(!portal());
    CHECK(until(3 * M, portal) && sim.notice == "Internet yok");
    N("ev").internet = true;
    CHECK(until(4 * M, [] { return online("ev"); }));
  } else if (t == "hub_down") {  // sunucu arızasında bilinen ağda kurulum açılmaz
    net("ev"); saved("ev"); hubDeviceBegin(); run(20 * S);
    sim.hubUp = false; run(14 * M); CHECK(!portal());
    sim.hubUp = true; run(20 * S); CHECK(online("ev"));
  } else if (t == "flap") {  // modem kısa süre gidip gelince hemen kurulum açılmaz
    net("ev"); saved("ev"); hubDeviceBegin(); run(20 * S);
    N("ev").up = false; run(150 * S); N("ev").up = true; N("ev").internet = false;
    run(8 * M); CHECK(!portal());
  } else if (t == "failover") {
    net("ev", -40); net("tel", -70); book({"ev", "tel"}); saved("ev"); hubDeviceBegin(); run(20 * S);
    N("ev").internet = false;
    CHECK(until(5 * M, [] { return online("tel"); }));
  } else if (t == "failover_alone") {
    net("ev"); net("ofis").up = false; book({"ev", "ofis"}); saved("ev"); hubDeviceBegin(); run(20 * S);
    N("ev").internet = false; run(4 * M);
    for (auto &b : sim.begins) CHECK(b == "ev");
    CHECK(until(8 * M, portal) && sim.notice == "Internet yok");
  } else if (t == "lost") {
    net("ev").up = false; net("ofis").up = false; book({"ev", "ofis"}); saved("ev"); hubDeviceBegin();
    run(170 * S); CHECK(!portal());
    CHECK(until(20 * S, portal));
    N("ofis").up = true;
    CHECK(until(4 * M, [] { return online("ofis"); }));
  } else if (t == "form") {
    net("ev").up = false; net("ofis"); book({"ev"}); saved("ev"); hubDeviceBegin();
    CHECK(until(4 * M, portal));
    N("ev").up = true; sim.clients = 1; run(200);
    sim.routes.at("/scan")(); CHECK(sim.page.find("\"saved\":true") != std::string::npos);
    sim.routes.at("/")();
    if (getenv("SIM_PAGE")) { FILE *f = fopen(getenv("SIM_PAGE"), "w"); fputs(sim.page.c_str(), f); fclose(f); }
    submit("ev", "");
    CHECK(sim.nvs["wifi_pass"] == "pw123456" && sim.page.find("karakter") != std::string::npos);
  } else {
    fprintf(stderr, "bilinmeyen senaryo\n"); _Exit(2);
  }
  fflush(stdout); _Exit(0);
}
