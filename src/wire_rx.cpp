#include "wire_rx.h"

#include <Arduino.h>
#include <string.h>

#include <stdio.h>

#include "agenda.h"
#include "hub_device.h"
#include "session.h"

namespace {

char s_buf[160];
uint8_t s_n = 0;

void dispatch(char *line) {
  if (!line || !line[0]) return;
  if (!strncmp(line, "#AGN", 4)) {
    agendaOnWireLine(line);
    return;
  }
  if (!strncmp(line, "#SES", 4)) {
    sessionOnWireLine(line);
    return;
  }
  if (!strncmp(line, "#HUB", 4)) {
    char host[64] = {0};
    unsigned port = 0;
    if (sscanf(line + 4, " %63s %u", host, &port) == 2 && port > 0 && port < 65536) {
      hubDeviceSetEndpoint(host, (uint16_t)port);
    } else {
      Serial.println("DESP #HUB format: #HUB <host> <port>");
    }
    return;
  }
  if (!strncmp(line, "#CLAIM", 6)) {
    char tok[96] = {0};
    if (sscanf(line + 6, " %95s", tok) == 1 && tok[0]) {
      hubDeviceSetClaimToken(tok);
    } else {
      Serial.println("DESP #CLAIM format: #CLAIM <claim_or_viewer_token>");
    }
    return;
  }
}

}  // namespace

void wireRxPoll() {
  while (Serial.available() > 0) {
    const int c = Serial.read();
    if (c < 0) break;
    if (c == '\r') continue;
    if (c == '\n') {
      s_buf[s_n] = 0;
      dispatch(s_buf);
      s_n = 0;
      continue;
    }
    if (s_n < sizeof(s_buf) - 1) s_buf[s_n++] = (char)c;
  }
}
