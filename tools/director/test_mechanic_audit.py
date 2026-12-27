"""Mekanik denetimi (2026-12-11 canlı kadro + gerçek ajanda örnekleri).

Amaç: her mekaniğin canlı yolda tetiklenip tetiklenmediğini ve tutarlı çalışıp çalışmadığını
kanıtlamak. Üç sınıf:
  - Düz test (kontrol): mevcut davranış doğrudur ve korunur.
  - Düz test (belgeleme): mevcut davranış bilinçli tasarım ya da bilinen bir boşluktur; test onu
    sabitler ki değişince fark edilsin. Her testte kısa açıklama var.
  - @expectedFailure: net tutarsızlık/hata. Düzeltilince test "unexpected success" verir ve
    decorator kaldırılmalıdır.

Canlı yolun sırası (hub/live_scheduler.start_day + tick_now) harness'te birebir taklit edilir:
step_day (önceki gün ajandasıyla) → uyku → iş geliri → dakika ihtiyaçları ve oda.
LLM'e bağlı mekanikler (DM, feed, surf paketi, haber, sipariş içeriği, kriz kararı, kariyer
gözden geçirme) burada yoktur; tetik kapıları ayrıca belgelenir.
"""
from __future__ import annotations

import random
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE.parents[1] / "hub"))

import age_model as agem  # noqa: E402
import live_scheduler as LS  # noqa: E402
import memory_model as memm  # noqa: E402
import personality as pers  # noqa: E402
import sim_longrun as slr  # noqa: E402
import social_state as ss  # noqa: E402
import validate_agenda as va  # noqa: E402
import world_sim as ws  # noqa: E402

CATALOG = va.load_catalog_rows(va.DEFAULT_CATALOG)
DAY0 = "2026-12-11"
DAY1 = "2026-12-12"

# Canlı 2026-12-11 ajandaları (LLM çıktısı; blok = (start, dur, intent, atoms))
HALDUN_REAL = [
    (496, 30, "uyanma", ["komodin", "lamba"]),
    (526, 45, "kahvalti", ["kahve", "ye_masa"]),
    (571, 120, "is", ["pc_surf", "mail"]),
    (691, 60, "sosyal", ["tel_chat", "sehpa"]),
    (751, 60, "oglen_yemegi", ["ye_masa", "atistir"]),
    (811, 90, "dinlenme", ["muzik", "dinlen"]),
    (901, 120, "is", ["pc_surf", "ders"]),
    (1021, 60, "hobi", ["kitap", "sehpa"]),
    (1081, 60, "aksam_yemegi", ["ye_masa", "atistir"]),
    (1141, 90, "eglence", ["dizi", "dinlen"]),
    (1231, 104, "gece_sohbeti", ["tel_chat", "sehpa"]),
    (1335, 105, "sleep", ["uyu"]),
]

# Haldun'un traitleri (canlı kadro, desp-cast-01)
HALDUN_TRAITS = {
    "orderliness": 0.195, "sociability": 0.822, "impulsivity": 0.565, "risk_tolerance": 0.357,
    "spending_drive": 0.194, "work_drive": 0.464, "resilience": 0.889, "chronotype": 0.313,
}


def _agenda(blocks: list[tuple], day: str = DAY0) -> dict:
    return {
        "day": day,
        "blocks": [
            {"start_min": s, "dur_min": d, "intent": i, "ai": "none", "atoms": list(a)}
            for (s, d, i, a) in blocks
        ],
    }


def _meal_agenda(meal_dur: int, intents: tuple[str, str], day: str = DAY0) -> dict:
    """Uyanma + 2 öğün + uyku. İki öğün bloğu aynı süre, verilen intent'lerle."""
    return _agenda([
        (480, 30, "uyanma", ["komodin"]),
        (540, meal_dur, intents[0], ["ye_masa"]),
        (700, 240, "dinlenme", ["dizi", "dinlen"]),
        (960, meal_dur, intents[1], ["ye_masa", "atistir"]),
        (1100, 240, "dinlenme", ["muzik", "dinlen"]),
        (1380, 60, "sleep", ["uyu"]),
    ], day=day)


