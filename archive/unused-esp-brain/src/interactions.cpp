#include "interactions.h"

#include "action_queue.h"
#include "agent_anim.h"
#include "events.h"
#include "verbs.h"

namespace {

enum class DemoPhase : uint8_t {
  Idle = 0,
  Flavor,
  Recipe,
  RecipeDelay,
};

struct FlavorDef {
  const char *label;
  Verb verb;
  SpotId spot;
  int16_t waitMs;
  HandProp prop;
};

struct RecipeBeat {
  Verb verb;
  SpotId spot;
  int16_t waitMs;
  const char *label;
  uint16_t delayAfterMs;
  HandProp prop;
};

static const FlavorDef kP0[] = {
    {"Kestir", Verb::Sleep, SpotId::Bed, 6000, HandProp::None},
    {"Yatakta oku", Verb::SitUse, SpotId::Bed, 5000, HandProp::Book},
    {"Yataga otur", Verb::SitUse, SpotId::Bed, 2500, HandProp::None},
    {"Dinlen", Verb::SitUse, SpotId::Sofa, 6500, HandProp::None},
    {"Dizi izle", Verb::SitUse, SpotId::Sofa, 7500, HandProp::None},
    {"Muzik dinle", Verb::SitUse, SpotId::Sofa, 4800, HandProp::None},
    {"Mesaj yaz", Verb::SitUse, SpotId::Sofa, 4200, HandProp::Phone},
    {"Telefon et", Verb::SitUse, SpotId::Sofa, 5300, HandProp::Phone},
    {"Hayal kur", Verb::SitUse, SpotId::Sofa, 3800, HandProp::None},
    {"Atistir", Verb::Eat, SpotId::Sofa, 3600, HandProp::Food},
    {"Kod yaz", Verb::SitUse, SpotId::Desk, 8000, HandProp::None},
    {"Ders calis", Verb::SitUse, SpotId::Desk, 7500, HandProp::Book},
    {"Mail yanitla", Verb::SitUse, SpotId::Desk, 5500, HandProp::None},
    {"Plan yap", Verb::SitUse, SpotId::Desk, 3800, HandProp::None},
    {"Cizim yap", Verb::SitUse, SpotId::Desk, 6500, HandProp::None},
    {"Rapor yaz", Verb::SitUse, SpotId::Desk, 7200, HandProp::None},
    {"Kahvalti et", Verb::Eat, SpotId::Desk, 6200, HandProp::Food},
    {"Sandvic ye", Verb::Eat, SpotId::Desk, 3900, HandProp::Food},
    {"Sehpayi sil", Verb::StandUse, SpotId::Table, 2600, HandProp::None},
    {"Sehpayi topla", Verb::StandUse, SpotId::Table, 3100, HandProp::None},
    {"Dis fircala", Verb::StandUse, SpotId::Sink, 6800, HandProp::None},
    {"Yuzunu yika", Verb::StandUse, SpotId::Sink, 3500, HandProp::None},
    {"Agzini calkala", Verb::StandUse, SpotId::Sink, 2200, HandProp::None},
    {"Sacini yika", Verb::StandUse, SpotId::Shower, 6200, HandProp::None},
    {"Durulan", Verb::StandUse, SpotId::Shower, 3000, HandProp::None},
    {"Biraz oyalan", Verb::SitUse, SpotId::Toilet, 5900, HandProp::Phone},
    {"Ihtiyac gider", Verb::SitUse, SpotId::Toilet, 4500, HandProp::None},
    {"Disariyi izle", Verb::StandUse, SpotId::Window, 4800, HandProp::None},
    {"Havaya bak", Verb::StandUse, SpotId::SalonWindow, 1800, HandProp::None},
    {"Sokagi izle", Verb::StandUse, SpotId::SalonWindow, 5000, HandProp::None},
    {"Hole gec", Verb::GoRoom, SpotId::Door, 1500, HandProp::None},
    {"Banyoya gec", Verb::GoRoom, SpotId::HolBanyo, 1500, HandProp::None},
    {"Yataga gec", Verb::GoRoom, SpotId::HolYatak, 1500, HandProp::None},
    {"Salondan cik", Verb::GoRoom, SpotId::SalonDoor, 1500, HandProp::None},
};

constexpr uint8_t kP0N = sizeof(kP0) / sizeof(kP0[0]);

// Sipariş: masadan ver → yaşam devam → EVENT kapıda → otonomi teslimat
static const RecipeBeat kOrderFood[] = {
    {Verb::SitUse, SpotId::Desk, 2200, "siparis", 0, HandProp::None},
};

// Kargo takip: telefonda bak → EVENT
static const RecipeBeat kKargoBekle[] = {
    {Verb::SitUse, SpotId::Sofa, 2500, "kargo takip", 0, HandProp::Phone},
};

constexpr uint8_t kOrderFoodN = sizeof(kOrderFood) / sizeof(kOrderFood[0]);
constexpr uint8_t kKargoBekleN = sizeof(kKargoBekle) / sizeof(kKargoBekle[0]);

// DEV: ~8 dk oyun ≈ 48s wall @10x. Final scale=1 → ~8 dk gerçek.
constexpr uint32_t kFoodEtaGameMs = 8UL * 60UL * 1000UL;
constexpr uint32_t kParcelEtaGameMs = 10UL * 60UL * 1000UL;

DemoPhase s_phase = DemoPhase::Idle;
uint32_t s_delayUntilMs = 0;
uint8_t s_flavorIdx = 0;
uint8_t s_recipeIdx = 0;
uint8_t s_recipePick = 0;
const RecipeBeat *s_recipe = nullptr;
uint8_t s_recipeN = 0;
const char *s_status = "A: flavor";
uint8_t s_pendingSchedule = 0;  // 1=food 2=parcel

bool startRecipeBeat() {
  if (!s_recipe || s_recipeIdx >= s_recipeN) return false;
  const RecipeBeat &b = s_recipe[s_recipeIdx];
  agentSetHandProp(b.prop);
  if (!executeVerb(b.verb, b.spot, b.waitMs, b.label)) {
    Serial.printf("DESP IX: recipe deny %s\n", b.label);
    return false;
  }
  s_phase = DemoPhase::Recipe;
  s_status = b.label;
  Serial.printf("DESP IX: recipe [%u] %s\n", (unsigned)s_recipeIdx, b.label);
  return true;
}

bool beginRecipe(const RecipeBeat *beats, uint8_t n) {
  s_recipe = beats;
  s_recipeN = n;
  s_recipeIdx = 0;
  if (!startRecipeBeat()) {
    s_phase = DemoPhase::Idle;
    s_recipe = nullptr;
    s_recipeN = 0;
    return false;
  }
  return true;
}

void finishRecipeOrDelay() {
  const RecipeBeat &b = s_recipe[s_recipeIdx];
  s_recipeIdx++;
  if (s_recipeIdx >= s_recipeN) {
    if (s_pendingSchedule == 1) {
      eventsScheduleFood(kFoodEtaGameMs);
      s_status = "yemek yolda";
    } else if (s_pendingSchedule == 2) {
      eventsScheduleParcel(kParcelEtaGameMs);
      s_status = "kargo yolda";
    } else {
      s_status = "A: flavor";
    }
    s_pendingSchedule = 0;
    s_phase = DemoPhase::Idle;
    s_recipe = nullptr;
    s_recipeN = 0;
    Serial.println("DESP IX: recipe done → event scheduled / idle");
    return;
  }
  if (b.delayAfterMs > 0) {
    s_delayUntilMs = millis() + b.delayAfterMs;
    s_phase = DemoPhase::RecipeDelay;
    s_status = "bekleniyor";
  } else if (!startRecipeBeat()) {
    s_phase = DemoPhase::Idle;
    s_recipe = nullptr;
    s_pendingSchedule = 0;
    s_status = "recipe deny";
  }
}

}  // namespace

