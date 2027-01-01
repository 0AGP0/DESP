#pragma once
// hub_device.cpp'yi bilgisayarda çalıştırmak için sahte Arduino/Wi-Fi ortamı.
#include <stdint.h>
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <condition_variable>
#include <deque>
#include <functional>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#define PROGMEM
#define ARDUINOJSON_ENABLE_ARDUINO_STRING 0

class String {
 public:
  std::string s;
  String() {}
  String(const char *c) : s(c ? c : "") {}
  String(const std::string &c) : s(c) {}
  String(int v) : s(std::to_string(v)) {}
  String(unsigned v) : s(std::to_string(v)) {}
  String(unsigned short v) : s(std::to_string(v)) {}
  const char *c_str() const { return s.c_str(); }
  unsigned length() const { return s.size(); }
  void reserve(unsigned n) { s.reserve(n); }
  long toInt() const { return atol(s.c_str()); }
  void trim() {
    size_t a = s.find_first_not_of(" \t\r\n"), b = s.find_last_not_of(" \t\r\n");
    s = a == std::string::npos ? "" : s.substr(a, b - a + 1);
  }
  String &operator+=(const String &o) { s += o.s; return *this; }
  String &operator+=(const char *o) { s += o; return *this; }
  String &operator+=(char o) { s += o; return *this; }
  mutable size_t pos = 0;
  int read() const { return pos < s.size() ? (unsigned char)s[pos++] : -1; }
  size_t write(uint8_t c) { s += (char)c; return 1; }
  size_t write(const uint8_t *b, size_t n) { s.append((const char *)b, n); return n; }
};
inline String operator+(const String &a, const String &b) { return String(a.s + b.s); }
inline String operator+(const String &a, const char *b) { return String(a.s + b); }
inline String operator+(const char *a, const String &b) { return String(a + b.s); }
inline bool operator==(const String &a, const String &b) { return a.s == b.s; }
inline bool operator==(const String &a, const char *b) { return a.s == b; }
inline bool operator!=(const String &a, const char *b) { return a.s != b; }

struct SimNet {
  std::string ssid, pass;
  int rssi = -50;
  bool up = true, internet = true, hubBlocked = false;
  int firewall = 0;  // ör. 403: HTML hata sayfası
};

struct Sim {
  uint32_t now = 1000;
  std::vector<SimNet> nets;
  bool hubUp = true;
  int hubForce = 0;  // sync için hub JSON hatası
  std::map<std::string, std::string> nvs;
  int nvsWrites = 0;
  int mode = 0;
  bool autoRe = true, connected = false, trying = false;
  std::string ssid, pass;
  uint32_t tryAt = 0;
  bool scanning = false, scanDone = false;
  uint32_t scanAt = 0;
  int scans = 0, scanWhileTrying = 0;
  int clients = 0;
  int requests = 0, probes = 0;
  uint32_t apOnMs = 0;
  std::vector<std::string> begins;
  std::string notice, log;
  bool verbose = false;
  std::map<std::string, std::function<void()>> routes;
  std::map<std::string, std::string> args;
  std::string page;
  SimNet *find(const std::string &n) {
    for (auto &x : nets) if (x.ssid == n) return &x;
    return nullptr;
  }
  void tick() {
    SimNet *n = find(ssid);
    bool ok = n && n->up && n->pass == pass;
    if (connected && !ok) { connected = false; trying = autoRe; tryAt = now; }
    if (trying && !connected && now - tryAt >= 2000) {
      if (ok) { connected = true; trying = false; }
      else if (autoRe) tryAt = now;
      else trying = false;
    }
    if (scanning && now - scanAt >= 2500) { scanning = false; scanDone = true; }
  }
};
inline Sim sim;
struct SimRestart {};

inline uint32_t millis() { return sim.now; }
inline void delay(uint32_t ms) { sim.now += ms; sim.tick(); }
struct SimSerial {
  void println(const char *s) { printf("%s\n", s); }
  void printf(const char *f, ...) {
    char b[256]; va_list a; va_start(a, f); vsnprintf(b, sizeof b, f, a); va_end(a);
    sim.log += b;
    if (sim.verbose) fprintf(stderr, "[%7.1f] %s", sim.now / 1000.0, b);
  }
};
inline SimSerial Serial;
struct SimEsp { void restart() { throw SimRestart(); } };
inline SimEsp ESP;
#define ESP_OK 0
#define ESP_MAC_WIFI_STA 0
inline int esp_read_mac(uint8_t *m, int) { memset(m, 0xAB, 6); return 0; }