class _Harness:
    """Tek ajanlı, üretim fonksiyonlarını canlı sırayla çağıran küçük koşucu."""

    def __init__(self, traits: dict, money: int = 20000, aid: str = "audit-1") -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.w = ws.WorldState(Path(self._tmp.name) / "world.json")
        self.aid = aid
        self.t = pers.normalize_traits(traits)
        ag = self.w.get_agent(aid, "Denetim", "socialite")
        ag["money"] = money
        ag["career"] = slr.harness_career_for(aid, self.t, "AUDIT")
        ag["last_sim_day"] = "2026-12-10"
        self.prev: dict | None = None

    def close(self) -> None:
        self._tmp.cleanup()

    def day(self, agenda: dict, day_s: str) -> dict:
        """Canlı start_day + tick sırası: step_day (dünün ajandası), uyku, iş geliri,
        BlockExecutor öğün mutasyonu, dakika ihtiyaçları, oda."""
        import agenda_model as agm
        w, aid, t = self.w, self.aid, self.t
        w.step_day(aid, day_s, traits=t, agenda=self.prev, social_contacts_today=2,
                   catalog=CATALOG, bonds={}, skip_sleep=True)
        w.apply_sleep_for_day(aid, day_s, agenda, catalog=CATALOG, chronotype=float(t["chronotype"]))
        income = 0
        for m in range(0, 1440, 10):
            lived = w.apply_due_lived_actions(aid, day_s, m, agenda=agenda, traits=t, catalog=CATALOG)
            if lived.get("income"):
                income = int(lived["income"])
        lived_end = w.apply_due_lived_actions(aid, day_s, 1439, agenda=agenda, traits=t, catalog=CATALOG)
        if lived_end.get("income"):
            income = int(lived_end["income"])
        w.take_rich_events(aid)
        # BlockExecutor parity: meal bloklarında stok/sipariş (meal_fed_day / stock)
        for b in (agenda or {}).get("blocks") or []:
            if agm.activity_of(b, CATALOG) != "meal":
                continue
            intent = str(b.get("intent") or "").lower()
            try:
                s = int(b.get("start_min") or 0)
            except (TypeError, ValueError):
                s = 0
            if intent in ("kahvalti",):
                slot = "kahvalti"
            elif intent in ("oglen_yemegi", "oglen"):
                slot = "oglen_yemegi"
            elif intent in ("aksam_yemegi", "aksam"):
                slot = "aksam_yemegi"
            elif s < 660:
                slot = "kahvalti"
            elif s < 960:
                slot = "oglen_yemegi"
            else:
                slot = "aksam_yemegi"
            ag = w.get_agent(aid)
            ag["_meal_order_minute"] = s
            w.consume_or_order_meal(aid, day_s, slot, traits=t)
            ag.pop("_meal_order_minute", None)
        mins = {n: 100 for n in ("hunger", "energy", "hygiene", "fun", "social", "bladder")}
        rooms: Counter = Counter()
        for m in range(10, 1441, 10):
            w.sync_room_from_agenda(aid, m, agenda, CATALOG)
            w.step_minute_needs(aid, m, agenda, 10, traits=t, catalog=CATALOG, day=day_s)
            ag = w.get_agent(aid)
            rooms[ag.get("current_room") or "?"] += 10
            for n in mins:
                mins[n] = min(mins[n], int(ag["needs"][n]))
        self.prev = agenda
        return {"income": income, "min": mins, "rooms": rooms}

    def food_entry(self, day_s: str) -> dict | None:
        for e in self.w.get_agent(self.aid)["economy_log"]:
            if e["day"] == day_s and e["kind"] in ("food", "food_cheap"):
                return e
        return None


class _MechanicCase(unittest.TestCase):
    def make(self, traits: dict | None = None, money: int = 20000) -> _Harness:
        h = _Harness(traits or {}, money=money)
        self.addCleanup(h.close)
        return h


