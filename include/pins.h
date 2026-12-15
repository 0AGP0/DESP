#pragma once

// ESP32-C3 tek OLED (K1). USB 18/19 ve flash 12–17 dokunulmaz.

#if defined(DESP_BOARD_C3) || defined(CONFIG_IDF_TARGET_ESP32C3)
static const int DESP_OLED_SCK = 4;
static const int DESP_OLED_MOSI = 6;
static const int DESP_OLED_DC = 7;
static const int DESP_OLED_CS = 5;
static const int DESP_OLED_RST = 3;
#else
// Eski WROOM breadboard (yalnız env:esp32dev)
static const int DESP_OLED_SCK = 18;
static const int DESP_OLED_MOSI = 23;
static const int DESP_OLED_DC = 16;
static const int DESP_OLED_CS = 5;
static const int DESP_OLED_RST = 4;
#endif