void interactionsBegin() {
  s_phase = DemoPhase::Idle;
  s_delayUntilMs = 0;
  s_flavorIdx = 0;
  s_recipeIdx = 0;
  s_recipe = nullptr;
  s_recipeN = 0;
  s_pendingSchedule = 0;
  s_status = "A: flavor";
}

void interactionsStartNextFlavor() {
  const FlavorDef &f = kP0[s_flavorIdx];
  s_flavorIdx = (uint8_t)((s_flavorIdx + 1) % kP0N);
  s_recipe = nullptr;
  s_recipeN = 0;
  s_pendingSchedule = 0;
  agentSetHandProp(f.prop);
  if (!executeVerb(f.verb, f.spot, f.waitMs, f.label)) {
    s_status = "flavor deny";
    s_phase = DemoPhase::Idle;
    return;
  }
  s_phase = DemoPhase::Flavor;
  s_status = f.label;
  Serial.printf("DESP IX: flavor %s\n", f.label);
}

void interactionsStartOrderFoodDemo() {
  // A-uzun: sipariş / kargo → EVENT ETA (yaşam otonom devam eder)
  if (s_recipePick == 0) {
    s_pendingSchedule = 1;
    if (!beginRecipe(kOrderFood, kOrderFoodN)) {
      s_pendingSchedule = 0;
      s_status = "recipe deny";
    }
  } else {
    s_pendingSchedule = 2;
    if (!beginRecipe(kKargoBekle, kKargoBekleN)) {
      s_pendingSchedule = 0;
      s_status = "recipe deny";
    }
  }
  s_recipePick = (uint8_t)(1 - s_recipePick);
}

void interactionsCancel() {
  actionQueueInterrupt();
  s_phase = DemoPhase::Idle;
  s_delayUntilMs = 0;
  s_recipe = nullptr;
  s_recipeN = 0;
  s_recipeIdx = 0;
  s_pendingSchedule = 0;
  s_status = "A: flavor";
  Serial.println("DESP IX: cancel");
}

void interactionsUpdate() {
  const uint32_t now = millis();

  if (s_phase == DemoPhase::Flavor) {
    if (actionQueueEmpty()) {
      s_phase = DemoPhase::Idle;
      s_status = "A: flavor";
    }
  } else if (s_phase == DemoPhase::Recipe) {
    if (actionQueueEmpty()) finishRecipeOrDelay();
  } else if (s_phase == DemoPhase::RecipeDelay) {
    if (now >= s_delayUntilMs) {
      if (!startRecipeBeat()) {
        s_phase = DemoPhase::Idle;
        s_recipe = nullptr;
        s_pendingSchedule = 0;
        s_status = "recipe deny";
      }
    }
  }
}

const char *interactionsStatusLine() { return s_status; }

bool interactionsDemoActive() { return s_phase != DemoPhase::Idle; }