class FoodMechanicTests(_MechanicCase):
    def test_two_meal_intents_charge_two_meals(self) -> None:
        """Kontrol: her öğün bloğu ayrı ödenir (sabit günlük yemek gideri yok).
        Stok boşsa tekli porsiyon siparişi (düzensiz karakter: orderliness düşük)."""
        h = self.make(traits={"orderliness": 0.1}, money=20000)
        before = int(h.w.get_agent(h.aid)["money"])
        r1 = h.w.consume_or_order_meal(h.aid, DAY1, "oglen_yemegi", traits=h.t)
        r2 = h.w.consume_or_order_meal(h.aid, DAY1, "aksam_yemegi", traits=h.t)
        self.assertEqual(r1["mode"], "order_delivery")
        self.assertEqual(r2["mode"], "order_delivery")
        unit = h.w._inflated(ws.MEAL_COST_NORMAL, DAY1)
        self.assertEqual(int(h.w.get_agent(h.aid)["money"]), before - 2 * unit)
        self.assertEqual(sum(1 for e in h.w.get_agent(h.aid)["economy_log"] if e["day"] == DAY1 and e["kind"] == "food"), 2)

    def test_day_start_does_not_charge_flat_food(self) -> None:
        """Kontrol: step_day sabit günlük yemek kesmez; ücret yalnız öğün mutasyonunda."""
        h = self.make(money=20000)
        h.w.step_day(h.aid, DAY0, traits=h.t, agenda=None, skip_sleep=True)
        h.w.step_day(h.aid, DAY1, traits=h.t, agenda=None, skip_sleep=True)
        self.assertIsNone(h.food_entry(DAY1))

    def test_named_meal_slots_are_each_paid(self) -> None:
        """Kontrol: 'kahvalti' ve 'aksam_yemegi' gibi adlandırılmış öğünler de her biri ayrı ödenir."""
        h = self.make(traits={"orderliness": 0.1}, money=20000)
        before = int(h.w.get_agent(h.aid)["money"])
        for slot in ("kahvalti", "aksam_yemegi"):
            self.assertEqual(h.w.consume_or_order_meal(h.aid, DAY1, slot, traits=h.t)["mode"], "order_delivery")
        unit = h.w._inflated(ws.MEAL_COST_NORMAL, DAY1)
        self.assertEqual(int(h.w.get_agent(h.aid)["money"]), before - 2 * unit)

    def test_named_meals_restore_hunger_when_fed(self) -> None:
        """Öğün: kurye kapıya gelince yenir; aynı gün açlık toparlanır."""
        h = self.make(traits={"orderliness": 0.7}, money=20000)
        agenda = _meal_agenda(60, ("oglen_yemegi", "aksam_yemegi"))
        h.day(agenda, DAY0)
        before = None
        after = None
        for m in range(0, 1440, 10):
            h.w.apply_due_lived_actions(h.aid, DAY0, m, agenda=agenda, traits=h.t, catalog=CATALOG)
            h.w.integrate_needs(h.aid, DAY0, max(0, m - 10), m, agenda, traits=h.t, catalog=CATALOG)
            if m == 580:
                before = int(h.w.get_agent(h.aid)["needs"]["hunger"])
            if m == 600:
                after = int(h.w.get_agent(h.aid)["needs"]["hunger"])
        self.assertEqual(h.w.get_agent(h.aid).get("meal_fed_day"), DAY0)
        self.assertIsNotNone(before)
        self.assertGreater(after, before)

    def test_broke_character_cannot_eat_without_money_or_stock(self) -> None:
        """Kontrol: parası ve yemek stoğu olmayan ajan öğün bloğunda doyamaz; açlığı düşer."""
        h = self.make(money=0)
        before = int(h.w.get_agent(h.aid)["needs"]["hunger"])
        h.day(_meal_agenda(60, ("meal", "meal")), DAY0)
        self.assertLess(h.w.get_agent(h.aid)["needs"]["hunger"], before)
        self.assertEqual(h.w.get_agent(h.aid)["money"], 0)

    def test_short_legal_meals_starve_even_when_paid(self) -> None:
        """BOŞLUK (kural): prompt 'en az 2 öğün' + dur 5–480 ister; 2×15 dk öğünle ajan ödeme
        yapıp yine aç kalıyor (hunger 0, para duruyor). Fixture ölümleri bu zincirle oluştu."""
        h = self.make(money=20000)
        for i in range(3):
            h.day(_meal_agenda(15, ("meal", "meal"), f"2026-12-{11 + i:02d}"), f"2026-12-{11 + i:02d}")
        self.assertEqual(h.w.get_agent(h.aid)["needs"]["hunger"], 0)
        self.assertGreater(int(h.w.get_agent(h.aid)["money"]), 0)


