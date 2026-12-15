#pragma once

#include <Arduino.h>

// Sims-benzeri seçici: skor + eşik + top-N + cooldown + commitment.
// Kuyruk doluyken kesmez; dizi/pc oturumu bitene kadar yerinde kalır
// (sert ihtiyaç / kapı event bozar). AI cihaz içeriği en sonda.

void autonomyBegin();
void autonomyUpdate();  // needsUpdate sonrası; kuyruk boşsa aday seçer

bool autonomyEnabled();
void autonomySetEnabled(bool on);

const char *autonomyLastLabel();  // HUD
