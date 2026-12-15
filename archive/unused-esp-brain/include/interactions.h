#pragma once

#include <Arduino.h>

// Üst katman: flavor / recipe → yalnız executeVerb.
// ActionKind’a doğrudan push yok.

void interactionsBegin();
void interactionsUpdate();

void interactionsStartNextFlavor();
void interactionsStartOrderFoodDemo();
void interactionsCancel();

const char *interactionsStatusLine();
bool interactionsDemoActive();
