# Gün planı hal denetimi Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Plan notunun paketteki hale uymasını sağlamak; uydurma yorgunluk ve benzeri haller sonraki testte geçmesin.

**Architecture:** Director serbest yazar. Snapshot/guidance şu anki hali düz söyler. `fact_note_errors` hava denetimi gibi notu paketle karşılaştırır; çelişki `previous_errors` ile yeniden yazılır. Yatış penceresi yok.

**Tech Stack:** Python director, mevcut unittest.

**Spec:** `docs/superpowers/specs/2026-12-28-plan-hal-denetimi-design.md`

## Global Constraints

- Yatış saati, öğün sayısı, hobi kotası yok.
- Host saati düzeltmez.
- Commit yok. Canlıya alma bu işte yok, ayrı istek ister.
- Testler sırayla. Tam paketi paralel çalıştırma.

## Review Focus

- Enerji 100, uyku borcu yokken “yorgun” notu reddedilir; “erken kalktım, sakin kapanıyorum” geçer.
- Enerji düşükken yorgunluk notu geçer.
- `dinlen` salon atomuyken not “yatak odası” derse reddedilir.
- Stoktaki yemeği adıyla yemek geçer; mutfakta pişirme reddedilir.
- `DEFAULT_WORLD` gibi beden alanı olmayan paket mevcut director testlerini bozmaz.

### Task 1: Hal notu denetimi

**Files:**
- Modify: `tools/director/validate_agenda.py`
- Modify: `tools/director/run_director.py`
- Modify: `tools/director/personality.py`
- Test: `tools/director/test_life_rhythm.py`
- Test: `tools/director/test_director.py`

- [ ] Kırmızı testler
- [ ] Briefing + fact_note_errors + plan() bağlama
- [ ] Director ve ritim testleri
- [ ] Haldun için yerel plan üretip notları kontrol
