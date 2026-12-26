# Gün planı kilidi Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Her gün o güne ait ayrıntılı plan gelene kadar denemek; plan yokken 16 Aralık gibi eski günü yeni gün olarak oynatmamak.

**Architecture:** Bugünün onaylı planı yoksa yaşam, yazışma, ihtiyaç ve cihaz eski planı kullanmaz. Karakter evde bekler; yalnız kira ödenir. Plan gelince uyku, müzik, menü, gezinme ve sipariş o andan sonrası için başlar. Kaçmış blok geri yazılmaz.

**Tech Stack:** Python hub ve director, mevcut `unittest`, ESP32-C3 firmware.

**Spec:** `docs/superpowers/specs/2026-12-26-gun-plani-kilidi-design.md`

## Global Constraints

- Klon kapısı, yatış penceresi ve kişilik yatış/uyanış aralığı aynı kalır.
- Model geçerli plan yazana kadar deneme sürer. Altı turdan sonra vazgeçilmez.
- Ödeme, kota ve ağ hatası içerik reddi sayılmaz; deneme hakkı yanmaz.
- Plan yokken karakter evde bekler.
- Plan yokken duranlar: günlük olayları, iş ücreti, yemek, sipariş, lüks, gezinme, yazışma, paylaşım, evcil bakımı, ilaç, danışmanlık, yatırım, eşya kullanımı ve satış.
- İhtiyaçlar, uyku borcu ve hastalık ilerlemesi plan gelene kadar donar.
- Kira vadesi takvimde kalır. Plan gecikmesi kirayı silmez. Vade gelince ödeme yapılır; bu satır günlükte görünür. Bu, bekleme günlüğünün tek istisnasıdır.
- Saat 1’e 1 akar. Plan gün ortasında gelirse kaçmış bloklar geri yazılmaz; plan o andan sonrasını oynatır.
- Plan gelince o günün uyku muhasebesi bir kez, yeni plandan yazılır. Eski planın yatışı kullanılmaz.
- Plan gelince müzik, günlük menü, gezinme ve eşya siparişi başlar. Saati geçmiş blok için geçmiş saatli günlük satırı yazılmaz. Henüz gelmemiş blokların paketleri üretilir. Alışveriş dakikası geçmişse sipariş, planın geldiği dakikada aynı gün bir kez denenir.
- Geçmiş günlük yeniden yazılmaz.
- Cihaz yazılımı da plan yokken son kayıtlı günü yeni gün gibi oynatmaz; evde bekler. Hub kapalıyken veya cihaz yeniden açılınca da eski gün yeni gün gibi başlamaz. Cihaza yükleme ayrı açık istek ister.
- Canlı sunucuya alma bu işin parçası değil.
- Sahte ajanda, şablon gün ve eski notun bugüne kopyalanması yok.
- Bekleme metni: `Bugünün planı bekleniyor`.
- Commit yok. Kullanıcı açıkça istemeden commit etme.
- Testler sırayla. `PYTHONPATH=tools/director`. Tam paketi paralel çalıştırma. Ağır işten önce `free -h`; available 8 GB altındaysa tam paket yok.
- DESP USB kuralı: bu planda cihaza yükleme, seri port ve reset yok.

## File Structure

- `tools/director/pending.py` — ajanda denemesi `failed` olmaz.
- `tools/director/retry_pending.py` — ajanda için yeni bump; surf tavanı aynı.
- `tools/director/run_director.py` ve `tools/director/llm_resilience.py` — 402, 429, 5xx ve ağ `infra`.
- `hub/live_scheduler.py` — `today_agenda`; yaşam, DM, cihaz, ihtiyaç yalnız bugünün planı.
- `hub/server.py` — `now_doing` ve ajan `agenda` yalnız bugünün planı.
- `tools/director/world_sim.py` — bekleme gününde kira dışında lived durur; hastalık donar.
- `tools/director/block_executor.py` — geç planda kaçmış blok günlüğe yazılmaz.
- `hub/live_scheduler.py` ayrıca planı olmayan ajanı günlük post ve yorum cast’inden çıkarır.
- `hub/web/api-map.js`, `hub/web/lab/canli.js` — bekleme cümlesi.
- `src/agenda.cpp`, `include/agenda.h`, `src/hub_device.cpp`, `src/game_clock.cpp` — boot ve gece yarısı bekleme.

## Review Focus

