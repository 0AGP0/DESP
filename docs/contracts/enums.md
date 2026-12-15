# DESP Village — Enums (M-A kontrat)

## Needs (0–100, yüksek = iyi; stimülasyon hariç aynı mantık)

| id | Anlam |
|----|--------|
| `hunger` | Tokluk (100=tok) |
| `energy` | Enerji |
| `social` | Sosyal doyum |
| `stimulation` | Sıkılmamışlık |
| `mood` | Mutluluk |

## Action (LifeDirector seçimi)

| id | Açıklama |
|----|----------|
| `sleep` | Uyu → pose lie |
| `rest` | Mola otur/uzan |
| `work` | PC iş session → para |
| `eat` | Yemek ye / sipariş bekle |
| `order_food` | Yemek sipariş |
| `shop` | Alışveriş / biriktir hedef |
| `surf` | Kısa web satırı |
| `pay_rent` | Kira öde |
| `gamble` | Kumar |
| `invest` | Yatırım |
| `pet_feed` | Mama |
| `pet_pet` | Sev |
| `pace` | Kısa yürü |
| `read` | Kitap |
| `browse_profiles` | Sosyal profil gez (hub) |
| `chat_dm` | DM niyeti (hub; LLM sonra) |
| `lobby` | Ortak oda (hub) |
| `struggle` | Borçta yoğun çalış |
| `end_life` | Simülasyon ölümü |

## Pose (OLED1)

`lie_bed` | `lie_floor` | `sit_chair` | `sit_bed` | `sit_at_pc` | `type_at_pc` | `eat_at_desk` | `walk` | `jump` | `read` | `hold_box` | `open_box` | `open_door` | `fidget` | `dead_floor`

**Yasak:** uzun `stand_idle`

## Room furniture (çekirdek her zaman)

`bed` | `desk` | `chair` | `pc` | `closet` | `door` | `window` | optional: `bookshelf` | `plant` | `rug` | `poster`

## Inventory location

`room` | `closet` | `consumed`
