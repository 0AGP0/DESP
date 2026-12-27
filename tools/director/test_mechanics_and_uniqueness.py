#!/usr/bin/env python3
"""Tekrarsızlık (günler, dünya olayları, medya detayları, feed) ve tüm stat mekanikleri doğrulama paketi.

Bu dosya iki soruyu kesin kanıtla doğrular:
1. Günler, dünya olayları (daily + weekly), günlük yemek/iş detayları ve sosyal paylaşımlar
   tekrar etmiyor mu?
2. Her bir stat (hunger, energy, hygiene, bladder, fun, social, passion_sat, health, illness,
   immunity, mood, depression, life_satisfaction, vitality, sleep_debt) oyunda gerçekten bir
   mekaniği/sonucu tetikliyor mu, yoksa boşta mı duruyor?
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import budget as bg
import calendar_model as calm
import feed_social as fs
import feed_store as fstore
import media_model as medm
import memory_model as memm
import pet_model as petm
import repetition_model as rpm
import world_sim as ws


class _ScriptedClient:
    """Ardışık önceden tanımlı JSON yanıtları dönen deterministik sahte LLM istemcisi."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.prompts: list[str] = []

    def complete(self, system: str, user: str) -> str:
        self.prompts.append(user)
        if not self._responses:
            raise RuntimeError("no scripted response left")
        return self._responses.pop(0)


def _make_world(tmp: str) -> ws.WorldState:
    return ws.WorldState(Path(tmp) / "world.json")


def _make_budget(tmp: str, limit: int = 200) -> bg.DailyBudget:
    return bg.DailyBudget(Path(tmp) / "b.json", limit=limit)