- Plan 14:00’te gelirse 12:45 yürüyüşü günlüğe yazılmamalı; Task 4 `test_late_plan_skips_missed_morning_and_starts_rest`.
- Kira günü plan yokken kira ödenmeli, başka yaşam satırı düşmemeli; Task 3 `test_wait_day_pays_rent_and_freezes_needs`.
- `HTTP 402` altı turdan sonra planı `failed` yapmamalı; Task 1 `test_http_402_is_infra_deferred` ve `test_agenda_retry_stays_pending_after_six_cycles`.
- Cihaz açılışında dünün NVS planı bugünün günü gibi oynamamalı; Task 6 `test_firmware_boot_does_not_load_nvs_plan`.
- Benzer plan hâlâ reddedilmeli; Task 1 `test_similar_agenda_rejected_routine_below_threshold_ok` bozulmamalı.

---

### Task 1: Plan denemesi vazgeçmez

**Files:**
- Modify: `tools/director/pending.py`
- Modify: `tools/director/retry_pending.py`
- Modify: `tools/director/run_director.py`
- Modify: `tools/director/llm_resilience.py`
- Test: `tools/director/test_director.py`
- Test: `tools/director/test_life_rhythm.py`

**Interfaces:**
- Consumes: `pending.bump`, `pending.defer_infra`, `run_director.plan`, `llm_resilience.classify_http`
- Produces: `pending.bump_agenda(item: dict, now: datetime, errors: list[str]) -> dict` — `status` her zaman `"pending"`, `cycles` bir artar, `next_try_at` `BACKOFF_MIN` son değeri 720 dk tavanında kalır, `failed` yazılmaz
- Produces: `run_director.plan(...)` 402 / 429 / 5xx / `URLError` / timeout için `(None, {"infra": True, "reason": "infra_deferred", ...})`
- Produces: `retry_day` ajanda hatasında `bump_agenda` kullanır; surf için mevcut `bump` ve 6 tur `failed` kalır
- Produces: `agenda.json` yokken `agenda.meta.json` `status` `"failed"` ise `retry_day` kaydı yeniden `pending` sayar ve dener

- [ ] **Step 1: Write the failing tests**

`tools/director/test_director.py` içine, `DirectorTests` sınıfına ekle:

```python
def test_agenda_retry_stays_pending_after_six_cycles(self) -> None:
    import pending as pq
    item = pq.new_pending(pq.utcnow(), ["agenda_similar:1.000:2026-12-16"])
    now = pq.utcnow()
    for _ in range(8):
        item = pq.bump_agenda(item, now, ["agenda_similar:1.000:2026-12-16"])
    self.assertEqual(item["status"], "pending")
    self.assertIn("next_try_at", item)
    self.assertGreaterEqual(item["cycles"], 8)

def test_http_402_is_infra_deferred(self) -> None:
    import io
    import urllib.error

    class PayClient:
        model = "fake"

        def complete(self, system, user, category="general"):
            raise urllib.error.HTTPError(
                "https://example.test/chat", 402, "Payment Required",
                hdrs={}, fp=io.BytesIO(b""),
            )

    wire, meta = rd.plan(CHAR, "2026-11-26", dict(rd.DEFAULT_WORLD), "", CATALOG, PayClient())
    self.assertIsNone(wire)
    self.assertTrue(meta.get("infra"))
    self.assertEqual(meta.get("reason"), "infra_deferred")
```

`RetryQueueTests.test_reaches_failed_after_max_cycles` bugün ajandanın 6. turda `failed` olmasını bekliyor. Aynı kurulumu koru; beklenen sonuç:

```python
self.assertEqual(rep["director"][0]["result"], "pending")
self.assertEqual(meta["status"], "pending")
self.assertIn("next_try_at", meta)
```

Aynı sınıfa ekle: meta `status` `"failed"`, `agenda.json` yok, `next_try_at` geçmiş. `retry_day` istemciyi çağırmalı; `client.users` boş olmamalı.

- [ ] **Step 2: Run tests to verify they fail**

Run: `PYTHONPATH=tools/director python3 -m unittest tools.director.test_director.DirectorTests.test_agenda_retry_stays_pending_after_six_cycles tools.director.test_director.DirectorTests.test_http_402_is_infra_deferred tools.director.test_director.RetryQueueTests.test_reaches_failed_after_max_cycles`

Expected: FAIL. `bump_agenda` yok, 402 `content_rejected`, eski test `failed` beklerken yeni assertion kırmızı.

- [ ] **Step 3: Implement retry, 402, and failed reopen**

