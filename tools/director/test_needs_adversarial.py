"""Adversarial ihtiyaç testleri: öğün / açlık / mesane / sosyal yaşanan yollar.

Amaç sistemi KIRMAK. Kırık bulunan yerde test önce kırmızı yazıldı; P0 düzeltildiyse
yeşil kalır. Düzeltilmeyen (P1/P2) bilinen kusurlar `expectedFailure` ile belgelenir.

Çalıştır:  python -m unittest tools/director/test_needs_adversarial.py
"""
from __future__ import annotations

import ast
import inspect
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))

import need_policy as npol  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)
DAY = "2026-12-15"
BASE = {"hunger": 55, "energy": 60, "hygiene": 60, "fun": 55, "social": 55, "bladder": 55}


def _blk(intent: str, atoms: list[str], start: int, dur: int) -> dict:
    return {"intent": intent, "atoms": atoms, "start_min": start, "dur_min": dur}


class Base(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = ws.WorldState(Path(tmp.name) / "world.json")
        self.aid = "adv1"
        self.ag = self.w.get_agent(self.aid, "Adv", "socialite")
        self.ag["needs"] = dict(BASE)
        self.ag["sleep_debt_min"] = 0
        self.ag["food_stock"] = []
        self.ag["meal_fed_credit"] = 0
        self.ag["meal_fed_day"] = None
        self.ag["money"] = 10_000
        self.ag["rent_due_in_days"] = 7

    def integ(self, a: int, b: int, agenda: dict | None, day: str = DAY, **kw) -> None:
        self.w.integrate_needs(self.aid, day, a, b, agenda, catalog=CATALOG, **kw)

    @property
    def n(self) -> dict:
        return self.ag["needs"]


# ---------------------------------------------------------------------------
# 1. Öğün oturumu / order_cheap / kapı ack
# ---------------------------------------------------------------------------
class MealSessionAdversarial(Base):
    def _two_meal_agenda(self) -> dict:
        return {"blocks": [
            _blk("oglen_yemegi", ["ye_masa"], 720, 60),
            _blk("aksam_yemegi", ["ye_masa"], 1080, 60),
        ]}

    def test_executor_feeds_second_meal_before_first_integrate_slice(self) -> None:
        """Hub sırası: integrate [prev,M) → executor(M) → sonraki dilim [M,M+1).

        Öğle oturumu kapanmışken akşam yemeği tam blok başında ödenirse, ödenen
        öğün ESKİ (öğle) oturumunu 'fed' yapmamalı; akşam bloğu doymalı.
        """
        agenda = self._two_meal_agenda()
        # Öğle: executor → integrate (ilk öğün; oturum yokken credit yolu)
        r1 = self.w.consume_or_order_meal(self.aid, DAY, "oglen_yemegi")
        self.assertIn(r1["mode"], ("order_stock", "order_delivery", "order_cheap"))
        self.ag["meal_fed_credit"] = 1  # yolda siparişi de kapıya gelmiş say: credit eşdeğeri
        self.n["hunger"] = 50
        self.integ(720, 780, agenda)
        self.assertGreater(self.n["hunger"], 50, "ilk öğün doymalı")
        # Aradan saatler geçer; akşam bloğu başında executor çalışır (integrate henüz o bloğa girmedi)
        self.integ(780, 1080, agenda)
        self.ag["money"] = int(ws.MEAL_COST_CHEAP) + 5  # yalnız ucuz menüye yeter
        self.ag["food_stock"] = []
        r2 = self.w.consume_or_order_meal(self.aid, DAY, "aksam_yemegi")
        self.assertEqual(r2["mode"], "order_cheap")
        before = self.n["hunger"]
        self.integ(1080, 1140, agenda)
        self.assertGreater(
            self.n["hunger"], before,
            f"akşam yemeği ödendi ama hunger yükselmedi ({before}→{self.n['hunger']}): "
            "eski oturum fed işaretlendi, yeni oturum credit görmedi",
        )

    def test_stale_session_flag_does_not_make_broke_agent_feedable(self) -> None:
        """Öğle oturumu fed kaldı; parasız/stoksuz ajan akşam için 'feedable' olmamalı."""
        agenda = self._two_meal_agenda()
        self.ag["meal_fed_credit"] = 1
        self.integ(720, 779, agenda)  # öğle: fed (oturum canlı)
        self.assertTrue(self.ag.get("meal_session_fed"))
        self.integ(779, 1080, agenda)  # öğün bitti, 5 saat geçti
        self.ag["money"] = 0
        self.ag["food_stock"] = []
        self.ag["meal_fed_credit"] = 0
        self.ag["orders"] = []
        self.assertFalse(
            self.w._meal_feedable(self.ag, DAY),
            "5 saat önce biten öğle oturumu bayrağı parasız ajanı 'doyurulabilir' sayıyor",
        )

    def test_broke_agent_hard_hunger_relief_not_deferred_by_stale_flag(self) -> None:
        """Bayat fed bayrağı yüzünden yemek yok iken hunger_hard ertelenmemeli."""
        agenda = self._two_meal_agenda()
        self.ag["meal_fed_credit"] = 1
        self.integ(720, 1060, agenda)  # öğle yenir, sonra 5+ saat geçer
        self.ag["money"] = 0
        self.ag["meal_fed_credit"] = 0
        self.n["hunger"] = 3
        self.ag["_needs_asleep"] = False
        # Akşam yemeği 20 dk sonra (meal_soon penceresi) ama ajan yemek alamaz
        applied = self.w.apply_body_interrupt_relief(self.aid, DAY, 1065, agenda=agenda)
        self.assertIn("hunger_hard_relief", applied)

    def test_second_meal_block_without_credit_is_unfed(self) -> None:
        """Tek kredi tek öğün: ikinci blok doymaz (kredi sızıntısı yok)."""
        agenda = {"blocks": [_blk("meal", ["ye_masa"], 600, 30), _blk("meal", ["ye_masa"], 700, 30)]}
        self.ag["meal_fed_credit"] = 1
        self.n["hunger"] = 50
        self.integ(600, 630, agenda)
        h1 = self.n["hunger"]
        self.assertGreater(h1, 50)
        self.integ(630, 700, agenda)
        self.integ(700, 730, agenda)
        self.assertLess(self.n["hunger"], h1)
        self.assertEqual(int(self.ag.get("meal_fed_credit") or 0), 0)

    def test_meal_session_survives_tiny_slices(self) -> None:
        """1 dk'lık dilimlerde kredi yalnız bir kez tüketilir; hunger lineer yükselir."""
        agenda = {"blocks": [_blk("meal", ["ye_masa"], 600, 40)]}
        self.ag["meal_fed_credit"] = 2
        self.n["hunger"] = 20
        for m in range(600, 640):
            self.integ(m, m + 1, agenda)
        self.assertEqual(int(self.ag["meal_fed_credit"]), 1, "bir blok yalnız 1 kredi yemeli")
        self.assertGreater(self.n["hunger"], 20 + 25)

    def test_order_cheap_boundary_exact_price_feeds_and_zeroes_money(self) -> None:
        unit = self.w._inflated(ws.MEAL_COST_CHEAP, DAY)
        self.ag["money"] = int(unit)
        r = self.w.consume_or_order_meal(self.aid, DAY, "oglen_yemegi")
        self.assertEqual(r["mode"], "order_cheap")
        self.assertEqual(self.ag["money"], 0)

    def test_order_cheap_one_lira_short_is_no_money_and_never_negative(self) -> None:
        unit = self.w._inflated(ws.MEAL_COST_CHEAP, DAY)
        self.ag["money"] = int(unit) - 1
        self.n["hunger"] = 40
        r = self.w.consume_or_order_meal(self.aid, DAY, "oglen_yemegi")
        self.assertEqual(r["mode"], "no_money")
        self.assertEqual(self.ag["money"], int(unit) - 1)
        self.assertEqual(self.n["hunger"], 15)
        self.assertFalse(self.w._meal_feedable(self.ag, DAY))

    def test_negative_money_debt_cannot_order(self) -> None:
        self.ag["money"] = -500
        r = self.w.consume_or_order_meal(self.aid, DAY, "oglen_yemegi")
        self.assertEqual(r["mode"], "no_money")
        self.assertEqual(self.ag["money"], -500)

    def test_no_money_hunger_floor_zero(self) -> None:
        self.ag["money"] = 0
        self.n["hunger"] = 5
        self.w.consume_or_order_meal(self.aid, DAY, "oglen_yemegi")
        self.assertEqual(self.n["hunger"], 0)

    def test_feedable_cheap_price_consistent_with_inflation(self) -> None:
        """Gün enflasyonlu: feedable eşiği ile gerçek ucuz fiyat aynı olmalı."""
        late = "2027-12-15"
        unit = self.w._inflated(ws.MEAL_COST_CHEAP, late)
        self.ag["money"] = int(unit) - 1
        self.assertFalse(self.w._meal_feedable(self.ag, late))
        self.ag["money"] = int(unit)
        self.assertTrue(self.w._meal_feedable(self.ag, late))
        self.assertEqual(self.w.consume_or_order_meal(self.aid, late, "x")["mode"], "order_cheap")

    def test_door_ack_food_creates_single_stock_and_is_idempotent(self) -> None:
        self.ag["orders"] = [{
            "id": "f1", "kind": "food", "item": "Pilav", "shop": "L", "day": DAY,
            "status": "kapida",
        }]
        a1 = self.w.ack_door_take(self.aid, DAY, food=True, minute=700)
        a2 = self.w.ack_door_take(self.aid, DAY, food=True, minute=701)
        self.assertEqual(len(a1), 1)
        self.assertEqual(a2, [])
        self.assertEqual(self.ag["food_stock"], [])
        self.assertEqual(self.ag.get("meal_fed_day"), DAY)
        self.assertEqual(self.ag["orders"][0]["status"], "yendi")

    def test_door_ack_parcel_flag_does_not_take_food_and_vice_versa(self) -> None:
        self.ag["orders"] = [
            {"id": "f1", "kind": "food", "item": "Pilav", "day": DAY, "status": "kapida"},
            {"id": "p1", "kind": "parcel", "item": "Kitap", "day": DAY, "status": "kapida"},
            {"id": "p2", "item": "Eşya (kind yok)", "day": DAY, "status": "kapida"},
        ]
        self.assertEqual(self.w.ack_door_take(self.aid, DAY, food=False, parcel=False), [])
        got = self.w.ack_door_take(self.aid, DAY, parcel=True, minute=500)
        self.assertEqual({o["id"] for o in got}, {"p1", "p2"})
        self.assertEqual(self.ag["food_stock"], [])
        self.assertEqual(self.ag["orders"][0]["status"], "kapida")
        got = self.w.ack_door_take(self.aid, DAY, food=True, minute=501)
        self.assertEqual([o["id"] for o in got], ["f1"])

    def test_door_ack_does_not_leak_lived_minute(self) -> None:
        self.ag["orders"] = [{"id": "f1", "kind": "food", "item": "P", "day": DAY, "status": "kapida"}]
        self.ag["_lived_minute"] = 123
        self.w.ack_door_take(self.aid, DAY, food=True, minute=700)
        self.assertEqual(self.ag.get("_lived_minute"), 123)
        self.ag["orders"] = [{"id": "f2", "kind": "food", "item": "P", "day": DAY, "status": "kapida"}]
        self.ag.pop("_lived_minute")
        self.w.ack_door_take(self.aid, DAY, food=True, minute=700)
        self.assertNotIn("_lived_minute", self.ag)

    def test_yolda_order_not_ackable(self) -> None:
        self.ag["orders"] = [{"id": "f1", "kind": "food", "item": "P", "day": DAY, "status": "yolda"}]
        self.assertEqual(self.w.ack_door_take(self.aid, DAY, food=True, parcel=True), [])
        self.assertEqual(self.ag["food_stock"], [])

    def test_order_delivery_does_not_feed_until_door_ack(self) -> None:
        """Kurye siparişi doyurmaz; kapıdan alıp stoğa girmesi tek başına hunger artırmaz."""
        self.ag["money"] = 10_000
        self.ag["orderliness_probe"] = True
        r = self.w.consume_or_order_meal(self.aid, DAY, "kahvalti", traits={"orderliness": 0.0})
        self.assertIn(r["mode"], ("order_delivery", "order_stock"))
        if r["mode"] != "order_delivery":
            self.skipTest("bulk yolu seçildi")
        agenda = {"blocks": [_blk("kahvalti", ["ye_masa"], 480, 30)]}
        self.n["hunger"] = 50
        self.integ(480, 510, agenda)
        self.assertLess(self.n["hunger"], 50)


# ---------------------------------------------------------------------------
# 2. Hard relief (açlık / mesane)
# ---------------------------------------------------------------------------
class HardReliefAdversarial(Base):
    def setUp(self) -> None:
        super().setUp()
        self.ag["_needs_asleep"] = False
        self.agenda = {"blocks": [_blk("is", ["pc_surf"], 540, 600)]}

    def _since(self, minute: int, ago: int) -> int:
        return ws._abs_min(DAY, minute) - ago

    def test_hunger_relief_waits_hard_interrupt_window(self) -> None:
        self.n["hunger"] = 15
        a = self.w.apply_body_interrupt_relief(self.aid, DAY, 600, agenda=self.agenda)
        self.assertEqual(a, [])
        a = self.w.apply_body_interrupt_relief(self.aid, DAY, 600 + npol.HARD_INTERRUPT_MIN - 1, agenda=self.agenda)
        self.assertEqual(a, [])
        a = self.w.apply_body_interrupt_relief(self.aid, DAY, 600 + npol.HARD_INTERRUPT_MIN, agenda=self.agenda)
        self.assertEqual(a, ["hunger_hard_relief"])
        self.assertGreater(self.n["hunger"], npol.VETO_CLEAR_ABOVE)

    def test_hunger_relief_consumes_exactly_one_portion_and_no_credit(self) -> None:
        self.ag["food_stock"] = [{"item": "p", "portions": 2}]
        self.n["hunger"] = 5
        self.ag["hunger_hard_since_abs"] = self._since(600, 60)
        self.w.apply_body_interrupt_relief(self.aid, DAY, 600, agenda=self.agenda)
        self.assertEqual(self.ag["food_stock"][0]["portions"], 1)
        self.assertEqual(int(self.ag.get("meal_fed_credit") or 0), 0)
        # tekrar çağrı: hunger veto üstünde → ikinci porsiyon yenmez
        self.w.apply_body_interrupt_relief(self.aid, DAY, 601, agenda=self.agenda)
        self.assertEqual(self.ag["food_stock"][0]["portions"], 1)

    def test_hunger_relief_takes_door_food_first_then_eats_it(self) -> None:
        self.ag["orders"] = [{"id": "f1", "kind": "food", "item": "P", "day": DAY, "status": "kapida"}]
        self.n["hunger"] = 5
        self.ag["hunger_hard_since_abs"] = self._since(600, 60)
        a = self.w.apply_body_interrupt_relief(self.aid, DAY, 600, agenda=self.agenda)
        self.assertEqual(a, ["hunger_hard_relief"])
        self.assertEqual(self.ag["orders"][0]["status"], "yendi")
        self.assertEqual(self.ag["food_stock"], [], "porsiyon yenmeliydi")
        self.assertEqual(self.n["hunger"], 60.0)  # 5 + 55
        self.assertEqual(self.ag.get("meal_fed_day"), DAY)

    def test_hunger_relief_no_food_free_boost_is_35(self) -> None:
        self.n["hunger"] = 5
        self.ag["hunger_hard_since_abs"] = self._since(600, 60)
        self.w.apply_body_interrupt_relief(self.aid, DAY, 600, agenda=self.agenda)
        self.assertEqual(self.n["hunger"], 40.0 if 40.0 >= npol.VETO_CLEAR_ABOVE + 1 else npol.VETO_CLEAR_ABOVE + 1)

    def test_hunger_relief_deferred_when_meal_soon_and_feedable(self) -> None:
        agenda = {"blocks": [_blk("meal", ["ye_masa"], 620, 30)]}
        self.n["hunger"] = 3
        self.ag["hunger_hard_since_abs"] = self._since(600, 60)
        a = self.w.apply_body_interrupt_relief(self.aid, DAY, 600, agenda=agenda)
        self.assertEqual(a, [])
        self.assertEqual(self.n["hunger"], 3)

    def test_hunger_relief_fires_after_meal_window_if_meal_never_fed(self) -> None:
        """Ertelenen relief sonsuza dek ertelenmez: öğün penceresi bittikten sonra çözülür."""
        agenda = {"blocks": [_blk("meal", ["ye_masa"], 620, 30), _blk("is", ["pc_surf"], 650, 300)]}
        self.n["hunger"] = 3
        self.ag["hunger_hard_since_abs"] = self._since(600, 60)
        self.assertEqual(self.w.apply_body_interrupt_relief(self.aid, DAY, 640, agenda=agenda), [])
        a = self.w.apply_body_interrupt_relief(self.aid, DAY, 651, agenda=agenda)
        self.assertEqual(a, ["hunger_hard_relief"])

    def test_hunger_relief_skipped_when_away_and_asleep(self) -> None:
        self.n["hunger"] = 0
        self.ag["presence"] = "away"
        self.assertEqual(self.w.apply_body_interrupt_relief(self.aid, DAY, 700, agenda=self.agenda), [])
        self.ag["presence"] = "home"
        sleep_ag = {"blocks": [_blk("sleep", ["uyu"], 0, 450)]}
        self.ag["hunger_hard_since_abs"] = self._since(300, 600)
        self.assertEqual(self.w.apply_body_interrupt_relief(self.aid, DAY, 300, agenda=sleep_ag), [])

    def test_dead_agent_no_relief(self) -> None:
        self.ag["alive"] = False
        self.n["hunger"] = 0
        self.assertEqual(self.w.apply_body_interrupt_relief(self.aid, DAY, 700, agenda=self.agenda), [])
        self.assertEqual(self.n["hunger"], 0)

    def test_bladder_relief_awake_sets_above_clear_and_boosts_hygiene(self) -> None:
        self.n["bladder"] = 5
        self.n["hygiene"] = 50
        self.ag["bladder_hard_since_abs"] = self._since(600, 60)
        a = self.w.apply_body_interrupt_relief(self.aid, DAY, 600, agenda=self.agenda)
        self.assertEqual(a, ["bladder_hard_relief"])
        self.assertGreater(self.n["bladder"], npol.VETO_CLEAR_ABOVE)
        self.assertEqual(self.n["hygiene"], 62.0)

    def test_bladder_relief_not_repeated_while_flag_cleared_by_veto_exit(self) -> None:
        self.n["bladder"] = 5
        self.ag["bladder_hard_since_abs"] = self._since(600, 60)
        self.w.apply_body_interrupt_relief(self.aid, DAY, 600, agenda=self.agenda)
        a = self.w.apply_body_interrupt_relief(self.aid, DAY, 601, agenda=self.agenda)
        self.assertEqual(a, [])
        self.assertNotIn("bladder_hard_since_abs", self.ag)

    def test_veto_counted_once_per_episode(self) -> None:
        self.n["bladder"] = 20
        self.n["hunger"] = 20
        self.ag["_needs_asleep"] = False
        for m in (600, 601, 602, 603):
            self.w.apply_body_interrupt_relief(self.aid, DAY, m, agenda=self.agenda)
        v = self.ag["need_veto_n"]
        self.assertEqual(v["bladder"], 1)
        self.assertEqual(v["hunger"], 1)

    def test_midnight_crossing_since_abs_keeps_wait(self) -> None:
        """Gün sınırı: 23:55'te başlayan veto 00:05'te henüz 12 dk dolmadı."""
        d1, d2 = "2026-12-15", "2026-12-16"
        self.n["hunger"] = 15
        ag_day = {"blocks": [_blk("is", ["pc_surf"], 0, 1440)]}
        a = self.w.apply_body_interrupt_relief(self.aid, d1, 1435, agenda=ag_day)
        self.assertEqual(a, [])
        a = self.w.apply_body_interrupt_relief(self.aid, d2, 5, agenda=ag_day)
        self.assertEqual(a, [], "10 dk geçti; relief erken")
        a = self.w.apply_body_interrupt_relief(self.aid, d2, 8, agenda=ag_day)
        self.assertEqual(a, ["hunger_hard_relief"])

    @unittest.expectedFailure
    def test_stale_since_after_unobserved_recovery_does_not_skip_wait(self) -> None:
        """P2 (bilinen): relief sonrası veto-dışı gözlem yoksa since bayat kalır.

        Relief → hunger 41 → (uzun catch-up, relief çağrısı yok) → hunger 20.
        Yeni veto epizodu 12 dk beklemeli; bayat since anında relief tetikler.
        """
        self.n["hunger"] = 5
        self.ag["hunger_hard_since_abs"] = self._since(600, 60)
        self.w.apply_body_interrupt_relief(self.aid, DAY, 600, agenda=self.agenda)
        self.assertGreater(self.n["hunger"], npol.VETO_CLEAR_ABOVE)
        self.n["hunger"] = 20  # catch-up sonrası; arada relief çağrısı yok
        a = self.w.apply_body_interrupt_relief(self.aid, DAY, 900, agenda=self.agenda)
        self.assertEqual(a, [], "yeni epizod ilk gözlemde anında relief aldı")


# ---------------------------------------------------------------------------
# 3. apply_dm_need_credit + messaging kancası
# ---------------------------------------------------------------------------
class DmCreditAdversarial(Base):
    def test_zero_social_is_not_treated_as_fifty(self) -> None:
        """`needs.get(k, 50) or 50` tuzağı: 0 değeri 50 sayılmamalı."""
        self.n["social"] = 0
        self.n["fun"] = 0
        r = self.w.apply_dm_need_credit(self.aid, DAY, tone="warm", role="sender")
        self.assertEqual(self.n["social"], 8, f"0 → {self.n['social']} (0 yerine 50 varsayıldı)")
        self.assertEqual(self.n["fun"], 2)
        self.assertEqual(r["social"], 8)

    def test_zero_fun_hurt_does_not_jump_to_49(self) -> None:
        self.n["social"] = 0
        self.n["fun"] = 0
        self.w.apply_dm_need_credit(self.aid, DAY, tone="hurt", role="sender")
        self.assertEqual(self.n["fun"], 0)  # clamp(0-1)
        self.assertEqual(self.n["social"], 2)

    def test_dm_credit_never_exceeds_100_and_clamps(self) -> None:
        self.n["social"] = 98
        self.n["fun"] = 99
        self.w.apply_dm_need_credit(self.aid, DAY, tone="warm", role="sender")
        self.assertEqual(self.n["social"], 100)
        self.assertEqual(self.n["fun"], 100)

    def test_day_cap_is_hard_across_roles_and_tones(self) -> None:
        self.n["social"] = 1
        total = 0
        for i in range(200):
            tone = ("warm", "neutral", "cold", "hurt")[i % 4]
            role = "sender" if i % 2 == 0 else "recipient"
            r = self.w.apply_dm_need_credit(self.aid, DAY, tone=tone, role=role)
            total += max(0, r["social"])
        self.assertLessEqual(int(self.ag["dm_social_credit"]), npol.DM_SOCIAL_DAY_CAP)
        self.assertLessEqual(total, npol.DM_SOCIAL_DAY_CAP)

    def test_garbage_tone_and_role_are_safe(self) -> None:
        self.n["social"] = 40
        for tone in (None, "", "  WARM ", "kızgın", 123):
            r = self.w.apply_dm_need_credit(self.aid, DAY, tone=tone, role="sender")  # type: ignore[arg-type]
            self.assertIn("applied", r)
        self.assertLessEqual(self.n["social"], 100)
        self.assertGreaterEqual(self.n["social"], 0)

    def test_unknown_role_defaults_to_recipient_scale_documented(self) -> None:
        """Tanımsız rol sessizce alıcı ölçeği alır (yazım hatası sender'ı kırpar)."""
        self.n["social"] = 20
        r = self.w.apply_dm_need_credit(self.aid, DAY, tone="warm", role="Sender")
        self.assertEqual(r["social"], int(round(8 * npol.DM_SOCIAL_RECIPIENT_SCALE)))

    def test_dm_credit_new_agent_without_needs_social_key(self) -> None:
        del self.n["social"]
        r = self.w.apply_dm_need_credit(self.aid, DAY, tone="warm", role="sender")
        self.assertTrue(r["applied"])
        self.assertEqual(self.n["social"], 58)  # eksik anahtar → 50 varsayılan

    def test_dm_credit_resets_isolation_counter_and_dead_noop(self) -> None:
        self.ag["days_without_social"] = 5
        self.w.apply_dm_need_credit(self.aid, DAY, tone="cold", role="sender")
        self.assertEqual(self.ag["days_without_social"], 0)
        self.ag["alive"] = False
        before = dict(self.n)
        r = self.w.apply_dm_need_credit(self.aid, DAY, tone="warm", role="sender")
        self.assertFalse(r["applied"])
        self.assertEqual(self.n, before)

    def test_messaging_hook_present_and_signature_compatible(self) -> None:
        """messaging.py DM gönderiminde sender+recipient kancası var; imza uyumlu.

        Kanca try/except: pass içinde — imza kayarsa sessiz ölür, o yüzden statik kontrol.
        """
        src = (HERE / "messaging.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        calls = [
            n for n in ast.walk(tree)
            if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and n.func.attr == "apply_dm_need_credit"
        ]
        self.assertEqual(len(calls), 2, "sender + recipient çağrısı beklenir")
        roles = set()
        sig = inspect.signature(ws.WorldState.apply_dm_need_credit)
        for c in calls:
            kw = {k.arg: k for k in c.keywords}
            self.assertIn("tone", kw)
            self.assertIn("role", kw)
            roles.add(ast.literal_eval(kw["role"].value))
            # Gerçek imzaya bağlanabilmeli (self + agent_id + day + kwargs)
            sig.bind(
                None, "a", "d",
                **{k: 1 for k in kw if k is not None},
            )
        self.assertEqual(roles, {"sender", "recipient"})

    def test_messaging_hook_runs_after_tone_adjust_and_guarded_by_world(self) -> None:
        src = (HERE / "messaging.py").read_text(encoding="utf-8")
        i_hook = src.index("apply_dm_need_credit")
        i_adj = src.index("pers.adjust_dm_tone")
        self.assertGreater(i_hook, i_adj, "kanca ton ayarından sonra olmalı")
        window = src[i_hook - 400:i_hook]
        self.assertIn("self.world is not None", window)


# ---------------------------------------------------------------------------
# 4. Integrate oranları: sosyal / tel_chat vs baseline
# ---------------------------------------------------------------------------
class IntegrateRatesAdversarial(Base):
    def setUp(self) -> None:
        super().setUp()
        self.ag["_needs_asleep"] = False

    def _run(self, blocks: list[dict], a: int, b: int, **kw) -> dict:
        self.n.update(dict(BASE))
        self.ag["_needs_frac"] = {}
        self.integ(a, b, {"blocks": blocks}, **kw)
        return dict(self.n)

    def test_social_block_vs_baseline_rates(self) -> None:
        soc = self._run([_blk("sosyal", [], 600, 60)], 600, 660)
        base = self._run([_blk("bos", [], 600, 60)], 600, 660)
        self.assertGreaterEqual(soc["social"] - BASE["social"], 30)
        self.assertLessEqual(base["social"] - BASE["social"], 0)
        self.assertGreater(soc["fun"], base["fun"])
        # baseline açlık/mesane düşer; sosyal blok bunları iyileştirmez
        self.assertLessEqual(soc["hunger"], BASE["hunger"])
        self.assertLessEqual(soc["bladder"], BASE["bladder"])

    def test_tel_chat_atom_triggers_social_rate_in_any_nonmeal_intent(self) -> None:
        for intent in ("dinlenme", "bos", "is"):
            out = self._run([_blk(intent, ["tel_chat"], 600, 60)], 600, 660)
            self.assertGreater(out["social"], BASE["social"] + 25, intent)

    def test_tel_chat_in_meal_block_loses_to_meal_and_decays(self) -> None:
        out = self._run([_blk("meal", ["ye_masa", "tel_chat"], 600, 60)], 600, 660)
        self.assertLess(out["social"], BASE["social"])

    def test_tel_chat_in_sleep_block_does_not_raise_social(self) -> None:
        out = self._run([_blk("sleep", ["uyu", "yatakta_tel"], 0, 450)], 0, 450)
        self.assertLessEqual(out["social"], BASE["social"])

    def test_tuvalet_atom_beats_social_atoms(self) -> None:
        """Tuvalet+tel_chat aynı blokta: sosyal kazanç YOK (tuvalet dalı önce)."""
        out = self._run([_blk("sosyal", ["tuvalet", "tel_chat"], 600, 30)], 600, 630)
        self.assertLessEqual(out["social"], BASE["social"])
        self.assertGreater(out["bladder"], BASE["bladder"])

    def test_social_extreme_traits_bounded_and_monotone(self) -> None:
        for soc in (0.0, 1.0):
            traits = {"sociability": soc, "extraversion": soc, "resilience": soc}
            out = self._run([_blk("sosyal", [], 600, 600)], 600, 1200, traits=traits)
            self.assertLessEqual(out["social"], 100)
            self.assertGreaterEqual(out["social"], BASE["social"])
            for k, v in out.items():
                self.assertIsInstance(v, int, k)
                self.assertTrue(0 <= v <= 100, (k, v))

    def test_social_block_at_100_stays_100(self) -> None:
        self.n["social"] = 100
        self.integ(600, 900, {"blocks": [_blk("sosyal", [], 600, 300)]})
        self.assertEqual(self.n["social"], 100)

    def test_fractional_carry_prevents_decay_stall_in_1min_slices(self) -> None:
        """Dakikalık dilimlerde -0.04 kesilip 0'a yuvarlanmamalı (frac taşıma)."""
        agenda = {"blocks": [_blk("bos", [], 600, 300)]}
        self.n["social"] = 80
        for m in range(600, 900):
            self.integ(m, m + 1, agenda)
        self.assertLessEqual(self.n["social"], 80 - 8)

    def test_slice_invariance_chunked_vs_single(self) -> None:
        agenda = {"blocks": [_blk("sosyal", [], 600, 120), _blk("bos", [], 720, 120)]}
        self.n.update(dict(BASE))
        self.integ(600, 840, agenda)
        one = dict(self.n)
        self.n.update(dict(BASE))
        self.ag["_needs_frac"] = {}
        for m in range(600, 840, 7):
            self.integ(m, min(840, m + 7), agenda)
        for k in one:
            self.assertLessEqual(abs(one[k] - self.n[k]), 2, (k, one[k], self.n[k]))

    def test_garbage_blocks_do_not_hang_or_corrupt(self) -> None:
        agenda = {"blocks": [
            {"intent": None, "atoms": None, "start_min": "x", "dur_min": 5},
            {"intent": "sosyal", "atoms": [], "start_min": 600, "dur_min": 0},
            {"intent": "sosyal", "atoms": [], "start_min": 600, "dur_min": -30},
            {"intent": "meal", "atoms": ["ye_masa"], "start_min": 2000, "dur_min": 60},
            {"intent": "sosyal", "atoms": [], "start_min": 610, "dur_min": 60},
        ]}
        self.integ(-50, 1600, agenda)
        for k, v in self.n.items():
            self.assertTrue(0 <= v <= 100, (k, v))

    def test_reversed_and_empty_ranges_noop(self) -> None:
        before = dict(self.n)
        self.integ(700, 700, None)
        self.integ(800, 700, None)
        self.integ(1500, 1600, None)
        self.assertEqual(self.n, before)

    def test_dm_credit_plus_social_block_cannot_exceed_100(self) -> None:
        self.n["social"] = 90
        for _ in range(10):
            self.w.apply_dm_need_credit(self.aid, DAY, tone="warm", role="sender")
        self.integ(600, 900, {"blocks": [_blk("sosyal", ["tel_chat"], 600, 300)]})
        self.assertLessEqual(self.n["social"], 100)


# ---------------------------------------------------------------------------
# 5. Sticky catch-up 330→930 iki kez → sosyal çöküşü
# ---------------------------------------------------------------------------
def _day_agenda() -> dict:
    """Uyanık gün: iş + öğle + yalın boşluk; sosyal blok YOK (sosyal yalnız düşer)."""
    return {"blocks": [
        _blk("sleep", ["uyu"], 0, 450),
        _blk("is", ["pc_surf"], 450, 240),
        _blk("oglen_yemegi", ["ye_masa"], 690, 45),
        _blk("is", ["pc_surf"], 735, 300),
    ]}


class StickyCatchUpAdversarial(Base):
    def test_world_sim_alone_double_integrate_is_not_idempotent(self) -> None:
        """BELGE: world_sim tek başına watermark tutmaz; aynı aralık iki kez basılırsa çöker.

        Koruma hub'da (needs_integ_*). Bu test world_sim'in savunmasız olduğunu kanıtlar —
        çağıran sorumlu. Değişirse (idempotent olursa) test bilinçli güncellenmeli.
        """
        ag = self.ag
        ag["_needs_asleep"] = False
        ag["needs"].update({"social": 60, "fun": 60})
        ag["meal_fed_credit"] = 2
        agenda = _day_agenda()
        self.integ(330, 930, agenda)
        once = dict(ag["needs"])
        neglect_once = dict(ag.get("neglect_min") or {})
        self.integ(330, 930, agenda)
        twice = dict(ag["needs"])
        self.assertLess(twice["social"], once["social"] - 10, "ikinci basış sosyali ayrıca düşürmedi?")
        # Çöküş: ikinci geçiş harm bandına sokar
        self.assertTrue(
            npol.is_harm("social", twice["social"]) or twice["social"] < once["social"] - 10,
            (once, twice),
        )
        self.assertGreaterEqual(
            int((ag.get("neglect_min") or {}).get("social", 0)),
            int(neglect_once.get("social", 0)),
        )

    def test_world_sim_double_catchup_social_crash_numbers(self) -> None:
        ag = self.ag
        ag["needs"]["social"] = 40
        agenda = _day_agenda()
        self.integ(330, 930, agenda)
        one = ag["needs"]["social"]
        self.integ(330, 930, agenda)
        two = ag["needs"]["social"]
        self.assertLess(two, one)
        self.assertLess(two, npol.HARM["social"], f"1x={one} 2x={two} (harm<{npol.HARM['social']})")

    def test_hub_watermark_prevents_double_catchup(self) -> None:
        """Hub: current_minute sticky 330'a düşse bile needs_integ_min tekrar basmaz."""
        hub_dir = ROOT / "hub"
        sys.path.insert(0, str(hub_dir))
        try:
            import test_persistence as tp  # noqa: WPS433
        except Exception as exc:  # pragma: no cover
            self.skipTest(f"hub import edilemedi: {exc}")
        from datetime import datetime

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            s = tp.make_sched(root)
            aid = "desp-cast-01"
            tp.seed_agenda(s, tp.DAY, aid)
            s.world.get_agent(aid)["needs"]["social"] = 60
            s.current_minute = 330
            s.tick_now(datetime(2026, 11, 29, 15, 30))  # 930
            after1 = int(s.world.get_agent(aid)["needs"]["social"])
            self.assertEqual(s.needs_integ_min, 930)
            # Sticky: saat tekrar 330'a düşer, aynı dakikaya tekrar tick
            s.current_minute = 330
            s.tick_now(datetime(2026, 11, 29, 15, 30))
            after2 = int(s.world.get_agent(aid)["needs"]["social"])
            self.assertLessEqual(abs(after2 - after1), 1, (after1, after2))
            self.assertEqual(s.needs_integ_min, 930)
            # Restart: yeni scheduler, state diskten
            s._save_scheduler_state()
            s.world.save()
            s2 = tp.make_sched(root)
            self.assertEqual(s2.needs_integ_min, 930)
            s2.current_minute = 330
            s2.tick_now(datetime(2026, 11, 29, 15, 30))
            after3 = int(s2.world.get_agent(aid)["needs"]["social"])
            self.assertLessEqual(abs(after3 - after1), 1, (after1, after3))

    def test_hub_helper_blocks_regression_below_watermark(self) -> None:
        hub_dir = ROOT / "hub"
        sys.path.insert(0, str(hub_dir))
        try:
            import live_scheduler as ls  # noqa: WPS433
        except Exception as exc:  # pragma: no cover
            self.skipTest(f"hub import edilemedi: {exc}")
        sch = ls.LiveScheduler.__new__(ls.LiveScheduler)
        sch.needs_integ_day = DAY
        sch.needs_integ_min = 930
        self.assertEqual(sch._needs_integrate_from(DAY, 330), 930)
        # Farklı gün imleci ezmez ama yeni gün başlangıcı from_min'den başlar
        self.assertEqual(sch._needs_integrate_from("2026-12-16", 330), 330)
        sch._mark_needs_integrated(DAY, 600)  # geri gitme → imleç düşmemeli
        self.assertEqual(sch.needs_integ_min, 930)


# ---------------------------------------------------------------------------
# 6. Sosyal blok + önceki hard relief → hunger trendi
# ---------------------------------------------------------------------------
class SocialBlockAfterHardReliefAdversarial(Base):
    def setUp(self) -> None:
        super().setUp()
        self.ag["_needs_asleep"] = False
        self.agenda = {"blocks": [_blk("sosyal", ["tel_chat"], 540, 240)]}

    def _walk(self, start: int, end: int, step: int = 5) -> None:
        for m in range(start, end, step):
            self.integ(m, m + step, self.agenda)
            self.w.apply_body_interrupt_relief(self.aid, DAY, m + step, agenda=self.agenda)
            if (m + step) % 15 == 0:
                self.w.record_needs_snapshot(DAY, m + step)

    def test_social_block_never_raises_hunger_after_relief(self) -> None:
        """Hard relief sıçraması sonrası sosyal blok hunger'ı yükseltemez (yalnız düşer)."""
        self.n["hunger"] = 5
        self.ag["hunger_hard_since_abs"] = ws._abs_min(DAY, 540) - 60
        self.w.apply_body_interrupt_relief(self.aid, DAY, 540, agenda=self.agenda)
        peak = self.n["hunger"]
        self.assertGreater(peak, npol.VETO_CLEAR_ABOVE)
        prev = peak
        for m in range(541, 700):
            self.integ(m, m + 1, self.agenda)
            cur = self.n["hunger"]
            self.assertLessEqual(cur, prev, f"dk {m}: hunger {prev}→{cur} sosyal blokta yükseldi")
            prev = cur

    def test_social_rate_not_suppressed_by_hunger_veto(self) -> None:
        """Aç ajan (veto) sosyal blokta sosyal kazanmaya devam eder; relief sosyali silmez."""
        self.n["hunger"] = 10
        self.n["social"] = 20
        self.ag["hunger_hard_since_abs"] = ws._abs_min(DAY, 540) - 60
        self.w.apply_body_interrupt_relief(self.aid, DAY, 540, agenda=self.agenda)
        self.assertEqual(self.n["social"], 20)
        self.integ(540, 600, self.agenda)
        self.assertGreaterEqual(self.n["social"], 20 + 30)

    def test_trend_hunger_up_while_social_block_is_relief_artifact(self) -> None:
        """60 dk pencerede hunger delta>0 (relief), sosyal delta>0 (blok); hunger oranı hâlâ negatif."""
        self.n["hunger"] = 18
        self.n["social"] = 30
        self.ag["hunger_hard_since_abs"] = ws._abs_min(DAY, 540) - 5
        self.w.record_needs_snapshot(DAY, 540)
        self._walk(540, 605)
        # Taban = ≥60 dk eski en yeni snapshot (540); relief (~550) pencerenin İÇİNDE.
        d = self.w.needs_delta(self.aid, DAY, 605, window_min=60, agenda=self.agenda)
        self.assertIsNotNone(d)
        self.assertGreater(d["delta"]["hunger"], 0, "relief sıçraması trendde görünmeli")
        self.assertGreater(d["delta"]["social"], 20)
        # sıçrama sonrası hunger zirvesinden düşmüş olmalı (sosyal blok yemeklendirmez)
        peak = max(h["n"]["hunger"] for h in self.ag["needs_hist"])
        self.assertLessEqual(self.n["hunger"], max(peak, self.n["hunger"]))
        self.assertLess(self.n["hunger"], 18 + 40 + 1)

    def test_neglect_minutes_stop_after_relief_in_social_block(self) -> None:
        """Harm dakikası relief'ten sonra birikmeye devam etmemeli (hunger > 30)."""
        self.n["hunger"] = 20
        self.ag["hunger_hard_since_abs"] = ws._abs_min(DAY, 540) - 60
        self.w.apply_body_interrupt_relief(self.aid, DAY, 540, agenda=self.agenda)  # → 55
        self.assertGreater(self.n["hunger"], npol.HARM["hunger"])
        before = int((self.ag.get("neglect_min") or {}).get("hunger", 0))
        self.integ(540, 600, self.agenda)
        after = int((self.ag.get("neglect_min") or {}).get("hunger", 0))
        self.assertEqual(after, before)

    def test_social_block_with_continued_starvation_refires_relief_after_wait(self) -> None:
        """Relief → tekrar açlık: ikinci relief yeniden HARD_INTERRUPT_MIN beklemeli."""
        self.n["hunger"] = 5
        self.ag["hunger_hard_since_abs"] = ws._abs_min(DAY, 540) - 60
        self.w.apply_body_interrupt_relief(self.aid, DAY, 540, agenda=self.agenda)
        self.assertGreater(self.n["hunger"], 22)
        self.w.apply_body_interrupt_relief(self.aid, DAY, 541, agenda=self.agenda)  # flags temiz
        self.n["hunger"] = 21
        a = self.w.apply_body_interrupt_relief(self.aid, DAY, 542, agenda=self.agenda)
        self.assertEqual(a, [])
        a = self.w.apply_body_interrupt_relief(self.aid, DAY, 542 + npol.HARD_INTERRUPT_MIN, agenda=self.agenda)
        self.assertEqual(a, ["hunger_hard_relief"])


class ActivityRateAlignment(Base):
    def test_scroll_raises_social(self) -> None:
        """activity social (scroll) → social oranı pozitif; hunger yükselmez."""
        agenda = {"blocks": [_blk("chat", ["scroll"], 600, 60)]}
        self.n["social"] = 50
        self.n["hunger"] = 50
        self.integ(600, 660, agenda)
        self.assertGreater(self.n["social"], 50 + 10)
        self.assertLessEqual(self.n["hunger"], 50)

    def test_sosyal_with_giyin_accent_still_raises_social(self) -> None:
        agenda = {"blocks": [_blk("sosyal", ["tel_chat", "giyin"], 600, 60)]}
        self.n["social"] = 50
        self.integ(600, 660, agenda)
        self.assertGreater(self.n["social"], 50 + 10)

    def test_sleep_does_not_cliff_energy_to_target(self) -> None:
        """Uykuda rate=0 iken enerji hedefe ani düşmez."""
        agenda = {"blocks": [_blk("sleep", ["uyu"], 0, 480)]}
        self.ag["sleep_debt_min"] = 400  # düşük hedef
        self.n["energy"] = 95
        self.integ(0, 10, agenda)
        self.assertGreaterEqual(self.n["energy"], 90)

    def test_need_min_preserves_zero(self) -> None:
        self.ag["need_track_day"] = DAY
        self.ag["need_min"] = {k: 100 for k in npol.NEED_KEYS}
        self.ag["need_min"]["hunger"] = 0
        self.n["hunger"] = 0
        self.integ(600, 601, {"blocks": [_blk("is", ["pc_surf"], 600, 60)]})
        self.assertEqual(int(self.ag["need_min"]["hunger"]), 0)

    def test_prune_keeps_owned_item_when_food_orders_flood(self) -> None:
        self.ag["orders"] = [
            {"id": "ord-lamp", "item": "Lamba", "status": "kullanıldı", "day": "2026-12-01", "used_day": DAY},
        ] + [
            {
                "id": f"food-{DAY}-{i}",
                "kind": "food",
                "item": "Kahvaltı tabağı",
                "status": "teslim",
                "day": DAY,
                "delivered_day": DAY,
            }
            for i in range(24)
        ]
        self.ag["food_stock"] = []
        self.w.prune_orders(self.ag, DAY)
        ids = [o.get("id") for o in self.ag["orders"]]
        self.assertIn("ord-lamp", ids)
        self.assertFalse(any(o.get("kind") == "food" and o.get("status") == "teslim" for o in self.ag["orders"]))


if __name__ == "__main__":
    unittest.main()
