# Yaşam kararı Implementation Plan

> **For agentic workers:** Use TDD. Commit only if the user asks.

**Goal:** Tek seferlik gün planını kaldırıp karakterin o anki haline bakarak yakın saatleri yazmasını sağlamak.

**Architecture:** `life_mind` kısa paketle karar verir. Hub parçayı günün ajandasına ekler. Cihaz aynı wire’ı oynatır. Hayat kapıları karar yolunda çalışmaz.

**Tech Stack:** Python hub + director, mevcut ESP ajanda wire.

## Global Constraints

- Hayat kararı için yatış/uyanış/öğün/uyanık-blok kapısı yok.
- K10: sahte plan yok.
- Cihaz fiziği kalır.
- Canlıya alma ve dünya sıfırlama yok.
- Commit yok.

## Review Focus

- 02:55 uykudayken bütün gün uyku yazılması: karakter uyanma kararını ayrı verir.
- Plansız uyanık dakika: ihtiyaç donması yerine karar beklenir; karar yoksa K10.
- Gelir: iş parçası henüz yazılmadıysa ücret erken kesilmez.
- Cihaz 16 blok penceresi: gün uzasa da sync süren+gelecek blokları yollar.
- Eski `rd.plan` canlı yolda çağrılmaz.

---

### Task 1: life_mind kararı

**Files:** Create `tools/director/life_mind.py`, `tools/director/test_life_mind.py`

- [ ] Kısa paket ve karar JSON için kırmızı test
- [ ] `make_brief` / `decide` yaz
- [ ] Test yeşil

### Task 2: parça derleme

**Files:** Modify `tools/director/validate_agenda.py`; `life_mind.merge_day`

- [ ] Kısmi gün cihaz fiziği testi
- [ ] Hayat kapısı olmadan derle
- [ ] Test yeşil

### Task 3: hub

**Files:** Modify `hub/live_scheduler.py`, `tools/director/retry_pending.py`, `tools/director/world_sim.py`

- [ ] start_day tek seferlik plan yazmaz
- [ ] tick karar ister
- [ ] yarın planı yatışta yazılmaz
- [ ] gelir iş bitmeden kilitlenmez

### Task 4: doğrula

- [ ] `python3 tools/director/test_life_mind.py`
- [ ] ilgili hub testleri
- [ ] canlıya alma