`pending.bump_agenda`: `cycles` artar, `status` `"pending"`, `next_try_at` `now + backoff_minutes(cycles)` . `max_cycles` yok.

`llm_resilience.classify_http`: `code == 402` için `"daily_quota"` dön. 429 zaten kota/geçici.

`run_director.plan` `except` bloğunda `HTTPError` için `classify_http` bak. `daily_quota`, `transient_429`, `server_5xx`, `timeout` ise mevcut infra sözlüğünü dön. `URLError` ve timeout aynı. 401/403/400 içerik veya anahtar hatası olarak kalır; cycles yakabilir.

`retry_day`: ajanda kaydı `failed` ve dosya yoksa `status` `"pending"` yapıp dene. Başarısız içerikte `pq.bump` yerine `pq.bump_agenda`. Infra hâlâ `defer_infra`. Surf `bump` değişmez.

`MAX_ATTEMPTS = 2` aynı kalır. Klon ve yatış doğrulaması değişmez.

- [ ] **Step 4: Run tests to verify they pass**

Run: `PYTHONPATH=tools/director python3 -m unittest tools.director.test_director`

Run: `PYTHONPATH=tools/director python3 -m unittest tools.director.test_life_rhythm.CloneGateTests.test_similar_agenda_rejected_routine_below_threshold_ok`

Expected: PASS. Benzer plan reddi durur. Surf `failed` tavanı durur.

- [ ] **Step 5: Do not commit**

---

### Task 2: Bugünün planı yoksa eski plan yaşamı sürmez

**Files:**
- Modify: `hub/live_scheduler.py`
- Modify: `hub/server.py`
- Test: `hub/test_pending_retry.py`
- Test: `hub/test_hub.py`

**Interfaces:**
- Consumes: `LiveScheduler.agendas`, `out_root/<current_day>/<agent_id>/agenda.json`
- Produces: `LiveScheduler.today_agenda(agent_id: str) -> dict | None` — yalnız `current_day`; önceki gün klasörüne bakmaz
- Produces: `_agenda_for`, `_dm_agendas`, `_effective_agendas` `today_agenda` kullanır. Plan yoksa `_effective_agendas` o ajanı sözlüğe koymaz; boş `{"blocks": []}` ile eski gün oynatılmaz
- Produces: `device_sync_payload(...)["agenda"]` bugünün planı yoksa `None`
- Produces: `/api/home` hayattaki ajan ve bugünün planı yoksa `now_doing` = `{"intent": "wait", "room": "Salon", "note": "Bugünün planı bekleniyor"}`
- Produces: `/api/agents` `agenda` alanı `today_agenda`

- [ ] **Step 1: Write the failing test**

`hub/test_pending_retry.py` içine yeni sınıf `DayPlanLockTests(unittest.TestCase)`. `AID = "desp-cast-01"`.

```python
def setUp(self) -> None:
    self.tmp = tempfile.TemporaryDirectory()
    self.addCleanup(self.tmp.cleanup)
    base = Path(self.tmp.name)
    self.s = ls.LiveScheduler(
        cast_path=FIXTURE, data_root=base, offline=True, budget_limit=1000,
    )
```

Bu sınıfta `setUp` tick atmaz. Replay testi `tick_now(datetime(2026, 11, 29, 10, 0))` çağırır. `world.get_agent(AID)` tick öncesi ajanı yoksa `get_agent(AID, "Mira", "socialite")` ile oluştur.

```python
def test_missing_today_agenda_does_not_replay_yesterday(self) -> None:
    ydir = self.s.out_root / "2026-11-28" / AID
    ydir.mkdir(parents=True, exist_ok=True)
    yesterday = {
        "day": "2026-11-28",
        "agent_id": AID,
        "blocks": [
            {"start_min": 540, "dur_min": 60, "intent": "disari", "atoms": ["yuru"], "ai": "none",
             "note": "Yağmurda yürüyüş"},
            {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
        ],
    }
    (ydir / "agenda.json").write_text(json.dumps(yesterday), encoding="utf-8")
    today_agenda = self.s.out_root / "2026-11-29" / AID / "agenda.json"
    if today_agenda.exists():
        today_agenda.unlink()
    self.s.agendas.pop(AID, None)
    before = list(self.s.social.get_agent(AID).get("episodes") or [])
    self.s.tick_now(datetime(2026, 11, 29, 10, 0))
    after = list(self.s.social.get_agent(AID).get("episodes") or [])
    new_today = [e for e in after if e not in before and e.get("day") == "2026-11-29"]
    self.assertFalse(any("Yağmurda yürüyüş" in str(e.get("text") or "") for e in new_today))
    self.assertIsNone(self.s.today_agenda(AID))
    self.assertIsNone(self.s.device_sync_payload(AID, now=datetime(2026, 11, 29, 10, 0))["agenda"])
    self.assertEqual(self.s._dm_agendas(), {})
```

