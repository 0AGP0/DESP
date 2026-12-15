#pragma once

#include <Arduino.h>

// M7 Session Writer — cihazda yalnız HUD özeti (companion full pack host'ta).

void sessionBegin();
void sessionOnWireLine(char *line);  // mutates line

bool sessionActive();
const char *sessionKind();     // "none"|"surf"|"chat"
const char *sessionHudLine();  // ≤40
const char *sessionChatWith(); // "" if none
