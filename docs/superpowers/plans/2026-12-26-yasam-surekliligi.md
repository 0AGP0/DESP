# Yaşam sürekliliği Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Yapay zekâ karaktere özel gün yazar; kapı yalnız yaşanabilirliğe bakar; plan gecikince hayat son yaşanan geceden sürer ve izleyici bekleme yazısı görmez.

**Architecture:** Kişilik ritmi isteme metninde ipucu kalır, red nedeni olmaz. Plan yokken dünün işi oynatılmaz; son yaşanan yatış/uyanış geceyi tamamlar. İhtiyaç, evcil, kapı, ilaç, hastalık sürer. Web ve cihaz uyku veya ev halini gösterir.

**Tech Stack:** Python hub/director `unittest`, mevcut web eşlemesi, ESP32-C3 senkron ipucu.

**Spec:** `docs/superpowers/specs/2026-12-26-yasam-surekliligi-design.md`

## Global Constraints

- Host saati düzeltmez. 18:50 de 22:10 da kabul edilir.
- Sahte şablon gün yok. Dünün birebir kopyası yeni gün değil.
- Eski günün işi, yürüyüşü, şarkısı, yemeği yeni gün gibi oynamaz.
- Plan yokken yatırım ve yeni sipariş yazılmaz.
- Commit yok.
- Canlı hub ve gerekirse C3 yazılır. USB yalnız `/dev/serial/by-id/usb-Espressif_USB_JTAG_serial_debug_unit_48:F6:EE:13:D3:18-if00`.
- UI metni Türkçe; “Bugünün planı bekleniyor” kalkar.

## Review Focus

- 18:50 yatışlı, tek öğünlü, kısa plan kabul edilir.
- Plan yokken 06:30’da `/api/home` `now_doing.intent` `sleep` olur, `wait` olmaz.
- Plan yokken dünkü yürüyüş notu bugüne yazılmaz.
- Plan yokken tokluk değişir; kira yine ödenir.
- Hiç yaşanmış gece yoksa uyanış/yatış uydurulmaz; o anki hal kalır.

---

### Task 1: Kapı yalnız yaşanabilirlik

**Files:**
- Modify: `tools/director/validate_agenda.py`
- Modify: `tools/director/run_director.py`
- Test: `tools/director/test_director.py`
- Test: `tools/director/test_life_rhythm.py`
- Test: `tools/director/test_sleep.py`

**Interfaces:**
- Produces: `validate(agenda, catalog, rhythm=None)` kişilik penceresi, öğün sayısı, banyo sayısı, toplam süre, 18:00 yatış tabanı ile red vermez. Karışık oda, bilinmeyen atom, çakışma, gün sonu uyku bloğu durur.

- [ ] **Step 1:** `test_life_rhythm.py` içinde 18:50 yatışın `bedtime_pref` üretmediğini yaz; `test_director.py` içinde tek öğün ve kısa sürenin geçtiğini yaz.
- [ ] **Step 2:** Testleri çalıştır, kırmızı gör.
- [ ] **Step 3:** `validate` içinden sıkı redleri çıkar. `SYSTEM_PROMPT` ve retry notunda saati öneri yap, zorunlu pencere yazma. Klon kapısı kalsın.
- [ ] **Step 4:** İlgili director/rhythm/sleep testleri yeşil.

### Task 2: Plan yokken gece ve bakım

**Files:**
- Modify: `hub/live_scheduler.py`
- Modify: `tools/director/world_sim.py`
- Modify: `hub/server.py`
- Test: `hub/test_pending_retry.py`

**Interfaces:**
- Produces: `continuity_night(agent_id) -> {bedtime, wake} | None` son yaşanan geceden. Plan yokken `now_doing` uyku veya ev uyanıklığı. `_integrate_living_needs` plansızken de akar. `apply_due_lived_actions(..., agenda=None)` kira + evcil + kapı + ilaç.

- [ ] **Step 1:** `test_pending_retry.py` içinde 06:30 uyku, 10:00 ev, ihtiyaç değişimi, yürüyüş yok, evcil bakımı testlerini yaz.
- [ ] **Step 2:** Kırmızı gör.
- [ ] **Step 3:** Süreklilik geceyi uygula. Dünün gündüz bloklarını yürütme. `wait` üretme.
- [ ] **Step 4:** `hub.test_pending_retry` yeşil.

### Task 3: Görünüm ve cihaz

**Files:**
- Modify: `hub/web/api-map.js`
- Modify: `hub/web/lab/canli.js`
- Modify: `hub/live_scheduler.py` `device_sync_payload`
- Modify: `src/hub_device.cpp` gerekirse
- Test: `hub/test_web_adversarial.py`

**Interfaces:**
- Consumes: Task 2 `now_doing` ve `hint_pose`
- Produces: plan yok + gece → `hint_pose=uyu`, `hint_room=Yatak`. UI uyku/ev metni.

- [ ] **Step 1:** Web testinden bekleme cümlesini çıkar; uyku/ev beklentisini yaz.
- [ ] **Step 2:** Kırmızı gör.
- [ ] **Step 3:** Eşlemeyi ve cihaz ipucunu bağla. Eski tam planı yeni gün diye gönderme.
- [ ] **Step 4:** Web testi yeşil.

### Task 4: Akşamdan ertesi gün planı

**Files:**
- Modify: `hub/live_scheduler.py`
- Test: `hub/test_pending_retry.py`

**Interfaces:**
- Produces: kabul edilmiş bugünün yatışı başladıktan sonra yarının `agenda.json` üretimi. Varsa gece yarısı `start_day` onu yükler.

- [ ] **Step 1:** Yatış sonrası yarın planı denendiğini gösteren testi yaz.
- [ ] **Step 2:** Kırmızı gör.
- [ ] **Step 3:** Tick içinde bir kez dene; başarısızsa pending kalsın.
- [ ] **Step 4:** Test yeşil.

### Task 5: Doğrulama ve canlı

- [ ] Dar testler, sonra ilgili paketler sırayla.
- [ ] Cihaz kodu değiştiyse C3 derle ve yalnız Espressif by-id ile yaz.
- [ ] Railway’e yalnız kod yükle; diskteki dünya korunsun.
- [ ] Canlıda 26 Aralık planı yeniden denensin; `/api/home` bekleme yazmasın.
- [ ] Commit/push yok.