struct Preferences {
  bool begin(const char *, bool) { return true; }
  void end() {}
  size_t getString(const char *k, char *o, size_t n) {
    auto i = sim.nvs.find(k); if (i == sim.nvs.end()) return 0;
    strncpy(o, i->second.c_str(), n - 1); o[n - 1] = 0; return strlen(o);
  }
  size_t putString(const char *k, const char *v) { sim.nvs[k] = v; sim.nvsWrites++; return 1; }
  unsigned short getUShort(const char *k, unsigned short d) { auto i = sim.nvs.find(k); return i == sim.nvs.end() ? d : atoi(i->second.c_str()); }
  size_t putUShort(const char *k, unsigned short v) { return putString(k, std::to_string(v).c_str()); }
  bool getBool(const char *k, bool d) { auto i = sim.nvs.find(k); return i == sim.nvs.end() ? d : i->second == "1"; }
  size_t putBool(const char *k, bool v) { return putString(k, v ? "1" : "0"); }
  bool remove(const char *k) { return sim.nvs.erase(k); }
  bool isKey(const char *k) { return sim.nvs.count(k); }
  size_t getBytesLength(const char *k) { auto i = sim.nvs.find(k); return i == sim.nvs.end() ? 0 : i->second.size(); }
  size_t getBytes(const char *k, void *o, size_t n) { memcpy(o, sim.nvs[k].data(), n); return n; }
  size_t putBytes(const char *k, const void *v, size_t n) { sim.nvs[k] = std::string((const char *)v, n); sim.nvsWrites++; return n; }
};

enum { WIFI_OFF = 0, WIFI_STA = 1, WIFI_AP = 2, WIFI_AP_STA = 3 };
enum { WL_CONNECTED = 3, WL_DISCONNECTED = 6 };
enum { WIFI_POWER_8_5dBm, WIFI_PS_MAX_MODEM };
enum wifi_auth_mode_t { WIFI_AUTH_OPEN, WIFI_AUTH_WPA2_PSK, WIFI_AUTH_ENTERPRISE, WIFI_AUTH_WPA2_ENTERPRISE = WIFI_AUTH_ENTERPRISE,
  WIFI_AUTH_WPA3_ENT_192, WIFI_AUTH_WPA3_ENTERPRISE, WIFI_AUTH_WPA2_WPA3_ENTERPRISE, WIFI_AUTH_WPA_ENTERPRISE };
#define WIFI_SCAN_RUNNING (-1)
#define WIFI_SCAN_FAILED (-2)
struct SimWifi {
  std::vector<SimNet> seen() { std::vector<SimNet> v; for (auto &n : sim.nets) if (n.up) v.push_back(n); return v; }
  bool mode(int m) { sim.mode = m; if (!(m & WIFI_STA)) sim.connected = sim.trying = false; return true; }
  void persistent(bool) {}
  bool setAutoReconnect(bool a) { sim.autoRe = a; return true; }
  void setTxPower(int) {}
  void setSleep(int) {}
  int begin(const char *s, const char *p) {
    sim.ssid = s; sim.pass = p; sim.connected = false; sim.trying = true; sim.tryAt = sim.now;
    sim.begins.push_back(s); return 0;
  }
  bool disconnect(bool off = false, bool = false) { sim.connected = sim.trying = false; if (off) sim.mode &= ~WIFI_STA; return true; }
  int status() { return sim.connected ? WL_CONNECTED : WL_DISCONNECTED; }
  bool softAP(const char *, const char *, int, int, int) { return true; }
  bool softAPdisconnect(bool) { sim.mode &= ~WIFI_AP; return true; }
  int softAPgetStationNum() { return sim.clients; }
  int softAPIP() { return 0; }
  int16_t scanNetworks(bool async = false, bool = false) {
    sim.mode |= WIFI_STA; sim.scans++;
    if (sim.trying) { sim.scanWhileTrying++; return WIFI_SCAN_FAILED; }
    if (!async) return seen().size();
    sim.scanning = true; sim.scanDone = false; sim.scanAt = sim.now; return WIFI_SCAN_RUNNING;
  }
  int16_t scanComplete() { return sim.scanDone ? seen().size() : sim.scanning ? WIFI_SCAN_RUNNING : WIFI_SCAN_FAILED; }
  void scanDelete() { sim.scanDone = sim.scanning = false; }
  String SSID(int i) { return seen()[i].ssid; }
  int RSSI(int i) { return seen()[i].rssi; }
  wifi_auth_mode_t encryptionType(int i) { return seen()[i].pass.empty() ? WIFI_AUTH_OPEN : WIFI_AUTH_WPA2_PSK; }
};
inline SimWifi WiFi;

