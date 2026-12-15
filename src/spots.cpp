#include "spots.h"

namespace {

// seatDrop = seatLift (px yukarı). Kanepe/tuvalet/PC oturak ~y50–51.
static const SpotDef kSpots[] = {
    {SpotId::Bed, DespRoom::Yatak, 38, 7, 1, AffSleep | AffSitUse | AffStandUse, "yatak"},
    {SpotId::Night, DespRoom::Yatak, 60, 0, 1, AffStandUse, "komodin"},
    // PC: sandalye oturağına popo — sağa + aşağı (negatif lift); StandUse = masa toplama
    {SpotId::Desk, DespRoom::Salon, 106, -2, 1, AffSitUse | AffEat | AffStandUse, "masa-pc"},
    {SpotId::Closet, DespRoom::Yatak, 114, 0, 1, AffStandUse, "dolap"},
    // x≥8: agent clamp [6..116] — x=4 hedefe asla varılmaz (sol kenar kilit)
    {SpotId::Door, DespRoom::Yatak, 10, 0, -1, AffStandUse | AffGoRoom, "kapi"},
    {SpotId::Window, DespRoom::Yatak, 83, 0, 1, AffStandUse, "pencere"},
    {SpotId::Lamp, DespRoom::Yatak, 14, 0, -1, AffStandUse, "lamba"},
    {SpotId::Sofa, DespRoom::Salon, 50, 6, 1, AffSitUse | AffSleep | AffEat,
     "kanepe"},
    // Sehpa: yemek yeri değil (servis yüzeyi)
    {SpotId::Table, DespRoom::Salon, 70, 0, 1, AffStandUse, "sehpa"},
    {SpotId::Sink, DespRoom::Banyo, 22, 0, 1, AffStandUse, "lavabo"},
    {SpotId::Shower, DespRoom::Banyo, 102, 0, 1, AffStandUse, "dus"},
    {SpotId::Toilet, DespRoom::Banyo, 65, 5, 1, AffSitUse, "tuvalet"},
    {SpotId::SalonDoor, DespRoom::Salon, 10, 0, -1, AffStandUse | AffGoRoom,
     "salon-kapi"},
    {SpotId::SalonWindow, DespRoom::Salon, 88, 0, 1, AffStandUse, "salon-pen"},
    {SpotId::BanyoDoor, DespRoom::Banyo, 10, 0, -1, AffStandUse | AffGoRoom,
     "banyo-kapi"},
    {SpotId::HolYatak, DespRoom::Hol, 22, 0, -1, AffGoRoom | AffStandUse,
     "hol-yatak"},
    {SpotId::HolBanyo, DespRoom::Hol, 64, 0, 1, AffGoRoom | AffStandUse,
     "hol-banyo"},
    {SpotId::HolSalon, DespRoom::Hol, 104, 0, 1, AffGoRoom | AffStandUse,
     "hol-salon"},
    // Dış kapı: Take = kargo; StandUse = dışarıda / kapıda (away v1)
    {SpotId::HolDis, DespRoom::Hol, 8, 0, -1, AffTake | AffStandUse, "dis-kapi"},
};

static_assert(sizeof(kSpots) / sizeof(kSpots[0]) ==
                  static_cast<size_t>(SpotId::Count),
              "spot table size");

}  // namespace

const SpotDef &spotGet(SpotId id) {
  uint8_t i = static_cast<uint8_t>(id);
  if (i >= static_cast<uint8_t>(SpotId::Count)) i = 0;
  return kSpots[i];
}

int16_t spotX(SpotId id) { return spotGet(id).x; }
int8_t spotSeatDrop(SpotId id) { return spotGet(id).seatDrop; }
int8_t spotFacing(SpotId id) { return spotGet(id).facing; }
DespRoom spotRoom(SpotId id) { return spotGet(id).room; }
uint8_t spotFlags(SpotId id) { return spotGet(id).flags; }
const char *spotName(SpotId id) { return spotGet(id).name; }

bool spotHas(SpotId id, uint8_t flag) {
  return (spotFlags(id) & flag) != 0;
}

uint8_t spotCountInRoom(DespRoom room) {
  uint8_t n = 0;
  for (const SpotDef &s : kSpots) {
    if (s.room == room) n++;
  }
  return n;
}

SpotId spotInRoomAt(DespRoom room, uint8_t index) {
  uint8_t n = 0;
  for (const SpotDef &s : kSpots) {
    if (s.room != room) continue;
    if (n == index) return s.id;
    n++;
  }
  return SpotId::Door;
}
