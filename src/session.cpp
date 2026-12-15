#include "session.h"

#include <stdlib.h>
#include <string.h>

namespace {

struct State {
  bool active;
  char kind[8];
  char with[20];
  char hud[41];
};

State s = {};

void clear() {
  s.active = false;
  s.kind[0] = 0;
  s.with[0] = 0;
  s.hud[0] = 0;
}

}  // namespace

void sessionBegin() {
  clear();
  Serial.println("DESP SES boot (M7 stub — full pack on host)");
}

void sessionOnWireLine(char *line) {
  if (!line) return;

  if (!strcmp(line, "#SES CLEAR")) {
    clear();
    Serial.println("DESP SES_RX cleared");
    return;
  }

  // #SES SET <kind> <with|-> <hud...>
  if (strncmp(line, "#SES SET ", 9) != 0) {
    Serial.println("DESP SES_RX err bad_cmd");
    return;
  }

  char *p = line + 9;
  while (*p == ' ') p++;
  char *kind = p;
  while (*p && *p != ' ') p++;
  if (!*p) {
    Serial.println("DESP SES_RX err trunc");
    return;
  }
  *p++ = 0;
  while (*p == ' ') p++;
  char *with = p;
  while (*p && *p != ' ') p++;
  if (!*p) {
    Serial.println("DESP SES_RX err trunc");
    return;
  }
  *p++ = 0;
  while (*p == ' ') p++;
  char *hud = p;

  if (strcmp(kind, "surf") != 0 && strcmp(kind, "chat") != 0) {
    Serial.println("DESP SES_RX err kind");
    return;
  }
  if (strlen(hud) == 0 || strlen(hud) > 40) {
    Serial.println("DESP SES_RX err hud");
    return;
  }
  if (strlen(with) >= sizeof(s.with)) {
    Serial.println("DESP SES_RX err with");
    return;
  }

  clear();
  s.active = true;
  strncpy(s.kind, kind, sizeof(s.kind) - 1);
  if (strcmp(with, "-") == 0)
    s.with[0] = 0;
  else
    strncpy(s.with, with, sizeof(s.with) - 1);
  strncpy(s.hud, hud, sizeof(s.hud) - 1);

  Serial.printf("DESP SES_RX ok kind=%s with=%s hud=%s\n", s.kind,
                s.with[0] ? s.with : "-", s.hud);
}

bool sessionActive() { return s.active; }

const char *sessionKind() { return s.active ? s.kind : "none"; }

const char *sessionHudLine() { return s.active ? s.hud : ""; }

const char *sessionChatWith() { return s.active ? s.with : ""; }
