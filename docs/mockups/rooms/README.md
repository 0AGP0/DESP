# Desp odaları (temiz build)

Kaynak: **Pixel Nook — GB Studio Indoor** (`../refs/pixelnook_*.png`)

| Oda | Kaynak | Yöntem |
|-----|--------|--------|
| yatak | `pixelnook_bedroom.png` | bitişik 128×64 kırpma (sol) |
| salon | `pixelnook_living.png` | bitişik 128×64 kırpma |
| banyo | `pixelnook_bath.png` | bitişik 128×64 kırpma (sağ, küvet) |
| hol | — | boş koridor + 3 kapı → Yatak / Salon / Banyo |

Kural: mobilya parçalarını ayrı yapıştırma. Tek strip → tek oda.

Hub: `Yatak ↔ Hol ↔ Salon`, `Hol ↔ Banyo`.