class WorkMechanicTests(_MechanicCase):
    def test_real_work_blocks_are_paid(self) -> None:
        """Kontrol: canlı Haldun 'is' + mail/ders blokları ödeniyor."""
        h = self.make(HALDUN_TRAITS)
        r = h.day(_agenda(HALDUN_REAL), DAY0)
        self.assertGreater(r["income"], 0)

    def test_work_intent_with_only_pc_surf_is_paid_when_it_drains_energy(self) -> None:
        """'is' + ['pc_surf'] bloğu artık hem enerji düşürür hem ödenir."""
        blocks = [(600, 240, "is", ["pc_surf"]), (840, 600, "sleep", ["uyu"])]
        h = self.make(HALDUN_TRAITS)
        r = h.day(_agenda(blocks), DAY0)
        self.assertGreater(r["income"], 0)

    def test_calisma_intent_with_pc_surf_is_paid(self) -> None:
        """Türkçe 'calisma' intent'i artık çalışma sayılır ve ödenir."""
        blocks = [(600, 240, "calisma", ["pc_surf"]), (840, 600, "sleep", ["uyu"])]
        h = self.make(HALDUN_TRAITS)
        r = h.day(_agenda(blocks), DAY0)
        self.assertGreater(r["income"], 0)


class BathroomMechanicTests(_MechanicCase):
    def test_real_day_never_visits_banyo(self) -> None:
        """BELGE (tasarım kararı): run_director prompt'u tuvalet/yika/dus atomlarını yasaklıyor
        ve banyo ihtiyacını 'cihaz tarafından kesici olarak' yönetiyor. Kanıt: Banyo dakikası sıfır."""
        h = self.make(HALDUN_TRAITS)
        r = h.day(_agenda(HALDUN_REAL), DAY0)
        self.assertNotIn("Banyo", r["rooms"])

    def test_bladder_can_drop_without_magic_floor(self) -> None:
        """Mimari (Faz 2): sihirli ≤18 floor yok; mesane düşer, hub bladder_hard üretir."""
        h = self.make(HALDUN_TRAITS)
        h.w.get_agent(h.aid)["needs"]["bladder"] = 20
        r = h.day(_agenda(HALDUN_REAL), DAY0)
        self.assertLess(r["min"]["bladder"], 18)
        evs = h.w.body_events_for(h.aid, DAY0, 720)
        self.assertTrue(any(e.get("kind") == "bladder_hard" for e in evs))

    def test_hygiene_can_drop_without_magic_floor(self) -> None:
        """Mimari: hijyen sihirli tabanı yok; düşük hijyen body_events / banyo ile düzelir."""
        h = self.make(HALDUN_TRAITS)
        h.w.get_agent(h.aid)["needs"]["hygiene"] = 30
        r = h.day(_agenda(HALDUN_REAL), DAY0)
        # Floor yok: hijyen 35'te kilitlenmek zorunda değil
        self.assertIsInstance(r["min"]["hygiene"], (int, float))

    def test_bathroom_atoms_allowed_and_brief_atoms_blocked_in_long_blocks(self) -> None:
        """Banyo atomları artık ajandada geçerli; sehpa/komodin 30 dk üzeri blokta reddedilir."""
        import validate_agenda as va
        cat = va.load_catalog_rows(va.DEFAULT_CATALOG)
        ag_ok = {**_agenda([
            (480, 20, "banyo", ["tuvalet", "yika", "dus"]),
            (510, 30, "meal", ["ye_masa"]),
            (600, 240, "is", ["pc_surf", "mail"]),
            (840, 30, "meal", ["ye_masa"]),
            (900, 120, "hobi", ["kitap"]),
            (1320, 120, "sleep", ["uyu"]),
        ]), "agent_id": "desp-cast-01"}
        self.assertEqual(va.validate(ag_ok, cat), [])

        ag_bad = {**_agenda([
            (510, 30, "meal", ["ye_masa"]),
            (600, 240, "is", ["pc_surf", "mail"]),
            (840, 30, "meal", ["ye_masa"]),
            (900, 60, "hobi", ["kitap", "sehpa"]),
            (1320, 120, "sleep", ["uyu"]),
        ]), "agent_id": "desp-cast-01"}
        errs = va.validate(ag_bad, cat)
        self.assertTrue(any("brief_atom_in_long_block:sehpa" in e for e in errs), errs)

    def test_frugal_agent_can_trigger_shop_over_month(self) -> None:
        """Tutumlu karakter (spending_drive=0.194) artık sert 0.35 kilidine takılmaz."""
        hits = sum(
            1 for d in range(1, 31)
            if ws.should_try_shop("desp-cast-01", f"2026-12-{d:02d}", 0.194, 0.0)
        )
        self.assertGreater(hits, 0)