class UniquenessAndNonRepetitionTests(unittest.TestCase):
    def test_world_news_rejects_repeated_weekly_and_retries_with_feedback(self) -> None:
        """Haftalık büyük olay da tekrar kontrolünden geçer, 14+ gün pencereyi görür ve 2. denemede düzeltir."""
        with tempfile.TemporaryDirectory() as tmp:
            w = _make_world(tmp)
            w.ensure_world_day("2026-05-11")
            cal = w._calendar()
            # 10 gün önce yaşanmış bir haftalık olay + arada 7 günlük haber (eski [-5:] penceresinin dışında!)
            cal["news"] = [
                {
                    "day": "2026-05-01",
                    "tier": "weekly",
                    "headline": "Toptancı pazarında soğuk hava dalgası gıda nakliyesini vurdu",
                    "body": "Kamyonlar geç girdi, sebze ve meyve kasaları yarı yarıya azaldı.",
                },
            ] + [
                {
                    "day": f"2026-05-0{i}",
                    "tier": "daily",
                    "headline": f"Mahalle haber numara {i} farklı konu başlığı",
                    "body": f"Sıradan günlük şehir gelişmesi detay {i}.",
                }
                for i in range(2, 9)
            ]
            cal["weekly_event"]["news_pending"] = True
            cal["weekly_event"]["headline"] = None
            cal["daily_bulletin"]["news_pending"] = False
            cal["daily_bulletin"]["headline"] = "Bugünkü bülten hazır"
            cal["daily_bulletin"]["body"] = "Önceden doldu."
            w.save()

            client = _ScriptedClient([
                json.dumps({
                    "headline": "Soğuk hava dalgası toptancı pazarında gıda nakliyesini vurdu",
                    "body": "Kamyonlar geç girdi, sebze kasaları yarı yarıya azaldı.",
                    "axes": {},
                }, ensure_ascii=False),
                json.dumps({
                    "headline": "Şehir içi metro hattında gece bakım ihalesi elektrik zamlarını tetikledi",
                    "body": "Taşeron firmalar vardiya artırdı, serbest yazılımcı işleri hareketlendi.",
                    "axes": {},
                }, ensure_ascii=False),
            ])
            res = w.generate_world_news("2026-05-11", client=client, budget=_make_budget(tmp, 100))
            self.assertEqual(res["status"], "published", f"res={res}")
            self.assertEqual(len(client.prompts), 2, "Tekrarlanan weekly haber reddedilip 2. deneme yapılmalı")
            self.assertIn("previous_error", client.prompts[1])
            self.assertIn("metro", res["news"]["headline"].lower())

    def test_world_news_30_day_simulation_has_zero_duplicates(self) -> None:
        """30 günlük simülasyonda (günlük + haftalık) ara ara tekrar üreten LLM'e rağmen sıfır tekrar çıkar."""
        with tempfile.TemporaryDirectory() as tmp:
            w = _make_world(tmp)
            start = date(2026, 6, 1)  # Pazartesi
            topics = [
                ("Vapur iskelesi boyandı", "İskele korkulukları laciverte boyandı, yolcular taze boya kokusuyla geçti."),
                ("Kütüphane akşam açık", "İlçe kütüphanesi yaz boyu saat yirmi ikiye kadar açık kalacağını duyurdu."),
                ("Pazar yerinde kiraz bolluğu", "Erken hasat kiraz kasaları tezgahlarda yarı fiyatına indi."),
                ("Bisiklet yolu genişletildi", "Sahil bandında eski kaldırım sökülüp iki şeritli bisiklet şeridi çekildi."),
                ("Elektrikli otobüs hattı", "Yeni sessiz otobüsler sabah sekizden itibaren çevre yolunda sefere başladı."),
                ("Sahaflar sokağı şenliği", "Eski dergi ve plak tezgahları hafta sonu avluda toplandı."),
                ("Fırında ekşi maya akını", "Köşe fırınının yeni buğday hamuru öğleye kalmadan tükendi."),
                ("Parkta açık hava sineması", "Belediye çim alana perde gerdi, akşam eski komedi filmi gösterildi."),
                ("Su kesintisi uyarısı", "Ana boru yenilemesi yüzünden üç sokakta öğleden sonra basınç düştü."),
                ("Kahve kavurucusu açıldı", "Ara sokakta küçük bir çekirdek kavurma atölyesi kapılarını açtı."),
                ("Martılar balıkçıları sardı", "Sabah rıhtıma dönen teknelerin peşinden yüzlerce martı havalandı."),
                ("Tramvay sinyal yenilemesi", "Kavşak ışıkları senkronize edildi, geçiş süresi iki dakika kısaldı."),
                ("Eski sinema binası onarılıyor", "Yıllardır kapalı duran taş cephe iskeleyle kaplandı."),
                ("Çiçek pazarı erken kuruldu", "Yağmur öncesi seracılar saksıları şafakta meydana dizdi."),
                ("Kurye sendikası bildirisi", "Yağışlı günlerde ek teslimat ücreti için imza toplandı."),
                ("Kırtasiyede defter indirimi", "Dönem sonu kampanyasıyla eskiz defterleri raflardan kapışıldı."),
                ("Kedi evleri parka kondu", "Gönüllüler ahşap kulübeleri çınar ağaçlarının dibine yerleştirdi."),
                ("Rüzgar türbini bakımı", "Tepedeki pervaneler gün boyu durdu, teknisyenler kanat kontrolü yaptı."),
                ("Gece eczanesi yer değiştirdi", "Nöbetçi levhası ana caddenin iki blok yukarısına taşındı."),
                ("Tiyatro gişesinde kuyruk", "Sezon kapanış oyununa son biletler sabah dokuzda tükendi."),
                ("Berberde eski radyo tamiri", "Usta kırk yıllık lambalı radyoyu çalıştırınca dükkan alkış tuttu."),
                ("Yazılım topluluğu buluşması", "Yerel geliştiriciler akşam ortak çalışma alanında açık kod konuştu."),
                ("Meydanda satranç masaları", "Taş masalara yeni ahşap takımlar kondu, emekliler turnuva başlattı."),
                ("Kargo şubesi yoğunluğu", "İndirim haftası paketleri kapı önüne kadar taşarak kaldırımı daralttı."),
                ("Halk ekmek büfesi yenilendi", "Eski kulübe kaldırılıp güneş panelli yeni büfe indirildi."),
                ("Yağmur sonrası gökkuşağı", "İkindi sağanağı dinince körfez üstünde çift yaylı gökkuşağı çıktı."),
                ("Peynirci yeni tulum getirdi", "Yayladan gelen ilk tenekeler tadım tepsisine açıldı."),
                ("Müzik dükkanında gitar ayarı", "Luthier hafta sonu boyunca ücretsiz tel ve sap kontrolü yaptı."),
                ("Çöp kamyonu saati değişti", "Gürültü şikayetleri üzerine toplama turu sabah yediye çekildi."),
                ("Şehir korosu prova sesi", "Kültür merkezi pencerelerinden akşamüstü çok sesli şarkılar yayıldı."),
                ("Taksi durağına şarj noktası", "Durak kenarına iki hızlı elektrikli araç soketi monte edildi."),
                ("Eski saat kulesi kuruldu", "Ustalar sarkacı yağlayınca kule çanı aylar sonra yeniden çaldı."),
                ("Bostanda ilk domatesler", "Mahalle bostanındaki sırıklar kırmızı salkımlarla dolmaya başladı."),
                ("Sinemada sessiz film gecesi", "Canlı piyano eşliğinde siyah beyaz kısa filmler gösterildi."),
                ("Postane pul sergisi", "Cumhuriyet dönemi hatıra pulları cam vitrinlerde sergilendi."),
                ("Limanda vinç değişimi", "Dev sarı vinç gece römorkörle çekilip rıhtımın ucuna kuruldu."),
            ]
            t_idx = 0
            seen_headlines: list[str] = []
            budget = _make_budget(tmp, 500)

            for offset in range(30):
                d = (start + timedelta(days=offset)).isoformat()
                w.ensure_world_day(d)
                cal = w._calendar()
                need_w = bool((cal.get("weekly_event") or {}).get("news_pending"))
                need_d = bool((cal.get("daily_bulletin") or {}).get("news_pending"))
                slots_n = int(need_w) + int(need_d)
                if slots_n == 0:
                    continue

                responses: list[str] = []
                for s_i in range(slots_n):
                    if seen_headlines and offset % 3 == 0 and s_i == 0:
                        # 6 haber (6+ gün) öncesinden bile tekrar denese reddedilip 2. denemeye geçmeli!
                        dup_h = seen_headlines[max(0, len(seen_headlines) - 6)]
                        responses.append(json.dumps({
                            "headline": dup_h,
                            "body": "Aynı hikaye kelimesi kelimesine tekrarlandı.",
                            "axes": {},
                        }, ensure_ascii=False))
                    h, b = topics[t_idx]
                    t_idx += 1
                    responses.append(json.dumps({
                        "headline": h,
                        "body": b,
                        "axes": {},
                    }, ensure_ascii=False))

                res = w.generate_world_news(d, client=_ScriptedClient(responses), budget=budget)
                self.assertEqual(res["status"], "published", f"day={d} res={res}")
                for key in ("weekly_event", "daily_bulletin"):
                    ev = w._calendar().get(key) or {}
                    if ev.get("day") == d and ev.get("headline"):
                        seen_headlines.append(ev["headline"])

            self.assertGreaterEqual(len(seen_headlines), 30)
            self.assertEqual(len(seen_headlines), len(set(seen_headlines)), "30 gün içinde tek başlık bile tekrar etmemeli")

    def test_agenda_days_reject_clone_near_duplicate_and_copied_notes_over_10_days(self) -> None:
        """Ajanda tekrar kapıları klon günü, yakın kopyayı ve son 3 günden kopya notu reddeder."""
        day1 = {
            "day": "2026-06-01",
            "blocks": [
                {"start_min": 0, "dur_min": 420, "intent": "sleep", "atoms": ["uyu"], "note": "derin uyku"},
                {"start_min": 420, "dur_min": 60, "intent": "meal", "atoms": ["ye"], "note": "tost ve çay"},
                {"start_min": 480, "dur_min": 240, "intent": "work", "atoms": ["mail", "pc_surf"], "note": "raporları temizledi"},
                {"start_min": 720, "dur_min": 180, "intent": "hobby", "atoms": ["kitap", "muzik"], "note": "romanda bölüm bitirdi"},
                {"start_min": 900, "dur_min": 540, "intent": "sleep", "atoms": ["uyu"], "note": "erken yattı"},
            ],
        }
        def _hist_row(d: str, ag: dict) -> dict:
            return {
                "day": d,
                "fingerprint": rpm.agenda_fingerprint(ag),
                "signature": rpm.agenda_atom_signature(ag),
                "notes": rpm.agenda_notes(ag),
                "blocks": ag["blocks"],
            }

        # 1) Birebir klon (3. ardışık gün) ve tek günde bile yüksek atom benzerliği reddedilir
        h1 = _hist_row("2026-06-01", day1)
        h2 = _hist_row("2026-06-02", day1)
        self.assertIsNotNone(rpm.reject_identical_agenda([h1, h2], day1, "2026-06-03"))
        self.assertIsNotNone(rpm.reject_similar_agenda([h1], day1, "2026-06-02"))

        # 2) Farklı atomlar ama dünkü notları kopyalayan gün reddedilir
        day_copied_note = {
            "day": "2026-06-02",
            "blocks": [
                {"start_min": 0, "dur_min": 450, "intent": "sleep", "atoms": ["uyu"], "note": "derin uyku"},
                {"start_min": 450, "dur_min": 90, "intent": "egzersiz", "atoms": ["egzersiz"], "note": "raporları temizledi"},
                {"start_min": 540, "dur_min": 180, "intent": "hobby", "atoms": ["dizi"], "note": "romanda bölüm bitirdi"},
                {"start_min": 720, "dur_min": 720, "intent": "sleep", "atoms": ["uyu"], "note": "erken yattı"},
            ],
        }
        err_notes = rpm.reject_copied_notes([h1], day_copied_note, "2026-06-02")
        self.assertIsNotNone(err_notes)

        # 3) Farklılaşan 10 günlük seri tamamen kabul edilir + anti_repeat_hint üretilir
        variants = [
            (["egzersiz", "dizi"], "sabah esneme", "yeni sezon ilk bölüm"),
            (["muzik", "ders"], "plak dinledi", "not defterini temize çekti"),
            (["kitap", "oyun"], "deneme okudu", "akşam strateji turu"),
            (["evcil", "mail"], "tüy taradı", "gelen kutuyu ayıkladı"),
            (["pc_surf", "yatakta_oku"], "makale gezdi", "uyku öncesi öykü"),
            (["dizi", "muzik"], "belgesel açtı", "caz listesi kurdu"),
            (["ders", "egzersiz"], "sunum provası", "evde mat antrenmanı"),
            (["oyun", "kitap"], "bulmaca çözdü", "şiir dergisi karıştırdı"),
            (["mail", "dizi"], "fatura kontrol", "mini dizi finali"),
            (["muzik", "evcil"], "gitar akordu", "mama kabını tazeledi"),
        ]
        history = [h1]
        for idx, (atoms, n1, n2) in enumerate(variants, start=2):
            d_str = f"2026-06-{idx:02d}"
            cand = {
                "day": d_str,
                "blocks": [
                    {"start_min": 0, "dur_min": 400 + idx * 5, "intent": "sleep", "atoms": ["uyu"], "note": f"uyku günü {idx}"},
                    {"start_min": 400 + idx * 5, "dur_min": 120, "intent": "activity", "atoms": [atoms[0]], "note": n1},
                    {"start_min": 520 + idx * 5, "dur_min": 180, "intent": "leisure", "atoms": [atoms[1]], "note": n2},
                    {"start_min": 700 + idx * 5, "dur_min": 740 - idx * 5, "intent": "sleep", "atoms": ["uyu"], "note": f"gece {idx}"},
                ],
            }
            self.assertIsNone(rpm.reject_identical_agenda(history, cand, d_str))
            self.assertIsNone(rpm.reject_copied_notes(history, cand, d_str))
            self.assertIsNone(rpm.reject_similar_agenda(history, cand, d_str))
            history.append(_hist_row(d_str, cand))

        hint = rpm.director_anti_repeat_hint(history)
        self.assertTrue(hint, "anti_repeat_hint geçmiş günlerden kaçınma uyarısı üretmeli")
        enriched = memm.enrich_director_world(
            {"money": 1000},
            digest="",
            mem={},
            life_goal=None,
            bond_notes=[],
            agenda_history=history,
        )
        self.assertEqual(enriched["anti_repeat_hint"], hint)

    def test_media_daily_details_tracks_history_and_rejects_repeated_day(self) -> None:
        """Günlük yemek/lokanta/iş odağı recent_daily'de tutulur, avoid'a girer ve tekrar gelirse reddedilir."""
        with tempfile.TemporaryDirectory() as tmp:
            ag = {"name": "Haldun", "passions": ["muzik"], "mood": 60, "career": {"title": "yazılımcı"}}
            char = {"name": "Haldun", "traits": {}, "values": {}}
            agenda = {"blocks": [{"atoms": ["ye", "mail"]}]}
            budget = _make_budget(tmp, 50)

            day1_payload = {
                "daily": {
                    "restaurant": "Çınar Köfte",
                    "breakfast": "kaşarlı tost ve portakal suyu",
                    "lunch": "ızgara köfte ve ayran",
                    "dinner": "mercimek çorbası ve pide",
                    "work_focus": "ödeme servisindeki zaman aşımı hatasını ayıklıyor",
                    "luxury_item": "filtre kahve paketi",
                }
            }
            c1 = _ScriptedClient([json.dumps(day1_payload, ensure_ascii=False)])
            r1 = medm.ensure_media_for_agenda(ag, "2026-06-01", agenda, char, "", c1, budget)
            self.assertEqual(r1["status"], "ok")
            self.assertEqual(len(ag["media"]["recent_daily"]), 1)

            # 2. gün: LLM birebir aynı work_focus ve yemekleri verirse repeated_daily ile reddedilmeli
            c2 = _ScriptedClient([json.dumps(day1_payload, ensure_ascii=False)])
            r2 = medm.ensure_media_for_agenda(ag, "2026-06-02", agenda, char, "", c2, budget)
            self.assertEqual(r2["status"], "failed")
            self.assertEqual(r2["reason"], "repeated_daily")
            sent_prompt = json.loads(c2.prompts[0])
            self.assertIn("Çınar Köfte", sent_prompt["avoid"]["restaurants"])
            self.assertIn("ödeme servisindeki zaman aşımı hatasını ayıklıyor", sent_prompt["avoid"]["work_focus"])

            # 2. gün yeniden deneme: taze detaylar kabul edilir
            day2_fresh = {
                "daily": {
                    "restaurant": "Liman Mantı",
                    "breakfast": "simit ve taze beyaz peynir",
                    "lunch": "yoğurtlu ev mantısı",
                    "dinner": "fırın sebze ve pilav",
                    "work_focus": "yeni kullanıcı yetkilendirme testlerini yazıyor",
                    "luxury_item": "not defteri",
                }
            }
            c3 = _ScriptedClient([json.dumps(day2_fresh, ensure_ascii=False)])
            r3 = medm.ensure_media_for_agenda(ag, "2026-06-02", agenda, char, "", c3, budget)
            self.assertEqual(r3["status"], "ok")
            self.assertEqual(len(ag["media"]["recent_daily"]), 2)

    def test_feed_post_rejects_own_repeat_across_days_and_passes_history(self) -> None:
        """Karakterin önceki günlerdeki paylaşımları prompt'a girer ve aynı/yakın paylaşım reddedilir."""
        with tempfile.TemporaryDirectory() as tmp:
            feed = fstore.FeedStore(Path(tmp) / "feed.json")
            feed.add_post("a1", "2026-06-01", 600, "Sabah kahvemi içerken camdan yağan yağmuru izledim huzurlu bir başlangıç", "")
            feed.save()

            char = {"agent_id": "a1", "name": "Ceren", "traits": {"extraversion": 1.0, "sociability": 1.0}}
            ag = {"alive": True, "mood": 80, "depression": 0, "pet": None, "orders": []}
            budget = _make_budget(tmp, 200)
            # Deterministik _want_share==True gününü bul
            post_day = next(
                f"2026-06-{d:02d}" for d in range(2, 20)
                if fs._want_share(ag, char["traits"], f"2026-06-{d:02d}", "a1")[0]
            )

            dup_client = _ScriptedClient([json.dumps({
                "share": True,
                "caption": "Sabah kahvemi içerken camdan yağan yağmuru izledim huzurlu bir başlangıç!",
                "image_query": "",
            }, ensure_ascii=False)])
            p_dup = fs.try_create_post(
                feed=feed, character=char, ag=ag, day=post_day, minute=660,
                digest="", episodes=[], surf_huds=[], client=dup_client, budget=budget,
                cache_path=Path(tmp) / "img.json",
            )
            self.assertIsNone(p_dup, "Önceki günle aynı paylaşım reddedilmeli")
            sent = json.loads(dup_client.prompts[0])
            self.assertTrue(sent.get("onceki_paylasimlarin"), "Karakterin önceki paylaşımları prompt'ta yer almalı")

            fresh_client = _ScriptedClient([json.dumps({
                "share": True,
                "caption": "Akşamüstü eski plakları toplayıp rafı yeniden düzenledim, tozlu ama keyifli oldu.",
                "image_query": "",
            }, ensure_ascii=False)])
            p_ok = fs.try_create_post(
                feed=feed, character=char, ag=ag, day=post_day, minute=700,
                digest="", episodes=[], surf_huds=[], client=fresh_client, budget=budget,
                cache_path=Path(tmp) / "img.json",
            )
            self.assertIsNotNone(p_ok)