`/api/home` için aynı kurulumda HTTP sunucusu aç; `now_doing["intent"]` `"wait"` ve `now_doing["note"]` `"Bugünün planı bekleniyor"`.

`tools/director/test_life_rhythm.py` `test_hydrate_agendas_k10_schedules_base_sessions` SessionEngine’e doğrudan ajanda verir; scheduler fallback’ini ölçmez. Bu testi değiştirme. Scheduler tarafı `_dm_agendas` boşluğu ile kilitlenir.

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONPATH=tools/director python3 -m unittest hub.test_pending_retry.DayPlanLockTests.test_missing_today_agenda_does_not_replay_yesterday`

Expected: FAIL. `today_agenda` yok veya sync dünün planını verir.

- [ ] **Step 3: Cut the fallback**

`today_agenda(agent_id)`:

1. `self.agendas.get(agent_id)` varsa ve `day` alanı yoksa veya `current_day` ise onu dön.
2. Yoksa yalnız `out_root / current_day / agent_id / agenda.json` oku.
3. Önceki güne bakma.

Şu çağrıları `today_agenda` yap:

- `_agenda_for`, `_dm_agendas`, `_effective_agendas`
- `_start_day_body` önceki gün kapanışı: `prev_agendas.get(aid) or self._load_agenda_file(aid, prev_day)` — `latest_approved_agenda` yok. Önceki günün kendi planı yoksa o gün için lived kapanışı yapma.
- `tick_now` gün flip ihtiyaç flush: yalnız `prev_agendas_flush` veya `_load_agenda_file(aid, prev_day_flush)`. Önceki günün planı yoksa o ajanı flush etme.
- `start_day` `sleep_agenda = wire` — `latest_approved_agenda` yok. `wire is None` ise `apply_sleep_for_day` çağırma.
- `device_sync_payload`: `agenda = self.today_agenda(agent_id) if ag["alive"] else None`
- `server.py` satır 567 ve 595: `latest_approved_agenda` yerine `today_agenda`

Plan yokken `_sync_rooms_from_agendas` odayı `Salon` yapar, `presence` `"home"`. Cihaz taze heartbeat verse bile hub bekleme gününde odayı dünün `out` yerinde bırakmaz; Task 6 cihazı da bekletir.

`latest_approved_agenda` silinmek zorunda değil. Yaşam yolundan çıkar. Yorumlardaki “son onaylı plan oynar” cümlelerini bu davranışa göre düzelt.

`start_day` `step_day(..., agenda=prev_agendas.get(aid))` bugünün planı yokken `agenda=None` geçirir. Oda dünkü plandan kurulmaz.

- [ ] **Step 4: Run tests to verify they pass**

Run: `PYTHONPATH=tools/director python3 -m unittest hub.test_pending_retry.DayPlanLockTests`

Run: `PYTHONPATH=tools/director python3 -m unittest hub.test_hub.HubIntegrationTests.test_device_sync_sleep_hint_from_agenda`

Expected: PASS. Bugünün planı bellekteyken sync hâlâ o planı verir.

- [ ] **Step 5: Do not commit**

---

### Task 3: Bekleme gününde hayat donar, kira ödenir

**Files:**
- Modify: `hub/live_scheduler.py`
- Modify: `tools/director/world_sim.py`
- Test: `hub/test_pending_retry.py`

**Interfaces:**
- Consumes: `today_agenda` from Task 2
- Produces: `WorldState.pay_rent_without_agenda(agent_id: str, day: str, minute: int) -> bool`
- Produces: `WorldState.step_day(..., wait_day: bool = False)` — `wait_day` True ise `_step_physical_health` ve `_step_investment` çalışmaz; `_step_food_and_rent` çalışır
- Produces: `apply_due_lived_actions(..., agenda=None)` kira dışında lived uygulamaz; kapı teslimi de durur
- Produces: plan yokken `_integrate_living_needs` o ajanı atlar
- Produces: hub, planı olmayan ajanı `run_daily_posts` ve `try_comment_batch` cast listesine koymaz

- [ ] **Step 1: Write the failing test**

Kira vadesi `start_day` içindeki `step_day` sırasında ilerler. Bu yüzden değerler ilk tick’ten önce yazılır. `rent_due_in_days = 1` gece `0` olur ve ödeme kuyruğa girer.

```python
def test_wait_day_pays_rent_and_freezes_needs(self) -> None:
    ag = self.s.world.get_agent(AID)
    ag["rent_due_in_days"] = 1
    ag["money"] = 20000
    ag["illness"] = 20
    ag["sleep_debt_min"] = 40
    hunger_before = ag["needs"]["hunger"]
    pet = ag.get("pet")
    pet_hunger = None if not isinstance(pet, dict) else pet.get("hunger")
    money_before = int(ag["money"])
    self.s.tick_now(datetime(2026, 11, 29, 11, 0))
    ag = self.s.world.get_agent(AID)
    rent = int(ag["rent_amount"])
    self.assertEqual(int(ag["money"]), money_before - rent)
    self.assertEqual(ag["needs"]["hunger"], hunger_before)
    self.assertEqual(int(ag["illness"]), 20)
    self.assertEqual(int(ag["sleep_debt_min"]), 40)
    if pet_hunger is not None:
        self.assertEqual(ag["pet"]["hunger"], pet_hunger)
    eps = [e for e in self.s.social.get_agent(AID).get("episodes") or [] if e.get("day") == "2026-11-29"]
    self.assertTrue(any(e.get("kind") == "rent" for e in eps))
    self.assertFalse(any(e.get("kind") in {"meal", "work", "order", "pet", "surf", "dm"} for e in eps))