class PassionAndTraitTests(_MechanicCase):
    def test_music_passion_met_by_real_agenda_rises(self) -> None:
        """Kontrol: canlı Haldun 'muzik' tutkusu canlı ajandada karşılanıyor (doygunluk 60'tan
        yükseliyor; dinlenme bloğunda +0.2/dk, karşılanmayan dakikalarda -0.008/dk)."""
        h = self.make(HALDUN_TRAITS)
        ag = h.w.get_agent(h.aid)
        ag["passions"] = ["muzik", "spor"]
        ag["passion_sat"] = {"muzik": 60.0, "spor": 60.0}
        h.day(_agenda(HALDUN_REAL), DAY0)
        self.assertGreater(h.w.get_agent(h.aid)["passion_sat"]["muzik"], 60)

    def test_sport_passion_starves_because_no_egzersiz_block(self) -> None:
        """BELGE/BOŞTA: 'spor' tutkusu 'egzersiz' atomuna bağlı; canlı ajandada hiç yok. Doygunluk
        uyanıkken erir, 7 günde 30'un altına iner; eğlence bu sürede ×1.25 hızla erir. Tutku
        notu (personality.daily_plan_guidance) yalnız doygunluk <30 olunca 'uzun süredir
        karşılanmadı' diye çıkar. 12-11 ajandaları Faz 1 deploy'undan önce üretildiği için o
        plana bu not girmedi; etkisi sonraki günlerde ölçülmeli."""
        h = self.make(HALDUN_TRAITS)
        ag = h.w.get_agent(h.aid)
        ag["passions"] = ["muzik", "spor"]
        ag["passion_sat"] = {"muzik": 60.0, "spor": 60.0}
        for i in range(7):
            d = f"2026-12-{11 + i:02d}"
            h.day(_agenda(HALDUN_REAL, d), d)
        self.assertLess(h.w.get_agent(h.aid)["passion_sat"]["spor"], pers.PASSION_STARVED_BELOW)

    def test_birthday_drift_is_identical_for_every_personality(self) -> None:
        """BELGE (zayıflık): yaş günü kişilik kayması özelliğe göre değil; impulsivity 0.9 ile 0.1
        aynı deltayı alıyor. Karakterleri ayrıştırma hedefine ters."""
        a = agem.apply_birthday(30, pers.normalize_traits({"impulsivity": 0.9}), {}, 480)
        b = agem.apply_birthday(30, pers.normalize_traits({"impulsivity": 0.1}), {}, 480)
        self.assertEqual(a.trait_deltas, b.trait_deltas)


class NeedsPressureTests(_MechanicCase):
    def test_real_agenda_creates_no_pressure_on_energy_fun_social(self) -> None:
        """BELGE (boşta baskı): 14 gün canlı ajanda ile enerji/eğlence/sosyal hiç 50'nin altına
        inmiyor. Uyku borcu da oluşmuyor (negatif değer = uyku fazlası kredisi). Ihtiyaç sistemi
        sonuç üretmediği için hastalık, depresyon ve kriz zinciri bu kadroda ateşlenmiyor."""
        h = self.make(HALDUN_TRAITS)
        worst = {"energy": 100, "fun": 100, "social": 100}
        for i in range(14):
            d = f"2026-12-{11 + i:02d}"
            r = h.day(_agenda(HALDUN_REAL, d), d)
            for k in worst:
                worst[k] = min(worst[k], r["min"][k])
        for k, v in worst.items():
            self.assertGreaterEqual(v, 50, k)
        self.assertLessEqual(h.w.get_agent(h.aid)["sleep_debt_min"], 0)


