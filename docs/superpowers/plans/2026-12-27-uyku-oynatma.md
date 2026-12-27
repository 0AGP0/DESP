# Uyku oynatma Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Yapay zekânın seçtiği yatış kabul edilir ve oynar; cihaz uzun uyku bloğunu düşürmez; plan yokken 07:30 / 23:00 gece uydurulmaz.

**Architecture:** Validator yatış saatine bakmaz. Hub tam günü saklar, cihaza 16’lık pencere ve kesilmemiş uyku süresi gönderir. Cihaz `intent=sleep` için 1440 dakikaya kadar alır. İhtiyaç dilimi yalnız plan veya son yaşanan gece penceresini kullanır.

**Tech Stack:** Python `unittest`, hub firmware sözleşme testi, ESP32-C3 `src/agenda.cpp`.

**Spec:** `docs/superpowers/specs/2026-12-27-uyku-oynatma-design.md`

## Global Constraints

- Sıkı sabit yatış saati yok. Kişilik penceresi ve 18:00 tabanı red olmaz.
- Host saati düzeltmez. 16:40 ve 07:00 kabul edilir.
- Hub uyku `dur_min` değerini 960’a kesmez.
- Cihazda yalnız `intent=sleep` tavanı 1440 olur. Diğer bloklarda 960 durur.
- `kMaxBlocks` 16 kalır. Hub `DEVICE_AGENDA_WINDOW` 16 kalır.
- Plan yokken 450 / 1380 yedek gece yok.
- Commit yok. Karta yazma yok.

## Review Focus

- 16:40 yatışlı plan `validate` boş hata listesi döner.
- 07:00 yatış, uyku `dur_min=1020` planı kabul edilir; hub sync aynı `dur_min` değerini gönderir.
- Cihaz JSON ve tel yolunda `intent=sleep` + `dur=1020` kaynakta 960 ile reddedilmez.
- 32 bloklu günde cihaz sync en fazla 16 blok taşır.
- Plan yok, süreklilik yok, saat 23:30: ihtiyaç uykusu ve `_asleep_since_abs` gece uydurmaz.

---

### Task 1: Yatış AI’da kalır

**Files:**
- Test: `tools/director/test_sleep.py`
- Test: `tools/director/test_life_rhythm.py`

**Interfaces:**
- Consumes: `validate_agenda.validate(agenda, catalog, rhythm=None) -> list[str]`
- Produces: erken yatışın kabul edildiğini kilitleyen testler. Validator’a saat kapısı eklenmez.

- [ ] **Step 1: Write the failing test**

`tools/director/test_sleep.py` içine ekle:

```python
    def test_ai_bedtime_1640_and_0700_are_accepted(self) -> None:
        for bed in (1000, 420):
            agenda = {
                "day": "2026-12-27",
                "agent_id": "x",
                "blocks": [
                    {"start_min": 480, "dur_min": 30, "intent": "uyanma", "ai": "none", "atoms": ["kahve"]},
                    {"start_min": bed, "dur_min": 1440 - bed, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
                ],
            }
            self.assertEqual(va.validate(agenda, CATALOG), [], bed)
```

- [ ] **Step 2: Run test to verify current acceptance**

Run: `python3 tools/director/test_sleep.py SleepValidatorTests.test_ai_bedtime_1640_and_0700_are_accepted`

Expected: PASS ise kapı zaten açık; kırmızıysa saat reddi vardır, o reddi kaldır. Saat kapısı ekleme.

- [ ] **Step 3: Keep validator free of bedtime reject**

`validate_agenda.py` içinde `BEDTIME_LO` kullanılmadan kalsın. `rhythm` parametresi red üretmesin.

- [ ] **Step 4: Re-run**

Run: `python3 tools/director/test_sleep.py` and `python3 tools/director/test_life_rhythm.py`

Expected: PASS. `test_haldun_early_bed_accepted` durur.

---

### Task 2: Cihaz uyku bloğunu 1440’a kadar alır

**Files:**
- Modify: `src/agenda.cpp`
- Modify: `hub/test_hub.py`
- Test: `hub/test_firmware_pose.py` veya yeni `hub/test_firmware_agenda.py`

