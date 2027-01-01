# Karakter ayrımı Implementation Plan

> **For agentic workers:** Use TDD. Commit only if the user asks.

**Goal:** Doğumda kopya hobi ve fazla yakın kişiliği reddetmek, canlıda sokak fotoğrafçılığını iki kişide tutmak, kimlik sayfasında gerçek 8 ekseni göstermek.

**Architecture:** `birth_model.generate_birth` yazılan kişiyi hobiler ve eksenlerle ölçer. Hub açılışında tek seferlik ayıklama cast ve dünyayı birlikte günceller. `identity_for_api` kişi yazısı varken de 8 eksen spektrumunu yollar.

**Tech Stack:** Python hub + director, mevcut web kimlik sayfası.

**Spec:** `docs/superpowers/specs/2027-01-01-karakter-ayrim-design.md`

## Global Constraints

- Yaşayan huy sayıları, iş, yaş, para, cihaz, geçmiş değişmez.
- Dünya sıfırlanmaz. Hobiler her gün yeniden yazılmaz.
- K10: kapıdan geçmeyen doğum pending kalır; zar kişilik yok.
- Canlıya alma ve commit yok.

## Review Focus

- Sokak / cadde fotoğraf yazımları aynı hobi sayılır.
- İki kişide duran hobi üçüncüye doğumda ve sonradan eklemede kapalıdır; bir kişide duran hobi paylaşılabilir.
- İkinci doğum yazımı kopya hobiyi bırakırsa özgün hobiler kalır; hiç kalmazsa pending.
- Ayıklama iş, para, eksen ve geçmişe dokunmaz; ikinci çalıştırma no-op’tur.
- Kişi yazısı varken kimlik spektrumu 8 eksendir; 0,50 facet satırı yoktur.

---

### Task 1: Doğum kapısı

**Files:**
- Modify: `tools/director/birth_model.py`, `tools/director/world_sim.py`, `hub/live_scheduler.py`, `tools/director/birth_fixture.py`
- Test: `tools/director/test_live_balance.py`, `tools/director/test_birth.py`

**Interfaces:**
- Produces: `forbidden_interests(peer_passions) -> list[str]`, `axes_too_close(a, b) -> bool`, `generate_birth(..., peer_axes=None)`
- Consumes: `interest_key`, `pers.LIFE_AXIS_KEYS`

- [ ] Kopya hobi, yakın eksen, bir kez yeniden yazım ve pending için kırmızı test
- [ ] Kapıyı yaz; claim/genesis/rebirth yaşayan hobileri ve eksenleri geçirsin
- [ ] Test istemcisi ikinci kişiyi klonlamasın
- [ ] Test yeşil

### Task 2: Canlı ayıklama

**Files:**
- Modify: `tools/director/birth_model.py`, `hub/live_scheduler.py`, `tools/director/life_choices.py`
- Test: `tools/director/test_birth.py`, `tools/director/test_interests_transition.py`

**Interfaces:**
- Produces: `trim_copied_street_photo(cast, world) -> bool`
- Consumes: Task 1 `interest_key`

- [ ] Ramiz ve Tralala kalır, diğerlerinden yalnız fotoğraf düşer testi
- [ ] Ayıklamayı yaz; hub açılışında bir kez uygula
- [ ] Sonradan hobi ekleme/geri alma aynı tavanı uygulasın
- [ ] Test yeşil

### Task 3: Kimlik 8 eksen

**Files:**
- Modify: `tools/director/personality.py`
- Test: `tools/director/test_personality_ipip.py`

**Interfaces:**
- Produces: kişi yazısı varken `identity_spectrum` 8 eksen satırı
- Consumes: `life_axes`

- [ ] Portreli pakette 8 eksen var, 0,50 facet yok testi
- [ ] `identity_for_api` spektrumu boşaltmasın
- [ ] Test yeşil