```

Mira yaş maliyeti 55 altındaysa 0’dır; para farkı yalnız kira olmalıdır.

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONPATH=tools/director python3 -m unittest hub.test_pending_retry.DayPlanLockTests.test_wait_day_pays_rent_and_freezes_needs`

Expected: FAIL

- [ ] **Step 3: Freeze the wait day**

`start_day` bugünün `wire` değeri yoksa `step_day(..., wait_day=True, agenda=None, skip_sleep=True)`.

`wait_day=True` iken:

- yaş ve kira vadesi işler
- `_step_physical_health` atlanır; `illness` ve `health` değişmez
- `_step_investment` atlanır
- `_queue_lived_day` yine kurulur ki kira pending yazılsın; diğer kuyruklar Task uygulamasında lived kapısında kesilir

`apply_due_lived_actions`: `agenda is None` ise yalnız `_rent_pay_pending` varsa `_pay_rent_lived` çalışır. Uyanık olma şartı yok. Yemek, iş, sipariş, lüks, evcil, ilaç, danışmanlık, yatırım, eşya, kapı alma çalışmaz. Yeni fonksiyon adı: mevcut metodun başında bu dal; ayrı `pay_rent_without_agenda` aynı ödemeyi çağırır.

`_apply_lived_now`: `today_agenda(aid) is None` ise `agenda=None` geçir.

`_integrate_living_needs`: planı olmayan ajanı atla.

`apply_sleep_for_day` eski planla çağrılmaz (Task 2).

`_tick_body_interrupt_relief`: planı olmayan ajanı atla.

`start_day` `run_daily_posts` çağrısından önce cast’i süzer: yalnız `today_agenda(aid)` dolu ajanlar kalır.

`tick_now` `do_feed` turunda `try_comment_batch` için `cast=living` yerine planı olan ajanları geçirir. `feed_social.py` imzası değişmez.

DM: `_dm_agendas` boş; `hydrate_agendas` taban oturum eklemez. `engine.step_to` planı olmayan ajan için yeni mesaj yazmaz.

Kira satırı mevcut `_pay_rent_lived` metnini kullanır.

- [ ] **Step 4: Run test to verify it passes**

Run: `PYTHONPATH=tools/director python3 -m unittest hub.test_pending_retry`

Expected: PASS

- [ ] **Step 5: Do not commit**

---

### Task 4: Geç gelen plan o andan sonrasını başlatır

**Files:**
- Modify: `hub/live_scheduler.py`
- Modify: `tools/director/retry_pending.py`
- Modify: `tools/director/block_executor.py`
- Test: `hub/test_pending_retry.py`