**Interfaces:**
- Consumes: hub `device_sync_payload` içindeki tam `dur_min`
- Produces: `agenda.cpp` içinde uyku tavanı 1440. Tel `parseBlockLine` ve JSON `applyHubAgendaObject` aynı tavanı kullanır.

- [ ] **Step 1: Write the failing tests**

`hub/test_hub.py`:

```python
    def test_device_sync_keeps_sleep_longer_than_960(self):
        aid = "desp-cast-01"
        agenda = {
            "day": "2026-11-29",
            "agent_id": aid,
            "blocks": [
                {"start_min": 400, "dur_min": 30, "intent": "uyanma", "ai": "none", "atoms": ["kahve"]},
                {"start_min": 420, "dur_min": 1020, "intent": "sleep", "ai": "none", "atoms": ["uyu"]},
            ],
        }
        self.sched.agendas[aid] = agenda
        sync = self.sched.device_sync_payload(aid, now=datetime(2026, 11, 29, 8, 0))
        sleep = [b for b in sync["agenda"]["blocks"] if b["intent"] == "sleep"][0]
        self.assertEqual(sleep["dur_min"], 1020)
```

Firmware sözleşme testi (`hub/test_firmware_agenda.py`):

```python
def test_sleep_duration_cap_is_1440_in_json_and_wire(self):
    src = (ROOT / "src" / "agenda.cpp").read_text(encoding="utf-8")
    self.assertNotRegex(src, r"dur\s*>\s*960\)\s*return false")
    self.assertIn("1440", src)
    json_fn = src.split("bool applyHubAgendaObject", 1)[1]
    self.assertIn("sleep", json_fn)
    self.assertIn("1440", json_fn)
```

Sözleşme testi, düzeltme geri alınırsa kırmızıya dönecek satırı kilitler. `dur > 960` yalnız uyku dışı yolda kalabilir; uyku yolu `1440` kullanır.

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 hub/test_hub.py HubIntegrationTests.test_device_sync_keeps_sleep_longer_than_960`

Hub testi bugün yeşil olabilir; o zaman hub kesmiyor demektir, kırmızı firmware testindedir.

Run: `python3 hub/test_firmware_agenda.py -v`

Expected: FAIL, kaynak hâlâ her blokta `dur > 960`.

- [ ] **Step 3: Raise sleep cap in `src/agenda.cpp`**

Ortak yardımcı:

```cpp
static bool durationOk(const char *intent, int dur) {
  if (dur < 5) return false;
  if (intent && !strcmp(intent, "sleep")) return dur <= 1440;
  return dur <= 960;
}
```

`parseBlockLine`: `if (start < 0 || start > 1439 || !durationOk(intent, dur)) return false;`

`applyHubAgendaObject`: `if (start < 0 || start > 1439 || !durationOk(intent, dur)) continue;`

`uint16_t durMin` 1440’ı tutar.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 hub/test_firmware_agenda.py -v` and ilgili `hub/test_hub.py` testi

Expected: PASS

- [ ] **Step 5: Firmware derle, karta yazma**

Run: `/home/AGP/.platformio/penv/bin/pio run -e esp32c3`

Expected: SUCCESS. Upload yok.

---

### Task 3: 16 blok penceresi durur

**Files:**
- Test: `hub/test_hub.py` (`test_device_sync_sends_window_but_server_keeps_full_day` zaten var)
- Test: `hub/test_firmware_agenda.py`

**Interfaces:**
- Consumes: `device_agenda_window`, `DEVICE_AGENDA_WINDOW = 16`, `kMaxBlocks = 16`
- Produces: 32’lik günün cihaza 16 blok gittiğini ve firmware tavanının 16 kaldığını kilitleyen test.

- [ ] **Step 1: Write the failing contract test**

```python
    def test_device_block_cap_stays_16(self) -> None:
        src = (ROOT / "src" / "agenda.cpp").read_text(encoding="utf-8")
        self.assertIn("constexpr uint8_t kMaxBlocks = 16;", src)
        hub = (ROOT / "hub" / "live_scheduler.py").read_text(encoding="utf-8")
        self.assertIn("DEVICE_AGENDA_WINDOW = 16", hub)
```