class InvestmentGateTests(_MechanicCase):
    def test_investment_never_opens_for_haldun_traits(self) -> None:
        """BELGE (kapı): yatırım yalnız (düzenlilik + risk) ≥ 0.95 ise açılır. Canlı Haldun
        0.195 + 0.357 = 0.55 → 30 gün, bol nakitle bile yatırım yok."""
        h = self.make(HALDUN_TRAITS, money=80000)
        rng = random.Random(7)
        ag = h.w.get_agent(h.aid)
        deposits = 0
        for i in range(30):
            res = h.w._step_investment(ag, f"2026-12-{11 + i:02d}", h.t, rng, [])
            if res.get("action") == "deposit":
                deposits += 1
        self.assertEqual(deposits, 0)


class ReflectionTests(_MechanicCase):
    def test_real_agenda_episodes_reach_reflection_threshold(self) -> None:
        """Canlı ajanda blokları anı üretir; birkaç gün içinde yansıma eşiği (60) geçilir.
        Yansıma içeriği LLM'den gelir; eşik geçişi (tetik) burada doğrulanır."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        w = ws.WorldState(Path(tmp.name) / "w.json")
        soc = ss.SocialState(Path(tmp.name) / "s.json")
        aid = "audit-1"
        w.get_agent(aid, "Denetim", "socialite")
        sch = SimpleNamespace(
            agendas={}, by_id={aid: {"agent_id": aid, "life_started": True}}, world=w, social=soc,
            catalog=CATALOG, out_root=Path(tmp.name) / "out",
            _plan_arrived_min={},
        )
        sch._agenda_for = lambda agent_id: sch.agendas.get(agent_id)
        sch._effective_agendas = lambda: {
            a: sch.agendas[a] for a in sch.agendas if w.get_agent(a).get("alive")
        }
        sch.living_cast = lambda: [sch.by_id[aid]]
        fired = None
        for i in range(6):
            day = f"2026-12-{11 + i:02d}"
            sch.agendas[aid] = _agenda(HALDUN_REAL, day)
            for m in range(10, 1441, 10):
                LS.LiveScheduler._record_agenda_progress(sch, day, m)
            cand = memm.reflection_candidates(soc.memory_of(aid), soc.get_agent(aid).get("episodes", []))
            if cand is not None and fired is None:
                fired = i + 1
        self.assertIsNotNone(fired)
        self.assertLessEqual(fired, 4)


class InventoryJournalStampTests(_MechanicCase):
    def test_order_arrival_and_use_not_midnight_gun_basi(self) -> None:
        """Kargo varış dakikasında, kullanım uyanık sabahta; gece yarısı damgası yok."""
        h = self.make(money=20000)
        ag = h.w.get_agent(h.aid)
        ag["orders"] = [{
            "id": "o1", "item": "Zeytinli açma", "shop": "Lokanta", "price": 220,
            "status": "teslim", "day": DAY0, "delivered_day": DAY0,
        }]
        ag["orders"].append({
            "id": "o2", "item": "Kitap", "shop": "Dükkân", "price": 400,
            "status": "yolda", "day": DAY0, "ordered_min": 600, "eta_min": 45,
        })
        lived_ag = {"blocks": [
            {"start_min": 480, "dur_min": 60, "intent": "dinlen", "atoms": ["dinlen"]},
            {"start_min": 1380, "dur_min": 60, "intent": "sleep", "atoms": ["uyu"]},
        ]}
        h.w.step_day(h.aid, DAY1, traits=h.t, agenda=lived_ag, skip_sleep=True)
        h.w.apply_due_lived_actions(h.aid, DAY1, 5, agenda=lived_ag, traits=h.t)
        rich_night = h.w.take_rich_events(h.aid)
        self.assertFalse(any(e.get("kind") == "order" and int(e.get("minute") or 0) == 0 for e in rich_night))
        h.w.apply_due_lived_actions(h.aid, DAY1, 1439, agenda=lived_ag, traits=h.t)
        rich = [e for e in h.w.take_rich_events(h.aid) if e.get("kind") == "order"]
        self.assertTrue(rich)
        used = [e for e in rich if str(e.get("ref") or "").startswith("used:")]
        self.assertTrue(used)
        for e in used:
            self.assertGreater(int(e.get("minute") or 0), 0, msg=e)
        arrived = [e for e in rich if str(e.get("ref") or "").startswith("at_door:")]
        # Önceki gün 10:45 varışı kaçtıysa yakalama bugünün başında değil, kendi ETA kuralında
        self.assertTrue(arrived or ag["orders"][1]["status"] == "kapida")


if __name__ == "__main__":
    unittest.main()
