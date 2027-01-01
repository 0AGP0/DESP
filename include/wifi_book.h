#pragma once
// Kayıtlı Wi-Fi ağları ve bağlantı kararları. Arduino'ya bağlı değildir; host'ta test edilir.

#include <stdint.h>
#include <string.h>

namespace wifibook {

constexpr int kMaxNets = 4;
constexpr int kUnseen = -1000;

constexpr uint32_t kTryMs = 12000;               // çok ağda bir denemenin süresi
constexpr uint32_t kRoundGapMs = 30000;          // tur bitince bekleme
constexpr uint32_t kNewNoNetMs = 45000;          // yeni ağ: internet kontrolü
constexpr uint32_t kNewNoHubMs = 120000;         // yeni ağ: internet var, sunucu yok
constexpr uint32_t kFailoverMs = 3UL * 60000;    // bilinen ağ: başka kayıtlı ağa geç
constexpr uint32_t kKnownNoNetMs = 10UL * 60000; // bilinen ağ: kurulum ekranı
constexpr uint32_t kRecheckMs = 60000;

struct Net {
  char ssid[33];
  char pass[65];
};

inline void copyStr(char *dst, const char *src, size_t n) {
  strncpy(dst, src ? src : "", n - 1);
  dst[n - 1] = 0;
}

inline Net makeNet(const char *ssid, const char *pass) {
  Net n;
  memset(&n, 0, sizeof(n));
  copyStr(n.ssid, ssid, sizeof(n.ssid));
  copyStr(n.pass, pass, sizeof(n.pass));
  return n;
}

// Sunucuya ulaştığı kanıtlanmış ağlar; [0] en son kullanılan.
struct Book {
  uint8_t count;
  Net nets[kMaxNets];

  void clear() { memset(this, 0, sizeof(*this)); }

  bool sane() {
    if (count > kMaxNets) return false;
    for (int i = 0; i < count; i++) {
      nets[i].ssid[sizeof(nets[i].ssid) - 1] = 0;
      nets[i].pass[sizeof(nets[i].pass) - 1] = 0;
      if (!nets[i].ssid[0]) return false;
    }
    return true;
  }

  int find(const char *ssid) const {
    for (int i = 0; i < count; i++)
      if (!strcmp(nets[i].ssid, ssid)) return i;
    return -1;
  }

  // Başa alır; doluysa en eski düşer. Değişiklik olduysa true.
  bool promote(const char *ssid, const char *pass) {
    if (!ssid || !ssid[0]) return false;
    Net n = makeNet(ssid, pass);
    int at = find(n.ssid);
    if (at == 0 && !strcmp(nets[0].pass, n.pass)) return false;
    if (at < 0) at = count < kMaxNets ? count++ : kMaxNets - 1;
    for (int i = at; i > 0; i--) nets[i] = nets[i - 1];
    nets[0] = n;
    return true;
  }
};

// Görünen ağları güçlüden zayıfa dizer. skip bit maskesi dışarıda kalır.
inline int order(const int *rssi, int count, uint8_t skip, int *out) {
  int n = 0;
  if (count > kMaxNets) count = kMaxNets;
  for (int i = 0; i < count; i++) {
    if (rssi[i] == kUnseen || (skip & (1 << i))) continue;
    int j = n++;
    while (j > 0 && rssi[out[j - 1]] < rssi[i]) {
      out[j] = out[j - 1];
      j--;
    }
    out[j] = i;
  }
  return n;
}

// Bağlantı yokken sıradaki ağı seçer.
struct Roam {
  int queue[kMaxNets];
  int len = 0, pos = 0;
  int blind = 0;

  void reset() { len = pos = 0; }
  bool pending() const { return pos < len; }
  int next() { return pending() ? queue[pos++] : -1; }

  // avoid: az önce denenen ağ, turun sonuna gider. Hiçbiri görünmüyorsa sırayla biri denenir.
  void plan(const int *rssi, int count, int avoid) {
    if (count > kMaxNets) count = kMaxNets;
    len = order(rssi, count, 0, queue);
    pos = 0;
    for (int i = 0; i < len; i++) {
      if (queue[i] != avoid) continue;
      for (int j = i; j < len - 1; j++) queue[j] = queue[j + 1];
      queue[len - 1] = avoid;
      break;
    }
    if (len == 0 && count > 0) {
      blind = (avoid >= 0 ? avoid + 1 : blind + 1) % count;
      queue[len++] = blind;
    }
  }
};

enum class Verdict : uint8_t { Wait, Failover, Check, PortalNoNet, PortalNoHub };

// Wi-Fi bağlı ama sunucu yanıt vermiyor.
struct Outage {
  bool active = false;
  uint32_t since = 0;
  uint32_t checkedAt = 0;
  bool checked = false;
  bool internet = false;
  bool failedOver = false;

  void clear() { *this = Outage(); }
  void start(uint32_t now) {
    if (active) return;
    clear();
    active = true;
    since = now;
  }
  void onCheck(uint32_t now, bool net) {
    checked = true;
    checkedAt = now;
    internet = net;
  }

  Verdict decide(uint32_t now, bool proven, bool haveOther) const {
    if (!active) return Verdict::Wait;
    const uint32_t t = now - since;
    if (!proven) {
      if (t < kNewNoNetMs) return Verdict::Wait;
      if (!checked) return Verdict::Check;
      if (!internet) return Verdict::PortalNoNet;
      return t >= kNewNoHubMs ? Verdict::PortalNoHub : Verdict::Wait;
    }
    if (haveOther && !failedOver && t >= kFailoverMs) return Verdict::Failover;
    if (t < kKnownNoNetMs) return Verdict::Wait;
    if (!checked || now - checkedAt >= kRecheckMs) return Verdict::Check;
    // İnternet çalışıyorsa sorun sunucudadır; kullanıcıya kurulum açılmaz.
    return internet ? Verdict::Wait : Verdict::PortalNoNet;
  }
};

// Yanıt DESP sunucusundan mı geldi? Giriş sayfası ve güvenlik duvarı yanıtları sayılmaz.
inline bool fromHub(int code, bool jsonObject, bool hasError) {
  if (code >= 200 && code < 300) return jsonObject;
  return code >= 400 && code < 500 && jsonObject && hasError;
}

}  // namespace wifibook