- [ ] **Step 2: Run existing window test and new contract**

Run: `python3 hub/test_hub.py` ilgili pencere testi and `python3 hub/test_firmware_agenda.py -v`

Expected: pencere testi PASS. Sözleşme, tavan değişirse FAIL.

- [ ] **Step 3: Do not raise device or validator caps**

`kMaxBlocks` 16, `MAX_BLOCKS` 32, `DEVICE_AGENDA_WINDOW` 16 kalır. Hub pencere fonksiyonu değişmez.

- [ ] **Step 4: Re-run**

Expected: PASS

---

### Task 4: Plansız 07:30 / 23:00 kesiti kalkar

**Files:**
- Modify: `tools/director/world_sim.py`
- Test: `tools/director/test_sleep.py` veya `tools/director/test_character_channels.py`

**Interfaces:**
- Consumes: `sleep_window`, `_continuity_win`
- Produces: `_segment_end` uyku penceresi yoksa 450 / 1380 eklemez. `_asleep_since_abs` pencere yoksa gece uydurmaz, `None` döner.

- [ ] **Step 1: Write the failing tests**

```python
    def test_no_invented_night_without_sleep_window(self) -> None:
        agenda = {
            "day": "2026-12-27",
            "agent_id": "a1",
            "blocks": [
                {"start_min": 600, "dur_min": 30, "intent": "meal", "ai": "none", "atoms": ["ye_masa"]},
            ],
        }
        end = ws.WorldState._segment_end(agenda, 400, 500)
        self.assertEqual(end, 500)
        end_night = ws.WorldState._segment_end(agenda, 1300, 1400)
        self.assertEqual(end_night, 1400)

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        w = ws.WorldState(Path(tmp.name) / "w.json")
        w.get_agent("a1", "A", "night_owl")
        self.assertIsNone(w._asleep_since_abs("2026-12-27", 1410, agenda))
        self.assertFalse(w.agent_asleep_at("a1", 1410, None))
```

`_segment_end` `@staticmethod` ise sınıf üzerinden çağrılır.

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 tools/director/test_sleep.py` ilgili test

Expected: FAIL. `_segment_end` 450’de keser; `_asleep_since_abs` 1410 için 1380 tabanı uydurur.

- [ ] **Step 3: Remove 450 / 1380 fallbacks in `world_sim.py`**

`_segment_end`: `elif agenda: cuts = [450, 1380]` satırını sil. Pencere yoksa `cuts` boş kalır.

`_asleep_since_abs`:

```python
        if not asleep and not intent:
            asleep = slm.in_night_window(minute, win) if win else False
        if not asleep:
            return None
        if intent == "sleep" or "uyu" in atoms:
            bedtime = int(block_start if block_start is not None else (win or {}).get("bedtime") or minute)
        else:
            if not win or win.get("bedtime") is None:
                return None
            bedtime = int(win["bedtime"])
```

Plan yok + `_continuity_win` yolu `agent_asleep_at` ve `integrate_needs` içinde durur.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 tools/director/test_sleep.py` and `python3 tools/director/test_character_channels.py`

Expected: PASS. `test_passion_does_not_decay_while_asleep` süreklilik penceresiyle yeşil kalır.

---

### Task 5: Dar doğrulama

**Files:**
- Test only

- [ ] **Step 1: Run the touched suites one at a time**

```bash
python3 tools/director/test_sleep.py
python3 tools/director/test_life_rhythm.py
python3 tools/director/test_character_channels.py
python3 hub/test_hub.py
python3 hub/test_firmware_agenda.py
```

Tam paket ve paralel suite yok. `free -h` available 8 GB altındaysa dur.

- [ ] **Step 2: Report leftover scope**

Bu iş bitince hâlâ duranlar: web “dinleniyor”, bekleme günü dondurma kararı, geçersiz JSON’da eski plan, belge temizliği. Karta yazma ayrı istek.