class AllStatsMechanicsImpactTests(unittest.TestCase):
    def _accumulate_harm(self, w: ws.WorldState, aid: str, key: str, value: float, minutes: int, day: str = "2026-06-01") -> None:
        """Gerçek dakika tick'i ile belirli bir statta harm_hours biriktirir (sahte need_day yazmadan!)."""
        ag = w.get_agent(aid)
        idle_ag = {"blocks": [{"start_min": 480, "dur_min": 600, "intent": "work", "atoms": ["mail"]}]}
        for m in range(500, 500 + minutes, 10):
            ag["needs"][key] = value
            w.step_minute_needs(aid, m, idle_ag, 10, day=day)

    def test_hunger_stat_has_live_veto_and_daily_health_consequence(self) -> None:
        """hunger: canlıda <=22 12 dk veto + gün sonunda >=2 sa <30 sağlık/hastalık cezası."""
        with tempfile.TemporaryDirectory() as tmp:
            w = _make_world(tmp)
            ag = w.get_agent("h1")
            ag["money"] = 1000
            ag["needs"]["hunger"] = 15.0
            ag["food_stock"] = [{"day": "2026-06-01", "portions": 2}]
            evs_all: list[dict] = []
            for m in range(600, 616):
                evs_all.extend(w.body_events_for("h1", "2026-06-01", m, None))
            self.assertTrue(
                any(ev.get("kind") == "hunger_hard" for ev in evs_all) and ag["needs"]["hunger"] > 40.0,
                f"hunger <= 22 eşiği canlı telafi (hunger_hard) tetiklemeli: evs={evs_all} hunger={ag['needs']['hunger']}",
            )

            # Gün sonu hasar: 3 saat gerçek açlık ihmali → illness ↑, health ↓, body_neglect
            ag2 = w.get_agent("h2")
            ag2["health"] = 90
            ag2["illness"] = 0
            ag2["money"] = 0  # yemek söyleyemesin, gerçekten aç kalsın
            self._accumulate_harm(w, "h2", "hunger", 24.0, 180)
            w.step_day("h2", "2026-06-02", agenda=None, traits={}, skip_agenda_needs=True)
            self.assertGreater(ag2["illness"], 0)
            self.assertLess(ag2["health"], 90)
            self.assertTrue(any(t["id"] == "body_neglect" for t in ag2["thoughts"]))

    def test_hygiene_stat_has_daily_health_and_illness_consequence(self) -> None:
        """hygiene: gün içi >=2 sa <25 ihmal → body_neglect + illness ↑ + health ↓."""
        with tempfile.TemporaryDirectory() as tmp:
            w = _make_world(tmp)
            ag = w.get_agent("hy1")
            ag["health"] = 90
            ag["illness"] = 0
            self._accumulate_harm(w, "hy1", "hygiene", 15.0, 180)
            w.step_day("hy1", "2026-06-02", agenda=None, traits={}, skip_agenda_needs=True)
            self.assertGreater(ag["illness"], 0)
            self.assertLess(ag["health"], 90)
            self.assertTrue(any(t["id"] == "body_neglect" for t in ag["thoughts"]))

    def test_bladder_stat_triggers_day_relief_and_night_sleep_outcome(self) -> None:
        """bladder: gündüz <=25 12 dk → bladder_hard_relief; gece uykuda <=25 18 dk → gece mesane olayı."""
        with tempfile.TemporaryDirectory() as tmp:
            w = _make_world(tmp)
            ag = w.get_agent("b1")
            ag["needs"]["bladder"] = 18.0
            evs_day: list[dict] = []
            for m in range(600, 616):
                evs_day.extend(w.body_events_for("b1", "2026-06-01", m, None))
            self.assertTrue(any(ev.get("kind") == "bladder_hard" for ev in evs_day))
            self.assertGreater(ag["needs"]["bladder"], 60.0)

            ag2 = w.get_agent("b2")
            ag2["needs"]["bladder"] = 15.0
            sleep_ag = {"blocks": [{"start_min": 0, "dur_min": 420, "intent": "sleep", "atoms": ["uyu"]}]}
            applied_night: list[str] = []
            for m in range(100, 125):
                applied_night.extend(w.apply_body_interrupt_relief("b2", "2026-06-01", m, agenda=sleep_ag))
            self.assertTrue(
                any(k in ("bladder_night_toilet", "bladder_night_accident", "bladder_sleep_hold") for k in applied_night),
                f"Uykuda kritik mesane olayı bekleniyordu, gelen={applied_night}",
            )

    def test_energy_harm_hours_triggers_thought_physical_wear_and_plan_guidance(self) -> None:
        """energy: harm_hours >= 2 sa → energy_neglect + guidance dinlenme; >= 4 sa → fiziksel yıpranma."""
        with tempfile.TemporaryDirectory() as tmp:
            w = _make_world(tmp)
            ag = w.get_agent("e1")
            ag["health"] = 85
            ag["illness"] = 0
            # 4.5 saat gerçek enerji tükenmesi biriktir (<30)
            self._accumulate_harm(w, "e1", "energy", 20.0, 270)
            w.step_day("e1", "2026-06-02", agenda=None, traits={}, skip_agenda_needs=True)

            self.assertTrue(
                any(t["id"] == "energy_neglect" for t in ag["thoughts"]),
                f"energy_neglect düşüncesi eksik: {ag['thoughts']}",
            )
            self.assertGreater(ag["illness"], 0, "4+ saat enerji tükenmesi fiziksel yıpranma/hastalık başlatmalı")
            self.assertLess(ag["health"], 85, "4+ saat enerji tükenmesi sağlığı azaltmalı")

            # Kapanmış need_day üzerinden ertesi günün plan rehberi dinlenme önermeli
            snap = w.snapshot_for_director("e1", traits={}, day="2026-06-03")
            self.assertTrue(
                any("enerji" in n.lower() or "yorgun" in n.lower() or "dinlen" in n.lower() for n in snap["guidance"]["notes"]),
                f"energy harm guidance notu eksik: {snap['guidance']['notes']}",
            )

    def test_sleep_debt_hurts_work_income_and_causes_illness(self) -> None:
        """sleep_debt_min: uyku borcu iş verimini düşürür ve ağır kademede hastalık artırır."""
        with tempfile.TemporaryDirectory() as tmp:
            w = _make_world(tmp)
            work_ag = {"blocks": [{"start_min": 540, "dur_min": 240, "intent": "work", "atoms": ["mail"]}]}
            a_ok = w.get_agent("s_ok")
            a_ok["sleep_debt_min"] = 0
            inc_ok = w.apply_work_income("s_ok", work_ag, traits={}, day="2026-06-01")

            a_tired = w.get_agent("s_tired")
            a_tired["sleep_debt_min"] = 650  # bitkin kademesi (>=600)
            inc_tired = w.apply_work_income("s_tired", work_ag, traits={}, day="2026-06-01")
            self.assertGreater(inc_ok, inc_tired, "Uyku borcu iş gelirini düşürmeli")

            # Uykusuz gün (2 saat uyku bloğu) ile borç bitkin kademesinde kalır → hastalık artar
            short_sleep_ag = {"blocks": [{"start_min": 0, "dur_min": 120, "intent": "sleep", "atoms": ["uyu"]}]}
            a_tired["illness"] = 0
            w.step_day("s_tired", "2026-06-02", agenda=short_sleep_ag, traits={}, skip_agenda_needs=True)
            self.assertGreater(a_tired["illness"], 0, "Ağır uyku borcu hastalık biriktirmeli")

    def test_fun_and_passion_sat_affect_decay_and_mood(self) -> None:
        """fun + passion_sat: düşük tutku fun'ı daha hızlı tüketir; fun_h >= 3 → fun_neglect + mood düşer."""
        with tempfile.TemporaryDirectory() as tmp:
            w = _make_world(tmp)
            a_low = w.get_agent("f_low")
            a_low["passions"] = ["muzik"]
            a_low["passion_sat"] = {"muzik": 15.0}
            a_low["needs"]["fun"] = 70.0
            a_hi = w.get_agent("f_hi")
            a_hi["passions"] = ["muzik"]
            a_hi["passion_sat"] = {"muzik": 85.0}
            a_hi["needs"]["fun"] = 70.0
            idle = {"blocks": [{"start_min": 540, "dur_min": 120, "intent": "work", "atoms": ["mail"]}]}
            w.step_minute_needs("f_low", 600, idle, 60)
            w.step_minute_needs("f_hi", 600, idle, 60)
            self.assertLess(a_low["needs"]["fun"], a_hi["needs"]["fun"])

            self._accumulate_harm(w, "f_low", "fun", 15.0, 210)
            w.step_day("f_low", "2026-06-02", agenda=None, traits={}, skip_agenda_needs=True)
            self.assertTrue(any(t["id"] == "fun_neglect" for t in a_low["thoughts"]))

    def test_social_stat_triggers_neglect_isolation_and_lowers_life_satisfaction(self) -> None:
        """social: 3+ sa ihmal → social_neglect; 3 gün temas yok → social_isolated + yaşam doyumu düşer."""
        with tempfile.TemporaryDirectory() as tmp:
            w = _make_world(tmp)
            ag = w.get_agent("so1")
            sat0 = ag["life_satisfaction"]
            self._accumulate_harm(w, "so1", "social", 10.0, 210, day="2026-06-01")
            for idx in range(1, 5):
                w.step_day("so1", f"2026-06-0{idx}", agenda=None, traits={}, social_contacts_today=0, skip_agenda_needs=True)
                self._accumulate_harm(w, "so1", "social", 10.0, 210, day=f"2026-06-0{idx}")
            ids = {t["id"] for t in ag["thoughts"]}
            self.assertIn("social_neglect", ids)
            self.assertIn("social_isolated", ids)
            self.assertLess(ag["life_satisfaction"], sat0)

    def test_health_illness_immunity_race_and_death_threshold(self) -> None:
        """health/illness/immunity: hastalık iş verimini azaltır; bağışıklık iyileştirir; illness>=100 öldürür."""
        with tempfile.TemporaryDirectory() as tmp:
            w = _make_world(tmp)
            work_ag = {"blocks": [{"start_min": 540, "dur_min": 240, "intent": "work", "atoms": ["mail"]}]}
            w.get_agent("hi_ok")
            sick = w.get_agent("hi_sick")
            sick["health"] = 30
            sick["illness"] = 60
            self.assertGreater(
                w.apply_work_income("hi_ok", work_ag, traits={}, day="2026-06-01"),
                w.apply_work_income("hi_sick", work_ag, traits={}, day="2026-06-01"),
            )

            rec = w.get_agent("hi_rec")
            rec["illness"] = 25
            rec["immunity"] = 90
            rec["meds_day"] = "2026-06-02"
            rec["needs"]["energy"] = 80.0
            w.step_day("hi_rec", "2026-06-02", agenda=None, traits={})
            self.assertEqual(rec["illness"], 0)

            dead = w.get_agent("hi_dead")
            dead["illness"] = 98
            dead["immunity"] = 0
            dead["money"] = 0
            dead["needs"]["energy"] = 20.0
            w.step_day("hi_dead", "2026-06-02", agenda=None, traits={})
            self.assertFalse(dead["alive"])
            self.assertEqual(dead["death_cause"], "physical_neglect")

    def test_mood_depression_and_vitality_affect_work_feed_pet_and_crisis(self) -> None:
        """mood/depression/vitality: iş verimi, feed kesici, pet bakımı, kriz eşiği ve vitality KPI."""
        with tempfile.TemporaryDirectory() as tmp:
            w = _make_world(tmp)
            ag = w.get_agent("dep1")
            ag["depression"] = 85
            ag["depression_stage"] = "agir"
            ag["severe_crisis_days"] = 3
            ag["debt"] = 6000  # kriz kapısı: depression>=80 ve (mood<=20 veya debt>=5000)
            ag["mood"] = 18
            ag["health"] = 40
            ag["needs"]["energy"] = 25.0

            want, reason = fs._want_share(ag, {"extraversion": 0.9}, "2026-06-02", "dep1")
            self.assertFalse(want)
            self.assertEqual(reason, "depressed")

            import random as _rnd
            ag["pet"] = petm.normalize_pet(
                {"name": "Pamuk", "species": "kedi", "adopted_day": "2026-05-01", "alive": True, "hunger": 50},
                "2026-06-02",
            )
            ag["money"] = 1000
            w._step_pet(ag, "2026-06-02", {"conscientiousness": 0.5, "warmth": 0.5, "resilience": 0.5, "spending_drive": 0.5}, _rnd.Random(42), [])
            self.assertLess(ag["pet"]["hunger"], 50, "Ağır depresyon (>=75) pet bakımını durdurmalı")

            res = w.step_day("dep1", "2026-06-02", agenda=None, traits={}, skip_agenda_needs=True)
            self.assertTrue(res["crisis_eligible"])
            self.assertLess(ag["vitality"], 40)

    def test_snapshot_for_director_exposes_need_day_summary_not_raw_midnight_needs(self) -> None:
        """Director AI'a 00:00 ham needs yerine 6 statın gün sonu need_day özeti (min/harm_hours/veto_n) gider."""
        with tempfile.TemporaryDirectory() as tmp:
            w = _make_world(tmp)
            ag = w.get_agent("sn1")
            self._accumulate_harm(w, "sn1", "energy", 20.0, 150, day="2026-06-01")
            w.step_day("sn1", "2026-06-02", agenda=None, traits={}, skip_agenda_needs=True)
            snap = w.snapshot_for_director("sn1", traits={}, day="2026-06-02")
            self.assertNotIn("needs", snap, "00:00 ham needs panik planı yaratmasın diye snapshot'a konmaz")
            self.assertIn("need_day", snap)
            nd_needs = snap["need_day"]["needs"]
            self.assertEqual(set(nd_needs.keys()), {"hunger", "energy", "hygiene", "bladder", "fun", "social"})
            self.assertGreaterEqual(nd_needs["energy"]["harm_hours"], 2.0)


if __name__ == "__main__":
    unittest.main()
