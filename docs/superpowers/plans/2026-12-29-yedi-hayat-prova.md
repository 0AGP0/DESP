# Yedi hayat ayrı dünya provası Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Commit yok.

**Goal:** Canlı dünyaya dokunmadan ayrı yerel dünyada yedi hayatı bir gün yaşatmak.

**Architecture:** İzole `data_root` üzerinde genesis 7 yuva. İsimler `claim` ile doğar. `tick_now` günü hızlandırır. Varsayılan istemci `client_from_env`. Canlı hub ve `./state` yasak.

**Tech Stack:** Python hub, life_mind, Gemini, unittest.

**Spec:** `docs/superpowers/specs/2026-12-29-yedi-hayat-prova-design.md`

## Global Constraints

- Canlı Railway / `./state` / Haldun/Refik yazılmaz.
- Kart bağlanmaz.
- K10: sahte gün yok.
- PIN/token/anahtar yazdırılmaz.
- Commit yok.

## Review Focus

- `--root` proje `state` veya boşsa işlem durur.
- İsimlerden biri Haldun/Refik olamaz.
- Doğum yazılamazsa yuva pending kalır, sahte kişi yok.
- Gazete yoksa rapor bekliyor der, uydurma başlık yok.
- Rapor izleme jetonu ve PIN taşımaz.

---

### Task 1: İzole yedi hayat günü

**Files:**
- Create: `scripts/gift_seven_day.py`
- Test: `hub/test_gift_seven_day.py`

**Interfaces:**
- Produces: `assert_isolated_root(root: Path) -> Path`
- Produces: `run_seven_day(root: Path, *, client, day: str, step_min: int = 15) -> dict`

- [ ] **Step 1: Write the failing test**

`hub/test_gift_seven_day.py`: izole kök, sahte doğum+hayat istemcisi, 7 yaşam, Haldun/Refik yok, `./state` reddi.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest hub.test_gift_seven_day -v`

- [ ] **Step 3: Implement `scripts/gift_seven_day.py`**

- [ ] **Step 4: Run test to verify it passes**

- [ ] **Step 5: Real Gemini day on `/tmp/desp-hediye-prova`**

Run: `python3 scripts/gift_seven_day.py --root /tmp/desp-hediye-prova --day 2026-12-29`

Expected: 7 yaşam, rapor, canlı dünya aynı.