**Interfaces:**
- Consumes: `activate_day_agenda(agent_id, day, wire, cast_row, social, catalog) -> dict`
- Consumes: `ensure_media_for_agenda`, surf `session_writer.generate`, `generate_ai_order`
- Produces: `LiveScheduler.activate_arrived_plan(agent_id: str, day: str, wire: dict, minute: int) -> None`
- Produces: `block_executor.execute_due_blocks(..., arrived_min: dict[str, int] | None = None)` — `arrived_min[aid]` varsa `start_min + dur_min <= arrived_min[aid]` olan blok yazılmaz ve öğün/iş uygulamaz
- Produces: surf üretimi yalnız `start_min >= minute` bloklar; geçmiş `start_min` için episode yazılmaz

- [ ] **Step 1: Write the failing test**

```python
def test_late_plan_skips_missed_morning_and_starts_rest(self) -> None:
    wire = {
        "day": "2026-11-29",
        "agent_id": AID,
        "blocks": [
            {"start_min": 480, "dur_min": 30, "intent": "uyanma", "atoms": ["kahve"], "ai": "none"},
            {"start_min": 765, "dur_min": 40, "intent": "disari", "atoms": ["yuru"], "ai": "none",
             "note": "Oglen yuruyusu"},
            {"start_min": 900, "dur_min": 50, "intent": "surf", "atoms": ["pc_surf"], "ai": "surf"},
            {"start_min": 1320, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"], "ai": "none"},
        ],
    }
    adir = self.s.out_root / "2026-11-29" / AID
    adir.mkdir(parents=True, exist_ok=True)
    (adir / "agenda.json").write_text(json.dumps(wire), encoding="utf-8")
    self.s.agendas[AID] = wire
    self.s.current_minute = 840  # 14:00
    self.s.activate_arrived_plan(AID, "2026-11-29", wire, 840)
    self.s._record_agenda_progress("2026-11-29", 840)
    eps = [e for e in self.s.social.get_agent(AID).get("episodes") or [] if e.get("day") == "2026-11-29"]
    self.assertFalse(any("Oglen yuruyusu" in str(e.get("text") or e.get("note") or "") for e in eps))
    self.assertFalse(any(int(e.get("minute") or 0) == 765 for e in eps))
    self.assertEqual(self.s.world.get_agent(AID).get("sleep_applied_day"), "2026-11-29")
```