struct DNSServer { bool start(int, const char *, int) { return true; } void stop() {} void processNextRequest() {} };
enum { HTTP_GET, HTTP_POST };
struct WebServer {
  WebServer(int) {}
  void on(const char *p, int, std::function<void()> f) { sim.routes[p] = f; }
  void onNotFound(std::function<void()>) {}
  void begin() {}
  void stop() { sim.routes.clear(); }
  void handleClient() {}
  void sendHeader(const char *, const char *, bool) {}
  void send(int, const char *, const String &b) { sim.page = b.s; }
  String arg(const char *k) { return sim.args[k]; }
};

enum { HTTPC_DISABLE_FOLLOW_REDIRECTS };
struct HTTPClient {
  std::string url, body;
  bool begin(const String &u) { url = u.s; return true; }
  void setConnectTimeout(int) {}
  void setTimeout(int) {}
  void setFollowRedirects(int) {}
  void addHeader(const char *, const char *) {}
  void end() {}
  String getString() { return body; }
  int POST(const String &) { return GET(); }
  int GET() {
    SimNet *n = sim.find(sim.ssid);
    bool probe = url.find("generate_204") != std::string::npos;
    if (probe || url.find("/api/health") != std::string::npos) sim.probes++;
    sim.requests++;
    if (!sim.connected || !n || !n->internet) return -1;
    if (probe) return 204;
    if (n->firewall) { body = "<html>blocked</html>"; return n->firewall; }
    if (n->hubBlocked || !sim.hubUp) return -1;
    if (url.find("/api/health") != std::string::npos) { body = "{\"error\": \"unauthorized\"}"; return 401; }
    if (url.find("/bind") != std::string::npos) { body = "{\"agent_id\":\"a1\",\"device_secret\":\"s1\",\"life_started\":true}"; return 200; }
    if (sim.hubForce) { body = "{\"error\":\"not_found\"}"; return sim.hubForce; }
    body = "{\"ok\":true,\"alive\":true,\"life_started\":true}";
    return 200;
  }
};

// İşçi görevi ayrı iş parçacığında, ana döngüyle sırayla çalışır.
#define pdTRUE 1
#define portMAX_DELAY 0xffffffffu
struct SimQ { size_t sz; std::deque<std::string> q; bool jobs; };
typedef SimQ *QueueHandle_t;
inline std::mutex simM;
inline std::condition_variable simCv;
inline bool simBusy = false;
inline QueueHandle_t xQueueCreate(int, size_t sz) { static int n = 0; return new SimQ{sz, {}, n++ == 0}; }
inline int xQueueSend(QueueHandle_t q, const void *d, uint32_t) {
  std::unique_lock<std::mutex> l(simM);
  q->q.emplace_back((const char *)d, q->sz);
  simBusy = q->jobs; simCv.notify_all();
  if (q->jobs) simCv.wait(l, [] { return !simBusy; });
  return 1;
}
inline int xQueueReceive(QueueHandle_t q, void *d, uint32_t w) {
  std::unique_lock<std::mutex> l(simM);
  if (w) simCv.wait(l, [&] { return !q->q.empty(); });
  if (q->q.empty()) return 0;
  memcpy(d, q->q.front().data(), q->sz); q->q.pop_front();
  return 1;
}
inline int xTaskCreate(void (*f)(void *), const char *, int, void *, int, void *) { std::thread(f, nullptr).detach(); return 1; }