Medya ve sipariş LLM ister. Test `offline` hub’da `activate_arrived_plan` çağrısının `ensure_media_for_agenda` ve sipariş denemesine girdiğini sahte dünya ile doğrula: `client` yoksa üretim atlanır; fonksiyon yine `sleep_applied_day` yazar. Ayrı birim: `activate_arrived_plan` içinde `start_min < 840` surf için `session_0765.json` oluşmaz.

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONPATH=tools/director python3 -m unittest hub.test_pending_retry.DayPlanLockTests.test_late_plan_skips_missed_morning_and_starts_rest`

Expected: FAIL. `activate_arrived_plan` yok.

- [ ] **Step 3: Activate the arrived plan**

`retry_day` planı diske yazıp `activate_day_agenda` çağırdıktan sonra hub, `retried` görünce her çözülen ajan için `activate_arrived_plan(aid, day, wire, current_minute)` çağırır. `retry_pending` medya/surf/sipariş bilmez; hub bilir.

`activate_arrived_plan`:

1. `world.activate_day_agenda` — uyku bir kez (`sleep_applied_day` zaten bugünse `_step_sleep` çıkar), history.
2. `agendas[aid] = wire`
3. `ensure_media_for_agenda` — start_day ile aynı try/except.
4. Surf: `start_min >= minute` ve dosya yoksa üret; başarıda episode `minute=start_min`. `start_min < minute` için paket ve episode yok.
5. Sipariş: `should_try_shop` ve para kapısı start_day ile aynı. `lived_due_minutes` shop dakikası `minute` değerinden küçükse `_pending_shop` dakikasını `minute` yap; aynı gün `shop` lived işaretli değilse bir kez dene.
6. `_plan_arrived_min[aid] = minute` kaydet; scheduler state’e yaz, restart unutmasın.

`_record_agenda_progress` `execute_due_blocks(..., arrived_min=self._plan_arrived_min)` geçirir.

Plan gelişinde süren blok (`start_min <= minute < start_min+dur_min`) yazılır. Bitmiş blok yazılmaz.

DM hydrate Task 2 `_dm_agendas` ile yeni planı alır.

- [ ] **Step 4: Run tests to verify they pass**

Run: `PYTHONPATH=tools/director python3 -m unittest hub.test_pending_retry.DayPlanLockTests`

Run: `PYTHONPATH=tools/director python3 -m unittest tools.director.test_lived_clock`

Expected: PASS

- [ ] **Step 5: Do not commit**

---

### Task 5: Web bekleme metni

**Files:**
- Modify: `hub/web/api-map.js`
- Modify: `hub/web/lab/canli.js`
- Test: `hub/test_web_adversarial.py`

**Interfaces:**
- Consumes: `/api/home` `now_doing.intent == "wait"` from Task 2
- Produces: `mapHome(...).doing === "Bugünün planı bekleniyor"`
- Produces: `canli.js` üst satır ve durum sayfası bu cümleyi gösterir; `"Henüz güncellenmedi"` yazılmaz

- [ ] **Step 1: Write the failing test**

`WebAdversarialTests` içine, mevcut `API_NODE_PRELUDE` ile:

```javascript
m = A.mapHome(home({ now_doing: { intent: "wait", ai: "none", atoms: [], room: "Salon", note: "Bugünün planı bekleniyor" } }), ctx);
if (m.doing !== "Bugünün planı bekleniyor") throw new Error("wait " + m.doing);
```

Python metod adı: `test_wait_intent_label`. `now_doing: null` hâlâ `"Bekliyor"` kalır; mevcut assertion durur.

`canli.js` için dosyada `"Bugünün planı bekleniyor"` geçtiğini ve `S.doing === "Bekliyor"` dalının bu cümleyi `"Henüz güncellenmedi"` yapmadığını assert et.

- [ ] **Step 2: Run test to verify it fails**

Run: `PYTHONPATH=tools/director python3 -m unittest hub.test_web_adversarial.WebAdversarialTests.test_wait_intent_label`

Expected: FAIL

- [ ] **Step 3: Map the wait intent**

`INTENT_TR.wait = "Bugünün planı bekleniyor"`.

`canli.js` `renderTop` ve `statusBodyHtml`: `S.doing === "Bugünün planı bekleniyor"` ise o cümleyi yaz. `S.doing === "Bekliyor"` eski “Henüz güncellenmedi” dalında kalabilir.

Yeni ekran yok. `DESIGN.md` yoksa mevcut canlı kabuk stilleri kullanılır.

- [ ] **Step 4: Run test to verify it passes**

Run: `PYTHONPATH=tools/director python3 -m unittest hub.test_web_adversarial.WebAdversarialTests.test_wait_intent_label`

Expected: PASS. Bu dosyadaki önceden kırmızı `DESP_API` / birincil gezinme testlerini yeşile boyama.

- [ ] **Step 5: Do not commit**

Tarayıcı kontrolü: yerel hub bu görevden sonra ayaktaysa bekleme gününde üst satırı masaüstü ve mobil genişlikte oku. Hub yoksa veya canlıya alma yoksa bunu Task 7’de not et; canlı siteye yazma.

---

### Task 6: Cihaz eski günü yeni gün gibi oynatmaz

**Files:**
- Modify: `src/agenda.cpp`
- Modify: `include/agenda.h`
- Modify: `src/hub_device.cpp`
- Modify: `src/game_clock.cpp`
- Modify: `include/game_clock.h`
- Modify: `hub/live_scheduler.py` (yalnız Task 2 yetmezse sync `game_day`)
- Test: `hub/test_hub.py`
- Test: `hub/test_pending_retry.py`

**Interfaces:**
- Consumes: sync `game_day`, `game_minute`, `agenda` null — Task 2
- Produces: NVS anahtarları `plan` ve `day` (`YYYY-MM-DD`)
- Produces: `agendaBegin` NVS yüklemez; `clearToEmpty("boot")`
- Produces: `agendaClearFromHub` NVS `plan` kaydını da siler
- Produces: `gameClockMinutes()` bir önceki örneğe göre geri sarınca (dakika küçülünce) `agendaClearFromHub` çağrılır; yeni gün planı ancak sonraki hub sync ile gelir
- Produces: hub aynı gün koparsa, o gün için sync ile alınmış plan gün bitene kadar yerelde sürebilir

- [ ] **Step 1: Write the failing tests**

```python
def test_device_sync_without_today_plan_sends_null_agenda(self):
    aid = "desp-cast-01"
    self.sched.agendas.pop(aid, None)
    p = self.sched.out_root / self.sched.current_day / aid / "agenda.json"
    if p.exists():
        p.unlink()
    y = self.sched.out_root / "2026-11-28" / aid
    y.mkdir(parents=True, exist_ok=True)
    (y / "agenda.json").write_text(json.dumps({
        "day": "2026-11-28", "agent_id": aid,
        "blocks": [{"start_min": 600, "dur_min": 60, "intent": "is", "atoms": ["pc_surf"], "ai": "none"}],
    }), encoding="utf-8")
    payload = self.sched.device_sync_payload(aid, now=datetime(2026, 11, 29, 10, 0))
    self.assertIsNone(payload["agenda"])
    self.assertEqual(payload["game_day"], "2026-11-29")
```

Bu test Task 2 sonrası yeşil olabilir. Firmware kilidi ayrı:

```python
def test_firmware_boot_does_not_load_nvs_plan(self):
    src = (ROOT / "src" / "agenda.cpp").read_text(encoding="utf-8")
    begin = src.split("void agendaBegin()", 1)[1].split("void agendaUpdate()", 1)[0]
    self.assertNotIn("loadAgendaNvs", begin)
    self.assertIn("clearToEmpty", begin)
    clock = (ROOT / "src" / "game_clock.cpp").read_text(encoding="utf-8")
    self.assertIn("agendaClearFromHub", clock)
```

`HubIntegrationTests` içine ekle. `ROOT` bu dosyada tanımlı değilse `Path(__file__).resolve().parent.parent` kullan.

- [ ] **Step 2: Run tests to verify they fail**

Run: `PYTHONPATH=tools/director python3 -m unittest hub.test_hub.HubIntegrationTests.test_firmware_boot_does_not_load_nvs_plan hub.test_hub.HubIntegrationTests.test_device_sync_without_today_plan_sends_null_agenda`

Expected: FAIL. `agendaBegin` hâlâ `loadAgendaNvs` çağırır.

- [ ] **Step 3: Stop boot replay and midnight replay**

`agendaBegin`: `memset`, `s.on = true`, `clearToEmpty("boot")`. `loadAgendaNvs` yok.

`agendaApplyHubJson` başarılı olunca NVS’e plan ile birlikte hub’un son `game_day` değerini yaz. `hub_device` sync işlerken `game_day` string’ini `agendaSetHubDay` ile saklar.

`agendaClearFromHub`: RAM temizliği + NVS `plan` ve `day` sil.

`gameClockUpdate`: önceki `gameClockMinutes()` değerinden küçük yeni dakika, gün sarmasıdır. O anda `agendaHasPlan()` ise `agendaClearFromHub`. Hub aynı gün kopuksa sarma olmadan plan kalır.

`gameClockSetMinutes` hub senkronudur; sarma sayılmaz. Yalnız serbest akan saatte geri sarma temizler.

Hub `agenda: null` zaten `agendaClearFromHub` çağırır. Task 2 bunu bugünün planı yokken gönderir.

Cihaz bekleme pozu: boş ajanda, mevcut boş pozisyon. Yeni poz adı yok.

Yükleme, seri port ve reset yok. `pio run` ortamı varsa derle; yoksa kaynak testi yeter.

- [ ] **Step 4: Run tests to verify they pass**

Run: `PYTHONPATH=tools/director python3 -m unittest hub.test_hub.HubIntegrationTests.test_firmware_boot_does_not_load_nvs_plan hub.test_hub.HubIntegrationTests.test_device_sync_without_today_plan_sends_null_agenda`

Expected: PASS

- [ ] **Step 5: Do not commit**

---

### Task 7: Dar doğrulama

**Files:**
- Test only

- [ ] **Step 1: Check memory, then run focused tests in order**

Run: `free -h`

Available 8 GB altındaysa dur ve durumu söyle.

Sonra tek tek:

```bash
PYTHONPATH=tools/director python3 -m unittest tools.director.test_director
PYTHONPATH=tools/director python3 -m unittest tools.director.test_life_rhythm
PYTHONPATH=tools/director python3 -m unittest tools.director.test_lived_clock
PYTHONPATH=tools/director python3 -m unittest hub.test_pending_retry
PYTHONPATH=tools/director python3 -m unittest hub.test_hub.HubIntegrationTests.test_device_sync_without_today_plan_sends_null_agenda hub.test_hub.HubIntegrationTests.test_firmware_boot_does_not_load_nvs_plan hub.test_hub.HubIntegrationTests.test_device_sync_sleep_hint_from_agenda
PYTHONPATH=tools/director python3 -m unittest hub.test_web_adversarial.WebAdversarialTests.test_wait_intent_label
```

Expected: each command PASS.

- [ ] **Step 2: Do not deploy, flash, or commit**
