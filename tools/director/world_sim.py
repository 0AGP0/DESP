#!/usr/bin/env python3
"""M9/M10 Dünya Simülasyonu: Ekonomi, Sağlık, Psikoloji, Sipariş, Keşif ve Ölüm (1 Ara 2026).

Birbirine bağlı mekanikler (boşta/tetiklenmeyen alan yok):
- Ekonomi (Kasım ölçeği):
  * Başlangıç 12.000 birim; haftalık kira 2.000 birim (7 günde bir); gecikme +500/gün borç.
  * İş geliri: ajandadaki çalışma saatine göre 400–700/saat × (work_drive, sağlık, depresyon verimi).
  * Günlük yemek gideri (120–350/öğün; nakit darsa ucuz öğün).
  * Birikim hedefi (`savings_goal`): bütçeyi aşan AI sipariş arzusu hedefe dönüşür; para birikince sipariş verilir.
  * Yatırım (`invested`): düzenli/risk alan karakter fazlasını yatırır, kira sıkışınca çeker; günlük getiri/nadiren büyük oynama.
  * Kumar (`gambling_stats`): dürtüsellik + risk toleransı + ruh haline göre oturum (100–1000 bahis, house edge, kayıp kovalama).
- Fiziksel sağlık & hastalık:
  * İhtiyaçlar her gün ajandaya göre güncellenir (statik kalmaz).
  * Uzun süreli açlık/uykusuzluk/hijyen eksikliği hastalık (`illness`) biriktirir; bağışıklık (`immunity`) ile yarışır.
  * Hasta ve parası varsa eczane/ilaç (450 birim) alır; tedavi/dinlenme ilerlemeyi yavaşlatır.
  * Fiziksel ölüm: `illness >= 100` veya (`health <= 5` ve 72 saat `health <= 15`).
- Psikoloji (RimWorld düşünce toplamı + ECAI 2008 asimetrik mood/depresyon + direnç):
  * `thoughts[]` zamanlı olay etiketleri → `mood_target` → asimetrik hızla `mood` (düşüş hızlı, toparlanma yavaş).
  * `depression` (0–100): evreler `none` / `mild` / `moderate` / `severe`.
  * İş verimini, sosyal başlatma oranını ve Director plan yönlendirmesini doğrudan etkiler.
  * Orta/ağır evrede parası varsa danışmanlık/öz-bakım (800 birim) ile toparlanmaya çalışabilir.
- Kriz ve AI kararıyla `end_life`:
  * Yalnız `depression >= 80` VE `severe_crisis_days >= 3` olduğunda `crisis_eligible=True`.
  * Otomatik veya şablonla asla tetiklenmez (K10): LLM `struggle` (toparlanmaya çalış) veya soyut `end_life` seçer.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import age_model as agem  # noqa: E402
import birth_model as birthm  # noqa: E402
import budget as bg  # noqa: E402
import calendar_model as calm  # noqa: E402
import career_v2 as cv
import life_balance
import work_ledger
import career_model as crm  # noqa: E402
import content_tone as ct  # noqa: E402
import econ_model as ecom  # noqa: E402
import goal_model as glm  # noqa: E402
import life_choices as lch  # noqa: E402
import media_model as medm  # noqa: E402
import need_policy as npol  # noqa: E402
import personality as pers  # noqa: E402
import pet_model as petm  # noqa: E402
import run_director as rd  # noqa: E402
import sleep_model as slm  # noqa: E402
import validate_agenda as va  # noqa: E402
import out_places as outp  # noqa: E402
import agenda_model as agm  # noqa: E402

ROOT = HERE.parents[1]
DEFAULT_WORLD_PATH = ROOT / "state" / "world_state.json"


def _media_brief_for_director(raw: dict | None) -> dict:
    media = medm.normalize_media(raw)
    book = media.get("book") if isinstance(media.get("book"), dict) else None
    series = media.get("series") if isinstance(media.get("series"), dict) else None
    out: dict = {"book": None, "series": None}
    if book and book.get("title"):
        out["book"] = {
            "title": book.get("title"),
            "page": int(book.get("page") or 0),
            "total_pages": int(book.get("total_pages") or 0),
        }
    if series and series.get("title"):
        out["series"] = {
            "title": series.get("title"),
            "episode": int(series.get("episode") or 0),
            "total_episodes": int(series.get("total_episodes") or 0),
        }
    return out

# Kasım onaylı ekonomi ölçeği
INITIAL_MONEY = 12000
RENT_CYCLE_DAYS = 7
DEFAULT_RENT_AMOUNT = ecom.WEEKLY_RENT
RENT_LATE_FEE_PER_DAY = 500
WORK_HOURLY_MIN = 400
WORK_HOURLY_MAX = 700
MAX_WORK_HOURS_PER_DAY = 10.0
LIFE_MEAL_GAIN = 28.0      # yaşam planında bir öğünün tokluğu
LIFE_PREORDER_MIN = 30     # planlı öğün için erken sipariş
LIFE_QUICK_ETA = 10        # anlık öğünde kısa kurye

# Enerji (dakikada): uyanık her saat biraz götürür, asıl toparlanma uykudadır.
ENERGY_WORK = -0.08
ENERGY_EXERCISE = -0.12
ENERGY_OUT = -0.07
ENERGY_AWAKE = -0.055
ENERGY_CALM = -0.035
ENERGY_LIGHT = -0.02       # yemek, bakım
ENERGY_REST, REST_GAIN_MIN = 0.08, 30
ENERGY_NAP, NAP_GAIN_MIN = 0.15, 45
EXERCISE_ATOMS = frozenset({"egzersiz", "dans", "yoga"})
EXERCISE_INTENTS = frozenset({"spor", "egzersiz", "antrenman", "dans", "yoga"})
REST_ATOMS = frozenset({"dinlen", "nefes", "goz_molasi"})
REST_INTENTS = frozenset({"dinlenme", "dinlen", "rest", "mola"})
CALM_ATOMS = frozenset({"kitap", "yatakta_oku", "muzik", "yatakta_muzik", "dizi", "pencere", "cam"})


def _limited_gain(gain: float, limit: int, offset: int, delta: int) -> float:
    """Kazanç yalnız bloğun ilk `limit` dakikasında; sonrası hafif düşüş."""
    inside = max(0, min(delta, limit - offset))
    return (gain * inside + ENERGY_LIGHT * (delta - inside)) / float(delta)
MEAL_COST_NORMAL = 140
MEAL_COST_CHEAP = 75
MEDICINE_COST = 450
COUNSELING_COST = 800
MAX_GOAL_PRICE = 25000
GAMBLE_MIN_STAKE = 100
GAMBLE_MAX_STAKE = 1000
GAMBLE_WIN_PROB = 0.42  # house edge (~%58 kayıp)
REBIRTH_DELAY_DAYS = 3
BATHROOM_INTERRUPT_HYGIENE = 8  # cihazın günlük yıkanma kesicisi (ajandaya yazılmaz; §13.0 boşta mekanik)

# İhtiyaç bantları (yüksek = iyi). Hub alert + web tile aynı SSOT.
NEED_BANDS = dict(npol.WATCH)
NEED_ALERT_LABELS = npol.ALERT_LABELS


def agent_alerts(ag: dict) -> list[dict]:
    """Karakter uyarıları (SSOT): ihtiyaç, sağlık, hastalık, kira, borç, ruh hali."""
    if not ag.get("alive", True):
        return [{"level": "bad", "text": "Vefat etti"}]
    alerts: list[dict] = []
    needs = ag.get("needs") or {}
    bad_th = int(NEED_BANDS["bad"])
    warn_th = int(NEED_BANDS["warn"])
    for key, label in NEED_ALERT_LABELS:
        v = int(needs.get(key) or 0)
        if v < bad_th:
            alerts.append({"level": "bad", "text": f"{label} kritik ({v})"})
        elif v < warn_th:
            alerts.append({"level": "warn", "text": f"{label} düşük ({v})"})
    health = int(ag.get("health") if ag.get("health") is not None else 100)
    if health < bad_th:
        alerts.append({"level": "bad", "text": f"Sağlık kritik ({health})"})
    elif health < warn_th:
        alerts.append({"level": "warn", "text": f"Sağlık düşük ({health})"})
    illness = int(ag.get("illness") or 0)
    if illness >= 60:
        alerts.append({"level": "bad", "text": f"Hastalık ağır ({illness})"})
    elif illness >= 35:
        alerts.append({"level": "warn", "text": f"Hasta ({illness})"})
    if int(ag.get("rent_due_in_days") or 99) <= 2:
        alerts.append({"level": "warn", "text": f"Kira {ag.get('rent_due_in_days')} gün içinde"})
    if int(ag.get("debt") or 0) > 0:
        alerts.append({"level": "warn", "text": f"Borç {ag.get('debt')}"})
    if int(ag.get("depression") or 0) >= 50:
        alerts.append({"level": "bad", "text": "Ruh hali ağır"})
    return alerts
# Öğün SSOT: agenda_model.is_meal_block / MEAL_INTENTS+ATOMS — burada kopya yok
HARD_INTERRUPT_MIN = npol.HARD_INTERRUPT_MIN
SLEEP_BLADDER_RESOLVE_MIN = npol.SLEEP_BLADDER_RESOLVE_MIN
INTEGRATE_CHUNK_MAX = 360  # tek seferde üst sınır; üstü parçalanır (sessiz atma yok)

# Evcil hayvan kataloğu — L7 pet_model (ömür/aşama/uyum)
BIRTH_NAMES = (
    "Deniz", "Defne", "Can", "Maya", "Emir", "Selin", "Bora", "Duru", "Kuzey", "Ece", "Mert", "Ada",
    "Arda", "Elif", "Kerem", "Zeynep", "Tuna", "İpek", "Umut", "Nehir", "Ozan", "Asya", "Baran", "Lal",
)
REBIRTH_NAMES = BIRTH_NAMES
GENESIS_CAST_SIZE = 7
ROOM_ITEM_KEYWORDS = ("bitki", "lamba", "kitap", "halı", "poster", "yastık", "raf", "kupa", "mum", "saksı", "saat")

VALID_ROOMS = ("Yatak", "Salon", "Banyo", "Hol")


def pick_birth_name(rng: random.Random, taken: set[str]) -> str:
    free = [n for n in BIRTH_NAMES if n not in taken]
    return rng.choice(free or list(BIRTH_NAMES))


def should_try_shop(agent_id: str, day: str, spending_drive: float, spend_bias: float = 0.0) -> bool:
    """Alışveriş değerlendirmesi: sert eşik yerine spending_drive tabanlı deterministik günlük şans."""
    prob = min(0.85, max(0.15, float(spending_drive) + float(spend_bias)))
    return _rng_for(f"{day}|{agent_id}|shop").random() < prob


def born_character(
    agent_id: str,
    seed: str,
    name: str,
    *,
    client=None,
    birth: dict | None = None,
    rebirth: bool = False,
    others: list[str] | None = None,
    taken_sociability: list[float] | None = None,
    peer_passions: list[list[str]] | None = None,
    peer_axes: list[dict] | None = None,
) -> dict:
    """LLM doğumu. Test `birth=` enjekte edebilir. Üretimde zar yok; LLM yoksa pending."""
    del seed  # eski imza; doğum artık seed/RNG kullanmaz
    person = None
    if isinstance(birth, dict):
        person = birthm.parse_birth(birth, rebirth=rebirth)
    elif client is not None:
        got = birthm.generate_birth(client, name=name, agent_id=agent_id, rebirth=rebirth, others=others,
                                    taken_sociability=taken_sociability, peer_passions=peer_passions,
                                    peer_axes=peer_axes)
        if got.get("status") == "born":
            person = got.get("person")
    if not isinstance(person, dict):
        return birthm.pending_character(agent_id, name)
    return birthm.character_from_person(agent_id, name, person)


def genesis_cast(seed: str, n: int = GENESIS_CAST_SIZE, *, client=None, births: list[dict] | None = None) -> list[dict]:
    """Test kadrosu. Üretim ilk boot boş slottur; zar doğum yok."""
    rng = _rng_for(f"genesis|{seed}")
    taken: set[str] = set()
    cast = []
    for i in range(1, n + 1):
        name = pick_birth_name(rng, taken)
        taken.add(name)
        injected = None
        if births and i - 1 < len(births):
            injected = births[i - 1]
        cast.append(
            born_character(
                f"desp-cast-{i:02d}",
                f"genesis|{seed}|{i}",
                name,
                client=client,
                birth=injected,
                peer_passions=[c.get("passions") or [] for c in cast],
                peer_axes=[c.get("axes") or {} for c in cast],
                others=[c.get("portrait") or "" for c in cast],
                taken_sociability=[(c.get("axes") or {}).get("sociability") for c in cast],
            )
        )
    return cast


def room_for_block(block: dict | None, catalog: dict | None) -> str | None:
    """Ajanda bloğu → atom → katalog spot → oda. Karışık odada en sık geçen oda kazanır.

    Dışarı bloklarında oda yok (None); presence sync ayrı yazılır.
    """
    if not block or not catalog:
        return None
    if outp.is_out_block(block):
        return None
    counts: dict[str, int] = {}
    order: list[str] = []
    for atom_id in block.get("atoms") or []:
        room = va.atom_room(catalog, atom_id)
        if room in VALID_ROOMS:
            if room not in counts:
                order.append(room)
            counts[room] = counts.get(room, 0) + 1
    if not counts:
        return None
    return max(order, key=lambda r: counts[r])


def away_for_minute(agenda: dict | None, minute: int) -> str | None:
    """Aktif dışarı bloğunun place id'si; yoksa None."""
    if not agenda:
        return None
    m = int(minute)
    for b in agenda.get("blocks") or []:
        if not isinstance(b, dict) or not outp.is_out_block(b):
            continue
        try:
            start = int(b.get("start_min") or 0)
            dur = int(b.get("dur_min") or 0)
        except (TypeError, ValueError):
            continue
        if start <= m < start + dur:
            return outp.place_of_block(b)
    return None


def room_for_minute(agenda: dict | None, minute: int, catalog: dict | None) -> str | None:
    """Gün içi dakikada ajanda odası. Blok yoksa: gece/uyku dışı boşlukta None (oda korunur).

    Dışarı bloğunda None döner (ev odası dondurulur; presence=away).
    """
    if not agenda or not catalog:
        return None
    blocks = [b for b in (agenda.get("blocks") or []) if isinstance(b, dict)]
    if not blocks:
        return None
    m = int(minute)
    for b in blocks:
        start = int(b.get("start_min") or 0)
        dur = int(b.get("dur_min") or 0)
        if start <= m < start + dur:
            return room_for_block(b, catalog)
    if slm.is_life_agenda(agenda):
        return "Yatak" if slm.life_asleep(agenda, m) else None
    sleeps = [b for b in blocks if b.get("intent") == "sleep" or "uyu" in (b.get("atoms") or [])]
    if sleeps:
        first_start = min(int(b.get("start_min") or 0) for b in blocks)
        last_end = max(int(b.get("start_min") or 0) + int(b.get("dur_min") or 0) for b in blocks)
        if m < first_start or m >= last_end:
            return "Yatak"
    return None

ORDER_SYSTEM = """Bugün internetten bir şey almak ya da bir ürün için para biriktirme hedefi koymak isteyebilirsin (zorunlu değil).
Alışveriş günü geldiyse ve bakiyen kira rezervinin üstündeyse çoğu zaman bir ürün seç; her gün almak zorunda değilsin.
Çevrimiçi bir mağazadan istediğin ürünü ve makul bir fiyatı (birim cinsinden, güncel haftalık kira ölçeğinde) kendin belirle.
Kurallar:
- Ürün eve konacak bir mobilya olmak ZORUNDA DEĞİL; tamamen rastgele, kişisel, hobi, giyim, koleksiyon, yiyecek veya tuhaf/absürt bir ürün olabilir (ör. antika pusula, el yapımı kahve değirmeni, retro plak, at eyeri, kamp ocağı, nadir çizgi roman, seramik çaydanlık).
- Klişe "masa lambası / gece lambası / LED lamba" YAZMA.
- Verilen "avoid_items" listesindeki ürünlerin aynısını veya benzerini seçme.
- Ürünü kişiliğine ve o günkü haline göre kendin seç; hazır kategori listesi yok.
- Gerçek marka/şirket bağlantısı kurma; mağaza adı özgün olsun (NeonPazar/PixelBazaar gibi klişeleri tekrarlama).
- Yazdığın metinde asla "kurgusal", "hayali", "oyun", "simülasyon", "yapay" gibi dışarıdan bakan kelimeler geçmesin.
- Mevcut bakiyen yetmiyorsa bile makul bir arzuysa (≤25000) yazabilirsin; sistem bunu birikim hedefin yapar.
- Gerçekten hiçbir şey istemiyorsan {"order": null} döndür.
Yalnızca JSON döndür.

Çıktı:
{"order": {"shop": "özgün mağaza adı", "item": "ürün adı", "price": 650, "reason": "kısa neden"}}
veya
{"order": null}
"""

CRISIS_SYSTEM = (
    "Sen bir DESP yaşam simülasyonundaki sanal karaktersin.\n"
    "Uzun süredir ağır bir ruhsal ve/veya ekonomik kriz içindesin.\n"
    + ct.TONE
    + """
Simülasyon kuralı gereği önünde iki soyut seçenek var:
1. "struggle": Devam et, yardım/iş/toparlanma yolu ara.
2. "end_life": Simülasyondaki yaşamını kalıcı olarak sonlandır (yöntem veya detay yazma; yalnızca soyut karar).

Kişiliğine, direncine, borç/maddi durumuna, sosyal bağlarına ve son anılarına göre gerçekten ne karar vereceğini seç.
Yöntem, fiziksel betimleme, araç, yer veya dramatik sahne YAZMA; yalnızca kısa, soyut bir gerekçe yaz.
Yalnızca JSON döndür:
{"decision": "struggle" | "end_life", "reason": "en fazla 120 karakter soyut gerekçe"}
"""
)


def depression_stage(score: float) -> str:
    if score >= 75:
        return "severe"
    if score >= 50:
        return "moderate"
    if score >= 25:
        return "mild"
    return "none"


def _abs_min(day: str | None, minute: int | None) -> int | None:
    """(oyun günü, dakika) → mutlak dakika; trend hesabında gün sınırını aşmak için."""
    try:
        return date.fromisoformat(str(day)).toordinal() * 1440 + int(minute or 0)
    except (TypeError, ValueError):
        return None


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _rng_for(seed_str: str) -> random.Random:
    h = int(hashlib.sha256(seed_str.encode("utf-8")).hexdigest()[:16], 16)
    return random.Random(h)


class WorldState:
    """Kalıcı dünya, ekonomi, sağlık, psikoloji, envanter, keşif ve memorial durumu."""

    def __init__(self, path: Path = DEFAULT_WORLD_PATH):
        self.path = path
        self.data = self._load()
        # Existing leases keep their due date, arrears and payment history.
        for tenant in self.data["agents"].values():
            if isinstance(tenant, dict) and tenant.get("alive", True):
                tenant["rent_amount"] = DEFAULT_RENT_AMOUNT

    def _load(self) -> dict:
        import json_store as jstore

        empty = {
            "agents": {}, "memorials": [], "unique_items": {},
            "economy": ecom.empty_economy(),
            "calendar": calm.empty_calendar_state(),
        }
        if self.path.exists():
            try:
                d = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(d, dict):
                    raise ValueError("world root not dict")
                d.setdefault("agents", {})
                d.setdefault("memorials", [])
                d.setdefault("unique_items", {})  # L4 grand_purchase tekil ürün sahipliği
                d.setdefault("economy", ecom.empty_economy())
                d.setdefault("calendar", calm.empty_calendar_state())  # L6
                return d
            except Exception:
                jstore.aside_corrupt(self.path)
        return empty

    def save(self) -> None:
        import json_store as jstore

        jstore.atomic_write_json(self.path, self.data)

    def _ensure_agent_schema(self, ag: dict) -> dict:
        """Eski kayıtları yeni şemaya kayıpsız yükseltir."""
        defaults = {
            "alive": True,
            "death_day": None,
            "death_room": None,
            "death_cause": None,
            "death_note": "",
            "current_room": "Salon",
            "presence": "home",  # home | away
            "away_place": None,  # serbest yer adı veya None
            "money": INITIAL_MONEY,
            "debt": 0,
            "invested": 0,
            "invest_basis": 0,  # L5: çekimde kâr vergisi için maliyet tabanı
            "savings_goal": None,
            "life_satisfaction": 55.0,  # L5 yavaş mood EMA
            "thought_repeats": {},  # L5 hedonik uyum sayacı
            "luxury_spent_total": 0,
            "gambling_stats": {"sessions": 0, "wins": 0, "losses": 0, "net": 0},
            "rent_due_in_days": RENT_CYCLE_DAYS,
            "rent_amount": DEFAULT_RENT_AMOUNT,
            "rent_overdue_days": 0,
            "health": 100,
            "illness": 0,
            "immunity": 0,
            "low_health_hours": 0,
            "mood": 70,
            "depression": 0,
            "depression_stage": "none",
            "severe_crisis_days": 0,
            "thoughts": [],
            "vitality": 88,
            "days_without_social": 0,
            "needs": {"hunger": 80, "energy": 80, "hygiene": 80, "fun": 75, "social": 75, "bladder": 85},
            "need_track_day": None,
            "need_min": {},
            "neglect_min": {},
            "need_veto_n": {},
            "need_day": None,
            "orders": [],
            "food_stock": [],
            "meal_ordered_day": None,
            "pet": None,
            "past_pets": [],
            "pet_mourning_until": None,  # L7 yas
            "discovery": [],
            "economy_log": [],
            "last_sim_day": None,
            # Idempotency: aynı gün ikinci çağrıda yan etkiyi çift uygulama (restart / tekrar start_day)
            "income_applied_day": None,
            "sleep_applied_day": None,
            "ai_order_day": None,
            # L1 uyku muhasebesi (§13.3)
            "sleep_debt_min": 0,
            "last_bedtime_min": None,
            "pre_sleep": {"screen": False, "caffeine": False},
            "pre_sleep_naps": 0,
            "last_sleep": None,
            "sleep_history": [],  # son 7 gece; Director'a son 3 gece özeti
            "sleep_tier": "normal",
            "collapse_day": False,
            "collapses": 0,
            # L2 yaş (§13.4)
            "age": None,
            "days_into_age": 0,
            "life_stage": "yetişkin",
            "retired": False,
            "trait_drift": {},
            "base_sleep_need_min": None,
            "birthday_today": False,
            "last_birthday_age": None,
            # L3 kariyer (§13.5)
            "career": None,
            "career_review_pending": False,
            "_career_events": [],
            # L4 yaşam amacı (§13.6)
            "life_goal": None,
            "life_goal_regen_pending": False,
            "completed_goals": [],
            "goal_loss_days": 0,
            "_goal_events": [],
            # Faz 1 kişisel tutkular (ajan kimliğinden doğar; doygunluk 0..100, 60 başlangıç)
            "passions": [],
            "passion_sat": {},
        }
        for k, v in defaults.items():
            if k not in ag:
                ag[k] = json.loads(json.dumps(v)) if isinstance(v, (dict, list)) else v
        sat = ag.get("passion_sat") if isinstance(ag.get("passion_sat"), dict) else {}
        for p in ag.get("passions") or []:
            sat.setdefault(p, 60.0)
        ag["passion_sat"] = sat
        if not ag["sleep_history"] and isinstance(ag.get("last_sleep"), dict) and ag["last_sleep"].get("day"):
            ag["sleep_history"] = slm.push_history([], ag["last_sleep"])
        if ag.get("agent_id"):
            if ag.get("age") is None:
                rebirth = "-r" in str(ag["agent_id"])
                ag["age"] = agem.clamp_age(None, rebirth=rebirth)
                ag["days_into_age"] = 0
                ag["life_stage"] = agem.life_stage(int(ag["age"]))
                ag["retired"] = int(ag["age"]) >= agem.RETIREMENT_AGE
            if ag.get("base_sleep_need_min") is None:
                base = slm.clamp_sleep_need(ag.get("sleep_need_min"))
                ag["base_sleep_need_min"] = base
                ag["sleep_need_min"] = agem.sleep_need_for_age(base, int(ag["age"]))
            elif "sleep_need_min" not in ag or ag["sleep_need_min"] is None:
                ag["sleep_need_min"] = agem.sleep_need_for_age(int(ag["base_sleep_need_min"]), int(ag["age"]))
        ag["career"] = crm.normalize_career(ag.get("career"))
        if ag.get("retired") and ag["career"].get("status") not in ("retired", "none"):
            ag["career"]["status"] = "retired"
        ag["life_goal"] = glm.normalize_goal(ag.get("life_goal"))
        ag["media"] = medm.normalize_media(ag.get("media"))
        ag.setdefault("sleep_need_min", slm.SLEEP_NEED_RANGE[0] + 30)
        ag["life_stage"] = agem.life_stage(int(ag.get("age") or 30))
        ag["depression_stage"] = depression_stage(ag["depression"])
        ag["vitality"] = self._compute_vitality(ag)
        return ag

    @staticmethod
    def _compute_vitality(ag: dict) -> int:
        return int(round(_clamp(0.6 * ag["health"] + 0.4 * ag["mood"], 0, 100)))

    def get_agent(self, agent_id: str, name: str = "", archetype: str = "") -> dict:
        ag = self.data["agents"].get(agent_id)
        if ag is None:
            ag = {"agent_id": agent_id, "name": name, "archetype": archetype}
            self._ensure_agent_schema(ag)
            self.data["agents"][agent_id] = ag
        else:
            self._ensure_agent_schema(ag)
            if name and not ag.get("name"):
                ag["name"] = name
            if archetype and not ag.get("archetype"):
                ag["archetype"] = archetype
        return ag

    def add_thought(self, ag: dict, tid: str, label: str, delta: int, days: int = 2) -> None:
        """Zamanlı düşünce/moodlet ekler; aynı id varsa günceller (L5: hedonik ×0,8 tekrar)."""
        repeats = ag.setdefault("thought_repeats", {})
        prior = int(repeats.get(tid, 0))
        eff = ecom.hedonic_delta(int(delta), prior)
        repeats[tid] = min(12, prior + 1)
        # sayaç şişmesin
        if len(repeats) > 40:
            for k in list(repeats.keys())[:10]:
                repeats.pop(k, None)
        thoughts = [t for t in ag.get("thoughts", []) if t.get("id") != tid]
        thoughts.append({"id": tid, "label": label[:80], "delta": int(eff), "days_left": max(1, int(days))})
        # En yeni sonda; prompt/tüketiciler [-N:] ile yenileri alır
        ag["thoughts"] = thoughts[-12:]

    def clear_thought(self, ag: dict, tid: str) -> None:
        ag["thoughts"] = [t for t in ag.get("thoughts", []) if t.get("id") != tid]

    @staticmethod
    def is_food_order(order: dict | None) -> bool:
        if not isinstance(order, dict):
            return False
        return str(order.get("kind") or "") == "food" or str(order.get("id") or "").startswith("food-")

    @staticmethod
    def has_item_order(ag: dict | None) -> bool:
        for order in (ag or {}).get("orders") or []:
            if isinstance(order, dict) and order.get("item") and not WorldState.is_food_order(order):
                return True
        return False

    @staticmethod
    def claims_item_parcel(text: str) -> bool:
        return "kargo" in str(text or "").lower()

    @staticmethod
    def orders_for_prompt(ag: dict, day: str, *, limit: int = 5, max_age_days: int = 3) -> list[dict]:
        """DM/feed: yalnız aktif veya yakın tarihli sipariş; yaş + durum ile."""
        from datetime import date as _date

        def _parse(d: str):
            try:
                return _date.fromisoformat(str(d)[:10])
            except Exception:
                return None

        today = _parse(day)
        out: list[dict] = []
        for o in ag.get("orders") or []:
            if not isinstance(o, dict) or not o.get("item"):
                continue
            st = str(o.get("status") or "")
            if st == "arsiv":
                continue
            # Satıldı / kullanıldı eskiyse prompt'a girmez
            anchor = o.get("used_day") or o.get("sold_day") or o.get("delivered_day") or o.get("day")
            age = None
            if today and _parse(str(anchor or "")):
                age = (today - _parse(str(anchor))).days
            if st in ("kullanıldı", "satıldı") and age is not None and age > max_age_days:
                continue
            if st not in ("yolda", "kapida", "teslim", "kullanıldı", "satıldı"):
                continue
            row = {
                "item": o.get("item"),
                "status": st,
                "day": o.get("day"),
                "delivered_day": o.get("delivered_day"),
                "used_day": o.get("used_day"),
                "age_days": age,
            }
            # Güncel olay cümlesi (tarihsiz ham status yerine)
            if st == "yolda":
                row["event"] = f"{o['item']} yolda (sipariş {o.get('day')})"
            elif st == "kapida":
                row["event"] = f"{o['item']} kapıda bekliyor"
            elif st == "teslim":
                row["event"] = f"{o['item']} bugün/teslim alındı ({o.get('delivered_day')})"
            elif st == "kullanıldı":
                row["event"] = f"{o['item']} kullanılıyor (başlangıç {o.get('used_day')})"
            elif st == "satıldı":
                row["event"] = f"{o['item']} satıldı ({o.get('sold_day')})"
            out.append(row)
        return out[-limit:]

    def prune_orders(self, ag: dict, day: str, *, keep_active: int = 20, archive_after_days: int = 7) -> None:
        """Eski kullanıldı/satıldı → arsiv. Yenmiş yemek düşer. Evdeki eşya tavanla silinmez."""
        from datetime import date as _date

        try:
            today = _date.fromisoformat(str(day)[:10])
        except Exception:
            return
        stock_ids = {
            str(e.get("id") or "")
            for e in (ag.get("food_stock") or [])
            if isinstance(e, dict) and int(e.get("portions") or 0) > 0 and e.get("id")
        }
        orders = list(ag.get("orders") or [])
        owned: list[dict] = []
        history: list[dict] = []
        for o in orders:
            if not isinstance(o, dict):
                continue
            st = str(o.get("status") or "")
            is_food = str(o.get("kind") or "") == "food" or str(o.get("id") or "").startswith("food-")
            if is_food:
                if st in ("yolda", "kapida", "sipariş", "siparis"):
                    owned.append(o)
                    continue
                if st == "teslim" and str(o.get("id") or "") in stock_ids:
                    owned.append(o)
                    continue
                # Yenmiş ya da stokta olmayan yemek eşya değildir.
                anchor = o.get("eaten_day") or o.get("delivered_day") or o.get("day")
                try:
                    age = (today - _date.fromisoformat(str(anchor)[:10])).days
                except Exception:
                    age = 0
                if age <= 2:
                    history.append({**o, "status": "yendi"})
                continue
            if st in ("kullanıldı", "satıldı", "arsiv"):
                anchor = o.get("used_day") or o.get("sold_day") or o.get("delivered_day") or o.get("day")
                try:
                    age = (today - _date.fromisoformat(str(anchor)[:10])).days
                except Exception:
                    age = 0
                if st != "arsiv" and age > archive_after_days:
                    o = {**o, "status": "arsiv"}
                if o.get("status") == "arsiv" and age > archive_after_days + 14:
                    if lch.is_on(ag):
                        lch.remember_item(ag, o)
                    continue
                if o.get("status") == "arsiv":
                    history.append(o)
                else:
                    owned.append(o)
                continue
            owned.append(o)
        if lch.is_on(ag):
            for o in history[:-keep_active] if keep_active > 0 else []:
                lch.remember_item(ag, o)
        ag["orders"] = owned + history[-keep_active:]

    def _economy(self, day: str = "") -> dict:
        self.data["economy"] = ecom.ensure_economy(self.data.get("economy"), day)
        return self.data["economy"]

    def _ensure_market_day(self, day: str) -> float:
        eco = self._economy(day)
        pct = ecom.advance_market(eco, day)
        # L6 olay boost'u bir kez uygula
        boost = eco.pop("event_pct_boost", None)
        if boost is not None:
            pct = float(pct) + float(boost)
            eco.setdefault("market", {})["last_pct"] = pct
        return pct

    def _calendar(self) -> dict:
        self.data["calendar"] = calm.ensure_calendar(self.data.get("calendar"))
        return self.data["calendar"]

    def _inflated(self, base: int | float, day: str) -> int:
        eco = self._economy(day)
        epoch = eco.get("epoch_day") or day
        raw = ecom.inflate(base, epoch, day)
        # L6: enflasyon sıçraması geçici çarpan
        shock = float(self._calendar().get("inflation_shock") or 0.0)
        if shock > 0:
            return int(round(raw * (1.0 + shock)))
        return raw

    def _credit_income(
        self, ag: dict, day: str, gross: int, kind: str, note: str, detail: str | None = None
    ) -> int:
        """Brüt gelir → vergi → net para (L5). Döner: net."""
        if gross <= 0:
            return 0
        if kind == "work" and ag.get("career_v2"):
            # Günlük muafiyet planın kaç parçaya bölündüğünden bağımsızdır.
            profile = ag["career_v2"]
            accrued = profile.get("tax_base", {})
            prior = accrued["gross"] if accrued.get("day") == day else 0
            tax = ecom.income_tax(prior + gross) - ecom.income_tax(prior)
            net = gross - tax
            profile["tax_base"] = dict(day=day, gross=prior + gross)
        else:
            net, tax = ecom.net_after_tax(gross)
        ag["money"] += net
        self._log_econ(ag, day, kind, net, note, detail=detail)
        if tax > 0:
            self._log_econ(ag, day, "income_tax", -tax, f"gelir vergisi ({kind})")
        return net

    def _log_econ(
        self, ag: dict, day: str, kind: str, amount: int, note: str, detail: str | None = None,
        items: list[dict] | None = None,
    ) -> None:
        row: dict = {"day": day, "kind": kind, "amount": int(amount), "note": note[:80]}
        lived = ag.get("_lived_minute")
        if lived is not None:
            row["minute"] = int(lived)
        if detail:
            row["detail"] = str(detail).strip()[:160]
        if items:
            row["items"] = items
        ag["economy_log"].append(row)
        ag["economy_log"] = ag["economy_log"][-40:]

    @staticmethod
    def _push_rich(
        ag: dict,
        kind: str,
        title: str,
        *,
        lines: list[str] | None = None,
        room: str | None = None,
        minute: int | None = None,
        ref: str | None = None,
    ) -> None:
        if minute is None:
            lived = ag.get("_lived_minute")
            minute = int(lived) if lived is not None else 0
        ev: dict = {"kind": kind, "title": title, "minute": int(minute)}
        if lines:
            ev["lines"] = [str(l).strip()[:180] for l in lines if str(l or "").strip()][:8]
        if room:
            ev["room"] = room
        if ref:
            ev["ref"] = ref
        ag.setdefault("_day_rich_events", []).append(ev)

    def take_rich_events(self, agent_id: str) -> list[dict]:
        """Günlük kuyruğunu boşaltır. Yazım SSOT: olay anı `_push_rich`; okuma SSOT: episode."""
        ag = self.get_agent(agent_id)
        return list(ag.pop("_day_rich_events", None) or [])

    def agent_prompt_state(self, agent_id: str, day: str = "") -> dict:
        """DM/surf için agent durumu + L6 dünya özeti."""
        ag = dict(self.get_agent(agent_id))
        d = day or ag.get("last_sim_day") or ""
        ag["world"] = calm.summary_for_prompt(self._calendar(), d)
        # career/life_goal normalize özetleri (ham dict de olur)
        return ag

    def snapshot_for_director(
        self,
        agent_id: str,
        traits: dict | None = None,
        day: str = "",
        values: dict | None = None,
        minute: int | None = None,
    ) -> dict:
        ag = self.get_agent(agent_id)
        snap = {
            "money": ag["money"],
            "debt": ag["debt"],
            "invested": ag["invested"],
            "savings_goal": ag["savings_goal"],
            "pet": petm.summary_for_prompt(ag.get("pet"), day),
            "pet_mourning": bool(petm.mourning_active(ag, day)) if day else False,
            "rent_due_in_days": ag["rent_due_in_days"],
            "rent_amount": ag["rent_amount"],
            "rent_overdue_days": ag["rent_overdue_days"],
            "health": ag["health"],
            "illness": ag["illness"],
            "mood": ag["mood"],
            "depression": ag["depression"],
            "depression_stage": ag["depression_stage"],
            "vitality": ag["vitality"],
            "active_thoughts": [f"{t['label']} ({t['delta']:+d})" for t in ag.get("thoughts", [])[-5:]],
            "alive": ag["alive"],
            "sleep_debt_min": int(ag.get("sleep_debt_min", 0)),
            "sleep_need_min": int(ag["sleep_need_min"]),
            "sleep_tier": ag.get("sleep_tier", "normal"),
            "last_sleep": ag.get("last_sleep"),
            "last_meal": ag.get("last_meal"),
            "sleep_last3": slm.recent_summary(ag.get("sleep_history")),
            "need_day": ag.get("need_day"),
            "body_now": {
                k: int((ag.get("needs") or {}).get(k) or 0)
                for k in ("hunger", "energy", "hygiene", "fun", "social", "bladder")
            },
            "last_bedtime_clock": slm.clock_hhmm(
                (ag.get("last_sleep") or {}).get("bedtime_min")
                if isinstance(ag.get("last_sleep"), dict)
                else ag.get("last_bedtime_min")
            ),
            "age": ag.get("age"),
            "life_stage": ag.get("life_stage"),
            "retired": bool(ag.get("retired")),
            "career": crm.summary_for_prompt(ag.get("career")),
            "life_goal": glm.summary_for_prompt(ag.get("life_goal")),
            "life_satisfaction": round(float(ag.get("life_satisfaction", 55.0)), 2),
            "passions": list(ag.get("passions") or []),
            "passion_sat": {k: round(float(v), 1) for k, v in (ag.get("passion_sat") or {}).items()},
            "passion_atoms": {
                str(p).strip(): pers.bind_passion(str(p).strip())
                for p in (ag.get("passions") or [])
                if str(p).strip()
            },
            "food_stock": [
                {"item": str(e.get("item") or ""), "portions": int(e.get("portions") or 0)}
                for e in (ag.get("food_stock") or [])
                if isinstance(e, dict) and int(e.get("portions") or 0) > 0
            ],
            "media": _media_brief_for_director(ag.get("media")),
            "world": calm.summary_for_prompt(self._calendar(), day),
            "values": pers.normalize_values(
                values if values is not None else ag.get("values"),
                agent_id,
            ),
        }
        if lch.is_on(ag):
            snap["values"] = {}
        if minute is not None:
            snap["now_min"] = int(minute)
            snap["now_clock"] = slm.clock_hhmm(int(minute))
        snap["guidance"] = pers.daily_plan_guidance(traits, snap, day=day)
        return snap

    # ---- İş Geliri (süre + kişilik + sağlık/depresyon verimi) ----

    def apply_work_income(
        self,
        agent_id: str,
        agenda: dict,
        traits: dict | None = None,
        day: str = "",
        arrived_min: int | None = None,
        _piece: dict | None = None,
    ) -> int:
        ag = self.get_agent(agent_id)
        if not ag["alive"]:
            return 0
        if ag.get("career_v2") and not ag.get("retired"):
            return 0  # sözleşmeli işin tek ödeme yolu work_ledger
        # Idempotency: gün açıkça verildiyse aynı gün ikinci çağrı gelir uygulamaz.
        if day and _piece is None:
            if ag.get("income_applied_day") == day:
                return 0
            ag["income_applied_day"] = day
        t = pers.life_axes(traits)
        work_mins = 0
        import agenda_model as agm
        for b in agenda.get("blocks", []):
            intent_l = str(b.get("intent", "")).lower()
            if not agm.is_work_intent(intent_l):
                continue
            start = int(b.get("start_min", 0) or 0)
            dur = int(b.get("dur_min", 0) or 0)
            if arrived_min is not None and start + dur <= int(arrived_min):
                continue
            work_mins += dur
        hours = min(MAX_WORK_HOURS_PER_DAY, work_mins / 60.0)
        if _piece is not None:
            hours = float(_piece["hours"])
        day_s = day or ag.get("last_sim_day") or ""
        career = crm.normalize_career(ag.get("career"))
        ag["career"] = career
        if ag.get("retired") or career.get("status") == "retired":
            pension = crm.pension_from_career(
                career, t["work_drive"],
                stub_fn=lambda wd: agem.pension_daily(wd, WORK_HOURLY_MIN, WORK_HOURLY_MAX),
            )
            net = self._credit_income(ag, day_s, pension, "pension", "emekli maaşı")
            self._repay_debt_if_possible(ag, day_s)
            return net
        if career.get("status") == "unemployed":
            self._log_econ(ag, day_s, "work_skipped", 0, "işsiz")
            return 0
        if hours <= 0:
            return 0
        if ag.get("collapse_day"):
            self._log_econ(ag, day_s, "work_skipped", 0, "çöküş: zorunlu dinlenme")
            return 0
        sleep_mult = slm.tier_for(ag.get("sleep_debt_min", 0)).work_mult
        perf = crm.performance(ag["illness"], ag["depression"], ag["mood"], sleep_mult)
        if career.get("status") == "employed":
            res = crm.apply_work_day(
                career, hours, perf, count_day=_piece is None or bool(_piece.get("first")),
            )
            earned = int(res["earned"])
            ag["career"] = career
            net = 0
            perf_pct = int(round(perf * 100))
            if earned:
                net = self._credit_income(
                    ag, day_s, earned, "work",
                    f"{hours:.1f} sa · {crm.title_for_tier(career)}",
                    detail=f"Performans %{perf_pct} · {hours:.1f} saat",
                )
            prev_sum = ag.get("last_work_summary") if isinstance(ag.get("last_work_summary"), dict) else {}
            sum_hours, sum_net = hours, net
            if _piece is not None and prev_sum.get("day") == day_s and not _piece.get("first"):
                sum_hours = float(_piece.get("total_hours") or hours)
                sum_net = int(prev_sum.get("earned_net") or 0) + net
            ag["last_work_summary"] = {
                "day": day_s,
                "hours": round(sum_hours, 1),
                "perf_pct": perf_pct,
                "earned_net": sum_net,
                "tier_title": crm.title_for_tier(career),
            }
            if res.get("promoted"):
                self.add_thought(ag, "promotion", f"terfi: {res['new_title']}", +12, days=4)
                ag.setdefault("_career_events", []).append({"day": day_s, "kind": "promotion", "title": res["new_title"]})
            if res.get("fired"):
                self.add_thought(ag, "fired", "işinden çıkarıldı", -14, days=4)
                ag.setdefault("_career_events", []).append({"day": day_s, "kind": "fired", "title": career.get("title", "")})
            self._repay_debt_if_possible(ag, day_s)
            return net
        # pending/none: bootstrap — eski formül (offline / LLM beklerken boşta kalmasın)
        base_rate = WORK_HOURLY_MIN + (WORK_HOURLY_MAX - WORK_HOURLY_MIN) * t["work_drive"]
        earned = int(round(hours * base_rate * perf))
        net = self._credit_income(ag, day_s, earned, "work", f"{hours:.1f} sa çalışma")
        self._repay_debt_if_possible(ag, day_s)
        return net

    def _log_work_summary(self, ag: dict, day: str, minute: int) -> None:
        """Günlük performans satırı ödeme anında yazılır."""
        s = ag.get("last_work_summary") if isinstance(ag.get("last_work_summary"), dict) else {}
        if s.get("day") != day:
            return
        self._push_rich(
            ag, "is",
            f"Günlük performans: %{s.get('perf_pct', 100)} · {s.get('hours', 0)} sa · +{s.get('earned_net', 0)} ₺",
            room=ag.get("current_room") if ag.get("current_room") in VALID_ROOMS else None,
            minute=max(0, min(1439, int(minute))),
            ref=f"day_work:{day}",
        )

    def _pay_life_work(self, ag: dict, day: str, minute: int, agenda: dict,
                       traits: dict | None, arrived_min: int | None) -> int:
        """Yaşam planı: biten her iş parçası ödenir; günlük özet bir kez yazılır."""
        aid = ag["agent_id"]
        led = ag.get("_work_ledger") if isinstance(ag.get("_work_ledger"), dict) else {}
        if led.get("day") != day:
            led = {"day": day, "paid": [], "mins": 0, "counted": False, "logged": False,
                   "legacy": ag.get("income_applied_day") == day}
            ag["_work_ledger"] = led
        if led.get("legacy"):
            return 0
        career = crm.normalize_career(ag.get("career"))
        if ag.get("retired") or career.get("status") == "retired":
            if led["counted"] or minute < self.lived_wake_minute(ag, day, agenda, traits):
                return 0
            if self.agent_asleep_at(aid, minute, agenda) and minute < 1439:
                return 0
            led["counted"] = True
            ag["_lived_minute"] = int(minute)
            try:
                return self.apply_work_income(aid, {"blocks": []}, traits=traits, day=day)
            finally:
                ag.pop("_lived_minute", None)

        work = [(s, e, b) for s, e, b in slm._spans(agenda) if agm.is_work_block(b, agenda)]
        total = 0
        last_end = None
        for s, e, _b in work:
            if s in led["paid"] or e - 1 > minute:
                continue
            led["paid"].append(s)
            if arrived_min is not None and e <= int(arrived_min):
                continue
            mins = max(0, min(e - s, int(MAX_WORK_HOURS_PER_DAY * 60) - int(led["mins"])))
            if mins <= 0:
                continue
            career = crm.normalize_career(ag.get("career"))
            if led["counted"] and (career.get("status") == "unemployed" or ag.get("collapse_day")):
                continue
            led["mins"] = int(led["mins"]) + mins
            ag["_lived_minute"] = max(0, min(1439, e - 1))
            try:
                total += self.apply_work_income(
                    aid, {"blocks": []}, traits=traits, day=day,
                    _piece={"hours": mins / 60.0, "first": not led["counted"],
                            "total_hours": led["mins"] / 60.0},
                )
            finally:
                ag.pop("_lived_minute", None)
            led["counted"] = True
            ag["income_applied_day"] = day
            last_end = e - 1
        if last_end is not None:
            led["last_end"] = last_end
        if led["counted"] and not led["logged"]:
            pending = any(s not in led["paid"] for s, _e, _b in work)
            tail = slm.trailing_sleep(agenda)
            night = tail is not None and int(led.get("last_end") or 0) <= tail["start"] <= minute \
                and tail["start"] >= slm.BEDTIME_MIN
            if minute >= 1439 or (night and not pending):
                led["logged"] = True
                self._log_work_summary(ag, day, int(led.get("last_end") or minute))
        return total

    def _repay_debt_if_possible(self, ag: dict, day: str) -> int:
        if ag["debt"] <= 0 or ag["money"] <= 0:
            return 0
        pay = min(ag["debt"], ag["money"])
        ag["money"] -= pay
        ag["debt"] -= pay
        self._log_econ(ag, day, "debt_repay", -pay, "borç ödemesi")
        if ag["debt"] == 0:
            self.add_thought(ag, "debt_cleared", "borcunu kapattı", +10, days=3)
        return pay

    # ---- Günlük Adım: İhtiyaçlar + Ekonomi + Yatırım + Kumar + Sağlık + Psikoloji ----

    def _step_age(self, ag: dict, day: str, traits: dict[str, float], events: list[str]) -> dict:
        """L2 yaş günü: gün sayacı, doğum günü, evre, emeklilik, kişilik kayması."""
        ag["birthday_today"] = False
        ag["days_into_age"] = int(ag.get("days_into_age", 0)) + 1
        out = {"birthday": False, "age": int(ag["age"]), "stage": ag["life_stage"]}
        if ag["days_into_age"] < agem.AGE_DAYS_PER_YEAR:
            return out

        ag["days_into_age"] = 0
        drift = dict(ag.get("trait_drift") or {})
        stage_before = ag.get("life_stage")
        result = agem.apply_birthday(int(ag["age"]), traits, drift, int(ag["sleep_need_min"]))
        ag["age"] = result.age
        ag["life_stage"] = result.stage
        ag["retired"] = result.retired
        ag["birthday_today"] = True
        ag["last_birthday_age"] = result.age
        for k, d in result.trait_deltas.items():
            traits[k] = float(_clamp(traits.get(k, 0.5) + d, 0.0, 1.0))
            drift[k] = float(drift.get(k, 0.0)) + d
        ag["trait_drift"] = drift
        # cast traits dışarıda tutulur; dönüşte caller günceller. Uyku ihtiyacı burada.
        ag["sleep_need_min"] = max(360, int(ag["sleep_need_min"]) + result.sleep_need_delta)
        if result.retired:
            career = crm.normalize_career(ag.get("career"))
            if career.get("status") not in ("retired", "none"):
                career["status"] = "retired"
                ag["career"] = career
                events.append("retired")
        elif not lch.is_on(ag):
            ag["career_review_pending"] = True
        # L4: yaş evresi değişince yeni amaç üretimi
        if stage_before and stage_before != result.stage:
            if lch.is_on(ag):
                lch._st(ag)["stage_changed"] = {"day": day}
            else:
                ag["life_goal_regen_pending"] = True
            events.append(f"life_stage:{result.stage}")
        self.add_thought(ag, "birthday", f"{result.age}. yaş günü", +8, days=2)
        # result.notes host cümleleri: events'e basılmaz (doğum günü bölümü hub'da yapısal yazılır).
        out.update({"birthday": True, "age": result.age, "stage": result.stage, "retired": result.retired,
                    "trait_deltas": result.trait_deltas, "notes": result.notes})
        return out

    def apply_sleep_for_day(
        self,
        agent_id: str,
        day: str,
        agenda: dict | None,
        catalog: dict | None = None,
        chronotype: float = 0.5,
        minute: int | None = None,
    ) -> list[str]:
        """Bugünün ajandasıyla uyku muhasebesi (hub: step_day skip_sleep sonrası)."""
        ag = self.get_agent(agent_id)
        events: list[str] = []
        if not ag["alive"]:
            return events
        if slm.is_life_agenda(agenda):
            ag["_life_chrono"] = float(chronotype)
            self._step_life_sleep(ag, day, agenda, events, minute=minute)
            return events
        self._step_sleep(ag, day, agenda, events, catalog, chronotype=chronotype)
        if agenda is not None:
            self.refresh_tonight_from_agenda(agent_id, agenda)
        return events

    def refresh_tonight_from_agenda(self, agent_id: str, agenda: dict | None) -> None:
        """Yeniden plan: dünkü uyku borcuna dokunmadan bu gecenin yatışını yeni ajandadan alır."""
        ag = self.get_agent(agent_id)
        if not ag.get("alive") or not agenda:
            return
        if slm.is_life_agenda(agenda):
            return
        win = slm.sleep_window(agenda)
        if win is None:
            return
        ag["last_bedtime_min"] = win["bedtime"]
        ag["pre_sleep"] = slm.pre_sleep_flags(agenda, win["bedtime"])
        ag["pre_sleep_naps"] = slm.naps_minutes(agenda)

    def close_life_night(self, agent_id: str, day: str, agenda: dict | None) -> list[str]:
        """Gün kapanırken gece yarısını aşan uykuyu yarına saklar."""
        ag = self.get_agent(agent_id)
        events: list[str] = []
        if not ag.get("alive") or not slm.is_life_agenda(agenda):
            return events
        prev = ag.get("life_night") if isinstance(ag.get("life_night"), dict) else {}
        if prev.get("day") == day:
            return events
        main = self._step_life_sleep(ag, day, agenda, events, minute=None, closing=True)
        tail = slm.trailing_sleep(agenda)
        carry = 0
        flags = slm.pre_sleep_flags(agenda, 1440)
        if tail is not None:
            start = slm.run_start(agenda, tail)
            counted = main is not None and main.get("tib") and tail["start"] < main["end"]
            if not counted:
                carry = 1440 - start
                flags = slm.pre_sleep_flags(agenda, max(0, start))
                ag["last_bedtime_min"] = start % 1440
        ag["life_night"] = {
            "day": day, "carry": int(min(carry, slm.TIB_CAP)), "flags": flags,
            "naps": slm.life_naps(agenda, main),
        }
        return events

    @staticmethod
    def cap_waking_energy(ag: dict) -> None:
        target = slm.energy_target(ag.get("sleep_debt_min", 0), 0, 0)
        if ag["needs"]["energy"] >= target:
            ag["needs"]["energy"] = target
            ag.setdefault("_needs_frac", {})["energy"] = 0.0

    def _step_life_sleep(self, ag: dict, day: str, agenda: dict, events: list[str],
                         minute: int | None = None, closing: bool = False) -> dict | None:
        """Yaşam planı uyku muhasebesi: dünden süren ve bugün biten ana uyku tek gecedir."""
        done = ag.get("_life_main") if isinstance(ag.get("_life_main"), dict) else {}
        if ag.get("sleep_applied_day") == day:
            if done.get("day") == day:
                life_balance.extra_sleep(ag, agenda, day, done.get("main"), 1440 if closing else int(minute or 0))
            # Eski sürümde bugün uyanmış olanların borcunu bir defa uzlaştır.
            if (ag.get("last_sleep") or {}).get("day") == day and ag.get("energy_settled_day") != day:
                self.cap_waking_energy(ag)
                ag["energy_settled_day"] = day
            return done.get("main") if done.get("day") == day else None
        night = ag.get("life_night") if isinstance(ag.get("life_night"), dict) else None
        try:
            yday = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
        except ValueError:
            yday = ""
        if night is not None and night.get("day") != yday:
            night = None
        if night is None and ag.get("last_bedtime_min") is not None and ag.get("life_night") is None:
            # Eski yapıdan geçiş: son bilinen yatış.
            night = {"carry": max(0, 1440 - int(ag["last_bedtime_min"])),
                     "flags": ag.get("pre_sleep") or {}, "naps": int(ag.get("pre_sleep_naps") or 0)}
        carry = int((night or {}).get("carry") or 0)
        if not closing and minute is None:
            spans = slm._spans(agenda)
            minute = spans[-1][0] if spans else 0
        main = slm.main_sleep(agenda, carry, None if closing else int(minute))
        if main is None:
            return None
        ag["collapse_day"] = False
        ag["sleep_applied_day"] = day
        ag["_life_main"] = {"day": day, "main": main}
        if night is not None:
            flags = dict(night.get("flags") or {})
            if main["bedtime"] is not None and main["start"] >= 0:
                today_flags = slm.pre_sleep_flags(agenda, main["start"])
                flags["screen"] = bool(today_flags["screen"] or (main["start"] < 60 and flags.get("screen")))
            tib = int(main["tib"])
            eff = slm.efficiency(bool(flags.get("screen")), bool(flags.get("caffeine")),
                                 ag["depression"], ag["illness"])
            penalty = crm.night_shift_sleep_penalty(ag.get("career"), float(ag.get("_life_chrono", 0.5)))
            if penalty > 0:
                eff = round(max(slm.EFF_MIN, eff - penalty), 3)
            asleep = slm.asleep_minutes(tib, eff, int(night.get("naps") or 0))
            ag["sleep_debt_min"] = slm.apply_night(int(ag["sleep_debt_min"]), int(ag["sleep_need_min"]), asleep)
            ag["last_sleep"] = {
                "day": day,
                "time_in_bed": tib,
                "asleep": asleep,
                "efficiency": eff,
                "need": int(ag["sleep_need_min"]),
                "debt_after": int(ag["sleep_debt_min"]),
                "night_shift_penalty": penalty,
                "bedtime_min": main["bedtime"],
                "wake_min": int(main["wake"]),
            }
            ag["sleep_history"] = slm.push_history(ag.get("sleep_history"), ag["last_sleep"])
        if ag["sleep_debt_min"] >= slm.COLLAPSE_DEBT:
            ag["sleep_debt_min"] = int(ag["sleep_debt_min"]) - slm.COLLAPSE_CREDIT
            ag["collapse_day"] = True
            ag["collapses"] = int(ag.get("collapses", 0)) + 1
            self.add_thought(ag, "sleep_collapse", "bayıldı; zorunlu dinlenme", -12, days=2)
            events.append("sleep_collapse")
        # Uyurken henüz bilinmeyen uyku borcunu uyanışta enerjiye yansıt.
        if night is not None:
            self.cap_waking_energy(ag)
            ag["energy_settled_day"] = day
        tier = slm.tier_for(ag["sleep_debt_min"])
        ag["sleep_tier"] = tier.name
        ag["thoughts"] = [t for t in ag.get("thoughts", []) if t.get("id") != "sleep_debt"]
        if tier.thought_label:
            self.add_thought(ag, "sleep_debt", tier.thought_label, tier.thought_delta, days=1)
        return main

    def apply_deferred_impulse_spend(
        self,
        agent_id: str,
        day: str,
        traits: dict | None = None,
        rng_seed: str | None = None,
        minute: int | None = None,
    ) -> dict:
        """Kumar/lüks. Çöküş günü atlanır (SSOT collapse_day). Yaşanan kapı dakika verir."""
        ag = self.get_agent(agent_id)
        out = {"net": 0, "rounds": 0, "lux": 0, "skipped": None}
        if not ag.get("alive") or not ag.pop("_impulse_spend_pending", False):
            return out
        if ag.get("collapse_day") or int(ag.get("sleep_debt_min") or 0) >= 900:
            out["skipped"] = "collapse"
            return out
        prev_lived = ag.get("_lived_minute")
        if minute is not None:
            ag["_lived_minute"] = int(minute)
        t = pers.life_axes(traits)
        rng = _rng_for(rng_seed or f"{day}|{agent_id}|impulse")
        events: list[str] = []
        gmb = self._step_gambling(ag, day, t, rng, events)
        lux = self._step_luxury(ag, day, t, events)
        if events:
            ag.setdefault("_deferred_impulse_events", []).extend(events)
        out.update({
            "net": gmb.get("net", 0),
            "rounds": gmb.get("rounds", 0),
            "lux": lux,
            "events": events,
        })
        if minute is not None:
            if prev_lived is None:
                ag.pop("_lived_minute", None)
            else:
                ag["_lived_minute"] = prev_lived
        return out

    def _order_arrival(self, order: dict, day: str) -> tuple[str, int] | None:
        """Siparişin kapıya varış (gün, dakika). ETA geceyi aşarsa ertesi güne taşar."""
        oday = str(order.get("day") or "")
        if not oday:
            return None
        om = int(order.get("ordered_min") or 0)
        eta = int(order.get("eta_min") or 45)
        abs_min = om + eta
        arr_day = oday
        arr_min = abs_min
        if abs_min >= 1440:
            arr_min = abs_min - 1440
            try:
                arr_day = (date.fromisoformat(oday).toordinal() + 1)
                arr_day = date.fromordinal(arr_day).isoformat()
            except ValueError:
                arr_day = oday
                arr_min = 1439
        if arr_day > day:
            return None
        return (arr_day, int(arr_min))

    def advance_orders_to_door(self, agent_id: str, day: str, minute: int) -> int:
        """yolda → kapida. Varış dakikası ordered_min+eta_min; damga o dakikadır."""
        ag = self.get_agent(agent_id)
        if not ag.get("alive"):
            return 0
        n = 0
        for o in ag.get("orders") or []:
            if o.get("status") != "yolda":
                continue
            due = self._order_arrival(o, day)
            if due is None:
                continue
            arr_day, arr_min = due
            if arr_day == day and int(minute) < int(arr_min):
                continue
            if arr_day > day:
                continue
            # Kaçan önceki gün varışı: yakalama anının dakikası (sahte 00:00 yok)
            stamp = int(arr_min) if arr_day == day else int(minute)
            o["status"] = "kapida"
            o["arrived_day"] = day
            o["arrived_min"] = stamp
            o["delivery_spot"] = "HolDis"
            n += 1
            self.clear_thought(ag, "ordered_item")
            self.add_thought(ag, "item_at_door", f"{o['item']} kapıda bekliyor", +2, days=2)
            self._push_rich(
                ag, "order",
                f"Kargo kapıda: {o['item']}",
                lines=[f"Mağaza: {o.get('shop', '—')} · Hol kapısından alınmayı bekliyor"],
                room="Hol",
                minute=stamp,
                ref=f"at_door:{o.get('id', day)}",
            )
        return n

    def agent_asleep_at(self, agent_id: str, minute: int, agenda: dict | None) -> bool:
        """Uyku politikası: sleep/uyu bloğu veya (blok yok + gece penceresi)."""
        ag = self.get_agent(agent_id)
        intent, atoms, _start = self._block_context_at(agenda, minute)
        if intent == "sleep" or "uyu" in atoms:
            return True
        if intent:
            return False
        if slm.is_life_agenda(agenda):
            return slm.life_asleep(agenda, int(minute))
        if agenda:
            win = slm.sleep_window(agenda)
            if win:
                return bool(slm.in_night_window(minute, win))
        win = ag.get("_continuity_win") if isinstance(ag.get("_continuity_win"), dict) else None
        if win:
            if win.get("morning_only"):
                return int(minute) < int(win.get("wake") or 0)
            return bool(slm.in_night_window(minute, win))
        flag = ag.get("_needs_asleep")
        if flag is True:
            return True
        if flag is False:
            return False
        return False

    @staticmethod
    def sleep_bladder_probs(ag: dict, bladder: float) -> tuple[float, float]:
        """(p_accident, p_night_toilet) — kişi (id) + yaş/sağlık/hastalık/uyku borcu.

        Kaza düşük tavanlı; gece tuvalet çoğu sıkışık gecede baskın.
        """
        aid = str(ag.get("agent_id") or ag.get("id") or "x")
        # Kişisel mesane kontrolü (sabit, kişiden kişiye): ~0.45–0.88
        control = 0.45 + _rng_for(f"{aid}|bladder_control").random() * 0.43
        age = int(ag.get("age") or 30)
        illness = float(ag.get("illness") or 0)
        health = float(ag.get("health") or 70)
        debt = int(ag.get("sleep_debt_min") or 0)
        urgency = _clamp((25.0 - float(bladder)) / 25.0, 0.0, 1.0)

        p_acc = 0.012
        p_acc += 0.035 if age >= 65 else (0.02 if age >= 55 else 0.0)
        p_acc += 0.05 * min(1.0, illness / 80.0)
        p_acc += 0.04 * _clamp((45.0 - health) / 45.0, 0.0, 1.0)
        p_acc += 0.03 * min(1.0, debt / 700.0)
        p_acc += 0.05 * urgency
        p_acc *= 1.25 - control  # düşük kontrol → daha riskli
        p_acc = _clamp(p_acc, 0.004, 0.16)

        p_toilet = 0.28 + 0.40 * urgency
        p_toilet += 0.14 if age >= 50 else (0.08 if age >= 40 else 0.0)
        p_toilet += 0.10 * min(1.0, illness / 70.0)
        p_toilet += 0.08 * control
        p_toilet += 0.06 * min(1.0, debt / 500.0)  # uykusuz → uyanma da artar
        p_toilet = _clamp(p_toilet, 0.18, 0.90)
        return float(p_acc), float(p_toilet)

    def _roll_sleep_bladder_outcome(
        self, ag: dict, bladder: float, *, rng: random.Random | None = None
    ) -> str:
        """hold | night_toilet | accident — deterministik seed (test rng enjekte edebilir)."""
        p_acc, p_toilet = self.sleep_bladder_probs(ag, bladder)
        if rng is None:
            since = ag.get("bladder_hard_since_abs") or 0
            aid = str(ag.get("agent_id") or "x")
            rng = _rng_for(f"{aid}|sleep_bladder|{since}")
        r = rng.random()
        if r < p_acc:
            return "accident"
        if r < p_acc + p_toilet * (1.0 - p_acc):
            return "night_toilet"
        return "hold"

    def _apply_bladder_relief_awake(self, ag: dict, n: dict, bladder: float) -> None:
        n["bladder"] = float(_clamp(bladder + 55, 0, 100))
        n["hygiene"] = float(_clamp(float(n.get("hygiene", 50)) + 12, 0, 100))
        ag["bladder_hard_relieved"] = True

    def _apply_bladder_night_toilet(
        self, ag: dict, n: dict, bladder: float, day: str, minute: int
    ) -> None:
        self._apply_bladder_relief_awake(ag, n, bladder)
        n["energy"] = float(_clamp(float(n.get("energy", 50)) - 4, 0, 100))
        self.add_thought(ag, "bladder_night", "gece tuvalete kalktı", -2, days=1)
        self._push_rich(
            ag, "bakim", "Gece tuvalete kalktı",
            lines=["Sıkışınca uyandı, banyoya gitti."],
            room="Banyo",
            minute=minute,
            ref=f"bladder_night_toilet:{day}",
        )

    def _apply_bladder_sleep_accident(
        self, ag: dict, n: dict, bladder: float, day: str, minute: int
    ) -> None:
        n["bladder"] = float(_clamp(bladder + 55, 0, 100))
        n["hygiene"] = float(_clamp(float(n.get("hygiene", 50)) - 30, 0, 100))
        ag["mood"] = int(_clamp(int(ag.get("mood", 70)) - 10, 0, 100))
        ag["bladder_hard_relieved"] = True
        self.add_thought(ag, "bladder_accident", "uykuda altına kaçırdı", -12, days=2)
        self._push_rich(
            ag, "bakim", "Uykuda mesane kaçtı",
            lines=["Gece yetişemedi; çarşaf/hijyen bozuldu."],
            room=ag.get("current_room") or "Yatak",
            minute=minute,
            ref=f"bladder_sleep_accident:{day}",
        )

    def _mark_food_order_eaten(self, ag: dict, entry: dict, day: str) -> None:
        """Son porsiyon bitince yemek siparişi eşya listesinde kalmaz."""
        if not isinstance(entry, dict) or int(entry.get("portions") or 0) > 0:
            return
        oid = str(entry.get("id") or "")
        if not oid:
            return
        for o in ag.get("orders") or []:
            if str(o.get("id") or "") != oid:
                continue
            if str(o.get("kind") or "") != "food" and not oid.startswith("food-"):
                continue
            o["status"] = "yendi"
            o["eaten_day"] = day

    def _meal_feedable(self, ag: dict, day: str | None = None) -> bool:
        """Öğün ertelemesi için: stok, kredi, kapıda yemek veya ucuz menü parası."""
        stock = ag.get("food_stock") or []
        if any(isinstance(e, dict) and int(e.get("portions") or 0) > 0 for e in stock):
            return True
        if int(ag.get("meal_fed_credit") or 0) > 0:
            return True
        if ag.get("meal_session_fed"):
            return True
        for o in ag.get("orders") or []:
            if o.get("status") == "kapida" and str(o.get("kind") or "") == "food":
                return True
        unit_cheap = self._inflated(MEAL_COST_CHEAP, day or "2026-01-01")
        return int(ag.get("money") or 0) >= int(unit_cheap)

    def _meal_soon(
        self,
        agenda: dict | None,
        minute: int,
        within: int | None = None,
        *,
        ag: dict | None = None,
        day: str | None = None,
    ) -> bool:
        """Yakın/süren ve doyurulabilir öğün → hunger_hard ertelenir (M5)."""
        if not isinstance(agenda, dict):
            return False
        if ag is not None and not self._meal_feedable(ag, day):
            return False
        horizon = int(npol.MEAL_SOON_MIN if within is None else within)
        now = int(minute)
        if ag is not None and any(
            isinstance(o.get("life_meal"), dict) and o.get("status") in ("yolda", "kapida")
            and o.get("day") == day for o in (ag.get("orders") or [])
        ):
            return True
        for b in agenda.get("blocks") or []:
            if not agm.is_meal_block(b):
                continue
            start = int(b.get("start_min") or 0)
            dur = int(b.get("dur_min") or 0)
            end = start + dur
            if start <= now < end:
                return True
            if now < start <= now + horizon:
                return True
        return False

    def _ensure_need_track(self, ag: dict, day: str) -> None:
        if ag.get("need_track_day") == day:
            ag.setdefault("need_min", {})
            ag.setdefault("neglect_min", {})
            ag.setdefault("need_veto_n", {})
            return
        if ag.get("need_track_day") and ag.get("need_track_day") != day:
            # Gün değişti ama step_day henüz kapatmadı — track'i koru; kapanış step_day'de.
            return
        ag["need_track_day"] = day
        ag["need_min"] = {k: 100 for k in npol.NEED_KEYS}
        ag["neglect_min"] = {k: 0 for k in npol.NEED_KEYS}
        ag["need_veto_n"] = {k: 0 for k in npol.NEED_KEYS}

    def _count_need_veto(self, ag: dict, day: str, key: str) -> None:
        self._ensure_need_track(ag, day)
        veto = ag.setdefault("need_veto_n", {})
        veto[key] = int(veto.get(key, 0) or 0) + 1

    def _accumulate_neglect_rates(
        self,
        ag: dict,
        day: str,
        start_needs: dict,
        rates: dict[str, float],
        delta_min: int,
    ) -> None:
        """Harm bandında lineer geçen dakikayı yazar (segment sonu bayrağı değil)."""
        self._ensure_need_track(ag, day)
        mins = ag.setdefault("need_min", {})
        neglect = ag.setdefault("neglect_min", {})
        end_needs = ag.get("needs") or {}
        for k in npol.NEED_KEYS:
            end_v = int(end_needs.get(k, 0) or 0)
            # `or 100` YOK: need_min=0 geçerli (0→100 yutma)
            prev_m = mins.get(k)
            prev_i = 100 if prev_m is None else int(prev_m)
            mins[k] = min(prev_i, end_v)
            th = npol.HARM.get(k)
            if th is None:
                continue
            start_v = float(start_needs.get(k, end_v) or 0)
            rate = float(rates.get(k, 0.0) or 0.0)
            add = npol.harm_minutes(start_v, rate, delta_min, float(th))
            if add > 0:
                neglect[k] = int(neglect.get(k, 0) or 0) + int(round(add))

    def _close_need_day(
        self,
        ag: dict,
        day: str,
        *,
        avg_needs: float | None,
        skip_agenda_needs: bool,
    ) -> dict:
        """Dünkü ihmal saatlerini kapatır; ham 00:00 needs ile hastalık uydurmaz."""
        closed = str(ag.get("need_track_day") or "")
        neglect = dict(ag.get("neglect_min") or {})
        mins = dict(ag.get("need_min") or {})
        veto = dict(ag.get("need_veto_n") or {})
        tracked = bool(closed) and any(
            int(neglect.get(k, 0) or 0)
            or (100 if mins.get(k) is None else int(mins.get(k))) < 100
            for k in npol.NEED_KEYS
        )
        if avg_needs is not None:
            # Test/harness yolu: bilinçli avg_needs ile özet
            v = int(_clamp(avg_needs, 0, 100))
            for k in npol.NEED_KEYS:
                mins[k] = v
                if npol.is_harm(k, v):
                    neglect[k] = max(int(neglect.get(k, 0) or 0), 8 * 60)
            closed = closed or day
        elif not tracked:
            # Takip yoksa anlık needs'ten harm uydurma (K12 / §10.2)
            closed = closed or day
        _ = skip_agenda_needs  # imza uyumu; anlık uydurma yok
        summary = npol.summarize_need_day(closed or day, mins, neglect, veto)
        ag["need_day"] = summary
        ag["need_track_day"] = day
        ag["need_min"] = {k: 100 for k in npol.NEED_KEYS}
        ag["neglect_min"] = {k: 0 for k in npol.NEED_KEYS}
        ag["need_veto_n"] = {k: 0 for k in npol.NEED_KEYS}
        ag.pop("hunger_veto_counted", None)
        ag.pop("bladder_veto_counted", None)
        return summary

    def apply_body_interrupt_relief(
        self, agent_id: str, day: str, minute: int, agenda: dict | None = None,
        *, sleep_bladder_rng: random.Random | None = None,
    ) -> list[str]:
        """K12: beden interrupt SSOT. Cihaz animasyon; ihtiyaç hub'da düzelir.

        bladder/hunger eşiği → absolute dakika sayacı (gün değişince sıfırlanmaz).
        Uyanık: süre dolunca tuvalet/yemek relief.
        Uykuda mesane: süre dolunca kişi×sağlık zar — gece tuvalet (sık) / kaza (nadir) / tut (sabaha).
        """
        ag = self.get_agent(agent_id)
        if not ag.get("alive"):
            return []
        # Dışarıdayken hard relief yok (ev stoku / tuvalet eve ait)
        if (ag.get("presence") or "home") == "away":
            return []
        now_abs = _abs_min(day, minute)
        if now_abs is None:
            return []
        asleep = self.agent_asleep_at(agent_id, minute, agenda)
        n = ag.setdefault("needs", {})
        applied: list[str] = []
        bladder = float(n.get("bladder", 80))
        hunger = float(n.get("hunger", 80))

        if npol.is_veto("bladder", bladder):
            # Ölü kilit: hâlâ veto iken relieved yalancı → düş (sleep_resolved ayrı)
            if ag.get("bladder_hard_relieved"):
                ag.pop("bladder_hard_relieved", None)
            since_abs = ag.get("bladder_hard_since_abs")
            if since_abs is None:
                # Eski alanlardan migrate
                old_m, old_d = ag.get("bladder_hard_since_min"), ag.get("bladder_hard_since_day")
                if old_m is not None and old_d:
                    since_abs = _abs_min(str(old_d), int(old_m))
                # Kritik boşluk: cihaz sync kaçırılmış / uzun süredir 0 — beklemeden çözülsün
                if since_abs is None:
                    since_abs = int(now_abs)
                    if bladder <= npol.CRITICAL_NEED:
                        since_abs = int(now_abs) - int(SLEEP_BLADDER_RESOLVE_MIN)
                ag["bladder_hard_since_abs"] = int(since_abs)
                since_abs = ag["bladder_hard_since_abs"]
            elapsed = int(now_abs) - int(since_abs)
            if not ag.get("bladder_veto_counted"):
                self._count_need_veto(ag, day, "bladder")
                ag["bladder_veto_counted"] = True
            if (
                not asleep
                and elapsed >= HARD_INTERRUPT_MIN
                and not ag.get("bladder_hard_relieved")
            ):
                self._apply_bladder_relief_awake(ag, n, bladder)
                applied.append("bladder_hard_relief")
            elif (
                asleep
                and elapsed >= SLEEP_BLADDER_RESOLVE_MIN
                and not ag.get("bladder_hard_relieved")
                and not ag.get("bladder_sleep_hold")
                and not ag.get("bladder_sleep_resolved")
            ):
                outcome = self._roll_sleep_bladder_outcome(
                    ag, bladder, rng=sleep_bladder_rng
                )
                ag["bladder_sleep_resolved"] = True
                if outcome == "night_toilet":
                    self._apply_bladder_night_toilet(ag, n, bladder, day, minute)
                    applied.append("bladder_night_toilet")
                elif outcome == "accident":
                    self._apply_bladder_sleep_accident(ag, n, bladder, day, minute)
                    applied.append("bladder_sleep_accident")
                else:
                    ag["bladder_sleep_hold"] = True
                    applied.append("bladder_sleep_hold")
        else:
            # Veto dışı: since temiz (bayat timer ile anında relief yok)
            ag.pop("bladder_hard_since_abs", None)
            ag.pop("bladder_hard_since_min", None)
            ag.pop("bladder_hard_since_day", None)
            ag.pop("bladder_hard_relieved", None)
            ag.pop("bladder_veto_counted", None)
            # Gece zar bayrakları yalnız net toparlanmada
            if bladder > npol.VETO_CLEAR_ABOVE:
                ag.pop("bladder_sleep_resolved", None)
                ag.pop("bladder_sleep_hold", None)

        meal_soon = self._meal_soon(agenda, minute, ag=ag, day=day)
        if npol.is_veto("hunger", hunger) and not meal_soon:
            # Ölü kilit / yeni kriz: hâlâ veto iken relieved yalancı → düş
            if ag.get("hunger_hard_relieved"):
                ag.pop("hunger_hard_relieved", None)
            since_abs = ag.get("hunger_hard_since_abs")
            if since_abs is None:
                old_m, old_d = ag.get("hunger_hard_since_min"), ag.get("hunger_hard_since_day")
                if old_m is not None and old_d:
                    since_abs = _abs_min(str(old_d), int(old_m))
                # Kritik boşluk: uzun süredir 0 / cihaz kaçmış — beklemeden çözülsün
                if since_abs is None:
                    since_abs = int(now_abs)
                    if hunger <= npol.CRITICAL_NEED:
                        since_abs = int(now_abs) - int(HARD_INTERRUPT_MIN)
                ag["hunger_hard_since_abs"] = int(since_abs)
                since_abs = ag["hunger_hard_since_abs"]
            if not ag.get("hunger_veto_counted"):
                self._count_need_veto(ag, day, "hunger")
                ag["hunger_veto_counted"] = True
            if (
                not asleep
                and int(now_abs) - int(since_abs) >= HARD_INTERRUPT_MIN
                and not ag.get("hunger_hard_relieved")
            ):
                # Kapıda yemek varsa önce al (device sync yolu da stok görsün)
                has_kapida_food = any(
                    o.get("status") == "kapida" and str(o.get("kind") or "") == "food"
                    for o in (ag.get("orders") or [])
                )
                acked_food = (
                    self.ack_door_take(
                        agent_id, day, food=True, parcel=False, minute=minute, apply_hunger=False,
                    )
                    if has_kapida_food else []
                )
                stock = ag.get("food_stock") or []
                ate = bool(any(o.get("eaten_on_delivery") for o in acked_food))
                if not ate:
                    for entry in list(stock):
                        if isinstance(entry, dict) and int(entry.get("portions") or 0) > 0:
                            entry["portions"] = int(entry["portions"]) - 1
                            if entry["portions"] <= 0:
                                stock.remove(entry)
                                self._mark_food_order_eaten(ag, entry, day)
                            ate = True
                            break
                bought_emergency = False
                if not ate:
                    unit_cheap = self._inflated(MEAL_COST_CHEAP, day)
                    if int(ag.get("money") or 0) >= unit_cheap:
                        ag["money"] = int(ag["money"]) - unit_cheap
                        self._log_econ(
                            ag, day, "food_cheap", -unit_cheap, "acil atıştırmalık",
                            detail="açlık kesicisi · ekonomik menü",
                        )
                        bought_emergency = True
                if ate or bought_emergency:
                    # Histerezis: relief veto bandının üstüne çıksın
                    # meal_fed_credit YOK — hard relief hunger boost; çift öğün kredisi yok
                    boost = 55 if ate else 35
                    floor = float(npol.VETO_CLEAR_ABOVE + 1)
                    n["hunger"] = float(_clamp(max(hunger + boost, floor), 0, 100))
                    if ate:
                        ag["meal_fed_day"] = day
                    ag["last_meal"] = {"day": day, "min": int(minute)}
                    ag["hunger_hard_relieved"] = True
                    applied.append("hunger_hard_relief")
                else:
                    # Ne stok var ne nakit: OLED histerezisi için veto üstü tabana çıkar ama
                    # bedava değil — veresiye borç yazılır, açlık stresi eklenir
                    unit_cheap = self._inflated(MEAL_COST_CHEAP, day)
                    ag["debt"] = int(ag.get("debt") or 0) + int(unit_cheap)
                    ag["health"] = int(_clamp(int(ag.get("health", 80)) - 1, 0, 100))
                    self._log_econ(
                        ag, day, "food_debt", -unit_cheap, "acil veresiye atıştırmalık",
                        detail="nakit yok · borca yazıldı",
                    )
                    self.add_thought(ag, "hunger_starving", "nakit yok; veresiye atıştırıp idare etti", -6, days=1)
                    floor = float(npol.VETO_CLEAR_ABOVE + 1)
                    n["hunger"] = float(_clamp(max(hunger, floor), 0, 100))
                    ag["hunger_hard_relieved"] = True
                    applied.append("hunger_hard_relief")
        if not npol.is_veto("hunger", float(n.get("hunger", hunger))):
            # Zamanlayıcı hemen biter. Olay işareti bir sonraki gözleme kadar kalır.
            if "hunger_hard_relief" not in applied:
                ag.pop("hunger_hard_relieved", None)
            ag.pop("hunger_veto_counted", None)
            ag.pop("hunger_hard_since_abs", None)
            ag.pop("hunger_hard_since_min", None)
            ag.pop("hunger_hard_since_day", None)
        return applied

    def _step_sleep(self, ag: dict, day: str, agenda: dict | None, events: list[str],
                    catalog: dict | None, chronotype: float = 0.5) -> None:
        """Uyku muhasebesi (§13.3). AI yatış/uyanış saatini seçer; sonucu burada hesaplanır.

        1) Dünkü gece: yatakta süre × verim + şekerleme → uyku; uyku ihtiyacı − uyku = borç farkı.
        2) Borç ≥ COLLAPSE_DEBT: çöküş. Borçtan kredi düşülür, bugün çalışma geliri 0.
        3) Bu gecenin bağlamı (yatış, ekran, kahve, şekerleme) yarın için saklanır.
        4) Enerji çubuğuna dokunulmaz (dakika integrate yazar); kademe düşüncesi güncellenir.

        `agenda` bugünün planı olmalı: uyanış = bu sabah, bedtime = bu gece (yarına saklanır).
        """
        # Idempotency: aynı gün uyku muhasebesi bir kez (collapse_day de sıfırlanmaz).
        if day and ag.get("sleep_applied_day") == day:
            return
        ag["collapse_day"] = False
        wake = slm.first_awake_min(agenda)
        if wake is None:
            return
        if day:
            ag["sleep_applied_day"] = day

        prev_bed = ag.get("last_bedtime_min")
        if prev_bed is not None:
            flags = ag.get("pre_sleep") or {}
            tib = slm.time_in_bed(int(prev_bed), int(wake))
            eff = slm.efficiency(bool(flags.get("screen")), bool(flags.get("caffeine")),
                                 ag["depression"], ag["illness"])
            # L3: sabahçı + gece vardiyası → uyku verimine ek ceza
            penalty = crm.night_shift_sleep_penalty(ag.get("career"), chronotype)
            if penalty > 0:
                eff = round(max(slm.EFF_MIN, eff - penalty), 3)
            asleep = slm.asleep_minutes(tib, eff, int(ag.get("pre_sleep_naps", 0)))
            ag["sleep_debt_min"] = slm.apply_night(int(ag["sleep_debt_min"]), int(ag["sleep_need_min"]), asleep)
            ag["last_sleep"] = {
                "day": day,
                "time_in_bed": tib,
                "asleep": asleep,
                "efficiency": eff,
                "need": int(ag["sleep_need_min"]),
                "debt_after": int(ag["sleep_debt_min"]),
                "night_shift_penalty": penalty,
                "bedtime_min": int(prev_bed),
            }
            ag["sleep_history"] = slm.push_history(ag.get("sleep_history"), ag["last_sleep"])

        if ag["sleep_debt_min"] >= slm.COLLAPSE_DEBT:
            ag["sleep_debt_min"] = int(ag["sleep_debt_min"]) - slm.COLLAPSE_CREDIT
            ag["collapse_day"] = True
            ag["collapses"] = int(ag.get("collapses", 0)) + 1
            self.add_thought(ag, "sleep_collapse", "bayıldı; zorunlu dinlenme", -12, days=2)
            events.append("sleep_collapse")

        win = slm.sleep_window(agenda)
        if win is not None:
            ag["last_bedtime_min"] = win["bedtime"]
            ag["pre_sleep"] = slm.pre_sleep_flags(agenda, win["bedtime"])
            ag["pre_sleep_naps"] = slm.naps_minutes(agenda)

        tier = slm.tier_for(ag["sleep_debt_min"])
        ag["sleep_tier"] = tier.name
        ag["thoughts"] = [t for t in ag.get("thoughts", []) if t.get("id") != "sleep_debt"]
        if tier.thought_label:
            self.add_thought(ag, "sleep_debt", tier.thought_label, tier.thought_delta, days=1)

    def _update_social_isolation_day(self, ag: dict, social_contacts_today: int) -> None:
        """Gün sınırı: temas sayacı + yalnızlık düşüncesi. İhtiyaç değerine dokunmaz (canlı SSOT: dakika)."""
        if social_contacts_today > 0:
            ag["days_without_social"] = 0
            self.add_thought(ag, "social_good", "sohbet etti", +6, days=1)
        else:
            ag["days_without_social"] = int(ag.get("days_without_social") or 0) + 1
            if ag["days_without_social"] >= 3:
                self.add_thought(ag, "social_isolated", "günlerdir kimseyle konuşmadı", -10, days=2)

    def apply_dm_need_credit(
        self,
        agent_id: str,
        day: str,
        *,
        tone: str,
        role: str = "sender",
        thought: bool = True,
    ) -> dict:
        """Lived DM → needs.social (+ hafif fun). Hub SSOT; ajanda tel_chat rate ayrı.

        Günlük tavan (`DM_SOCIAL_DAY_CAP`) spam ile çubuğu max'e kilitlemez.
        Gönderen tam puan; alıcı `DM_SOCIAL_RECIPIENT_SCALE`.
        """
        ag = self.get_agent(agent_id)
        if not ag.get("alive"):
            return {"applied": False, "social": 0, "fun": 0}
        if ag.get("dm_social_credit_day") != day:
            ag["dm_social_credit_day"] = day
            ag["dm_social_credit"] = 0
        used = int(ag.get("dm_social_credit") or 0)
        cap = int(npol.DM_SOCIAL_DAY_CAP)
        remain = max(0, cap - used)
        if remain <= 0:
            return {"applied": False, "social": 0, "fun": 0, "capped": True}

        tone_l = str(tone or "neutral").strip().lower()
        row = dict(npol.DM_SOCIAL_BY_TONE.get(tone_l) or npol.DM_SOCIAL_BY_TONE["neutral"])
        scale = 1.0 if role == "sender" else float(npol.DM_SOCIAL_RECIPIENT_SCALE)
        social_add = float(row.get("social") or 0) * scale
        fun_add = float(row.get("fun") or 0) * scale
        if role != "sender" and tone_l == "hurt":
            social_add = 0.0
        # Social tavan: kalan kotaya göre kıs
        if social_add > remain:
            if social_add > 0:
                fun_add = fun_add * (remain / social_add)
            social_add = float(remain)
        social_i = int(round(social_add))
        fun_i = int(round(fun_add))
        if social_i == 0 and fun_i == 0:
            return {"applied": False, "social": 0, "fun": 0}

        needs = ag.setdefault("needs", {})
        # `or 50` YOK: 0 geçerli değer (0 → 50 sıçraması sosyal/eğlenceyi sahte doldurur).
        _s0, _f0 = needs.get("social"), needs.get("fun")
        before_s = int(50 if _s0 is None else _s0)
        before_f = int(50 if _f0 is None else _f0)
        if ag.get("career_v2"):
            if social_i > 0:
                social_i = round(social_i * min(1, (100 - before_s) / 40))
            if fun_i > 0:
                fun_i = round(fun_i * min(1, (100 - before_f) / 40))
        needs["social"] = int(_clamp(before_s + social_i, 0, 100))
        needs["fun"] = int(_clamp(before_f + fun_i, 0, 100))
        ag["dm_social_credit"] = used + max(0, social_i)
        ag["days_without_social"] = 0
        if thought and social_i > 0 and tone_l in ("warm", "neutral"):
            self.add_thought(ag, "social_good", "sohbet etti", +4, days=1)
        return {
            "applied": True,
            "social": int(needs["social"]) - before_s,
            "fun": int(needs["fun"]) - before_f,
            "capped": False,
        }

    def _update_needs_from_agenda(self, ag: dict, agenda: dict | None, traits: dict[str, float],
                                  social_contacts_today: int, catalog: dict | None = None,
                                  day: str | None = None) -> None:
        """DEPRECATED canlı için — offline/batch rollup. Hub `skip_agenda_needs=True`.

        Canlı SSOT: `integrate_needs`. Bu yol test/eski batch içindir; 00:00 dump tuzağı.
        """
        traits = pers.life_axes(traits)
        needs = ag["needs"]
        if agenda and agenda.get("blocks"):
            blocks = agenda["blocks"]
            meals = sum(1 for b in blocks if agm.is_meal_block(b))
            last_asleep = int((ag.get("last_sleep") or {}).get("asleep", 0))
            leisure_min = sum(
                int(b.get("dur_min", 0) or 0)
                for b in blocks
                if not agm.is_meal_block(b)
                and not slm.is_sleep_block(b)
                and not agm.is_work_intent(b.get("intent"))
            )
            # Katalog relief tablosundan atom bazlı iyileşme payı (boşta durmayan katalog bağlantısı)
            relief_bonus = {"hunger": 0, "energy": 0, "hygiene": 0, "fun": 0, "social": 0, "bladder": 0}
            if catalog:
                for b in blocks:
                    for atom_id in b.get("atoms", []):
                        rel = (catalog.get(atom_id) or {}).get("relief") or {}
                        for rk, rv in rel.items():
                            if rk in relief_bonus:
                                relief_bonus[rk] += int(rv)
            # Açlık: parası ve stoğu yoksa (ve o gün / bir önceki gün sipariş verilmediyse) öğün bloğu tek başına doyurmaz
            agenda_day = (agenda or {}).get("day") or day
            ate_via_order = bool(ag.get("meal_ordered_day")) and (
                agenda_day is None or ag.get("meal_ordered_day") == agenda_day
            )
            broke_no_food = (
                int(ag.get("money") or 0) < MEAL_COST_CHEAP
                and not ag.get("food_stock")
                and not ate_via_order
            )
            if broke_no_food:
                needs["hunger"] = int(_clamp(needs["hunger"] - 20, 0, 100))
            else:
                # 2+ öğün + katalog relief korur, azsa düşer
                needs["hunger"] = int(_clamp(needs["hunger"] + (meals - 2) * 18 + (5 if meals >= 2 else -10) + min(12, relief_bonus["hunger"] // 15), 0, 100))
            # Enerji: dakika integrate yazar; burada dokunulmaz.
            # Eğlence: boş zaman + katalog fun relief
            needs["fun"] = int(_clamp(needs["fun"] + (8 if leisure_min >= 90 else -8) + min(14, relief_bonus["fun"] // 25), 0, 100))
            # Hijyen: ajandada banyo bloğu varsa katalog relief'i gelir; yoksa hijyen düşer (ödül yok)
            has_bath_block = any(
                any(a in ("dus", "yika", "tuvalet") for a in (b.get("atoms") or []))
                for b in blocks
            )
            bath_delta = 0 if has_bath_block else -8
            needs["hygiene"] = int(_clamp(needs["hygiene"] + bath_delta
                                          + (4 if traits["orderliness"] >= 0.45 else -6)
                                          + min(18, relief_bonus["hygiene"] // 8), 0, 100))
            # Mesane (bladder): öğünler azaltır, tuvalet relief'i + uyku dengeler
            needs["bladder"] = int(_clamp(
                needs["bladder"] - meals * 6 + min(25, relief_bonus["bladder"] // 4) + (12 if last_asleep >= 300 else 6),
                20, 95,
            ))
        else:
            # Ajanda yoksa doğal erime
            needs["hunger"] = max(0, needs["hunger"] - 8)
            needs["energy"] = max(0, needs["energy"] - 6)
            needs["fun"] = max(0, needs["fun"] - 6)
            needs["bladder"] = int(_clamp(needs["bladder"] - 5, 25, 95))

        # Sosyal ihtiyaç: gün içi gerçek DM temasları + sosyallik ihtiyacı
        if social_contacts_today > 0:
            ag["days_without_social"] = 0
            needs["social"] = int(_clamp(needs["social"] + min(25, social_contacts_today * 8), 0, 100))
            self.add_thought(ag, "social_good", "sohbet etti", +6, days=1)
        else:
            ag["days_without_social"] += 1
            decay = int(6 + traits["sociability"] * 10)
            needs["social"] = max(0, needs["social"] - decay)
            if ag["days_without_social"] >= 3:
                self.add_thought(ag, "social_isolated", "günlerdir kimseyle konuşmadı", -10, days=2)

    def apply_surf_feedback(self, agent_id: str, day: str, hud_line: str) -> None:
        """Surf paketinin ruh hali / eğlenceye geri beslemesi."""
        ag = self.get_agent(agent_id)
        if not ag["alive"] or not hud_line:
            return
        ag["needs"]["fun"] = int(_clamp(ag["needs"]["fun"] + 6, 0, 100))
        self.add_thought(ag, "surf_enjoy", f"internette gezindi: {hud_line[:35]}", +3, days=1)

    def _step_food_and_rent(self, ag: dict, day: str, agenda: dict | None, events: list[str]) -> str | None:
        # L5: enflasyonlu fiyatlar (gerçek takvim yılı)
        ag["rent_amount"] = DEFAULT_RENT_AMOUNT
        late_fee = self._inflated(RENT_LATE_FEE_PER_DAY, day)
        # Yemek gideri artık öğün başına ödenir (consume_or_order_meal: stok → 0 ₺, sipariş → ücret,
        # parasızlık → açlık cezası). Gün başında sabit "N öğün yemek" gideri KESİLMEZ (çifte ücret olmasın).

        # Vade gece ilerler. Ödeme uyanık sabahta (`_pay_rent_lived`).
        # Ödeyemeyecekse gecikme gece yazılır; ödeyebilecekse niyet kuyruğuna alınır.
        rent_event = None
        pending = ag.get("_rent_pay_pending")
        if pending and pending.get("day") == day:
            # Aynı gün ikinci step yok; koru
            rent_event = "due"
        else:
            ag["rent_due_in_days"] -= 1
        can_cover = ag["money"] >= ag["rent_amount"] or (
            ag["invested"] > 0 and ag["money"] + ag["invested"] >= ag["rent_amount"]
        )
        if ag["rent_due_in_days"] <= 0 or ag["rent_overdue_days"] > 0:
            if can_cover:
                ag["_rent_pay_pending"] = {
                    "day": day,
                    "late": bool(ag["rent_overdue_days"] > 0),
                }
                if ag["rent_due_in_days"] < 0:
                    ag["rent_due_in_days"] = 0
                rent_event = "due"
            elif ag["rent_overdue_days"] > 0 or ag["rent_due_in_days"] <= 0:
                ag["rent_due_in_days"] = 0
                ag["rent_overdue_days"] = int(ag.get("rent_overdue_days") or 0) + 1
                ag["debt"] += late_fee
                ag.pop("_rent_pay_pending", None)
                rent_event = "overdue"
                self._log_econ(ag, day, "rent_late_fee", -late_fee, "kira gecikme borcu")
                self.add_thought(
                    ag, "rent_overdue",
                    "kira borcu büyüyor" if ag["rent_overdue_days"] > 1 else "kirayı ödeyemedi",
                    -15, days=3,
                )
                events.append("rent_overdue")

        if ag["debt"] >= 5000:
            self.add_thought(ag, "deep_debt", f"ağır borç baskısı ({ag['debt']} birim)", -22, days=3)
        return rent_event

    def _withdraw_for_rent(self, ag: dict, day: str) -> None:
        if ag["money"] >= ag["rent_amount"] or ag["invested"] <= 0:
            return
        for _ in range(2):
            if ag["money"] >= ag["rent_amount"] or ag["invested"] <= 0:
                break
            short = ag["rent_amount"] - ag["money"]
            pull = min(ag["invested"], int(short * 1.25) + 1)
            w = ecom.withdraw_with_gain_tax(
                ag["invested"], int(ag.get("invest_basis") or 0), pull,
            )
            ag["invested"] = w["new_invested"]
            ag["invest_basis"] = w["new_basis"]
            ag["money"] += w["to_money"]
            self._log_econ(ag, day, "invest_withdraw", w["to_money"], "kira için yatırımdan çekim")
            if w["tax"]:
                self._log_econ(ag, day, "invest_gain_tax", -w["tax"], "çekim kâr vergisi")

    def _pay_rent_lived(self, ag: dict, day: str) -> str | None:
        pending = ag.get("_rent_pay_pending")
        if not isinstance(pending, dict) or pending.get("day") != day:
            return None
        self._withdraw_for_rent(ag, day)
        if ag["money"] < ag["rent_amount"]:
            return None
        late = bool(pending.get("late"))
        ag["money"] -= ag["rent_amount"]
        ag["rent_due_in_days"] = RENT_CYCLE_DAYS
        ag["rent_overdue_days"] = 0
        ag.pop("_rent_pay_pending", None)
        if late:
            self._log_econ(ag, day, "rent_late_paid", -ag["rent_amount"], "gecikmiş kira ödendi")
            self._push_rich(
                ag, "rent",
                f"Gecikmiş kira ödendi (−{ag['rent_amount']} ₺)",
                lines=[f"Kalan bakiye: {ag['money']} ₺"],
                ref=f"rent_late:{day}",
            )
            self.add_thought(ag, "rent_paid", "gecikmiş kirayı kapattı", +6, days=2)
            return "paid_late"
        self._log_econ(ag, day, "rent", -ag["rent_amount"], "haftalık kira ödendi",
                       detail=f"Kalan bakiye: {ag['money']} ₺")
        self._push_rich(
            ag, "rent",
            f"Haftalık kira ödendi (−{ag['rent_amount']} ₺)",
            lines=[f"Kalan bakiye: {ag['money']} ₺ · sonraki kira {RENT_CYCLE_DAYS} gün sonra"],
            ref=f"rent_paid:{day}",
        )
        self.add_thought(ag, "rent_paid", "kirayı zamanında ödedi", +5, days=2)
        return "paid"

    def _step_investment(self, ag: dict, day: str, traits: dict[str, float],
                         rng: random.Random, events: list[str]) -> dict:
        traits = pers.life_axes(traits)
        res = {"action": "none", "delta": 0, "invested": ag["invested"], "market_pct": 0.0}
        market_pct = self._ensure_market_day(day)
        res["market_pct"] = market_pct
        # Mevcut portföye ortak piyasa getirisi (L5)
        if ag["invested"] > 0:
            pct = ecom.portfolio_daily_return(
                market_pct, traits["risk_tolerance"], ag["agent_id"], day,
            )
            delta = int(round(ag["invested"] * pct))
            ag["invested"] = max(0, ag["invested"] + delta)
            res["delta"] = delta
            if delta <= -400:
                self.add_thought(ag, "invest_loss", f"yatırımda {abs(delta)} birim kaybetti", -10, days=2)
            elif delta >= 400:
                self.add_thought(ag, "invest_gain", f"yatırımdan {delta} birim kazandı", +7, days=2)
            # Sürdürülebilirlik: büyük portföy yönetim ücreti
            fee = ecom.portfolio_mgmt_fee(ag["invested"])
            if fee > 0:
                fee = min(fee, ag["invested"])
                ag["invested"] -= fee
                # basis orantılı düşür
                if ag["invested"] == 0:
                    ag["invest_basis"] = 0
                else:
                    basis = int(ag.get("invest_basis") or 0)
                    if basis > ag["invested"]:
                        ag["invest_basis"] = ag["invested"]
                self._log_econ(ag, day, "portfolio_fee", -fee, "portföy yönetim ücreti")
                res["fee"] = fee

        # Mevduat kararı gece RNG ile kuyruğa alınır; para uyanık dakikada hareket eder.
        goal_reserve = int(ag["savings_goal"].get("target_price", 0)) if ag.get("savings_goal") else 0
        rent_reserve = ag["rent_amount"] + 1500 + goal_reserve
        surplus = ag["money"] - rent_reserve
        if surplus >= 1000 and ag["debt"] == 0 and not lch.is_on(ag) and (traits["orderliness"] + traits["risk_tolerance"]) >= 0.95:
            if rng.random() < 0.35 + 0.30 * traits["orderliness"]:
                dep = int(round(surplus * (0.15 + 0.20 * traits["orderliness"])))
                dep = int(round(dep * ecom.deposit_scale(int(ag.get("invested") or 0))))
                dep = min(surplus, max(0, dep))
                if dep >= 500:
                    ag["_invest_deposit_pending"] = {"day": day, "amount": dep}
                    res["action"] = "deposit_queued"
        res["invested"] = ag["invested"]
        return res

    def _apply_invest_deposit(self, ag: dict, day: str) -> int:
        pending = ag.get("_invest_deposit_pending")
        if not isinstance(pending, dict) or pending.get("day") != day:
            return 0
        dep = int(pending.get("amount") or 0)
        ag.pop("_invest_deposit_pending", None)
        if dep < 500 or ag["money"] < dep or ag["debt"] != 0:
            return 0
        ag["money"] -= dep
        ag["invested"] += dep
        ag["invest_basis"] = int(ag.get("invest_basis") or 0) + dep
        self._log_econ(ag, day, "invest_deposit", -dep, "yatırım hesabı",
                       detail=f"Toplam portföy: {ag['invested']} ₺")
        self._push_rich(
            ag, "invest",
            f"Yatırım hesabına {dep} ₺ aktardı",
            lines=[f"Toplam portföy: {ag['invested']} ₺ · nakit: {ag['money']} ₺"],
            ref=f"invest_dep:{day}",
        )
        return dep

    @staticmethod
    def _spend_text(items: list[dict], total: int) -> tuple[str, str]:
        """(günlük başlığı, hesap özeti) — ne alındığı başlıkta görünür."""
        top = max(items, key=lambda i: i["amount"])
        name = top["name"][:1].upper() + top["name"][1:]
        more = f" ve {len(items) - 1} harcama daha" if len(items) > 1 else ""
        detail = ", ".join(i["name"] for i in items)
        return f"{name}{more} (−{total} ₺)", detail

    @staticmethod
    def _spend_lines(items: list[dict]) -> list[str]:
        return [
            f"{i['name'][:1].upper() + i['name'][1:]}{' (haftalık ödeme)' if i.get('sub') else ''}: {i['amount']} ₺"
            for i in items
        ]

    def _step_luxury(self, ag: dict, day: str, traits: dict[str, float], events: list[str]) -> int:
        """L5 lüks sink: nakit fazlası veya (yüksek servette) portföyden çekim."""
        traits = pers.life_axes(traits)
        wealth = int(ag["money"] + ag.get("invested", 0) - ag.get("debt", 0))
        free_cash = ag["money"]
        if lch.is_on(ag) and isinstance(ag.get("savings_goal"), dict):
            free_cash = max(0, free_cash - int(ag["savings_goal"].get("target_price") or 0))
        skim = ecom.luxury_skim(
            free_cash, ag["debt"], ag["rent_amount"],
            float(traits.get("spending_drive", 0.5)), wealth,
        )
        goal = glm.normalize_goal(ag.get("life_goal"))
        if goal.get("status") == glm.STATUS_ACTIVE and glm.is_money_goal(goal):
            price = int((goal.get("target") or {}).get("price") or 0)
            if price > 0:
                skim = min(skim, max(0, int(ag["money"]) - price))
        if skim > 0:
            ag["money"] -= skim
            ag["luxury_spent_total"] = int(ag.get("luxury_spent_total") or 0) + skim
            import media_model as medm
            items = medm.spend_breakdown(ag, day, skim)
            title, detail_txt = self._spend_text(items, skim) if items else (
                f"Kendine harcama yaptı (−{skim} ₺)", "Kişisel harcama")
            self._log_econ(ag, day, "luxury", -skim, "otomatik lüks/abonelik", detail=detail_txt, items=items)
            self._push_rich(
                ag, "luxury", title,
                lines=[*(self._spend_lines(items) if len(items) > 1 or any(i["sub"] for i in items) else []),
                       f"Kalan bakiye: {ag['money']} ₺"],
                ref=f"luxury:{day}",
            )
            self.add_thought(ag, "luxury_spend", "kendine bir şeyler aldı", +2, days=1)
            self._apply_value_event(ag, "luxury")
            return skim
        # Nakit dar ama portföy şişkin → servet sink (sürdürülebilirlik)
        want = ecom.asset_luxury_target(
            int(ag.get("invested") or 0), wealth, float(traits.get("spending_drive", 0.5)),
        )
        if want <= 0 or ag["debt"] > 0:
            return 0
        w = ecom.withdraw_with_gain_tax(
            ag["invested"], int(ag.get("invest_basis") or 0), want,
        )
        if w["withdrawn"] <= 0:
            return 0
        ag["invested"] = w["new_invested"]
        ag["invest_basis"] = w["new_basis"]
        # çekilen + vergi sonrası net lüks olarak akar (nakde girmez)
        spent = int(w["to_money"]) + int(w["tax"])
        if w["tax"] > 0:
            self._log_econ(ag, day, "invest_gain_tax", -w["tax"], "lüks çekim kâr vergisi")
        ag["luxury_spent_total"] = int(ag.get("luxury_spent_total") or 0) + spent
        import media_model as medm
        items = medm.spend_breakdown(ag, day, spent)
        title, detail_txt = self._spend_text(items, spent) if items else (
            f"Yatırımından harcama yaptı (−{spent} ₺)", "Yatırımdan karşılanan kişisel harcama")
        self._log_econ(ag, day, "luxury_asset", -spent, "portföyden lüks/yaşam maliyeti",
                       detail=detail_txt, items=items)
        self._push_rich(
            ag, "luxury", title,
            lines=[*self._spend_lines(items), f"Yatırımından ödendi · kalan yatırım: {ag['invested']} ₺"],
            ref=f"luxury_asset:{day}",
        )
        self.add_thought(ag, "luxury_spend", "yatırımından kendine harcadı", +1, days=1)
        self._apply_value_event(ag, "luxury")
        return spent

    def _step_gambling(self, ag: dict, day: str, traits: dict[str, float],
                       rng: random.Random, events: list[str]) -> dict:
        """Symula esinli katmanlı kumar oturumu: giriş, bahis, house edge, kayıp kovalama, dur/devam."""
        traits = pers.life_axes(traits)
        res = {"played": False, "rounds": 0, "net": 0}
        if ag["money"] < GAMBLE_MIN_STAKE or lch.is_on(ag):
            return res
        # Kira rezervinin altında kumar yok (advers yoksulluk → physical_neglect hızlanmasın)
        rent_floor = int(ag.get("rent_amount") or DEFAULT_RENT_AMOUNT) + 1500
        if ag["money"] < rent_floor or int(ag.get("debt") or 0) > 0 or int(ag.get("rent_overdue_days") or 0) > 0:
            return res

        # Yaşam amacı kapısı: grand_purchase birikimini ve stability hedefini kumara yedirme
        goal = glm.normalize_goal(ag.get("life_goal"))
        goal_entry_scale = 1.0
        if goal.get("status") == glm.STATUS_ACTIVE:
            kind = str(goal.get("kind") or "")
            if kind in ("grand_purchase", "money"):
                price = int((goal.get("target") or {}).get("price") or 0)
                progress = float(goal.get("progress") or 0.0)
                remaining = max(0, int(round(price * (1.0 - progress))))
                goal_floor = rent_floor + min(remaining, price)
                if ag["money"] < goal_floor + GAMBLE_MIN_STAKE:
                    return res
                goal_entry_scale = 0.35
            elif kind in ("stability", "health", "debt"):
                goal_entry_scale = 0.25

        # Giriş olasılığı: dürtüsellik + risk toleransı + kaçış/sıkıntı motivasyonu
        escape_drive = 0.18 if (ag["mood"] < 40 or ag["needs"]["fun"] < 40) else 0.0
        entry_prob = _clamp(
            (0.35 * traits["impulsivity"] + 0.35 * traits["risk_tolerance"] + escape_drive - 0.32 * traits["orderliness"])
            * goal_entry_scale,
            0.0,
            0.75,
        )
        if entry_prob < 0.12 or rng.random() >= entry_prob:
            return res

        res["played"] = True
        net = 0
        rounds = 0
        hand_lines: list[str] = []
        wins_n = 0
        losses_n = 0
        max_rounds = 1 + int(traits["impulsivity"] * 3)  # 1..4 el
        base_stake = int(GAMBLE_MIN_STAKE + (GAMBLE_MAX_STAKE - GAMBLE_MIN_STAKE) * traits["risk_tolerance"])
        stake = min(ag["money"], max(GAMBLE_MIN_STAKE, base_stake))

        for _ in range(max_rounds):
            if ag["money"] < GAMBLE_MIN_STAKE:
                break
            bet = min(ag["money"], max(GAMBLE_MIN_STAKE, min(GAMBLE_MAX_STAKE, stake)))
            rounds += 1
            won = rng.random() < GAMBLE_WIN_PROB
            if won:
                ag["money"] += bet
                net += bet
                wins_n += 1
                ag["gambling_stats"]["wins"] += 1
                hand_lines.append(f"{rounds}. el: {bet} ₺ yatırdı → kazandı (+{bet} ₺)")
                # Kazanınca temkinli olan durur, dürtüsel devam edebilir
                if rng.random() > traits["impulsivity"] * 0.65:
                    break
            else:
                ag["money"] -= bet
                net -= bet
                losses_n += 1
                ag["gambling_stats"]["losses"] += 1
                hand_lines.append(f"{rounds}. el: {bet} ₺ yatırdı → kaybetti (−{bet} ₺)")
                # Kayıp kovalama (loss chasing): dürtüsellik + düşük mood → bahsi artırıp devam etme
                chase_prob = _clamp(traits["impulsivity"] * 0.65 + (0.20 if ag["mood"] < 45 else 0.0), 0.0, 0.85)
                if rng.random() < chase_prob:
                    stake = int(min(GAMBLE_MAX_STAKE, bet * 1.4))
                else:
                    break
        return self._close_gamble(ag, day, res, net, rounds, wins_n, losses_n, hand_lines)

    def play_gamble(self, ag: dict, day: str, stake: int, max_rounds: int, floor: int = 0) -> dict:
        """Karakterin seçtiği oturum. Bahis ve el sayısı ondan, sonuç koddan."""
        res = {"played": False, "rounds": 0, "net": 0}
        rng = _rng_for(f"{day}|{ag['agent_id']}|gamble")
        net = rounds = wins_n = losses_n = 0
        hand_lines: list[str] = []
        for _ in range(max_rounds):
            bet = min(stake, int(ag["money"]) - int(floor))
            if bet < GAMBLE_MIN_STAKE:
                break
            rounds += 1
            if rng.random() < GAMBLE_WIN_PROB:
                ag["money"] += bet
                net += bet
                wins_n += 1
                ag["gambling_stats"]["wins"] += 1
                hand_lines.append(f"{rounds}. el: {bet} ₺ yatırdı → kazandı (+{bet} ₺)")
            else:
                ag["money"] -= bet
                net -= bet
                losses_n += 1
                ag["gambling_stats"]["losses"] += 1
                hand_lines.append(f"{rounds}. el: {bet} ₺ yatırdı → kaybetti (−{bet} ₺)")
        if not rounds:
            return res
        res["played"] = True
        return self._close_gamble(ag, day, res, net, rounds, wins_n, losses_n, hand_lines)

    def _close_gamble(self, ag: dict, day: str, res: dict, net: int, rounds: int,
                      wins_n: int, losses_n: int, hand_lines: list[str]) -> dict:
        ag["gambling_stats"]["sessions"] += 1
        ag["gambling_stats"]["net"] += net
        ag["gambling_stats"]["last_session"] = dict(day=day, rounds=rounds, net=net)
        res["rounds"] = rounds
        res["net"] = net
        res["hand_lines"] = hand_lines
        net_lbl = f"+{net} ₺" if net > 0 else (f"−{abs(net)} ₺" if net < 0 else "0 ₺ · başa baş")
        summary_line = f"{wins_n} galibiyet, {losses_n} kayıp · net {net_lbl}"
        self._log_econ(ag, day, "gamble", net, f"kumar ({rounds} el)", detail=summary_line)
        self._push_rich(
            ag,
            "gamble",
            f"Kumar oynadı ({rounds} el · {net_lbl})",
            lines=hand_lines + [f"Kalan bakiye: {ag['money']} ₺"],
            room="Salon",
            ref=f"gamble:{day}",
        )

        if net >= 300:
            self.add_thought(ag, "gamble_win", f"kumarda {net} birim kazandı", +8, days=1)
            self._apply_value_event(ag, "gamble_win")
        elif net <= -300:
            self.add_thought(ag, "gamble_loss", f"kumarda {abs(net)} birim kaybetti", -12, days=2)
            self._apply_value_event(ag, "gamble_loss")
        return res

    def _step_savings_goal(self, ag: dict, day: str, traits: dict[str, float], events: list[str]) -> str | None:
        traits = pers.life_axes(traits)
        goal = ag.get("savings_goal")
        if not goal:
            return None
        target = int(goal.get("target_price", 0))
        if target <= 0:
            ag["savings_goal"] = None
            return None
        if lch.is_on(ag):
            lch.sync_savings(ag)
            return "saving"
        # Düzenli karakter kira güvencesini korur; dürtüsel olan parası yeter yetmez alır
        rent_reserve = ag["rent_amount"] if (traits["orderliness"] >= 0.45 and ag["rent_due_in_days"] <= 5) else 0
        available = ag["money"] - rent_reserve
        goal["saved"] = max(0, min(target, available))
        if available >= target and ag["debt"] == 0:
            ag["_savings_buy_pending"] = {"day": day}
            return "ready"
        return "saving"

    def _buy_savings_goal_lived(self, ag: dict, day: str, traits: dict[str, float]) -> str | None:
        pending = ag.get("_savings_buy_pending")
        goal = ag.get("savings_goal")
        if not isinstance(pending, dict) or pending.get("day") != day or not goal:
            ag.pop("_savings_buy_pending", None)
            return None
        traits = pers.life_axes(traits)
        target = int(goal.get("target_price", 0))
        rent_reserve = ag["rent_amount"] if (traits["orderliness"] >= 0.45 and ag["rent_due_in_days"] <= 5) else 0
        available = ag["money"] - rent_reserve
        if available < target or ag["debt"] != 0:
            return None
        ord_res = self.place_order(
            ag["agent_id"], day,
            goal.get("shop", "Sanal Çarşı"),
            goal.get("item", "Hedef Ürün"),
            target,
            reason=goal.get("reason", "birikim hedefi tamamlandı"),
        )
        ag.pop("_savings_buy_pending", None)
        if ord_res.get("status") == "ordered":
            item_name = goal.get("item", "ürün")
            ag["savings_goal"] = None
            self.add_thought(ag, "goal_bought", f"biriktirip {item_name} aldı", +15, days=3)
            return "purchased"
        return None

    # ---- Evcil Hayvan (Pet) Sistemi (Kasım planı §9/§10/§14) ----

    def adopt_pet(self, agent_id: str, day: str, species: str, name: str | None = None,
                  traits: dict | None = None) -> dict:
        ag = self.get_agent(agent_id)
        if not ag["alive"]:
            return {"status": "rejected_dead"}
        if ag.get("pet") is not None:
            return {"status": "already_has_pet"}
        if petm.mourning_active(ag, day):
            return {"status": "mourning", "until": ag.get("pet_mourning_until")}
        species = str(species or "").strip()[:40]
        pet_name = str(name or "").strip()[:32]
        if not species or not pet_name:
            return {"status": "invalid_species"}
        spec = petm.care_stats(species)
        price = self._inflated(int(spec["price"]), day)
        if ag["money"] < price:
            return {"status": "rejected_insufficient_funds", "price": price, "money": ag["money"]}
        ag["money"] -= price
        t = pers.normalize_traits(traits)
        compat = petm.compatibility(species, t)
        ag["pet"] = {
            "species": species,
            "name": pet_name,
            "adopted_day": day,
            "hunger": 85,
            "affection": 75,
            "neglect_days": 0,
            "alive": True,
            "joy_days": 0.0,
            "last_vet_day": None,
            "compat": compat,
            "stage": "yavru",
            "age_years": 0.0,
            "cause_of_death": None,
        }
        ag["pet_mourning_until"] = None
        self._log_econ(ag, day, "pet_adopt", -price, f"evcil hayvan sahiplendi: {pet_name} ({species})")
        self.add_thought(ag, "pet_adopted", f"{pet_name} ({species}) sahiplendi", +12, days=3)
        self._push_rich(
            ag, "pet",
            f"{pet_name} adında bir {species} sahiplendi",
            lines=[f"Sahiplenme ücreti: −{price} ₺"],
            room="Salon",
            ref=f"pet_adopt:{day}",
        )
        return {"status": "adopted", "pet": ag["pet"]}

    def _kill_pet(self, ag: dict, day: str, pet: dict, cause: str, events: list[str]) -> str:
        pet["alive"] = False
        pet["death_day"] = day
        pet["cause_of_death"] = cause
        ag.setdefault("past_pets", []).append(dict(pet))
        ag["pet"] = None
        ag["pet_mourning_until"] = petm.mourning_until(day)
        grief = 18 if cause == "neglect" else 14
        ag["depression"] = int(_clamp(ag["depression"] + grief, 0, 100))
        label = "bakımsızlıktan" if cause == "neglect" else "yaşlılıktan / doğal"
        self.add_thought(ag, "pet_died", f"evcil hayvanı {pet['name']} öldü ({label})", -25, days=5)
        self._push_rich(
            ag, "pet",
            f"{pet['name']} öldü ({label})",
            lines=["Evde yas dönemi başladı."],
            room="Salon",
            ref=f"pet_died:{day}",
        )
        return "pet_died"

    def _step_pet(self, ag: dict, day: str, traits: dict[str, float],
                  rng: random.Random, events: list[str]) -> str | None:
        traits = pers.life_axes(traits)
        pet = ag.get("pet")
        if pet is None:
            if petm.mourning_active(ag, day):
                self.add_thought(ag, "pet_grief", "evcil yas tutuyor", -4, days=1)
                return "mourning"
            if ag["debt"] == 0 and ag["money"] >= ag["rent_amount"] + 5500 and ag.get("savings_goal") is None \
                    and not lch.is_on(ag):
                adopt_prob = 0.04 + 0.06 * traits["spending_drive"] + (0.05 if ag["mood"] < 55 else 0.0)
                if rng.random() < adopt_prob:
                    offer = ag.get("_pending_pet_offer") if isinstance(ag.get("_pending_pet_offer"), dict) else None
                    if offer and offer.get("species") and offer.get("name"):
                        r = self.adopt_pet(
                            ag["agent_id"], day, str(offer["species"]),
                            name=str(offer["name"]), traits=traits,
                        )
                        ag.pop("_pending_pet_offer", None)
                        if r.get("status") == "adopted":
                            return "adopted"
                    else:
                        ag["pet_offer_pending"] = True
            return None

        species = str(pet.get("species") or "").strip()
        adopted = pet.get("adopted_day") or day
        stage = petm.stage_of(species, adopted, day)
        pet["stage"] = stage
        pet["age_years"] = round(petm.pet_age_years(adopted, day), 2)
        pet["compat"] = float(pet.get("compat") or petm.compatibility(species, traits))
        spec = petm.care_stats(species)
        food_cost = self._inflated(int(spec["daily_food"]), day)
        # L7 veteriner
        if petm.should_charge_vet(adopted, day, pet.get("last_vet_day"), stage):
            vcost = petm.vet_cost(species, stage, lambda raw: self._inflated(raw, day))
            if ag["money"] >= vcost:
                ag["money"] -= vcost
                pet["last_vet_day"] = day
                self._log_econ(ag, day, "pet_vet", -vcost, f"{pet['name']} veteriner ({stage})")
                self.add_thought(ag, "pet_vet", f"{pet['name']} veteriner kontrolü", +3, days=1)
                self._push_rich(
                    ag, "pet",
                    f"{pet['name']} veterinere gitti",
                    lines=[f"Kontrol ücreti: −{vcost} ₺ · dönem: {stage}"],
                    room="Salon",
                    ref=f"pet_vet:{day}",
                )
            else:
                pet["affection"] = max(0, int(pet.get("affection", 50)) - 5)
                self.add_thought(ag, "pet_vet_skip", f"{pet['name']} veteriner ertelendi", -4, days=1)
                self._push_rich(
                    ag, "pet",
                    f"{pet['name']} için veteriner ertelendi",
                    lines=["Bu dönem kontrol yapılamadı."],
                    room="Salon",
                    ref=f"pet_vet_skip:{day}",
                )

        # Doğal ölüm (ömür sonu)
        nd = petm.natural_death_chance(species, adopted, day)
        if nd > 0 and rng.random() < nd:
            return self._kill_pet(ag, day, pet, "old_age", events)

        can_care = ag["money"] >= food_cost and ag["depression"] < 75
        if can_care:
            ag["money"] -= food_cost
            pet["hunger"] = int(_clamp(pet["hunger"] + 25, 0, 100))
            pet["affection"] = int(_clamp(pet["affection"] + 8, 0, 100))
            pet["neglect_days"] = 0
            pet["joy_days"] = 0.0
            ag["needs"]["fun"] = int(_clamp(ag["needs"]["fun"] + 5, 0, 100))
            food_word = petm.food_word(species)
            self._log_econ(ag, day, "pet_food", -food_cost, petm.food_note(pet.get("name"), species))
            joy = int(round(
                petm.mood_bonus_scaled(species, float(pet["compat"]), stage) * ecom.pet_joy_mult(pet["joy_days"])
            ))
            self.add_thought(ag, "pet_joy", f"{pet['name']} ({stage}) ile ilgilendi", joy, days=1)
            self._push_rich(
                ag, "pet",
                f"{pet['name']} ile ilgilendi",
                lines=[f"{food_word} −{food_cost} ₺ · {stage}"],
                room="Salon",
                ref=f"pet_care:{day}",
            )
            return "cared"

        pet["hunger"] = max(0, pet["hunger"] - 30)
        pet["affection"] = max(0, pet["affection"] - 15)
        pet["neglect_days"] = int(pet.get("neglect_days", 0)) + 1
        pet["joy_days"] = float(pet.get("joy_days") or 0.0) + 1.0
        self.add_thought(ag, "pet_neglect", f"{pet['name']} bakımsız kaldı", -8, days=2)
        self._push_rich(
            ag, "pet",
            f"{pet['name']} bakımsız kaldı",
            lines=[f"İhmal günü: {pet['neglect_days']}"],
            room="Salon",
            ref=f"pet_neglect:{day}",
        )

        if pet["hunger"] <= 0 or pet["neglect_days"] >= 4:
            return self._kill_pet(ag, day, pet, "neglect", events)
        return "neglected"

    def ensure_pet_offer(self, agent_id: str, day: str, character: dict, client, budget=None) -> dict:
        """Otomatik sahiplenme için LLM tür/ad önerir. Liste yok; fail → pending."""
        ag = self.get_agent(agent_id)
        if ag.get("pet") is not None or not ag.get("pet_offer_pending"):
            return {"status": "skipped"}
        if client is None:
            return {"status": "pending", "reason": "no_llm_config"}
        if budget is not None and budget.remaining() <= 0:
            return {"status": "skipped_budget"}
        prompt = json.dumps({
            "name": character.get("name", ""),
            "portrait": character.get("portrait") or "",
            "passions": character.get("passions") or ag.get("passions") or [],
            "day": day,
        }, ensure_ascii=False)
        system = (
            "Evde yaşayan kişi için bir evcil hayvan öner. Tür ve ad serbest Türkçe. "
            "Gerçek marka yok. Yalnız JSON: {\"species\":str,\"name\":str}"
        )
        try:
            obj = rd.parse_json_object(rd.llm_complete(client, system, prompt, "pet"))
        except Exception:
            return {"status": "pending", "reason": "llm_failed"}
        species = str((obj or {}).get("species") or "").strip()[:40]
        name = str((obj or {}).get("name") or "").strip()[:32]
        if not species or not name:
            return {"status": "pending", "reason": "invalid_response"}
        ag["_pending_pet_offer"] = {"species": species, "name": name}
        ag["pet_offer_pending"] = False
        return {"status": "offered", "species": species, "name": name}

    # ---- Envanter Yaşam Döngüsü (yolda → teslim → kullanıldı) & Borçta Eşya Satışı ----

    def ack_door_take(
        self, agent_id: str, day: str, *, food: bool = False, parcel: bool = False, minute: int | None = None,
        due_only: bool = False, apply_hunger: bool = True,
    ) -> list[dict]:
        """Cihaz Take ack: kapida → teslim. Episode + thought. Dakika yaşanan andır."""
        ag = self.get_agent(agent_id)
        acked: list[dict] = []
        if not food and not parcel:
            return acked
        prev_lived = ag.get("_lived_minute")
        if minute is not None:
            ag["_lived_minute"] = int(minute)
        for o in ag.get("orders") or []:
            if o.get("status") != "kapida":
                continue
            is_food = str(o.get("kind") or "") == "food"
            if is_food and not food:
                continue
            if (not is_food) and not parcel:
                continue
            if due_only and minute is not None:
                arr_day = str(o.get("arrived_day") or day)
                if arr_day > day:
                    continue
                if arr_day == day and o.get("arrived_min") is not None and int(minute) <= int(o.get("arrived_min") or 0):
                    if not (isinstance(o.get("life_meal"), dict) and int(minute) == int(o.get("arrived_min") or 0)):
                        continue
            o["status"] = "teslim"
            o["delivered_day"] = day
            if minute is not None:
                o["delivered_min"] = int(minute)
            self.clear_thought(ag, "item_at_door")
            self.add_thought(ag, "item_delivered", f"{o['item']} teslim alındı", +5, days=2)
            self._push_rich(
                ag, "order",
                f"Kapıdan aldı: {o['item']}",
                lines=[f"Mağaza: {o.get('shop', '—')} · Hol kapısından teslim alındı"],
                room="Hol",
                minute=int(minute) if minute is not None else None,
                ref=f"delivered:{o.get('id', day)}",
            )
            acked.append(o)
            if is_food:
                stock = ag.setdefault("food_stock", [])
                portions = max(1, int(o.get("portions") or 1))
                stock.append({
                    "id": o.get("id"),
                    "restaurant": o.get("shop"),
                    "item": o.get("item"),
                    "portions": portions,
                    "ordered_day": o.get("day"),
                })
                if isinstance(o.get("life_meal"), dict) and not o.get("eaten_on_delivery"):
                    o["eaten_on_delivery"] = True
                    self._take_life_meal(ag, o, stock[-1], day, minute, apply_hunger)
                    continue
                if not o.get("eaten_on_delivery"):
                    o["eaten_on_delivery"] = True
                    self.consume_or_order_meal(agent_id, day, "meal")
                    # Öğün bloğu 20-30 dk sürerken kurye 45 dk sonra geldiğinde
                    # yemek o an yenir: doğrudan tokluk artışı uygula (havaya uçmasın)
                    if apply_hunger and not ag.get("meal_session_id"):
                        n = ag.get("needs")
                        if isinstance(n, dict):
                            n["hunger"] = float(_clamp(float(n.get("hunger", 50)) + 25.0, 0, 100))
                    # Öğün bloğu bitmiş olsa da kapıdan yenen porsiyon sonraki dilimde doyursun
                    if int(ag.get("meal_fed_credit") or 0) <= 0:
                        ag["meal_fed_credit"] = 1
        if minute is not None:
            if prev_lived is None:
                ag.pop("_lived_minute", None)
            else:
                ag["_lived_minute"] = prev_lived
        return acked

    # ---- Yaşam planı öğünü: kurye öğüne yetişir, yemek alındığı an yenir ----

    def _feed_life_meal(self, ag: dict, day: str, minute: int, start: int | None, end: int | None) -> None:
        """Bir öğünlük tokluk. Kalan süre kısaysa eksik kısım hemen eklenir."""
        n = ag.setdefault("needs", {})
        ag["meal_fed_day"] = day
        ag["last_meal"] = {"day": day, "min": int(minute)}
        gain = LIFE_MEAL_GAIN
        if start is not None and end is not None and minute < end:
            sid = f"{day}:{int(start)}"
            ag["meal_session_id"] = sid
            ag["meal_session_fed"] = True
            ag["meal_last_fed_session"] = sid
            ag.pop("meal_session_stock_peek", None)
            ag["life_meal_from"] = max(int(minute), int(start))
            left = max(0, int(end) - max(int(minute), int(start)))
            gain = max(0.0, LIFE_MEAL_GAIN - 0.75 * min(left, LIFE_MEAL_GAIN / 0.75))
        if gain > 0:
            n["hunger"] = int(round(_clamp(float(n.get("hunger", 50)) + gain, 0, 100)))

    def _eat_entry(self, ag: dict, entry: dict, day: str) -> None:
        entry["portions"] = int(entry.get("portions") or 0) - 1
        if entry["portions"] <= 0:
            stock = ag.get("food_stock") or []
            if entry in stock:
                stock.remove(entry)
            self._mark_food_order_eaten(ag, entry, day)
        ag["meal_ordered_day"] = day

    def _take_life_meal(self, ag: dict, o: dict, entry: dict, day: str,
                        minute: int | None, apply_hunger: bool) -> None:
        lm_ = o["life_meal"]
        start, end = int(lm_.get("start") or 0), int(lm_.get("end") or 0)
        now = int(minute if minute is not None else (o.get("arrived_min") or start))
        same_day = lm_.get("day") == day
        if not apply_hunger:
            self._eat_entry(ag, entry, day)
            return
        if lm_.get("cancelled"):
            return
        if same_day and (now < start or (lm_.get("pre") and not lm_.get("opened") and now < end)):
            # Erken söylenen sipariş öğün kartında yenir.
            lm_["waiting"] = True
            return
        self._eat_entry(ag, entry, day)
        inside = same_day and now < end
        self._feed_life_meal(ag, day, now, start if inside else None, end if inside else None)
        self._push_rich(
            ag, "yemek", "Yemeğini yedi",
            lines=[f"{o.get('item')} ({o.get('shop') or 'Mahalle Lokantası'})"],
            room="Salon", minute=now, ref=f"ate:{o.get('id')}",
        )

    def _life_order_for(self, ag: dict, day: str, start: int) -> dict | None:
        for o in ag.get("orders") or []:
            lm_ = o.get("life_meal")
            if isinstance(lm_, dict) and lm_.get("day") == day and int(lm_.get("start", -1)) == int(start):
                return o
        return None

    def _place_life_order(self, ag: dict, day: str, slot: str, name: str, rest: str,
                          traits: dict | None, now: int, start: int, end: int, eta: int) -> dict:
        ag["_meal_order_minute"] = int(now)
        try:
            res = self.consume_or_order_meal(ag["agent_id"], day, slot, meal_name=name, restaurant=rest, traits=traits)
        finally:
            ag.pop("_meal_order_minute", None)
        if res.get("mode") == "order_delivery":
            for o in reversed(ag.get("orders") or []):
                if o.get("id") == res.get("order_id"):
                    o["eta_min"] = max(1, int(eta))
                    o["life_meal"] = {"day": day, "start": int(start), "end": int(end)}
                    break
        return res

    def preorder_life_meals(self, agent_id: str, day: str, minute: int, agenda: dict,
                            traits: dict | None = None) -> int:
        """Önceden planlanan öğün için siparişi erken verir; iptal olan öğünü bırakır."""
        import block_executor as be
        ag = self.get_agent(agent_id)
        meals = {s: (e, b) for s, e, b in slm._spans(agenda) if agm.is_meal_block(b)}
        for o in ag.get("orders") or []:
            lm_ = o.get("life_meal")
            if not isinstance(lm_, dict) or lm_.get("day") != day:
                continue
            st = int(lm_.get("start", -1))
            if st in meals:
                lm_["end"] = int(meals[st][0])
            elif st > minute:
                lm_["start"] = lm_["end"] = -1  # iptal: yemek stokta kalır
                lm_["cancelled"] = True
        if self.agent_asleep_at(agent_id, minute, agenda):
            return 0
        if any(isinstance(e, dict) and int(e.get("portions") or 0) > 0 for e in (ag.get("food_stock") or [])):
            return 0
        if any(str(o.get("kind") or "") == "food" and o.get("status") in ("yolda", "kapida")
               for o in (ag.get("orders") or [])):
            return 0
        rent_buf = int(ag.get("rent_amount") or DEFAULT_RENT_AMOUNT) if int(ag.get("rent_due_in_days") or 7) <= 2 else 0
        if int(ag.get("money") or 0) < self._inflated(MEAL_COST_NORMAL, day) + rent_buf:
            return 0
        for s, (e, b) in sorted(meals.items()):
            if not (minute < s <= minute + LIFE_PREORDER_MIN) or self._life_order_for(ag, day, s):
                continue
            slot, name, rest = be.meal_choice(ag, day, b)
            res = self._place_life_order(ag, day, slot, name, rest, traits, minute, s, e, max(1, s - minute - 1))
            if res.get("mode") == "order_delivery":
                self._life_order_for(ag, day, s)["life_meal"]["pre"] = True
                lines = list(res.get("lines") or [])
                self._push_rich(ag, "yemek", lines[0], lines=lines[1:], minute=minute,
                                room=ag.get("current_room"), ref=f"preorder:{res.get('order_id')}")
                return 1
            return 0
        return 0

    def start_life_meal(self, agent_id: str, day: str, minute: int, start: int, end: int,
                        slot: str, name: str = "", rest: str = "", traits: dict | None = None) -> dict:
        ag = self.get_agent(agent_id)
        now = max(int(start), min(int(minute), max(int(start), int(end) - 1)))
        o = self._life_order_for(ag, day, start)
        if o is not None:
            lm_ = o["life_meal"]
            lm_["opened"] = True
            if o.get("status") in ("yolda", "kapida"):
                return {"mode": "waiting", "lines": ["Kurye yolda — kapıya gelince alınacak"]}
            if not lm_.get("waiting"):
                return {"mode": "eaten", "lines": []}
            lm_["waiting"] = False
            entry = next((e for e in (ag.get("food_stock") or []) if e.get("id") == o.get("id")), None)
            if entry is not None:
                self._eat_entry(ag, entry, day)
                self._feed_life_meal(ag, day, now, start, end)
                return {"mode": "delivered", "item": o.get("item"),
                        "lines": [f"Gelen yemeği yedi: {o.get('item')} ({o.get('shop')})"]}
        # Başka bir öğün için yolda olan yemek varsa ikincisini söyleme.
        stock = [e for e in (ag.get("food_stock") or []) if isinstance(e, dict) and int(e.get("portions") or 0) > 0]
        if not stock:
            for other in ag.get("orders") or []:
                lm_ = other.get("life_meal")
                if isinstance(lm_, dict) and other.get("status") in ("yolda", "kapida") and other.get("day") == day:
                    other["life_meal"] = {"day": day, "start": int(start), "end": int(end), "opened": True}
                    return {"mode": "waiting", "lines": ["Kurye yolda — kapıya gelince alınacak"]}
        credit = int(ag.get("meal_fed_credit") or 0)
        eta = max(3, min(LIFE_QUICK_ETA, (int(end) - int(start)) // 3))
        res = self._place_life_order(ag, day, slot, name, rest, traits, now, start, end, eta)
        if res.get("mode") in ("stock", "order_cheap"):
            ag["meal_fed_credit"] = credit
            self._feed_life_meal(ag, day, now, start, end)
        return res

    def body_events_for(
        self, agent_id: str, day: str, minute: int, agenda: dict | None = None,
        *, sleep_bladder_rng: random.Random | None = None,
    ) -> list[dict]:
        """M5: hub'ın cihaza göndereceği beden/olay sinyalleri.

        Önce sipariş ETA ilerlemesi + interrupt relief (K12 ihtiyaç SSOT), sonra sinyaller.
        Dışarıdayken (presence=away) tuvalet/yemek hard kesilir; kapı Arrive eve dönüşte kalır.
        """
        ag = self.get_agent(agent_id)
        if not ag.get("alive"):
            return []
        self.advance_orders_to_door(agent_id, day, minute)
        applied = self.apply_body_interrupt_relief(
            agent_id, day, minute, agenda=agenda, sleep_bladder_rng=sleep_bladder_rng,
        )
        evs: list[dict] = []
        away = (ag.get("presence") or "home") == "away"
        n = ag.get("needs") or {}
        # Relief aynı çağrıda uygulandıysa OLED inject kaçmasın (eşik üstü olsa da).
        # Gece tuvalet → OLED bath. Uykuda "tut" → sabaha kadar hard basma (yanlış uyanma yok).
        asleep = self.agent_asleep_at(agent_id, minute, agenda)
        if not away:
            if "bladder_hard_relief" in applied or "bladder_night_toilet" in applied:
                self._emit_oled_hard_once(
                    ag, "bladder_oled_sent", "bladder_hard", day, minute, evs,
                )
            else:
                bladder_now = float(n.get("bladder", 80))
                if (
                    npol.is_veto("bladder", bladder_now)
                    and not ag.get("bladder_hard_relieved")
                    and not (asleep and ag.get("bladder_sleep_hold"))
                    and not asleep  # uykuda yalnız night_toilet sinyali; sürekli hard yok
                ):
                    self._emit_oled_hard_once(
                        ag, "bladder_oled_sent", "bladder_hard", day, minute, evs,
                    )
            if "hunger_hard_relief" in applied:
                self._emit_oled_hard_once(
                    ag, "hunger_oled_sent", "hunger_hard", day, minute, evs,
                )
            elif (
                npol.is_veto("hunger", float(n.get("hunger", 80)))
                and not ag.get("hunger_hard_relieved")
                and not asleep
                and not self._meal_soon(agenda, minute, ag=ag, day=day)
            ):
                self._emit_oled_hard_once(
                    ag, "hunger_oled_sent", "hunger_hard", day, minute, evs,
                )
        for o in ag.get("orders") or []:
            if o.get("status") != "kapida":
                continue
            if asleep and slm.is_life_agenda(agenda):
                continue  # kapıdaki teslimat uyanınca alınır
            kind = "FoodArrive" if o.get("kind") == "food" else "ParcelArrive"
            evs.append({
                "kind": kind,
                "order_id": o.get("id"),
                "day": day,
                "minute": minute,
            })
        n_after = ag.get("needs") or {}
        if float(n_after.get("bladder", 80)) > npol.VETO_CLEAR_ABOVE:
            ag.pop("bladder_oled_sent", None)
        if float(n_after.get("hunger", 80)) > npol.VETO_CLEAR_ABOVE:
            ag.pop("hunger_oled_sent", None)
        return evs

    def mark_oled_hard_sent(self, agent_id: str, kind: str) -> None:
        """Cihaza giden hard sinyal bir kez işaretlenir; pending tekrar basmasın."""
        ag = self.get_agent(agent_id)
        if kind == "bladder_hard":
            ag["bladder_oled_sent"] = True
        elif kind == "hunger_hard":
            ag["hunger_oled_sent"] = True

    def oled_hard_already_sent(self, agent_id: str, kind: str) -> bool:
        ag = self.get_agent(agent_id)
        if kind == "bladder_hard":
            return bool(ag.get("bladder_oled_sent"))
        if kind == "hunger_hard":
            return bool(ag.get("hunger_oled_sent"))
        return False

    def _emit_oled_hard_once(
        self, ag: dict, flag: str, kind: str, day: str, minute: int, evs: list[dict],
    ) -> None:
        if ag.get(flag):
            return
        ag[flag] = True
        evs.append({"kind": kind, "day": day, "minute": minute})

    def settle_out_costs(
        self,
        agent_id: str,
        day: str,
        agenda: dict | None,
        minute: int | None = None,
        arrived_min: int | None = None,
    ) -> list[str]:
        """Dışarı blokları: genel dışarı ücreti blok başlangıcında bir kez düşer.

        traits_boost katalog atomunda varsa needs yolunda zaten ölçeklenir; burada para SSOT.
        minute verilmezse gün sonuna kadar vadesi gelmiş bloklar işlenir.
        """
        ag = self.get_agent(agent_id)
        events: list[str] = []
        if not ag.get("alive") or not isinstance(agenda, dict):
            return events
        now_m = 1439 if minute is None else int(minute)
        settled = {
            int(x) for x in (ag.get("out_settled_blocks") or [])
            if str(ag.get("out_settled_day") or "") == day
        }
        if str(ag.get("out_settled_day") or "") != day:
            settled = set()
            ag["out_settled_blocks"] = []
            ag["out_settled_day"] = day
        for b in agenda.get("blocks") or []:
            if (ag.get("career_v2") and b.get("contract_id")) or not outp.is_out_block(b):
                continue
            try:
                start = int(b.get("start_min") or 0)
                dur = int(b.get("dur_min") or 0)
            except (TypeError, ValueError):
                continue
            if start > now_m or start in settled:
                continue
            if arrived_min is not None and start + dur <= int(arrived_min):
                continue
            place = outp.place_of_block(b)
            cost = int(outp.OUT_COST)
            prev_lived = ag.get("_lived_minute")
            ag["_lived_minute"] = start
            spent = 0
            if cost > 0 and ag["money"] >= cost:
                ag["money"] -= cost
                spent = cost
                label = place or "Dışarı"
                self._log_econ(ag, day, "out", -cost, f"disari:{label}", detail=place or "")
                events.append(f"out_spend:{place}:{cost}")
            if spent > 0:
                self._push_rich(
                    ag, "out",
                    f"Yol masrafı (−{spent} ₺)",
                    lines=[*([place] if place else []), f"Kalan bakiye: {ag['money']} ₺"],
                    room="Hol",
                    minute=start,
                    ref=f"out_spend:{day}:{start}",
                )
            if prev_lived is None:
                ag.pop("_lived_minute", None)
            else:
                ag["_lived_minute"] = prev_lived
            settled.add(start)
            ag.setdefault("out_settled_blocks", []).append(start)
        return events

    def _queue_inventory_lived(self, ag: dict, day: str) -> None:
        """Kullanım ve sıkışık satış gece yalnız niyet; mutasyon uyanık sabahta.

        Yemek siparişleri (kind=food) eşya değildir — stok/öğün yolunda kalır.
        """
        use_ids = [
            str(o.get("id") or "")
            for o in ag.get("orders") or []
            if (
                o.get("status") == "teslim"
                and str(o.get("kind") or "") != "food"
                and str(o.get("delivered_day") or day) < day
            )
        ]
        if use_ids:
            ag["_item_use_pending"] = {"day": day, "ids": use_ids}
        needs_cash = ag["debt"] >= 2000 or (ag["rent_due_in_days"] <= 1 and ag["money"] < ag["rent_amount"])
        if needs_cash:
            sellable = [
                o for o in ag.get("orders") or []
                if (
                    o.get("status") in ("teslim", "kullanıldı")
                    and str(o.get("kind") or "") != "food"
                    and int(o.get("price", 0)) >= 200
                )
            ]
            if sellable:
                target = max(sellable, key=lambda x: int(x.get("price", 0)))
                ag["_distress_sale_pending"] = {"day": day, "id": target.get("id")}

    def _apply_item_use_lived(self, ag: dict, day: str) -> int:
        pending = ag.get("_item_use_pending")
        if not isinstance(pending, dict) or pending.get("day") != day:
            return 0
        ids = set(pending.get("ids") or [])
        used = 0
        for o in ag.get("orders") or []:
            if str(o.get("id") or "") not in ids or o.get("status") != "teslim":
                continue
            if str(o.get("kind") or "") == "food":
                continue
            o["status"] = "kullanıldı"
            o["used_day"] = day
            used += 1
            ag["needs"]["fun"] = int(_clamp(ag["needs"]["fun"] + 6, 0, 100))
            self.clear_thought(ag, "ordered_item")
            self.clear_thought(ag, "item_delivered")
            self.add_thought(ag, "item_used", f"{o['item']} kullanmaya başladı", +4, days=2)
            self._push_rich(
                ag, "order",
                f"Yeni eşyasını kullanmaya başladı: {o['item']}",
                lines=[o.get("reason") or "Evde yerini aldı", "Eğlence +6"],
                room="Salon",
                ref=f"used:{o.get('id', day)}",
            )
        ag.pop("_item_use_pending", None)
        return used

    def _apply_distress_sale_lived(self, ag: dict, day: str, events: list[str]) -> int:
        pending = ag.get("_distress_sale_pending")
        if not isinstance(pending, dict) or pending.get("day") != day:
            return 0
        ag.pop("_distress_sale_pending", None)
        oid = pending.get("id")
        target = next((o for o in ag.get("orders") or [] if o.get("id") == oid), None)
        if target is None or target.get("status") not in ("teslim", "kullanıldı"):
            return 0
        if str(target.get("kind") or "") == "food":
            return 0
        resale = max(100, int(round(int(target["price"]) * 0.5)))
        target["status"] = "satıldı"
        target["sold_day"] = day
        target["resale_price"] = resale
        ag["money"] += resale
        self._log_econ(ag, day, "item_sale", resale, f"borç/kira için satıldı: {target['item']}",
                       detail=f"Alış {target['price']} ₺ → satış +{resale} ₺")
        self._push_rich(
            ag, "order",
            f"Sıkışıp eşyasını sattı: {target['item']}",
            lines=[f"Satış geliri: +{resale} ₺ (alış fiyatı {target['price']} ₺)", f"Kalan bakiye: {ag['money']} ₺"],
            ref=f"sold:{target.get('id', day)}",
        )
        self.add_thought(ag, "distress_sale", f"sıkışıp {target['item']} sattı", -6, days=2)
        events.append("distress_sale")
        self._repay_debt_if_possible(ag, day)
        return 1

    def _step_physical_health(self, ag: dict, day: str, events: list[str]) -> None:
        n = ag["needs"]
        nd = ag.get("need_day") if isinstance(ag.get("need_day"), dict) else {}
        nd_needs = nd.get("needs") if isinstance(nd.get("needs"), dict) else {}
        hunger_h = float((nd_needs.get("hunger") or {}).get("harm_hours") or 0)
        energy_h = float((nd_needs.get("energy") or {}).get("harm_hours") or 0)
        hygiene_h = float((nd_needs.get("hygiene") or {}).get("harm_hours") or 0)
        fun_h = float((nd_needs.get("fun") or {}).get("harm_hours") or 0)
        social_h = float((nd_needs.get("social") or {}).get("harm_hours") or 0)
        poor_care = int(hunger_h >= npol.HARM_HOURS_BILL) + int(hygiene_h >= npol.HARM_HOURS_BILL)
        tier = slm.tier_for(ag.get("sleep_debt_min", 0))
        if tier.illness_per_day:
            # Ağır uyku borcu hastalığı kendiliğinden besler (§13.3)
            ag["illness"] = int(_clamp(ag["illness"] + tier.illness_per_day, 0, 100))

        if poor_care > 0:
            ag["illness"] = int(_clamp(ag["illness"] + poor_care * 7, 0, 100))
            ag["health"] = int(_clamp(ag["health"] - poor_care * 4, 0, 100))
            self.add_thought(ag, "body_neglect", "kendini ihmal ediyor, halsiz", -10, days=2)
        if energy_h >= npol.HARM_HOURS_BILL:
            self.add_thought(ag, "energy_neglect", "gün boyu enerjisi tükendi, dinlenemedi", -7, days=2)
            if energy_h >= 4.0:
                ag["illness"] = int(_clamp(ag["illness"] + 3, 0, 100))
                ag["health"] = int(_clamp(ag["health"] - 2, 0, 100))
        if fun_h >= 3.0:
            self.add_thought(ag, "fun_neglect", "sıkıldı, gün tatsız geçti", -6, days=2)
        if social_h >= 3.0:
            self.add_thought(ag, "social_neglect", "kimseyle yeterince bağ kuramadı", -6, days=2)

        if ag["illness"] > 0:
            # İlaç uyanık bakım dakikasında alınır; dünkü uyanık ilaç bugünün gece yarışına yansır.
            prev_day = ""
            try:
                prev_day = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
            except Exception:
                prev_day = ""
            took_meds = ag.get("meds_day") in (day, prev_day) if prev_day else (ag.get("meds_day") == day)
            med = self._inflated(MEDICINE_COST, day)
            # Hastalık vs bağışıklık yarışı (dinlenme + ilaç belirleyici)
            # Gece yarısı enerjisi günün yorgunluğunu taşır; dinlenmişlik uykudan okunur.
            rested = n["energy"] >= 55 or (
                isinstance(ag.get("life_night"), dict)
                and tier.name == "normal" and energy_h < npol.HARM_HOURS_BILL
            )
            rest_bonus = 10 if rested else 0
            med_bonus = 18 if took_meds else 0
            cap = agem.immunity_cap(int(ag.get("age") or 30))
            ag["immunity"] = int(_clamp(ag["immunity"] + 8 + rest_bonus + med_bonus - tier.immunity_penalty, 0, cap))
            rise = 0
            if ag["immunity"] >= cap:
                ag["illness"] = max(0, ag["illness"] - 25)
                if ag["illness"] == 0:
                    ag["immunity"] = 0
                    self.add_thought(ag, "recovered", "hastalığı atlattı", +8, days=2)
            else:
                rise = max(0, 12 - (6 if took_meds else 0) - (5 if (n["energy"] >= 60 or (rested and isinstance(ag.get("life_night"), dict))) else 0))
                # 55+ bağışıklık tavanı düşük olduğu için hastalık biraz daha dirençli
                if int(ag.get("age") or 30) >= agem.IMMUNITY_SOFT_AGE:
                    rise += 1
                ag["illness"] = int(_clamp(ag["illness"] + rise, 0, 100))
                if ag["illness"] >= 40:
                    ag["health"] = max(0, ag["health"] - 6)
                    self.add_thought(ag, "illness_pain", "hasta ve bitkin hissediyor", -12, days=2)
            if (not took_meds) and ag["illness"] >= 30 and ag["money"] >= med:
                ag["_medicine_pending"] = {
                    "day": day,
                    "cost": med,
                    "illness_relief": min(6, rise) if rise > 0 else 6,
                }
        else:
            # İyi bakımda sağlık toparlanır
            if (
                hunger_h < npol.HARM_HOURS_BILL
                and hygiene_h < npol.HARM_HOURS_BILL
                and energy_h < npol.HARM_HOURS_BILL
                and tier.name == "normal"
            ):
                ag["health"] = min(100, ag["health"] + 4)

        # Yaşa bağlı sağlık gideri (§13.4) + L5 enflasyon
        cost = self._inflated(agem.daily_health_cost(int(ag.get("age") or 30)), day)
        if cost > 0 and ag["money"] >= cost:
            ag["money"] -= cost
            self._log_econ(ag, day, "age_health", -cost, "yaşa bağlı sağlık gideri")
        elif cost > 0:
            ag["health"] = max(0, ag["health"] - 2)
            self.add_thought(ag, "age_health_unpaid", "sağlık giderini karşılayamadı", -4, days=1)

        if ag["health"] <= 15:
            ag["low_health_hours"] += 24
        else:
            ag["low_health_hours"] = 0

    def reconcile_purchase(self, ag, day):
        """Teslim alınmış aynı ürün ikinci kez ücretlendirilmez."""
        goal = ag.get("life_goal") or {}
        target = goal.get("target") or {}
        item = target.get("item")
        if not item or goal.get("status") != glm.STATUS_ACTIVE or not glm.is_money_goal(goal):
            return False
        if not any(lch.same_item(item, x) for x in lch.owned_items(ag)):
            return False
        pending = ag.get("_life_goal_buy_pending") or {}
        if lch.same_item(item, pending.get("item")):
            ag.pop("_life_goal_buy_pending", None)
        if target.get("unique_id"):
            self.data.setdefault("unique_items", {}).setdefault(target["unique_id"], ag["agent_id"])
        goal.update(status=glm.STATUS_COMPLETED, progress=1.0, completed_day=day)
        goal["milestone_done"] = [True] * len(goal.get("milestones") or [])
        self._finish_goal(ag, goal, day)
        return True

    def _step_life_goal(
        self,
        ag: dict,
        day: str,
        agenda: dict | None,
        traits: dict[str, float],
        bonds: dict[str, int],
        events: list[str],
    ) -> dict:
        """L4 yaşam amacı: ilerleme, kilometre taşı, tamamlanma/kayıp (§13.6)."""
        self.reconcile_purchase(ag, day)
        goal = glm.normalize_goal(ag.get("life_goal"))
        ag["life_goal"] = goal
        out = {"status": goal.get("status"), "progress": goal.get("progress", 0.0)}
        if goal.get("status") != glm.STATUS_ACTIVE:
            return out

        career = crm.normalize_career(ag.get("career"))
        if goal["measure"] == "tier" and ag.get("career_v2"):
            contract = ag["career_v2"].get("contract")
            if not contract or goal["target"].setdefault("contract_id", contract["id"]) != contract["id"]:
                return out
        peer = str((goal.get("target") or {}).get("peer_id") or "")
        spendable = int(ag.get("money") or 0)
        if ag.get("career_v2") and glm.is_money_goal(goal) and goal["target"].get("item"):
            spendable = lch.spendable(ag)
        elif glm.is_money_goal(goal) and isinstance(ag.get("_rent_pay_pending"), dict):
            spendable = max(0, spendable - int(ag.get("rent_amount") or 0))
        ctx = {
            "agent_id": ag["agent_id"],
            "career_tier": int(career.get("tier") or 1),
            "career_xp": float(career.get("xp") or 0.0),
            "money": spendable,
            "debt": int(ag.get("debt") or 0),
            "health": int(ag.get("health") or 0),
            "bond_to_peer": int(bonds.get(peer, 0)) if peer else 0,
            "atom_minutes": glm.atom_minutes_from_agenda(agenda),
            "unique_owners": dict(self.data.get("unique_items") or {}),
        }
        res = glm.evaluate_day(goal, ctx)
        ag["life_goal"] = goal
        out.update(res)

        # Düşünceler temizlenmeden önce ekle (psikoloji gün sonunda days_left düşürür)
        ag["thoughts"] = [t for t in ag.get("thoughts", []) if t.get("id") not in ("life_purpose", "aimlessness")]
        if res.get("purpose_day") and not res.get("completed"):
            self.add_thought(ag, "life_purpose", "amacına doğru ilerliyor", glm.PURPOSE_THOUGHT_DELTA, days=1)
        if res.get("stalled"):
            self.add_thought(ag, "aimlessness", "amacında ilerleme yok", glm.STALL_THOUGHT_DELTA, days=2)
        if res.get("milestone_hit"):
            self.add_thought(
                ag, "goal_milestone", f"kilometre taşı: {res['milestone_hit']}",
                glm.MILESTONE_THOUGHT_DELTA, days=glm.MILESTONE_THOUGHT_DAYS,
            )
            ag.setdefault("_goal_events", []).append(
                {"day": day, "kind": "milestone", "title": goal.get("title"), "milestone": res["milestone_hit"]}
            )

        if res.get("lost"):
            goal["lost_day"] = day
            ag["life_goal"] = goal
            ag["goal_loss_days"] = 5
            ag["life_goal_regen_pending"] = True
            ag["depression"] = int(_clamp(ag["depression"] + glm.LOST_DEPRESSION_ADD, 0, 100))
            self.add_thought(
                ag, "goal_lost", f"amacı kayboldu: {goal.get('title', '')}",
                glm.LOST_THOUGHT_DELTA, days=glm.LOST_THOUGHT_DAYS,
            )
            ag.setdefault("_goal_events", []).append(
                {"day": day, "kind": "lost", "title": goal.get("title"), "kind_goal": goal.get("kind")}
            )
        elif res.get("completed"):
            goal["completed_day"] = day
            ag["life_goal"] = goal
            # grand_purchase: nakit düş, tekil sahiplik kaydet
            if glm.is_money_goal(goal) and (goal.get("target") or {}).get("item"):
                price = int((goal.get("target") or {}).get("price") or 0)
                uid = str((goal.get("target") or {}).get("unique_id") or "")
                item = str((goal.get("target") or {}).get("item") or goal.get("title") or "")
                spendable = int(ag["money"])
                if isinstance(ag.get("_rent_pay_pending"), dict):
                    spendable = max(0, spendable - int(ag.get("rent_amount") or 0))
                if price > 0 and spendable >= price:
                    ag["_life_goal_buy_pending"] = {
                        "day": day, "price": price, "item": item, "uid": uid,
                    }
                    if slm.is_life_agenda(agenda) or lch.is_on(ag):
                        # Bakiye yeterli olsa da satın alma, uyanıkken ödeme anında tamamlanır.
                        ag["_life_goal_buy_pending"]["goal_title"] = goal["title"]
                        goal.update(status=glm.STATUS_ACTIVE, completed_day="", progress=0.99)
                        ag["life_goal_regen_pending"] = False
                        out.update(status=glm.STATUS_ACTIVE, completed=False, progress=0.99)
                        return out
                else:
                    goal["status"] = glm.STATUS_ACTIVE
                    goal.pop("completed_day", None)
                    ag["life_goal"] = goal
                    ag["life_goal_regen_pending"] = False
                    if ag.get("completed_goals"):
                        ag["completed_goals"] = [
                            x for x in ag["completed_goals"]
                            if not (x.get("day") == day and x.get("kind") in ("grand_purchase", "money"))
                        ]
                    out["completed"] = False
                    out["status"] = glm.STATUS_ACTIVE
                    return out
            self._finish_goal(ag, goal, day)
        return out

    def _finish_goal(self, ag: dict, goal: dict, day: str) -> None:
        self.add_thought(
            ag, "goal_complete", f"amacına ulaştı: {goal.get('title', '')}",
            glm.COMPLETE_THOUGHT_DELTA, days=glm.COMPLETE_THOUGHT_DAYS,
        )
        ag.setdefault("completed_goals", []).append({
            "title": goal.get("title"),
            "kind": goal.get("kind"),
            "day": day,
            "why": goal.get("why"),
        })
        ag["completed_goals"] = ag["completed_goals"][-12:]
        ag["life_goal_regen_pending"] = True
        ag.setdefault("_goal_events", []).append(
            {"day": day, "kind": "completed", "title": goal.get("title"), "kind_goal": goal.get("kind")}
        )

    def _step_psychology(self, ag: dict, day: str, traits: dict[str, float], events: list[str]) -> bool:
        """RimWorld düşünce toplamı + ECAI 2008 asimetrik mood/depresyon + direnç modeli + L5 yavaş mood."""
        traits = pers.life_axes(traits)
        # L5: life_satisfaction EMA (mood + hedef + sosyal)
        goal = glm.normalize_goal(ag.get("life_goal"))
        goal_prog = float(goal.get("progress") or 0.0) if goal.get("status") == glm.STATUS_ACTIVE else 0.0
        social = float((ag.get("needs") or {}).get("social", 50))
        sample = ecom.satisfaction_sample(ag["mood"], goal_prog, social)
        prev_sat = float(ag.get("life_satisfaction", 55.0) or 55.0)
        ag["life_satisfaction"] = ecom.update_life_satisfaction(prev_sat, sample)

        thought_sum = sum(int(t.get("delta", 0)) for t in ag.get("thoughts", []))
        cal_today = self._calendar().get("today") or calm.day_context(day)
        winter_pen = calm.winter_mood_penalty(cal_today, float(traits.get("resilience", 0.5)))
        mood_target = _clamp(
            ecom.mood_target_with_satisfaction(thought_sum, ag["life_satisfaction"]) - winter_pen,
            0, 100,
        )

        resilience = traits["resilience"]
        diathesis = 1.0 - resilience  # kırılganlık (düşüş hızı)
        coping = 0.25 + 0.75 * resilience  # baş etme (toparlanma hızı)

        # Asimetrik mood takibi: düşüş hızlı, çıkış yavaş
        if mood_target < ag["mood"]:
            step = (ag["mood"] - mood_target) * (0.35 + 0.40 * diathesis)
            ag["mood"] = int(round(_clamp(ag["mood"] - max(2.0, step), 0, 100)))
        elif mood_target > ag["mood"]:
            step = (mood_target - ag["mood"]) * (0.18 + 0.25 * coping)
            ag["mood"] = int(round(_clamp(ag["mood"] + max(1.0, step), 0, 100)))

        # Depresyon dinamiği (0..100): uzun süreli düşük mood birikir, toparlanma yavaş
        # L4: aktif yaşam amacı birikimi yumuşatır (anlam koruyucu)
        shield = glm.depression_gain_mult(ag.get("life_goal"))
        if ag["mood"] < 35:
            severity = (35 - ag["mood"]) / 35.0
            gain = (6.0 + 14.0 * severity) * (0.6 + 0.9 * diathesis) * shield
            ag["depression"] = int(round(_clamp(ag["depression"] + gain, 0, 100)))
        elif ag["mood"] >= 55 and ag["depression"] > 0:
            decay = (3.0 + 7.0 * coping)
            # aktif hedef toparlanmayı da hafif hızlandırır
            if shield < 1.0:
                decay *= 1.15
            ag["depression"] = int(round(_clamp(ag["depression"] - decay, 0, 100)))

        # Danışmanlık uyanık bakım dakikasında; gece yalnız uygunluk niyeti.
        counsel = self._inflated(COUNSELING_COST, day)
        if ag["depression"] >= 50 and ag["money"] >= counsel + 1000 and ag["debt"] == 0:
            ag["_counseling_pending"] = {"day": day, "cost": counsel}
        ag["depression_stage"] = depression_stage(ag["depression"])

        # Düşüncelerin gün sayacını düşür
        kept = []
        for t in ag.get("thoughts", []):
            left = int(t.get("days_left", 1)) - 1
            if left > 0:
                kept.append({**t, "days_left": left})
        ag["thoughts"] = kept

        # Ağır kriz gün sayacı (AI end_life kararı için eşik)
        # L4: yakın hedef kaybı eşiği biraz düşürür (kriz tetikleyicisi)
        loss_boost = int(ag.get("goal_loss_days", 0)) > 0
        dep_gate = 70 if loss_boost else 80
        if ag["depression"] >= dep_gate and (ag["mood"] <= 20 or ag["debt"] >= 5000 or loss_boost):
            ag["severe_crisis_days"] += 1
        else:
            ag["severe_crisis_days"] = max(0, ag["severe_crisis_days"] - 1)
        eligible = self.is_crisis_eligible(ag)
        if ag.get("goal_loss_days", 0) > 0:
            ag["goal_loss_days"] = max(0, int(ag["goal_loss_days"]) - 1)
        return eligible

    @staticmethod
    def is_crisis_eligible(ag: dict) -> bool:
        loss_boost = int(ag.get("goal_loss_days", 0)) > 0
        dep_gate = 70 if loss_boost else 80
        return bool(
            ag.get("alive")
            and ag.get("depression", 0) >= dep_gate
            and ag.get("severe_crisis_days", 0) >= 3
        )

    def sync_room_from_agenda(self, agent_id: str, minute: int, agenda: dict | None,
                              catalog: dict | None) -> str | None:
        """Ajandadan türetilen oda + presence world'a yazılır (canlı ajan).

        Dışarıdayken current_room dokunulmaz (son ev odası kalır); presence=away.
        Eve dönünce presence=home. Oda türetilemezse (boşluk) odaya dokunmaz.
        """
        ag = self.get_agent(agent_id)
        if not ag.get("alive"):
            return None
        import agenda_model as agm
        pres = agm.resolve_presence(agenda, minute)
        ag["presence"] = pres["presence"]
        ag["away_place"] = pres["away_place"]
        if pres["presence"] == "away":
            # OLED kapı sahnesi için Hol; oda SSOT evde kalır
            return None
        room = room_for_minute(agenda, minute, catalog)
        if room in VALID_ROOMS:
            ag["current_room"] = room
            return room
        return None

    @staticmethod
    def _block_context_at(agenda: dict | None, minute: int) -> tuple[str, list[str], int | None]:
        """(intent, atoms, block_start_min) — dakika hangi blokta; yoksa ("", [], None)."""
        for b in (agenda or {}).get("blocks") or []:
            try:
                s = int(b.get("start_min", -1))
                d = int(b.get("dur_min", 0))
            except (TypeError, ValueError):
                continue
            if s <= minute < s + d:
                intent = str(b.get("intent") or "").lower()
                atoms = [str(a).lower() for a in (b.get("atoms") or [])]
                return intent, atoms, s
        return "", [], None

    @staticmethod
    def _segment_end(agenda: dict | None, t: int, until: int, continuity_win: dict | None = None) -> int:
        """[t, until) içinde bir sonraki politika sınırı; yoksa until.

        Blok start/end + gece/gündüz (sleep_window veya son yaşanan gece) — uzun boşlukta
        tüm aralığı tek 'uyku' dilimi saymamak için.
        """
        best = until
        for b in (agenda or {}).get("blocks") or []:
            try:
                s = int(b.get("start_min", -1))
                d = int(b.get("dur_min", 0))
            except (TypeError, ValueError):
                continue
            e = s + d
            if t < s < best:
                best = s
            if t < e < best:
                best = e
        win = slm.sleep_window(agenda) if agenda else None
        if win is None and isinstance(continuity_win, dict):
            win = continuity_win
        cuts: list[int] = []
        if win and win.get("morning_only"):
            cuts.append(int(win.get("wake") or 0))
        elif win:
            cuts.extend([int(win.get("bedtime") or 0), int(win.get("wake") or 0)])
        for c in cuts:
            if t < c < best:
                best = c
        return best

    def _ensure_meal_session(self, ag: dict, day: str | None, block_start: int | None,
                             intent: str, atoms: list[str]) -> bool:
        """Öğün oturumu SSOT: doyurma yalnız meal_fed_credit / fed bayrağı.

        Stok burada okunmaz/düşülmez — tek yazar `consume_or_order_meal` / hard relief.
        `meal_fed_day` yalnız journal; rate kapısı değil.
        """
        is_meal = agm.is_meal_block({"intent": intent, "atoms": atoms})
        if not is_meal or block_start is None or not day:
            return False
        sid = f"{day}:{int(block_start)}"
        if ag.get("meal_session_id") != sid:
            ag["meal_session_id"] = sid
            ag["meal_session_fed"] = False
            ag.pop("meal_session_stock_peek", None)
        # Restart: progress fed yazdı ama world.save kaçırdıysa last_fed ile kurtar
        if not ag.get("meal_session_fed") and ag.get("meal_last_fed_session") == sid:
            ag["meal_session_fed"] = True
        if not ag.get("meal_session_fed"):
            credit = int(ag.get("meal_fed_credit") or 0)
            if credit > 0:
                ag["meal_fed_credit"] = credit - 1
                ag["meal_session_fed"] = True
                ag["meal_last_fed_session"] = sid
        return bool(ag.get("meal_session_fed"))

    def integrate_needs(
        self,
        agent_id: str,
        day: str,
        from_min: int,
        to_min: int,
        agenda: dict | None,
        traits: dict | None = None,
        catalog: dict | None = None,
    ) -> None:
        """Canlı ihtiyaç SSOT: [from_min, to_min) aralığını blok sınırlarında parçala ve uygula.

        Gün sınırı çağıranın işi (önce prev_day→1440, sonra 0→minute). Uzun aralık
        INTEGRATE_CHUNK_MAX dilimlerinde işlenir; sessiz atma yok.
        """
        if to_min <= from_min:
            return
        t0 = max(0, int(from_min))
        t1 = min(1440, int(to_min))
        if t1 <= t0:
            return
        ag = self.get_agent(agent_id)
        continuity_win = None
        if not agenda and isinstance(ag.get("_continuity_win"), dict):
            continuity_win = ag.get("_continuity_win")
        while t0 < t1:
            chunk_end = min(t1, t0 + INTEGRATE_CHUNK_MAX)
            t = t0
            while t < chunk_end:
                end = self._segment_end(agenda, t, chunk_end, continuity_win=continuity_win)
                if end <= t:
                    end = chunk_end
                self._apply_needs_segment(
                    agent_id, day, t, end, agenda, traits=traits, catalog=catalog
                )
                t = end
            t0 = chunk_end

    def step_minute_needs(self, agent_id: str, minute: int, agenda: dict | None,
                          delta_min: int, traits: dict | None = None, catalog: dict | None = None,
                          day: str | None = None) -> None:
        """Geriye uyum: minute−delta → minute entegrasyonu (aynı gün). Tercihen integrate_needs."""
        if delta_min <= 0:
            return
        ag = self.get_agent(agent_id)
        day_s = day or ag.get("last_sim_day") or "2026-01-01"
        end = int(minute)
        start = end - int(delta_min)
        if start < 0:
            start = 0
        self.integrate_needs(agent_id, str(day_s), start, end, agenda, traits=traits, catalog=catalog)

    def _apply_needs_segment(
        self,
        agent_id: str,
        day: str,
        from_min: int,
        to_min: int,
        agenda: dict | None,
        traits: dict | None = None,
        catalog: dict | None = None,
    ) -> None:
        """Tek homojen dilim (aynı intent). NeedPolicy: asleep vs awake."""
        delta_min = int(to_min) - int(from_min)
        if delta_min <= 0:
            return
        ag = self.get_agent(agent_id)
        if not ag.get("alive"):
            return
        needs = ag.get("needs")
        if not isinstance(needs, dict):
            return
        # Dilimin ortası / başı: blok bağlamı başlangıç dakikasına göre
        minute = int(from_min)
        intent, atoms, block_start = self._block_context_at(agenda, minute)
        rates = {
            "hunger": -0.07,
            "energy": ENERGY_AWAKE,
            "hygiene": -0.025,
            "fun": -0.04,
            "social": -0.028,
            "bladder": -0.06,
        }
        is_night = False
        if not intent and slm.is_life_agenda(agenda):
            is_night = slm.life_asleep(agenda, minute)
        elif not intent:
            win = slm.sleep_window(agenda) if agenda else None
            if win is None:
                win = ag.get("_continuity_win") if isinstance(ag.get("_continuity_win"), dict) else None
            if win and win.get("morning_only"):
                is_night = int(minute) < int(win.get("wake") or 0)
            else:
                is_night = slm.in_night_window(minute, win) if win else False
        asleep = intent == "sleep" or "uyu" in atoms or is_night
        ag["_needs_asleep"] = bool(asleep)

        # Öğün oturumu yalnız öğün diliminde açık kalır. Blok bitince kapanır; yoksa
        # sonraki öğün için ödenen yemek ESKİ oturumu fed işaretler (yeni oturum aç kalır)
        # ve bayat fed bayrağı parasız ajanı "doyurulabilir" gösterir.
        if ag.get("meal_session_id") and (
            asleep or not agm.is_meal_block({"intent": intent, "atoms": atoms})
        ):
            ag.pop("meal_session_id", None)
            ag["meal_session_fed"] = False
            ag.pop("meal_session_stock_peek", None)

        offset = minute - int(block_start) if block_start is not None else 0
        block = agm.block_at_minute(agenda, minute) if block_start is not None else None
        working = agm.is_work_block(block, agenda) if block is not None else False
        if asleep:
            debt = int(ag.get("sleep_debt_min") or 0)
            e_gain = 0.20 if debt < 120 else (0.16 if debt < 400 else 0.12)
            # Enerji SSOT: provisional target tavanı (kör +0.20 → 100 yok)
            target = int(slm.energy_target(debt, 0, 0))
            cur_e = float(needs.get("energy", 70))
            gap = max(0.0, float(target) - cur_e)
            eff = 0.0 if gap <= 0 else min(e_gain, gap / float(delta_min))
            rates.update({
                "energy": eff,
                "hunger": -0.035,
                "bladder": -0.025,
                "hygiene": -0.01,
                "fun": 0.0,
                "social": -0.008,
            })
        elif agm.is_meal_block({"intent": intent, "atoms": atoms}):
            can_eat = self._ensure_meal_session(ag, day, block_start, intent, atoms)
            if can_eat:
                rates.update({"hunger": +0.75, "energy": ENERGY_LIGHT, "bladder": -0.08, "fun": +0.05})
                if slm.is_life_agenda(agenda):
                    fed_from = ag.get("life_meal_from")
                    fed_from = int(fed_from) if isinstance(fed_from, int) and fed_from >= int(block_start) else int(block_start)
                    span = max(0, min(delta_min, int(LIFE_MEAL_GAIN / 0.75) - (minute - fed_from)))
                    rates["hunger"] = 0.75 * span / float(delta_min)
            else:
                rates.update({"hunger": -0.06, "energy": -0.04, "bladder": -0.05, "fun": -0.04})
        elif intent in ("nap", "kestir", "sekerleme") or "kestir" in atoms:
            rates.update({"energy": _limited_gain(ENERGY_NAP, NAP_GAIN_MIN, offset, delta_min), "hunger": -0.03, "bladder": -0.04, "fun": +0.02, "social": -0.02})
        elif "tuvalet" in atoms:
            # Aynı banyo bloğunda tuvalet + duş/yika birlikte yazılabilir; hijyen gölgelenmesin
            if "dus" in atoms or intent == "dus":
                rates.update({"bladder": +1.6, "hygiene": +1.4, "energy": ENERGY_LIGHT})
            elif any(a in atoms for a in ("yika", "dis_fircala", "cilt_bakim", "tirnak_kes")):
                rates.update({"bladder": +1.6, "hygiene": +0.75, "energy": ENERGY_LIGHT})
            else:
                rates.update({"bladder": +1.6, "hygiene": +0.15, "energy": ENERGY_LIGHT})
        elif "dus" in atoms or intent == "dus":
            rates.update({"hygiene": +1.4, "bladder": +0.2, "energy": ENERGY_LIGHT})
        elif (intent == "out" or (outp.OUT_ATOM_IDS & set(atoms))) and not (working and block.get("contract_id")):
            rates.update({"hunger": -0.06, "bladder": -0.055, "hygiene": -0.02})
            rates.update(outp.OUT_RATES)
            rates["energy"] = ENERGY_OUT
        elif working and slm.is_life_agenda(agenda):
            rates.update({"energy": ENERGY_WORK, "hunger": -0.08, "fun": -0.05, "bladder": -0.065})
        elif intent in ("sosyal", "social", "gece_sohbeti", "chat") or (
            (agm.SOCIAL_ATOMS - outp.OUT_ATOM_IDS) & set(atoms)
        ):
            # activity_of ile hizalı: scroll dahil; giyin accent sosyal oranı ezmesin
            rates.update({"social": +0.68, "fun": +0.25, "energy": ENERGY_AWAKE})
        elif (
            any(a in atoms for a in ("yika", "giyin", "dis_fircala", "cilt_bakim", "tirnak_kes"))
            or intent in ("uyanma", "temizlik", "banyo", "bakim")
        ):
            rates.update({"hygiene": +0.75, "bladder": +0.3, "energy": ENERGY_LIGHT})
        elif (
            intent in ("dinlenme", "rest", "eglence", "fun", "hobi", "hobby", "leisure", "surf")
            or any(a in atoms for a in ("muzik", "yatakta_muzik", "dizi", "kitap", "yatakta_oku", "dinlen"))
            or (
                catalog
                and any(str((catalog.get(a) or {}).get("tod") or "") == "Fun" for a in atoms)
            )
        ):
            rates.update({"fun": +0.35, "energy": ENERGY_AWAKE})
            aset = set(atoms)
            if working:
                rates["energy"] = ENERGY_WORK
            elif EXERCISE_ATOMS & aset or intent in EXERCISE_INTENTS:
                rates["energy"] = ENERGY_EXERCISE
            elif (REST_ATOMS & aset and not (CALM_ATOMS & aset)) or (intent in REST_INTENTS and not (CALM_ATOMS & aset)):
                rates["energy"] = _limited_gain(ENERGY_REST, REST_GAIN_MIN, offset, delta_min)
            elif CALM_ATOMS & aset:
                rates["energy"] = ENERGY_CALM
        elif agm.is_work_intent(intent) or intent == "ders":
            rates.update({"energy": ENERGY_WORK, "hunger": -0.08, "fun": -0.05, "bladder": -0.065})
        elif EXERCISE_ATOMS & set(atoms) or intent in EXERCISE_INTENTS:
            rates["energy"] = ENERGY_EXERCISE
        elif REST_ATOMS & set(atoms) or intent in REST_INTENTS:
            rates["energy"] = _limited_gain(ENERGY_REST, REST_GAIN_MIN, offset, delta_min)

        passions = [str(p).strip() for p in (ag.get("passions") or []) if str(p).strip()]
        sat = ag.setdefault("passion_sat", {})
        for k, m in pers.need_decay_multipliers(traits).items():
            if rates.get(k, 0.0) < 0:
                rates[k] = rates[k] * m
        starved = any(float(sat.get(p, 60.0)) < pers.PASSION_STARVED_BELOW for p in passions)
        if starved and not asleep and rates.get("fun", 0.0) < 0:
            rates["fun"] *= 1.25
        boost = self._block_boost_factor(atoms, catalog, traits)
        if boost != 1.0 and not asleep:
            for k, v in rates.items():
                if v > 0:
                    rates[k] = v * boost
        met = pers.passions_met_by(atoms, passions=passions, catalog=catalog)
        if block and block.get("interest") in passions and not working:
            met = [block["interest"]]
        if met and not asleep:
            rates["fun"] = rates.get("fun", 0.0) + 0.15 * len(met)
        if not asleep and (intent == "out" or (outp.OUT_ATOM_IDS & set(atoms))):
            boost_keys = list(outp.OUT_TRAITS_BOOST)
            if boost_keys and traits:
                fac = pers.atom_boost_factor(boost_keys, traits)
                if fac != 1.0:
                    for k, v in list(rates.items()):
                        if v > 0:
                            rates[k] = v * fac
        if ag.get("career_v2") and not asleep:
            if working:
                rates["fun"] = min(-0.055, rates["fun"])
            if rates["social"] > 0:
                rates["social"] *= min(1, max(0, 100 - needs.get("social", 50)) / 45)
        if rates["fun"] > 0 and slm.is_life_agenda(agenda):
            # Aynı etkinliğin ilk dakikaları daha keyifli. Doygunlukta artış yavaşlar.
            limit = 0.20 if met else 0.16
            gain = min(limit, rates["fun"])
            # Aynı süreyi tek seferde ya da dakika dakika işlemek aynı sonucu verir.
            start = max(0, offset)
            span = min(delta_min, max(0, 90 - start))
            weighted = delta_min * 0.25 + 0.75 * span * (1 - (start + span / 2) / 90)
            rates["fun"] = gain * weighted / delta_min
            if ag.get("career_v2"):
                rates["fun"] *= min(1, max(0, 100 - needs.get("fun", 50)) / 45)
        if asleep:
            for k in list(rates.keys()):
                if k != "energy" and rates[k] > 0:
                    rates[k] = 0.0

        start_needs = {k: float(needs.get(k, 70)) + float((ag.get("_needs_frac") or {}).get(k, 0.0))
                       for k in npol.NEED_KEYS}
        frac = ag.setdefault("_needs_frac", {})
        for k, rate in rates.items():
            cur = float(needs.get(k, 70)) + float(frac.get(k, 0.0)) + rate * delta_min
            if asleep and k == "energy" and rate > 0:
                # Yalnız yükselişi hedefe tavanla; üstündeyken rate=0 iken hedefe uçurma
                target = float(slm.energy_target(int(ag.get("sleep_debt_min") or 0), 0, 0))
                cur = min(cur, target)
            cur = max(0.0, min(100.0, cur))
            if k == "fun" and rate > 0 and slm.is_life_agenda(agenda):
                # 85 üzerinde her puan için daha fazla zaman gerekir.
                old = start_needs[k]
                gain = rate * delta_min
                full = min(gain, max(0, 85 - old))
                cur = min(100, old + full + (gain - full) * 0.25)
            iv = int(cur)
            needs[k] = iv
            frac[k] = round(cur - iv, 4)

        if not asleep:
            for p in passions:
                cur = float(sat.get(p, 60.0))
                if p in met:
                    cur += 0.2 * delta_min
                else:
                    cur -= 0.008 * delta_min
                sat[p] = round(_clamp(cur, 0.0, 100.0), 2)

        self._accumulate_neglect_rates(ag, day, start_needs, rates, delta_min)

    @staticmethod
    def _block_boost_factor(atoms: list[str], catalog: dict | None, traits: dict | None) -> float:
        """Aktif atomların katalog traits_boost çarpanlarının ortalaması (boş/etiketsizse 1.0)."""
        if not catalog or not atoms:
            return 1.0
        facs = []
        for a in atoms:
            row = catalog.get(a) or {}
            if row.get("traits_boost"):
                facs.append(pers.atom_boost_factor(row.get("traits_boost"), traits))
        return round(sum(facs) / len(facs), 3) if facs else 1.0

    # --- İhtiyaç trendi (web: yön oku + "son N dk" farkı). Değerler yüksek = iyi. ---
    NEEDS_TREND_KEYS = ("hunger", "energy", "hygiene", "fun", "social", "bladder")
    NEEDS_SNAP_BUCKET_MIN = 15
    NEEDS_SNAP_KEEP = 48  # 15 dk kovası × 48 ≈ 12 oyun saati

    def record_needs_snapshot(self, day: str, minute: int) -> int:
        """Canlı ajanların ihtiyaçlarını 15 dk kovasında saklar (trend tabanı). Dönen: yazılan ajan sayısı."""
        bucket = int(minute) // self.NEEDS_SNAP_BUCKET_MIN
        written = 0
        for ag in self.data.get("agents", {}).values():
            if not ag.get("alive"):
                continue
            needs = ag.get("needs")
            if not isinstance(needs, dict):
                continue
            hist = ag.setdefault("needs_hist", [])
            if hist and hist[-1].get("d") == day and int(hist[-1].get("m", -1)) // self.NEEDS_SNAP_BUCKET_MIN == bucket:
                continue
            hist.append({
                "d": day,
                "m": int(minute),
                "n": {k: int(needs.get(k, 0) or 0) for k in self.NEEDS_TREND_KEYS},
            })
            del hist[:-self.NEEDS_SNAP_KEEP]
            written += 1
        return written

    def _asleep_since_abs(self, day: str, minute: int, agenda: dict | None) -> int | None:
        """Şu an uykudaysa yatışın absolute dakikası; değilse None."""
        if slm.is_life_agenda(agenda):
            run = slm.life_run_at(agenda, minute)
            base = _abs_min(day, 0)
            if run is None or base is None:
                return None
            return base + slm.run_start(agenda, run)
        intent, atoms, block_start = self._block_context_at(agenda, minute)
        asleep = intent == "sleep" or "uyu" in atoms
        win = slm.sleep_window(agenda) if agenda else None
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
        if minute >= bedtime:
            return _abs_min(day, bedtime)
        try:
            prev = date.fromisoformat(day).toordinal() - 1
            prev_day = date.fromordinal(prev).isoformat()
        except ValueError:
            return _abs_min(day, 0)
        return _abs_min(prev_day, bedtime)

    def needs_delta(
        self,
        agent_id: str,
        day: str,
        minute: int,
        window_min: int = 60,
        agenda: dict | None = None,
    ) -> dict | None:
        """Son ~window_min dakikadaki ihtiyaç farkı. Uykudayken taban yatıştan eskiye gitmez.

        Taban: şimdiden en az window_min önceki (ve uyku başladıysa ≥ yatış) en yeni görüntü.
        """
        ag = self.data.get("agents", {}).get(agent_id) or {}
        needs = ag.get("needs")
        hist = ag.get("needs_hist") or []
        now_abs = _abs_min(day, minute)
        if not isinstance(needs, dict) or not hist or now_abs is None:
            return None
        floor_abs = self._asleep_since_abs(day, minute, agenda) if agenda is not None else None
        if floor_abs is None and ag.get("_needs_asleep"):
            # Agenda yok ama integrate uyku demiş — tabanı agresif kısma: son 15 dk
            floor_abs = now_abs - min(window_min, 15)
        rows = []
        for h in hist:
            t = _abs_min(h.get("d"), h.get("m"))
            if t is not None and t < now_abs:
                if floor_abs is not None and t < floor_abs:
                    continue
                rows.append((t, h))
        if not rows:
            return None
        rows.sort(key=lambda x: x[0])
        base = None
        for t, h in rows:
            if now_abs - t >= window_min:
                base = (t, h)
        if base is None:
            t, h = rows[0]
            if now_abs - t < 10 and floor_abs is None:
                return None
            if now_abs - t < 1:
                return None
            base = (t, h)
        t, h = base
        old = h.get("n") or {}
        delta = {
            k: int(needs.get(k, 0) or 0) - int(old.get(k, 0) or 0)
            for k in self.NEEDS_TREND_KEYS
        }
        return {"window_min": int(now_abs - t), "delta": delta}

    def _apply_value_event(self, ag: dict, event: str) -> None:
        """Değer çelişkisi → thought (cast.values dünya ajanına yansımış olmalı)."""
        for tid, label, delta in pers.value_conflict_thoughts(ag.get("values"), event):
            self.add_thought(ag, tid, label, delta, days=2)

    def _queue_lived_day(self, ag: dict, day: str, *, first_life_day: bool = False) -> None:
        ag["_lived"] = {
            "day": day,
            "done": [],
            "first_life": bool(first_life_day),
        }

    def lived_wake_minute(
        self, ag: dict, day: str, agenda: dict | None, traits: dict | None = None,
    ) -> int:
        if isinstance(agenda, dict):
            wake = slm.first_awake_min(agenda)
            if wake is not None:
                return int(wake)
            tail = slm.trailing_sleep(agenda) if slm.is_life_agenda(agenda) else None
            if tail is not None:
                return int(min(1439, tail["end"]))
            win = slm.sleep_window(agenda)
            if win:
                return int(win["wake"])
        win = ag.get("_continuity_win") if isinstance(ag.get("_continuity_win"), dict) else None
        if win and win.get("wake") is not None:
            return int(win["wake"])
        facets = pers.normalize_traits(traits)
        prefs = slm.rhythm_prefs(
            chronotype=float(facets.get("chronotype", 0.5)),
            orderliness=float(facets.get("orderliness", 0.5)),
            day=day,
            age=int(ag.get("age") or 0),
        )
        return int(prefs["wake_pref_min"])

    def _first_block_start(
        self,
        agenda: dict | None,
        catalog: dict | None,
        *,
        after: int,
        activities: set[str] | None = None,
        atoms_any: set[str] | None = None,
        evening: bool = False,
    ) -> int | None:
        if not isinstance(agenda, dict):
            return None
        import agenda_model as agm
        found: list[int] = []
        for b in agenda.get("blocks") or []:
            try:
                start = int(b.get("start_min") or -1)
            except (TypeError, ValueError):
                continue
            if start < after:
                continue
            act = agm.activity_of(b, catalog)
            if act in ("sleep", "nap"):
                continue
            atoms = {str(a).lower() for a in (b.get("atoms") or [])}
            ok = False
            if activities and act in activities:
                ok = True
            if atoms_any and atoms & atoms_any:
                ok = True
            if not activities and not atoms_any:
                ok = act not in ("work", "out")
            if ok:
                found.append(start)
        if not found:
            return None
        if evening:
            eve = [m for m in found if m >= 1080]
            if eve:
                return min(eve)
        return min(found)

    def lived_due_minutes(
        self,
        ag: dict,
        day: str,
        agenda: dict | None,
        traits: dict | None = None,
        catalog: dict | None = None,
    ) -> dict[str, int]:
        wake = self.lived_wake_minute(ag, day, agenda, traits)
        home = self._first_block_start(
            agenda, catalog, after=wake, activities={"leisure", "meal", "bath", "rest"},
        )
        leisure = self._first_block_start(
            agenda, catalog, after=wake, activities={"leisure"}, evening=True,
        )
        shop = self._first_block_start(
            agenda, catalog, after=wake, activities={"leisure"},
            atoms_any={"pc_surf", "urun_incele", "scroll"},
        )
        care = self._first_block_start(
            agenda, catalog, after=wake, activities={"bath"},
        )
        eczane = None
        if isinstance(agenda, dict):
            for b in agenda.get("blocks") or []:
                if outp.is_out_block(b) and outp.place_of_block(b) == "eczane":
                    try:
                        eczane = int(b.get("start_min") or 0)
                    except (TypeError, ValueError):
                        eczane = None
                    break
        pet_due = home if home is not None else wake
        impulse_due = leisure if leisure is not None else wake
        shop_due = shop if shop is not None else (home if home is not None else wake)
        med_due = eczane if eczane is not None else (care if care is not None else wake)
        work_due = wake
        aid = str(ag.get("agent_id") or "")

        def awake_due(due: int) -> int:
            due = int(due)
            if not aid or not self.agent_asleep_at(aid, due, agenda):
                return due
            for m in range(due, 1440):
                if not self.agent_asleep_at(aid, m, agenda):
                    return m
            return due

        if isinstance(agenda, dict):
            import agenda_model as agm
            ends = []
            for b in agenda.get("blocks") or []:
                intent_l = str(b.get("intent", "")).lower()
                is_work = agm.is_work_intent(intent_l) or any(
                    a in ("ders", "mail") for a in (b.get("atoms") or [])
                )
                if is_work:
                    try:
                        ends.append(int(b.get("start_min") or 0) + int(b.get("dur_min") or 0))
                    except (TypeError, ValueError):
                        pass
            if ends:
                # Blok bitiş dakikası sonraki bloğun/uykunun başlangıcıdır; son iş dakikasında öde.
                work_due = max(0, max(ends) - 1)
            else:
                # Yaşam parçası: iş henüz yazılmadıysa ücreti sabah kilitleme.
                work_due = 1439
        raw = {
            "wake": wake,
            "rent": wake,
            "pet": pet_due,
            "impulse": impulse_due,
            "shop": shop_due,
            "savings": shop_due,
            "invest": shop_due,
            "medicine": med_due,
            "counsel": care if care is not None else wake,
            "item_use": wake,
            "distress": wake,
            "goal_buy": shop_due,
            "income": work_due,
        }
        return {k: awake_due(v) for k, v in raw.items()}

    def _lived_done(self, ag: dict, day: str) -> set[str]:
        lived = ag.get("_lived") if isinstance(ag.get("_lived"), dict) else {}
        if lived.get("day") != day:
            return set()
        return {str(x) for x in (lived.get("done") or [])}

    def _mark_lived(self, ag: dict, day: str, key: str) -> None:
        lived = ag.setdefault("_lived", {"day": day, "done": [], "first_life": False})
        if lived.get("day") != day:
            lived["day"] = day
            lived["done"] = []
        done = list(lived.get("done") or [])
        if key not in done:
            done.append(key)
        lived["done"] = done

    def _apply_medicine_lived(self, ag: dict, day: str) -> None:
        pending = ag.get("_medicine_pending")
        if not isinstance(pending, dict) or pending.get("day") != day:
            return
        cost = int(pending.get("cost") or 0)
        relief = int(pending.get("illness_relief") if pending.get("illness_relief") is not None else 6)
        ag.pop("_medicine_pending", None)
        if cost <= 0 or ag["illness"] < 30 or ag["money"] < cost or ag.get("meds_day") == day:
            return
        ag["money"] -= cost
        ag["meds_day"] = day
        cap = agem.immunity_cap(int(ag.get("age") or 30))
        ag["immunity"] = int(_clamp(int(ag.get("immunity") or 0) + 18, 0, cap))
        if relief > 0:
            ag["illness"] = max(0, int(ag["illness"]) - relief)
        if ag["immunity"] >= cap and ag["illness"] > 0:
            ag["illness"] = max(0, int(ag["illness"]) - 25)
            if ag["illness"] == 0:
                ag["immunity"] = 0
                self.add_thought(ag, "recovered", "hastalığı atlattı", +8, days=2)
        self._log_econ(ag, day, "medicine", -cost, "eczane / ilaç",
                       detail=f"Hastalık seviyesi {ag['illness']}/100")
        self._push_rich(
            ag, "health",
            f"Eczaneden ilaç aldı (−{cost} ₺)",
            lines=[f"Hastalık seviyesi: {ag['illness']}/100 · bağışıklık desteği +18"],
            ref=f"med:{day}",
        )

    def _apply_counseling_lived(self, ag: dict, day: str) -> None:
        pending = ag.get("_counseling_pending")
        if not isinstance(pending, dict) or pending.get("day") != day:
            return
        cost = int(pending.get("cost") or 0)
        ag.pop("_counseling_pending", None)
        if cost <= 0 or ag["depression"] < 50 or ag["money"] < cost + 1000 or ag["debt"] != 0:
            return
        ag["money"] -= cost
        ag["depression"] = max(0, ag["depression"] - 14)
        ag["depression_stage"] = depression_stage(ag["depression"])
        self.add_thought(ag, "counseling", "destek/danışmanlık aldı", +12, days=3)
        self._log_econ(ag, day, "counseling", -cost, "psikolojik destek",
                       detail=f"Depresyon {ag['depression']}/100")
        self._push_rich(
            ag, "health",
            f"Psikolojik destek / danışmanlık aldı (−{cost} ₺)",
            lines=[f"Depresyon −14 · güncel seviye {ag['depression']}/100"],
            ref=f"counsel:{day}",
        )

    def _apply_life_goal_buy_lived(self, ag: dict, day: str) -> None:
        if self.reconcile_purchase(ag, day):
            return
        pending = ag.get("_life_goal_buy_pending")
        if not isinstance(pending, dict) or pending.get("day") != day:
            return
        price = int(pending.get("price") or 0)
        item = str(pending.get("item") or "")
        uid = str(pending.get("uid") or "")
        ag.pop("_life_goal_buy_pending", None)
        goal = ag.get("life_goal") or {}
        deferred = pending.get("goal_title")
        if deferred and (goal.get("status") != glm.STATUS_ACTIVE or goal.get("title") != deferred
                         or (goal.get("target") or {}).get("item") != item):
            return
        owner = (self.data.get("unique_items") or {}).get(uid) if uid else None
        available = lch.spendable(ag) if ag.get("career_v2") else ag["money"]
        if price <= 0 or available < price or (owner and owner != ag["agent_id"]):
            if deferred:
                goal["progress"] = min(0.99, available / max(price, 1))
            return
        ag["money"] -= price
        if deferred:
            goal.update(status=glm.STATUS_COMPLETED, progress=1.0, completed_day=day)
            self._finish_goal(ag, goal, day)
        self._log_econ(ag, day, "life_goal_purchase", -price, f"yaşam amacı: {item}")
        if lch.is_on(ag):
            lch.remember_item(ag, {"item": item})
        self._push_rich(
            ag, "goal",
            f"Yaşam amacı için {item} aldı",
            lines=[f"−{price} ₺"],
            ref=f"goal_buy:{day}",
        )
        if uid:
            self.data.setdefault("unique_items", {})[uid] = ag["agent_id"]

    def _apply_pending_shop_lived(self, ag: dict, day: str) -> dict | None:
        pending = ag.get("_pending_shop")
        if not isinstance(pending, dict) or pending.get("day") != day:
            return None
        res = self.place_order(
            ag["agent_id"], day,
            str(pending.get("shop") or ""),
            str(pending.get("item") or ""),
            int(pending.get("price") or 0),
            str(pending.get("reason") or ""),
        )
        if res.get("status") == "ordered":
            ag.pop("_pending_shop", None)
            order = res.get("order") or {}
            self._push_rich(
                ag, "order",
                str(order.get("item") or pending.get("item") or "sipariş"),
                lines=[
                    f"Mağaza: {order.get('shop', '—')} · Tutar: {order.get('price', 0)} ₺",
                    *([str(order.get("reason"))] if order.get("reason") else []),
                ],
                ref=f"order_placed:{order.get('id', day)}",
            )
        return res

    def pay_rent_without_agenda(self, agent_id: str, day: str, minute: int) -> bool:
        """Plan yokken yalnız kira: uyanık olma şartı yok."""
        ag = self.get_agent(agent_id)
        pending = ag.get("_rent_pay_pending")
        if not isinstance(pending, dict) or pending.get("day") != day:
            return False
        ag["_lived_minute"] = int(minute)
        paid = self._pay_rent_lived(ag, day)
        ag.pop("_lived_minute", None)
        if paid or not ag.get("_rent_pay_pending"):
            self._mark_lived(ag, day, "rent")
        return bool(paid)

    def thaw_wait_day(self, agent_id: str, day: str, traits: dict | None = None,
                      minute: int | None = None) -> None:
        """Günün ilk planı gelince bekletilen yatırım ve sağlık hesabını bir kez uygular."""
        ag = self.get_agent(agent_id)
        if ag.get("_wait_thaw_day") != day:
            return
        ag.pop("_wait_thaw_day", None)
        if not ag.get("alive"):
            return
        t = pers.life_axes(pers.normalize_traits(traits))
        rng = _rng_for(f"{day}|{agent_id}|world")
        events: list[str] = []
        prev_lived = ag.get("_lived_minute")
        if minute is not None:
            ag["_lived_minute"] = int(minute)
        try:
            self._step_investment(ag, day, t, rng, events)
            self._step_physical_health(ag, day, events)
        finally:
            if prev_lived is None:
                ag.pop("_lived_minute", None)
            else:
                ag["_lived_minute"] = prev_lived
        ag["vitality"] = self._compute_vitality(ag)
        lived = ag.get("_lived") if isinstance(ag.get("_lived"), dict) else None
        if lived and lived.get("day") == day:
            reopen = {
                key for key, pend in (("medicine", "_medicine_pending"), ("invest", "_invest_deposit_pending"))
                if isinstance(ag.get(pend), dict) and ag[pend].get("day") == day
            }
            lived["done"] = [k for k in (lived.get("done") or []) if k not in reopen]

    def _lived_wait_rent_only(
        self, ag: dict, day: str, minute: int, traits: dict | None = None,
    ) -> dict:
        """Plan yokken kira, evcil, ilaç ve kapı teslimi sürer; yeni sipariş/yatırım yok."""
        out: dict = {"applied": [], "shop": None, "events": []}
        lived = ag.get("_lived") if isinstance(ag.get("_lived"), dict) else None
        if not lived or lived.get("day") != day:
            if self.pay_rent_without_agenda(ag["agent_id"], day, minute):
                out["applied"].append("rent")
            return out
        win = ag.get("_continuity_win") if isinstance(ag.get("_continuity_win"), dict) else None
        wake = int((win or {}).get("wake") or 0)
        asleep_now = self.agent_asleep_at(ag["agent_id"], minute, None)
        if asleep_now or minute < wake:
            return out
        if self.pay_rent_without_agenda(ag["agent_id"], day, minute):
            out["applied"].append("rent")
        self.advance_orders_to_door(ag["agent_id"], day, minute)
        away = (ag.get("presence") or "home") == "away"
        if not away:
            def _ready_take(order: dict) -> bool:
                if order.get("status") != "kapida":
                    return False
                arr_day = str(order.get("arrived_day") or day)
                if arr_day < day:
                    return True
                if arr_day > day:
                    return False
                if order.get("arrived_min") is None:
                    return True
                if isinstance(order.get("life_meal"), dict):
                    return int(minute) >= int(order.get("arrived_min") or 0)
                return int(minute) > int(order.get("arrived_min") or 0)

            take_food = any(
                str(o.get("kind") or "") == "food" and _ready_take(o)
                for o in (ag.get("orders") or [])
            )
            take_parcel = any(
                str(o.get("kind") or "") != "food" and _ready_take(o)
                for o in (ag.get("orders") or [])
            )
            if take_food or take_parcel:
                taken = self.ack_door_take(
                    ag["agent_id"], day, food=take_food, parcel=take_parcel, minute=minute,
                    due_only=True,
                )
                if taken:
                    out["applied"].append("door_take")
        done = self._lived_done(ag, day)
        prev_lived = ag.get("_lived_minute")
        ag["_lived_minute"] = int(minute)
        try:
            if "medicine" not in done:
                self._apply_medicine_lived(ag, day)
                self._mark_lived(ag, day, "medicine")
                out["applied"].append("medicine")
            if "pet" not in done:
                rng = _rng_for(f"{day}|{ag['agent_id']}|pet")
                pet_traits = pers.normalize_traits(
                    traits if isinstance(traits, dict) else (
                        ag.get("traits") if isinstance(ag.get("traits"), dict) else None
                    )
                )
                pet_event = self._step_pet(ag, day, pet_traits, rng, out["events"])
                self._mark_lived(ag, day, "pet")
                if pet_event:
                    out["applied"].append("pet")
                    out["pet_event"] = pet_event
        finally:
            if prev_lived is None:
                ag.pop("_lived_minute", None)
            else:
                ag["_lived_minute"] = prev_lived
        return out

    def apply_due_lived_actions(
        self,
        agent_id: str,
        day: str,
        minute: int,
        agenda: dict | None = None,
        traits: dict | None = None,
        catalog: dict | None = None,
        arrived_min: int | None = None,
    ) -> dict:
        """Vadesi gelmiş yaşanan eylemleri kendi dakikasında uygular. Çift harcama yok."""
        ag = self.get_agent(agent_id)
        out: dict = {"applied": [], "shop": None}
        if not ag.get("alive") or ag.get("last_sim_day") != day:
            return out
        minute = int(minute)
        self.reconcile_purchase(ag, day)
        if agenda is None:
            return self._lived_wait_rent_only(ag, day, minute, traits=traits)
        life = slm.is_life_agenda(agenda)
        sleep_events: list[str] = []
        if life:
            self.thaw_wait_day(agent_id, day, traits=traits, minute=minute)
            self._step_life_sleep(ag, day, agenda, sleep_events, minute=minute)
            if minute < 1439 and self.preorder_life_meals(agent_id, day, minute, agenda, traits):
                out["applied"].append("meal_preorder")
            if sleep_events:
                ag.setdefault("_life_sleep_events", []).extend(sleep_events)
        self.advance_orders_to_door(agent_id, day, minute)
        # K12: cihaz yokken de kapıdan alma yaşanan uyanık andır (stok/açlık kesici için)
        asleep_now = self.agent_asleep_at(agent_id, minute, agenda)
        away = (ag.get("presence") or "home") == "away"
        if (not asleep_now) and (not away):
            def _ready_take(order: dict) -> bool:
                if order.get("status") != "kapida":
                    return False
                arr_day = str(order.get("arrived_day") or day)
                if arr_day < day:
                    return True
                if arr_day > day:
                    return False
                if order.get("arrived_min") is None:
                    return True
                if isinstance(order.get("life_meal"), dict):
                    return int(minute) >= int(order.get("arrived_min") or 0)
                return int(minute) > int(order.get("arrived_min") or 0)

            take_food = any(
                str(o.get("kind") or "") == "food" and _ready_take(o)
                for o in (ag.get("orders") or [])
            )
            take_parcel = any(
                str(o.get("kind") or "") != "food" and _ready_take(o)
                for o in (ag.get("orders") or [])
            )
            if take_food or take_parcel:
                taken = self.ack_door_take(
                    agent_id, day, food=take_food, parcel=take_parcel, minute=minute,
                    due_only=True,
                )
                if taken:
                    out["applied"].append("door_take")
        lived = ag.get("_lived") if isinstance(ag.get("_lived"), dict) else None
        if not lived or lived.get("day") != day:
            # Eski gün / henüz step_day yok: yalnız kargo + kapı
            return out
        dues = self.lived_due_minutes(ag, day, agenda, traits, catalog)
        done = self._lived_done(ag, day)
        first_life = bool(lived.get("first_life"))

        def due_ready(key: str) -> bool:
            due = int(dues.get(key, dues["wake"]))
            if minute < due:
                return False
            if key in done:
                return False
            # Uyanık eylem: vade uyanık olmalı; şu an uyuyorsa ve vade geçmişse uyanışı bekle
            if self.agent_asleep_at(agent_id, due, agenda):
                return False
            if asleep_now and (minute < int(dues["wake"]) or (life and minute < 1439)):
                return False
            return True

        def stamp(key: str) -> int:
            return int(dues.get(key, dues["wake"]))

        events: list[str] = []
        if due_ready("rent"):
            ag["_lived_minute"] = stamp("rent")
            paid = self._pay_rent_lived(ag, day)
            ag.pop("_lived_minute", None)
            if paid or not ag.get("_rent_pay_pending"):
                self._mark_lived(ag, day, "rent")
            if paid:
                out["applied"].append("rent")

        if due_ready("item_use"):
            ag["_lived_minute"] = stamp("item_use")
            if self._apply_item_use_lived(ag, day):
                out["applied"].append("item_use")
            ag.pop("_lived_minute", None)
            self._mark_lived(ag, day, "item_use")

        if due_ready("distress"):
            ag["_lived_minute"] = stamp("distress")
            if self._apply_distress_sale_lived(ag, day, events):
                out["applied"].append("distress")
            ag.pop("_lived_minute", None)
            self._mark_lived(ag, day, "distress")

        if due_ready("medicine"):
            ag["_lived_minute"] = stamp("medicine")
            self._apply_medicine_lived(ag, day)
            ag.pop("_lived_minute", None)
            self._mark_lived(ag, day, "medicine")

        if due_ready("counsel"):
            ag["_lived_minute"] = stamp("counsel")
            self._apply_counseling_lived(ag, day)
            ag.pop("_lived_minute", None)
            self._mark_lived(ag, day, "counsel")

        if due_ready("pet"):
            ag["_lived_minute"] = stamp("pet")
            rng = _rng_for(f"{day}|{agent_id}|pet")
            if first_life and ag.get("pet") is None:
                pet_event = None
            else:
                pet_event = self._step_pet(ag, day, pers.life_axes(traits), rng, events)
            ag.pop("_lived_minute", None)
            self._mark_lived(ag, day, "pet")
            if pet_event:
                out["applied"].append("pet")
                out["pet_event"] = pet_event

        if due_ready("invest") and not first_life:
            ag["_lived_minute"] = stamp("invest")
            if self._apply_invest_deposit(ag, day):
                out["applied"].append("invest")
            ag.pop("_lived_minute", None)
            self._mark_lived(ag, day, "invest")

        if due_ready("savings"):
            ag["_lived_minute"] = stamp("savings")
            sav = self._buy_savings_goal_lived(ag, day, pers.life_axes(traits))
            ag.pop("_lived_minute", None)
            self._mark_lived(ag, day, "savings")
            if sav:
                out["applied"].append("savings")
                out["savings_event"] = sav

        if due_ready("shop") and not first_life:
            ag["_lived_minute"] = stamp("shop")
            shop = self._apply_pending_shop_lived(ag, day)
            ag.pop("_lived_minute", None)
            if shop and shop.get("status") == "ordered":
                self._mark_lived(ag, day, "shop")
                out["applied"].append("shop")
                out["shop"] = shop
            elif not ag.get("_pending_shop"):
                self._mark_lived(ag, day, "shop")

        if due_ready("goal_buy"):
            ag["_lived_minute"] = stamp("goal_buy")
            self._apply_life_goal_buy_lived(ag, day)
            ag.pop("_lived_minute", None)
            self._mark_lived(ag, day, "goal_buy")

        if due_ready("impulse") and not first_life:
            collapsed = bool(ag.get("collapse_day")) or int(ag.get("sleep_debt_min") or 0) >= 900
            if collapsed:
                self._mark_lived(ag, day, "impulse")
            else:
                ag["_impulse_spend_pending"] = True
                impulse = self.apply_deferred_impulse_spend(
                    agent_id, day, traits=traits, rng_seed=f"{day}|{agent_id}|impulse",
                    minute=stamp("impulse"),
                )
                self._mark_lived(ag, day, "impulse")
                if impulse.get("lux") or impulse.get("rounds"):
                    out["applied"].append("impulse")
                out["impulse"] = impulse

        if life:
            arrived_min = agenda.get("adopted_min")  # yaşam planındaki her blok yaşanmıştır
        use_contract = bool(ag.get("career_v2")) and not ag.get("retired")
        if use_contract and agenda is not None:
            earned = work_ledger.settle(self, ag, day, minute, agenda)
            if earned:
                out["income"] = earned
                out["applied"].append("income")
        if agenda is not None and not first_life:
            before_out = list(ag.get("out_settled_blocks") or [])
            self.settle_out_costs(
                agent_id, day, agenda, minute=minute, arrived_min=arrived_min,
            )
            if list(ag.get("out_settled_blocks") or []) != before_out:
                out["applied"].append("out")
            if life and not use_contract:
                earned = self._pay_life_work(ag, day, minute, agenda, traits, arrived_min)
                if earned:
                    out["income"] = earned
                    out["applied"].append("income")
            elif not use_contract and "income" not in done and minute >= int(dues["income"]):
                if not self.agent_asleep_at(agent_id, int(dues["income"]), agenda):
                    ag["_lived_minute"] = stamp("income")
                    earned = self.apply_work_income(
                        agent_id, agenda, traits=traits, day=day, arrived_min=arrived_min,
                    )
                    ag.pop("_lived_minute", None)
                    self._log_work_summary(ag, day, stamp("income"))
                    self._mark_lived(ag, day, "income")
                    out["income"] = earned
                    if earned:
                        out["applied"].append("income")

        out["events"] = events
        return out

    def step_day(
        self,
        agent_id: str,
        day: str,
        avg_needs: float | None = None,
        current_room: str | None = None,
        traits: dict | None = None,
        agenda: dict | None = None,
        social_contacts_today: int = 0,
        rng_seed: str | None = None,
        catalog: dict | None = None,
        bonds: dict[str, int] | None = None,
        skip_sleep: bool = False,
        skip_agenda_needs: bool = False,
        minute: int | None = None,
        first_life_day: bool = False,
        values: dict | None = None,
        wait_day: bool = False,
    ) -> dict:
        """Gece yarısı takvim muhasebesi: yaş, kira vadesi, piyasa, hastalık günü, psikoloji.

        Gündüz eylemleri (evcil, lüks, kumar, sipariş, kira ödemesi, ilaç, dışarı, iş ücreti)
        burada yapılmaz; `apply_due_lived_actions` yaşanan dakikada uygular.
        skip_sleep: Hub, bugünün ajandası henüz yokken prev ajandayla çağırır; uyku muhasebesini
        bugünün uyanış/yatışına göre ayrıca apply_sleep_for_day ile yapar.
        skip_agenda_needs: Canlı 1× hub — ihtiyaçlar `step_minute_needs` SSOT; gece yarısı
        dünkü öğün/tuvalet toplu dump'ı uyurken ▲ üretmesin. Sosyal gün sayacı yine işler.
        first_life_day: Claim/rebirth ilk günü — pet sahiplenme + kumar/lüks yok.
        """
        ag = self.get_agent(agent_id)
        if not ag["alive"]:
            return {"agent_id": agent_id, "alive": False, "death_room": ag["death_room"], "death_cause": ag.get("death_cause")}
        if current_room in VALID_ROOMS:
            ag["current_room"] = current_room
        else:
            # Cihazsız oda: ajanda bloğu → atom → katalog spot → oda (sahte hep Salon olmasın).
            self.sync_room_from_agenda(agent_id, 0 if minute is None else minute, agenda, catalog)
        if ag.get("last_sim_day") == day:
            return {"agent_id": agent_id, "alive": True, "skipped": "already_simulated"}
        # Claim/rebirth: daha önce hiç simüle edilmemiş ajan → ilk yaşam günü (sessiz ekonomi)
        if ag.get("last_sim_day") is None:
            first_life_day = True
            ag["life_start_day"] = day
        ag["last_sim_day"] = day

        # Hedonik adaptasyon günlük soğuması: tekrar sayacı sonsuza dek büyüyüp duyguları dondurmasın
        repeats = ag.get("thought_repeats")
        if isinstance(repeats, dict) and repeats:
            cooled = {k: int(v) - 1 for k, v in repeats.items() if int(v or 0) > 1}
            ag["thought_repeats"] = cooled

        # facets = cast SSOT; t = life axes (formüller). Birthday facets'i mutasyonlar.
        facets = pers.normalize_traits(traits)
        ag["values"] = {} if lch.is_on(ag) else pers.normalize_values(
            values if values is not None else ag.get("values"),
            agent_id,
        )
        rng = _rng_for(rng_seed or f"{day}|{agent_id}|world")
        events: list[str] = []
        ag.setdefault("_day_rich_events", [])

        # -1.5) L6 takvim / dünya olayı (günde bir, idempotent)
        world_day = self.ensure_world_day(day)
        self._apply_calendar_thoughts(ag, day, facets, events)

        # -1) Yaş günü (L2): sayaç, doğum günü, evre, emeklilik, kişilik kayması
        age_res = self._step_age(ag, day, facets, events)
        t = pers.life_axes(facets)

        # -0.5) L3 işsizlik gün sayacı (yeniden üretim hub/run_day'de ensure_career ile)
        career = crm.normalize_career(ag.get("career"))
        ag["career"] = career
        if ag.get("career_v2"):
            ag["career_review_pending"] = False
            cv.open_day(self, ag, day)
        elif career.get("status") == "unemployed" and not ag.get("retired"):
            tick = crm.tick_unemployed(career)
            ag["career"] = career
            if tick.get("ready_for_rehire"):
                events.append("job_search_ready")

        # 0) Uyku muhasebesi (L1): gece borcu, çöküş, enerji hedefi, kademe düşüncesi
        if not skip_sleep:
            self._step_sleep(ag, day, agenda, events, catalog, chronotype=float(facets.get("chronotype", 0.5)))

        # 1) İhtiyaçlar (avg_needs açıkça verilmişse test uyumluluğu için onu uygula)
        if avg_needs is not None:
            v = int(_clamp(avg_needs, 0, 100))
            for k in ("hunger", "energy", "hygiene", "fun", "social"):
                ag["needs"][k] = v
        elif skip_agenda_needs:
            # Canlı: değerler dakika tick'inden; yalnız yalnızlık gün sayacı
            self._update_social_isolation_day(ag, social_contacts_today)
        else:
            self._update_needs_from_agenda(ag, agenda, t, social_contacts_today, catalog=catalog, day=day)

        self._close_need_day(
            ag, day, avg_needs=avg_needs, skip_agenda_needs=skip_agenda_needs,
        )

        # 2) Kira vadesi (ödeme yaşanan sabahta)
        rent_event = self._step_food_and_rent(ag, day, agenda, events)

        # 3) Piyasa muhasebesi gece; mevduat / kumar / lüks / evcil / birikim niyet kuyruğunda
        if wait_day:
            inv_res = {"action": "none", "delta": 0, "invested": ag["invested"], "market_pct": 0.0}
            ag["_wait_thaw_day"] = day
        else:
            inv_res = self._step_investment(ag, day, t, rng, events)
        sav_event = self._step_savings_goal(ag, day, t, events)
        gmb_res = {"net": 0, "rounds": 0, "deferred": True}
        lux = 0
        pet_event = None
        ag["_impulse_spend_pending"] = False
        self._queue_lived_day(ag, day, first_life_day=first_life_day)
        self._queue_inventory_lived(ag, day)
        delivered, used_items, sold_items = 0, 0, 0
        self.prune_orders(ag, day)

        # 5) Fiziksel sağlık & hastalık — plansız günde donar (Faz 1 B)
        if not wait_day:
            self._step_physical_health(ag, day, events)

        # 5.5) L4 yaşam amacı ilerlemesi (host; LLM bildiremez)
        goal_res = self._step_life_goal(ag, day, agenda, t, bonds or {}, events)

        # 6) Psikoloji (mood + depresyon + kriz uygunluğu)
        crisis_eligible = self._step_psychology(ag, day, t, events)
        ag["vitality"] = self._compute_vitality(ag)

        # 7) Fiziksel ihmal / hastalık ölümü (K6)
        died = False
        death_cause = None
        if ag["illness"] >= 100 or (ag["health"] <= 5 and ag["low_health_hours"] >= 72):
            died = True
            death_cause = "physical_neglect"
            self._trigger_death(ag, day, cause="physical_neglect", note="tedavisiz hastalık / ağır fiziksel ihmal")
        elif agem.roll_natural_death(int(ag["age"]), ag["health"], ag.get("sleep_debt_min", 0), rng):
            died = True
            death_cause = "old_age"
            self._trigger_death(ag, day, cause="old_age", note=f"{ag['age']} yaşında doğal nedenlerle hayatını kaybetti")

        return {
            "agent_id": agent_id,
            "age": ag.get("age"),
            "life_stage": ag.get("life_stage"),
            "retired": bool(ag.get("retired")),
            "birthday": bool(age_res.get("birthday")),
            "age_event": age_res,
            "traits_after": dict(facets),
            "day": day,
            "alive": ag["alive"],
            "died": died,
            "death_cause": ag["death_cause"],
            "death_room": ag["death_room"],
            "money": ag["money"],
            "debt": ag["debt"],
            "invested": ag["invested"],
            "rent_event": rent_event,
            "rent_overdue_days": ag["rent_overdue_days"],
            "investment": inv_res,
            "gambling": gmb_res,
            "savings_event": sav_event,
            "pet_event": pet_event,
            "health": ag["health"],
            "illness": ag["illness"],
            "mood": ag["mood"],
            "depression": ag["depression"],
            "depression_stage": ag["depression_stage"],
            "vitality": ag["vitality"],
            "crisis_eligible": crisis_eligible and ag["alive"],
            "delivered_orders": delivered,
            "used_orders": used_items,
            "sold_orders": sold_items,
            "career": crm.summary_for_prompt(ag.get("career")),
            "career_review_pending": bool(ag.get("career_review_pending")),
            "life_goal": glm.summary_for_prompt(ag.get("life_goal")),
            "goal_event": goal_res,
            "life_satisfaction": round(float(ag.get("life_satisfaction", 55.0)), 2),
            "luxury": lux,
            "market_pct": inv_res.get("market_pct"),
            "calendar": (world_day or {}).get("calendar"),
            "world_event": (world_day or {}).get("event"),
            "events": events,
            "rich_events": self.take_rich_events(agent_id),
        }

    def evaluate_crisis_decision(
        self,
        agent_id: str,
        day: str,
        character: dict,
        digest: str,
        bonds_summary: list[dict],
        client,
        budget: bg.DailyBudget | None = None,
    ) -> dict:
        """Ağır ruhsal krizde gerçek AI kararı: struggle vs end_life (K10: fallback YOK)."""
        ag = self.get_agent(agent_id)
        if not self.is_crisis_eligible(ag):
            return {"status": "not_eligible", "decision": None}
        if client is None:
            return {"status": "pending", "reason": "no_llm_config", "decision": None}
        if budget is not None and budget.remaining() <= 0:
            return {"status": "skipped_budget", "decision": None}

        prompt = json.dumps({
            "day": day,
            "me": {
                "name": character.get("name", ""),
                "personality": pers.llm_personality_of(character),
            },
            "state": {
                "money": ag["money"],
                "debt": ag["debt"],
                "rent_overdue_days": ag["rent_overdue_days"],
                "health": ag["health"],
                "mood": ag["mood"],
                "depression": ag["depression"],
                "severe_crisis_days": ag["severe_crisis_days"],
                "thoughts": [x["label"] for x in ag.get("thoughts", [])],
            },
            "bonds": bonds_summary[:5],
            "digest": digest[:500],
        }, ensure_ascii=False, indent=2)

        try:
            obj = rd.parse_json_object(rd.llm_complete(client, CRISIS_SYSTEM, prompt, "crisis"))
        except bg.BudgetExhaustedError:
            return {"status": "skipped_budget", "decision": None}
        except Exception as exc:
            return {"status": "pending", "reason": f"llm_failed:{type(exc).__name__}", "decision": None}

        decision = str(obj.get("decision", "")).strip().lower()
        reason = ct.sanitize_crisis_reason(obj.get("reason"))
        if decision not in ("struggle", "end_life"):
            return {"status": "invalid_response", "decision": None}

        if decision == "end_life":
            self._trigger_death(
                ag, day, cause="crisis_decision",
                note=reason or "zorlu bir dönemin ardından aramızdan ayrıldı",
            )
            return {"status": "decided", "decision": "end_life", "reason": reason, "death_room": ag["death_room"]}

        # struggle: toparlanma iradesi
        ag["severe_crisis_days"] = 0
        ag["depression"] = max(0, ag["depression"] - 8)
        ag["mood"] = min(100, ag["mood"] + 6)
        ag["depression_stage"] = depression_stage(ag["depression"])
        ag["vitality"] = self._compute_vitality(ag)
        self.add_thought(ag, "crisis_struggle", "vazgeçmemeye karar verdi", +10, days=3)
        return {"status": "decided", "decision": "struggle", "reason": reason}

    def _trigger_death(self, ag: dict, day: str, cause: str = "physical_neglect", note: str = "") -> None:
        """Ölüm kaydı. Anıt metni LLM ile yazılır (generate_memorial_note); host şablon yok (K10)."""
        room = ag.get("current_room") if ag.get("current_room") in VALID_ROOMS else "Salon"
        ag["alive"] = False
        ag["death_day"] = day
        ag["death_room"] = room
        ag["death_cause"] = cause
        # Yapısal not (kriz reason vb.) saklanır; kullanıcıya gösterilecek epitaph LLM'den gelir.
        ag["death_note"] = ""
        ag["death_context_note"] = (note or "").strip()[:120]
        ag["memorial_pending"] = True
        self.data["memorials"].append({
            "agent_id": ag["agent_id"],
            "name": ag.get("name", ""),
            "archetype": ag.get("archetype", ""),
            "death_day": day,
            "death_room": room,
            "death_cause": cause,
            "death_note": "",
            "death_context_note": ag["death_context_note"],
            "memorial_pending": True,
            "final_money": ag["money"],
            "final_debt": ag["debt"],
            "orders_count": len(ag.get("orders", [])),
        })

    def notify_death_to_peers(self, dead_id: str, day: str, social) -> list[dict]:
        """Ölümün hayattaki arkadaşlara etkisi (yas / mood / depresyon / hafıza olayı)."""
        dead_ag = self.get_agent(dead_id)
        dead_name = dead_ag.get("name") or dead_id
        affected: list[dict] = []
        for aid, ag in self.data["agents"].items():
            if aid == dead_id or not ag.get("alive"):
                continue
            bond = social.bond_of(aid, dead_id)
            if bond >= 60:
                delta, dep_add, days, rel, rel_code = -22, 16, 5, "yakın arkadaşı", "close"
            elif bond >= 30:
                delta, dep_add, days, rel, rel_code = -14, 10, 4, "arkadaşı", "friend"
            elif bond >= 10:
                delta, dep_add, days, rel, rel_code = -6, 4, 2, "tanıdığı", "acquaintance"
            else:
                continue
            self.add_thought(ag, f"mourning_{dead_id}", f"{rel} {dead_name} hayatını kaybetti", delta, days=days)
            ag["depression"] = int(_clamp(ag["depression"] + dep_add, 0, 100))
            ag["depression_stage"] = depression_stage(ag["depression"])
            ag["vitality"] = self._compute_vitality(ag)
            social.add_episode(aid, day, 0, "mourning", dead_name, ref=f"mourning:{rel_code}")
            affected.append({"agent_id": aid, "bond": bond, "mood_delta": delta, "dep_add": dep_add})
        return affected

    def rebirth(self, old_agent_id: str, new_agent_id: str, name: str, archetype: str) -> dict:
        """Yeni doğum = yeni agent_id; eski bağlar miras değil, eski anı memorial'da kalır (T6)."""
        assert new_agent_id != old_agent_id, "rebirth requires a new agent_id"
        return self.get_agent(new_agent_id, name=name, archetype=archetype)

    def rebirth_if_ready(
        self,
        old_agent_id: str,
        day: str,
        existing_ids: set[str],
        *,
        client=None,
        birth: dict | None = None,
    ) -> dict | None:
        """Ölümden REBIRTH_DELAY_DAYS (3 gün) sonra LLM kişi doğar. LLM yoksa bekler."""
        ag = self.get_agent(old_agent_id)
        if ag["alive"] or ag.get("reborn_as"):
            return None
        death_day = ag.get("death_day")
        if not death_day:
            return None
        gap = (date.fromisoformat(day) - date.fromisoformat(death_day)).days
        if gap < REBIRTH_DELAY_DAYS:
            return None
        rng = _rng_for(f"{old_agent_id}|{day}|rebirth")
        stem = old_agent_id
        while True:
            cut = stem.rfind("-r")
            if cut <= 0:
                break
            tail = stem[cut + 2:]
            if not tail.isdigit():
                break
            stem = stem[:cut]
        idx = 2
        while f"{stem}-r{idx}" in existing_ids or f"{stem}-r{idx}" in self.data["agents"]:
            idx += 1
        new_id = f"{stem}-r{idx}"
        taken = {
            str(a.get("name") or "") for a in self.data["agents"].values()
            if a.get("alive") and a.get("name")
        }
        name = pick_birth_name(rng, taken)
        char = born_character(
            new_id, f"{new_id}|{day}", name, client=client, birth=birth, rebirth=True,
            peer_passions=[a.get("passions") or [] for a in self.data["agents"].values() if a.get("alive")],
            peer_axes=[a.get("axes") or a.get("traits") or {} for a in self.data["agents"].values() if a.get("alive")],
            others=[str(a.get("portrait")) for a in self.data["agents"].values()
                    if a.get("alive") and a.get("portrait")],
        )
        if char.get("birth_status") != "born":
            return None
        new_ag = self.rebirth(old_agent_id, new_id, name=name, archetype=char["archetype"])
        new_ag["portrait"] = char.get("portrait") or ""
        new_ag["passions"] = list(char.get("passions") or [])
        if char.get("axes"):
            new_ag["axes"] = dict(char["axes"])
        sat = {}
        for p in new_ag["passions"]:
            sat[p] = 60.0
        new_ag["passion_sat"] = sat
        if char.get("age") is not None:
            new_ag["age"] = agem.clamp_age(char["age"], rebirth=True)
            new_ag["life_stage"] = agem.life_stage(int(new_ag["age"]))
        if char.get("sleep_need_min") is not None:
            base = slm.clamp_sleep_need(char["sleep_need_min"])
            new_ag["base_sleep_need_min"] = base
            new_ag["sleep_need_min"] = base
        ag["reborn_as"] = new_id
        return char

    def activate_day_agenda(
        self,
        agent_id: str,
        day: str,
        wire: dict,
        cast_row: dict,
        social=None,
        catalog: dict | None = None,
    ) -> dict:
        """DayActivation (Faz 3): plan onaylanınca gelir + uyku + history — start_day ve retry ortak."""
        traits = pers.normalize_traits((cast_row or {}).get("traits"))
        out: dict = {"sleep": None, "income": 0}
        sleep_ev = self.apply_sleep_for_day(
            agent_id, day, wire, catalog=catalog,
            chronotype=float(traits.get("chronotype", 0.5)),
        )
        out["sleep"] = sleep_ev
        if social is not None:
            social.add_world_events(agent_id, day, sleep_ev)
            social.record_agenda_history(agent_id, day, wire)
        # İş ücreti yaşanan iş bloğunda; burada yalnız uyku + history.
        return out

    # ---- Dışardan Yemek Siparişi & Yemek Stoğu (evde mutfak yok) ----

    def _note_meal_fed(self, ag: dict) -> None:
        """Executor öğünü doyurdu: açık oturum fed; oturum yoksa credit (integrate okur).

        `meal_last_fed_session` restart sonrası fed bayrağı kaybında aynı oturumu kurtarır.
        """
        ag.pop("meal_session_stock_peek", None)
        sid = ag.get("meal_session_id")
        if sid:
            ag["meal_session_fed"] = True
            ag["meal_last_fed_session"] = sid
            return
        ag["meal_fed_credit"] = int(ag.get("meal_fed_credit") or 0) + 1

    def consume_or_order_meal(
        self,
        agent_id: str,
        day: str,
        meal_slot: str,
        meal_name: str = "",
        restaurant: str = "",
        traits: dict | None = None,
    ) -> dict:
        """Öğünde önce stoktaki paket yemeği tüketir; stok boşsa dışardan sipariş verir."""
        ag = self.get_agent(agent_id)
        if not ag.get("alive"):
            return {"mode": "dead", "lines": []}
        stock = ag.setdefault("food_stock", [])
        if not isinstance(stock, list):
            stock = []
            ag["food_stock"] = stock

        # 1) Stokta porsiyon varsa oradan ye
        for entry in list(stock):
            if isinstance(entry, dict) and int(entry.get("portions") or 0) > 0:
                entry["portions"] = int(entry["portions"]) - 1
                left = entry["portions"]
                item = str(entry.get("item") or meal_name or "Paket yemek")
                rest = str(entry.get("restaurant") or restaurant or "Mahalle Lokantası")
                if left <= 0:
                    stock.remove(entry)
                    self._mark_food_order_eaten(ag, entry, day)
                ag["meal_ordered_day"] = day
                ag["meal_fed_day"] = day
                self._note_meal_fed(ag)
                lines = [
                    f"Stoktan yedi: {item} ({rest})",
                    f"Kalan stok: {left} porsiyon" if left > 0 else "Son porsiyondu, stok bitti",
                ]
                return {
                    "mode": "stock",
                    "item": item,
                    "restaurant": rest,
                    "portions_left": left,
                    "cost": 0,
                    "lines": lines,
                }

        # 2) Stok boş → dışardan kurye ile yemek söyle
        t = pers.life_axes(traits)
        item = (meal_name or "").strip()[:80] or (
            "Kahvaltı tabağı" if meal_slot == "kahvalti" else "Sıcak paket yemek"
        )
        rest = (restaurant or "").strip()[:60] or "Mahalle Lokantası"
        unit_normal = self._inflated(MEAL_COST_NORMAL, day)
        unit_cheap = self._inflated(MEAL_COST_CHEAP, day)
        # Düzenli karakter + yeterli nakit varsa (kahvaltı dışı öğünde) 2–3 porsiyonluk paket söyleyip kalanı stoğa ayırır
        rent_buf = int(ag.get("rent_amount") or DEFAULT_RENT_AMOUNT) if int(ag.get("rent_due_in_days") or 7) <= 2 else 0
        bulk_portions = (
            (3 if t["orderliness"] >= 0.60 else (2 if t["orderliness"] >= 0.40 else 1))
            if meal_slot != "kahvalti"
            else 1
        )
        bulk_unit = int(round(unit_normal * 0.88))
        order_min = ag.get("_meal_order_minute")
        prev_lived = ag.get("_lived_minute")
        if order_min is not None and prev_lived is None:
            ag["_lived_minute"] = int(order_min)
        try:
            if bulk_portions > 1 and ag["money"] >= bulk_unit * bulk_portions + rent_buf:
                total = bulk_unit * bulk_portions
                ag["money"] -= total
                ag["meal_ordered_day"] = day
                self._log_econ(
                    ag, day, "food", -total, f"yemek siparişi: {item}",
                    detail=f"{rest} · {bulk_portions} porsiyon · yolda",
                )
                order = {
                    "id": f"food-{day}-{agent_id}-{len(ag.get('orders') or []) + 1}",
                    "kind": "food",
                    "item": item,
                    "shop": rest,
                    "price": total,
                    "day": day,
                    "status": "yolda",
                    "eta_min": 45,
                    "ordered_min": int(order_min or 0),
                    "portions": bulk_portions,
                }
                ag.setdefault("orders", []).append(order)
                return {
                    "mode": "order_delivery",
                    "item": item,
                    "restaurant": rest,
                    "portions_ordered": bulk_portions,
                    "portions_left": 0,
                    "cost": total,
                    "order_id": order["id"],
                    "lines": [
                        f"Dışardan söyledi: {item} ({rest}) · −{total} ₺",
                        f"{bulk_portions} porsiyon paket · kurye yolda",
                        "Kurye yolda — kapıya gelince alınacak",
                    ],
                }

            if ag["money"] >= unit_normal + rent_buf:
                ag["money"] -= unit_normal
                ag["meal_ordered_day"] = day
                # meal_fed_day YOK — kurye gelmeden doyurma yok
                self._log_econ(
                    ag, day, "food", -unit_normal, f"yemek siparişi: {item}",
                    detail=f"{rest} · 1 porsiyon · yolda",
                )
                # Anında ye yok: kurye siparişi → yolda → kapida → Take ack
                order = {
                    "id": f"food-{day}-{agent_id}-{len(ag.get('orders') or []) + 1}",
                    "kind": "food",
                    "item": item,
                    "shop": rest,
                    "price": unit_normal,
                    "day": day,
                    "status": "yolda",
                    "eta_min": 45,
                    "ordered_min": int(order_min or 0),
                }
                ag.setdefault("orders", []).append(order)
                return {
                    "mode": "order_delivery",
                    "item": item,
                    "restaurant": rest,
                    "portions_ordered": 1,
                    "portions_left": 0,
                    "cost": unit_normal,
                    "order_id": order["id"],
                    "lines": [
                        f"Dışardan söyledi: {item} ({rest}) · −{unit_normal} ₺",
                        "Kurye yolda — kapıya gelince alınacak",
                    ],
                }

            if ag["money"] >= unit_cheap:
                ag["money"] -= unit_cheap
                ag["meal_ordered_day"] = day
                ag["meal_fed_day"] = day
                self._note_meal_fed(ag)
                self._log_econ(
                    ag, day, "food_cheap", -unit_cheap, f"ekonomik yemek: {item}",
                    detail=f"{rest} · bütçe menüsü · anında yendi",
                )
                return {
                    "mode": "order_cheap",
                    "item": item,
                    "restaurant": rest,
                    "portions_ordered": 1,
                    "portions_left": 0,
                    "cost": unit_cheap,
                    "lines": [f"Ekonomik paket yedi: {item} ({rest}) · −{unit_cheap} ₺"],
                }
        finally:
            if order_min is not None and prev_lived is None:
                ag.pop("_lived_minute", None)

        ag["needs"]["hunger"] = max(0, int(ag["needs"].get("hunger", 0)) - 25)
        self.add_thought(ag, "no_food_money", "yemek alacak parası kalmadı", -14, days=2)
        return {
            "mode": "no_money",
            "cost": 0,
            "lines": ["Yemek siparişi için parası yetmedi · açlık arttı"],
        }

    # ---- Kurgusal Siparişler & Birikim Hedefi (§10.4) ----

    @staticmethod
    def classify_placement(item: str) -> str:
        low = item.lower()
        return "oda" if any(kw in low for kw in ROOM_ITEM_KEYWORDS) else "dolap"

    def place_order(
        self, agent_id: str, day: str, shop: str, item: str, price: int, reason: str = "",
        *, ordered_min: int | None = None,
    ) -> dict:
        """Bakiye kontrolü (price > 0 ve price <= money); oda/dolap sınıflandırması yapar."""
        ag = self.get_agent(agent_id)
        if not ag["alive"]:
            return {"status": "rejected_dead"}
        try:
            p = int(price)
        except Exception:
            return {"status": "rejected_invalid_price"}
        if p <= 0 or not str(shop).strip() or not str(item).strip():
            return {"status": "rejected_invalid_order"}
        if p > ag["money"]:
            return {"status": "rejected_insufficient_funds", "price": p, "money": ag["money"]}

        ag["money"] -= p
        clean_item = str(item).strip()[:80]
        order = {
            "id": f"ord-{day}-{agent_id}-{len(ag['orders']) + 1}",
            "day": day,
            "shop": str(shop).strip()[:80],
            "item": clean_item,
            "price": p,
            "reason": str(reason).strip()[:120],
            "placement": self.classify_placement(clean_item),
            "status": "yolda",
            "delivery_spot": "HolDis",
            "eta_min": 45,
            "ordered_min": int(
                ordered_min if ordered_min is not None
                else (ag.get("_lived_minute") if ag.get("_lived_minute") is not None else 0)
            ),
        }
        ag["orders"].append(order)
        detail_parts = [order["shop"]]
        if order.get("reason"):
            detail_parts.append(order["reason"][:100])
        self._log_econ(ag, day, "order", -p, f"sipariş: {order['item']}", detail=" · ".join(detail_parts))
        self.add_thought(ag, "ordered_item", f"{order['item']} sipariş etti", +6, days=2)
        return {"status": "ordered", "order": order, "money_left": ag["money"]}

    # ---- L3 Kariyer (§13.5) ----

    def village_careers_avoid(self, exclude_id: str = "") -> list[dict]:
        """Kadrodaki meslekleri avoid listesine çevirir (tekrar önleme)."""
        out: list[dict] = []
        for aid, other in self.data.get("agents", {}).items():
            if aid == exclude_id:
                continue
            c = crm.normalize_career(other.get("career"))
            if c.get("title") or c.get("employer"):
                out.append({"title": c.get("title", ""), "employer": c.get("employer", ""),
                            "field": c.get("field", "")})
        return out

    def needs_career(self, agent_id: str) -> bool:
        ag = self.get_agent(agent_id)
        if not ag["alive"] or ag.get("retired"):
            return False
        c = crm.normalize_career(ag.get("career"))
        p = ag.get("career_v2")
        if p:
            if cv.needs_standing(ag):
                return True
            return not p.get("initialized") or bool(p.get("search") and not p.get("offer"))
        if c["status"] in ("none", "pending"):
            return True
        if c["status"] == "unemployed" and int(c.get("unemployed_days", 0)) >= crm.UNEMPLOYED_REHIRE_DAYS:
            return True
        return False

    def generate_career(self, agent_id: str, day: str, character: dict,
                        client, budget: bg.DailyBudget | None = None) -> dict:
        """Doğum / işsizlik sonrası hayali meslek üretir (K10: fail → pending/unemployed)."""
        ag = self.get_agent(agent_id, character.get("name", ""), character.get("archetype", ""))
        if not ag["alive"] or ag.get("retired"):
            return {"status": "skipped"}
        career = crm.normalize_career(ag.get("career"))
        profile = ag.get("career_v2")
        # alan_degistir: demote sonrası kademe korunur; işten çıkarılmada kademe 1'e sıfırlanır
        keep_tier = int(career.get("tier", 1)) if career.get("pending_reason") == "field_change" else 1

        if profile and cv.needs_standing(ag):
            return self._seed_standing(ag, day, character, client, budget)

        if client is None:
            if career["status"] in ("none", "pending"):
                career["status"] = "pending"
                career["pending_reason"] = "no_llm_config"
                if not profile:
                    ag["career"] = career
            return {"status": "pending", "reason": "no_llm_config"}
        if budget is not None and budget.remaining() <= 0:
            career["status"] = "pending" if career["status"] != "unemployed" else "unemployed"
            career["pending_reason"] = "budget"
            if not profile:
                ag["career"] = career
            return {"status": "skipped_budget"}

        avoid = self.village_careers_avoid(agent_id)
        extra = lch.career_prompt(ag) if lch.is_on(ag) else {}
        prompt = json.dumps({
            "day": day,
            "me": {
                "name": character.get("name", ""),
                "personality": pers.llm_personality_of(character),
                "age": ag.get("age"),
                "life_stage": ag.get("life_stage"),
            },
            **({"conditions": [
                [other["career_v2"]["contract"][k] for k in ("location", "basis")]
                for other in self.data["agents"].values() if other.get("career_v2", {}).get("contract")
            ], "skills": profile["skills"]} if profile else {}),
            "work_rules": {"home_only": not profile, "real_brands": False, **({} if profile else {"internet": True})},
            "previous_career": crm.summary_for_prompt(career) if career.get("title") else None,
            "other_jobs": avoid,
            **extra,
        }, ensure_ascii=False, indent=2)
        system = (cv.SYSTEM if profile else crm.CAREER_SYSTEM) + (crm.CHOICE_NOTE if extra else "")
        try:
            obj = rd.parse_json_object(rd.llm_complete(client, system, prompt, "career"))
        except bg.BudgetExhaustedError:
            career["status"] = "pending" if career["status"] != "unemployed" else "unemployed"
            career["pending_reason"] = "budget"
            if not profile:
                ag["career"] = career
            return {"status": "skipped_budget"}
        except Exception as exc:
            career["status"] = "pending" if career["status"] != "unemployed" else "unemployed"
            career["pending_reason"] = f"llm_failed:{type(exc).__name__}"
            if not profile:
                ag["career"] = career
            return {"status": "pending", "reason": career["pending_reason"]}

        parsed = crm.parse_llm_career(obj, avoid=avoid)
        if parsed is None:
            career["status"] = "pending" if career["status"] != "unemployed" else "unemployed"
            career["pending_reason"] = "invalid_response"
            if not profile:
                ag["career"] = career
            return {"status": "invalid_response"}

        if profile:
            if not cv.valid(parsed, obj):
                return {"status": "invalid_response"}
            return cv.propose(ag, day, parsed, obj)
        if career.get("pending_reason") == "field_change":
            parsed["tier"] = max(1, min(crm.MAX_TIER, keep_tier))
            parsed["xp"] = float(crm.XP_THRESHOLDS[parsed["tier"] - 1])
        if lch.is_on(ag):
            lch.career_set(ag, parsed)
        ag["career"] = parsed
        title = crm.title_for_tier(parsed)
        self.add_thought(ag, "new_job", f"yeni iş: {title}", +10, days=3)
        ag.setdefault("_career_events", []).append({
            "day": day, "kind": "hired", "title": title, "employer": parsed["employer"],
        })
        return {"status": "employed", "career": crm.summary_for_prompt(parsed)}

    def _seed_standing(self, ag: dict, day: str, character: dict,
                       client, budget: bg.DailyBudget | None = None) -> dict:
        """Mevcut işi koruyarak kademeyi yapay zekâya seçtirir."""
        if client is None:
            return {"status": "pending", "reason": "no_llm_config"}
        if budget is not None and budget.remaining() <= 0:
            return {"status": "skipped_budget"}
        role = ag["career"]
        prompt = json.dumps({
            "day": day,
            "me": {
                "name": character.get("name", ag.get("name", "")),
                "personality": pers.llm_personality_of(character),
                "age": ag.get("age"),
                "life_stage": ag.get("life_stage"),
                "passions": list(ag.get("passions") or []),
            },
            "career": crm.summary_for_prompt(role),
            "keep": "Meslek, kurum, vardiya ve hobiler değişmez. Yalnız eğitim, alan yılı ve kademe.",
        }, ensure_ascii=False, indent=2)
        try:
            obj = rd.parse_json_object(rd.llm_complete(client, cv.STANDING_SYSTEM, prompt, "career"))
        except bg.BudgetExhaustedError:
            return {"status": "skipped_budget"}
        except Exception as exc:
            return {"status": "pending", "reason": f"llm_failed:{type(exc).__name__}"}
        if not cv.standing_ok(obj):
            return {"status": "invalid_response"}
        before = int(role.get("tier") or 1)
        title, employer = role.get("title"), role.get("employer")
        passions = list(ag.get("passions") or [])
        cv.apply_standing(ag, obj)
        if ag["career"].get("title") != title or ag["career"].get("employer") != employer:
            ag["career"]["title"], ag["career"]["employer"] = title, employer
        ag["passions"] = passions
        if int(ag["career"].get("tier") or 1) != before:
            cv.event(ag, day, "promotion", crm.title_for_tier(ag["career"]))
        return {"status": "standing", "career": crm.summary_for_prompt(ag["career"])}

    def ensure_career(self, agent_id: str, day: str, character: dict,
                      client, budget: bg.DailyBudget | None = None) -> dict:
        """Meslek yoksa / işsiz ve hazırsa üretim dener."""
        if not self.needs_career(agent_id):
            return {"status": "ok"}
        return self.generate_career(agent_id, day, character, client, budget)

    def review_career_on_birthday(self, agent_id: str, day: str, character: dict,
                                  client, budget: bg.DailyBudget | None = None) -> dict:
        """Doğum günü: kal / alan_degistir (K10)."""
        ag = self.get_agent(agent_id)
        ag["career_review_pending"] = False
        if not ag["alive"] or ag.get("retired"):
            return {"status": "skipped"}
        career = crm.normalize_career(ag.get("career"))
        if career.get("status") != "employed":
            return {"status": "no_job"}
        if client is None:
            return {"status": "pending", "reason": "no_llm_config"}
        if budget is not None and budget.remaining() <= 0:
            return {"status": "skipped_budget"}

        prompt = json.dumps({
            "day": day,
            "age": ag.get("age"),
            "career": crm.summary_for_prompt(career),
            "me": {
                "name": character.get("name", ""),
                "personality": pers.llm_personality_of(character),
            },
            "mood": ag.get("mood"),
            "money": ag.get("money"),
        }, ensure_ascii=False, indent=2)
        try:
            obj = rd.parse_json_object(rd.llm_complete(client, crm.CAREER_REVIEW_SYSTEM, prompt, "career"))
        except bg.BudgetExhaustedError:
            return {"status": "skipped_budget"}
        except Exception as exc:
            return {"status": "pending", "reason": f"llm_failed:{type(exc).__name__}"}

        decision = str(obj.get("decision", "")).strip().lower().replace("ı", "i")
        # alan_degistir / alan_değiştir normalizasyonu
        decision = decision.replace("ğ", "g")
        reason = str(obj.get("reason", "")).strip()[:120]
        if decision not in ("kal", "alan_degistir"):
            return {"status": "invalid_response"}
        if decision == "kal":
            self.add_thought(ag, "career_stay", "mesleğinde devam etmeye karar verdi", +4, days=2)
            return {"status": "decided", "decision": "kal", "reason": reason}
        crm.demote_for_field_change(career)
        career["pending_reason"] = "field_change"
        ag["career"] = career
        self.add_thought(ag, "career_change", "alan değiştirmeye karar verdi", -4, days=3)
        ag.setdefault("_career_events", []).append({"day": day, "kind": "field_change", "reason": reason})
        return {"status": "decided", "decision": "alan_degistir", "reason": reason}

    def consume_career_events(self, agent_id: str) -> list[dict]:
        ag = self.get_agent(agent_id)
        ev = list(ag.get("_career_events") or [])
        ag["_career_events"] = []
        return ev

    def consume_goal_events(self, agent_id: str) -> list[dict]:
        ag = self.get_agent(agent_id)
        ev = list(ag.get("_goal_events") or [])
        ag["_goal_events"] = []
        return ev

    # ---- L6 Takvim / Dünya olayı / Haber (§13.8) ----

    def ensure_world_day(self, day: str) -> dict:
        """Günde bir: takvim, günlük gazete slotu, Pazartesi weekly slot. Idempotent."""
        cal = self._calendar()
        if cal.get("sim_day") == day:
            weekly = cal.get("weekly_event") if isinstance(cal.get("weekly_event"), dict) else None
            daily = cal.get("daily_bulletin") if isinstance(cal.get("daily_bulletin"), dict) else None
            return {
                "status": "ok",
                "calendar": cal.get("today") or calm.day_context(day),
                "event": weekly if weekly and weekly.get("day") == day else None,
                "weekly": weekly,
                "daily": daily if daily and daily.get("day") == day else None,
            }

        if int(cal.get("inflation_shock_days") or 0) > 0:
            cal["inflation_shock_days"] = int(cal["inflation_shock_days"]) - 1
            if cal["inflation_shock_days"] <= 0:
                cal["inflation_shock"] = 0.0
                cal["inflation_shock_days"] = 0
        if int(cal.get("outage_days") or 0) > 0:
            cal["outage_days"] = int(cal["outage_days"]) - 1
            cal["outage"] = cal["outage_days"] > 0
        else:
            cal["outage"] = False

        ctx = calm.day_context(day)
        weekly_spawned = None
        prev_weekly = cal.get("weekly_event") if isinstance(cal.get("weekly_event"), dict) else None
        if calm.should_spawn_weekly(cal, day):
            if (
                prev_weekly
                and prev_weekly.get("news_pending")
                and prev_weekly.get("day")
                and not (prev_weekly.get("headline") or prev_weekly.get("body"))
            ):
                news = list(cal.get("news") or [])
                if not any(
                    isinstance(n, dict)
                    and n.get("day") == prev_weekly.get("day")
                    and n.get("tier") == "weekly"
                    for n in news
                ):
                    news.append({
                        "day": prev_weekly.get("day"),
                        "tier": "weekly",
                        "headline": "",
                        "body": "",
                        "chips": [],
                        "news_pending": True,
                    })
                    cal["news"] = news[-40:]
            weekly_spawned = calm.open_bulletin_slot(day, "weekly")
            cal["weekly_event"] = weekly_spawned
            cal["last_weekly_week"] = calm.iso_week_key(day)
            cal["last_event_day"] = day

        prev_daily = cal.get("daily_bulletin") if isinstance(cal.get("daily_bulletin"), dict) else None
        if (
            prev_daily
            and prev_daily.get("news_pending")
            and prev_daily.get("day")
            and prev_daily.get("day") != day
        ):
            news = list(cal.get("news") or [])
            if not any(
                isinstance(n, dict)
                and n.get("day") == prev_daily.get("day")
                and n.get("tier") == "daily"
                for n in news
            ):
                news.append({
                    "day": prev_daily.get("day"),
                    "tier": "daily",
                    "headline": "",
                    "body": "",
                    "chips": [],
                    "news_pending": True,
                })
                cal["news"] = news[-40:]

        # Her gün yeni gazete slotu (LLM doldurur; host metin yazmaz)
        daily_spawned = calm.open_bulletin_slot(day, "daily")
        cal["daily_bulletin"] = daily_spawned

        cal["active_event"] = cal.get("weekly_event")
        cal["sim_day"] = day
        cal["today"] = ctx
        cal["next_event_due"] = None
        self.data["calendar"] = cal
        return {
            "status": "ok",
            "calendar": ctx,
            "event": weekly_spawned,
            "weekly": weekly_spawned or cal.get("weekly_event"),
            "daily": daily_spawned,
        }

    def _apply_effects_to_economy(self, day: str, effects: dict) -> None:
        if not isinstance(effects, dict):
            return
        cal = self._calendar()
        eco = self._economy(day)
        if effects.get("market_force"):
            m = eco.setdefault("market", {})
            m["regime"] = effects["market_force"]
            m["days_left"] = max(int(m.get("days_left") or 15), 15)
            if effects.get("market_boost") is not None:
                eco["event_pct_boost"] = float(effects["market_boost"])
        if effects.get("inflation_shock"):
            cal["inflation_shock"] = float(effects["inflation_shock"])
            cal["inflation_shock_days"] = int(effects.get("shock_days", 10))
        if effects.get("outage_days"):
            cal["outage"] = True
            cal["outage_days"] = int(effects["outage_days"])
        self.data["calendar"] = cal

    def _apply_calendar_thoughts(self, ag: dict, day: str, traits: dict, events: list[str]) -> None:
        ctx = self._calendar().get("today") or calm.day_context(day)
        if ctx.get("holiday"):
            self.add_thought(ag, "holiday", f"resmî tatil: {ctx['holiday']}", +5, days=2)
        elif ctx.get("weekend"):
            self.add_thought(ag, "weekend", "hafta sonu", +3, days=2)
        cal = self._calendar()
        daily = cal.get("daily_bulletin")
        if isinstance(daily, dict) and daily.get("day") == day and not daily.get("news_pending"):
            th = (daily.get("effects") or {}).get("thought")
            if th and len(th) >= 3:
                self.add_thought(ag, str(th[0]), str(th[1]), int(th[2]), days=1)
        weekly = cal.get("weekly_event")
        if isinstance(weekly, dict) and weekly.get("day") and not weekly.get("news_pending"):
            try:
                age = (calm.parse_day(day) - calm.parse_day(str(weekly["day"]))).days
            except Exception:
                age = -1
            if 0 <= age < calm.WEEKLY_BIAS_DAYS:
                th = (weekly.get("effects") or {}).get("thought")
                if th and len(th) >= 3:
                    self.add_thought(ag, str(th[0]), str(th[1]), int(th[2]), days=2)
        if cal.get("outage"):
            self.add_thought(ag, "net_outage", "bağlantı sorunlu; surf kısıtlı", -3, days=1)

    def _fill_world_slot(
        self,
        slot: dict,
        day: str,
        client,
        budget: bg.DailyBudget | None,
    ) -> dict:
        """Tek slot (daily|weekly) için LLM doldur + clamp. K10: fail → pending."""
        if not slot.get("news_pending"):
            return {
                "status": "ok",
                "news": {
                    "headline": slot.get("headline"),
                    "body": slot.get("body"),
                    "tier": slot.get("tier"),
                },
            }
        if client is None:
            return {"status": "pending", "reason": "no_llm_config"}
        if budget is not None and budget.remaining() <= 0:
            return {"status": "skipped_budget"}

        cal = self._calendar()
        ctx = cal.get("today") or calm.day_context(day)
        eco = self._economy(day)
        all_news = [n for n in (cal.get("news") or []) if isinstance(n, dict)]
        # Tekrarsızlık penceresi: son 14 haber + geçmiş son 6 haftalık büyük olay (tekilleştirilmiş)
        recent_rows: list[dict] = []
        seen_keys: set[tuple[str, str]] = set()
        for n in all_news[-14:] + [x for x in all_news if x.get("tier") == "weekly"][-6:]:
            key = (str(n.get("day") or ""), str(n.get("headline") or ""))
            if key in seen_keys or not key[1]:
                continue
            seen_keys.add(key)
            recent_rows.append({
                "day": n.get("day"),
                "tier": n.get("tier"),
                "headline": n.get("headline"),
                "body": n.get("body"),
            })
        recent = recent_rows
        weekly = cal.get("weekly_event") if isinstance(cal.get("weekly_event"), dict) else None
        open_weekly = None
        if weekly and not weekly.get("news_pending") and weekly.get("headline"):
            open_weekly = {
                "day": weekly.get("day"),
                "headline": weekly.get("headline"),
                "body": weekly.get("body"),
            }
        weather = ctx.get("weather") if isinstance(ctx.get("weather"), dict) else calm.weather_for_day(day)
        banned = calm.banned_news_topics(recent, open_weekly if str(slot.get("tier") or "daily") == "daily" else None)
        tier = str(slot.get("tier") or "daily")
        previous_error: str | None = None
        parsed: dict | None = None
        last_reject = "invalid_response"
        relaxed = bool(self.data.get("self_directed"))
        for attempt in range(3):
            if attempt > 0 and budget is not None and budget.remaining() <= 0:
                return {"status": "skipped_budget"}
            payload = {
                "day": day,
                "tier": tier,
                "calendar": ctx,
                "market_regime": (eco.get("market") or {}).get("regime"),
                "recent_headlines": recent,
                "open_weekly_event": open_weekly,
                "banned_topics": banned,
            }
            if relaxed:
                payload.pop("banned_topics")
            if previous_error:
                payload["previous_error"] = previous_error
            prompt = json.dumps(payload, ensure_ascii=False, indent=2)
            try:
                obj = rd.parse_json_object(
                    rd.llm_complete(client, calm.NEWS_SYSTEM_OPEN if relaxed else calm.NEWS_SYSTEM, prompt, "news")
                )
            except bg.BudgetExhaustedError:
                return {"status": "skipped_budget"}
            except Exception as exc:
                return {"status": "pending", "reason": f"llm_failed:{type(exc).__name__}"}

            cand = calm.parse_llm_news(obj)
            if cand is None:
                last_reject = "invalid_response"
                previous_error = "Önceki yanıt geçersiz JSON şemasındaydı; headline, body ve axes zorunlu."
                continue

            if relaxed:
                problem = calm.news_problem(cand["headline"], cand["body"], recent,
                                            open_weekly if tier == "daily" else None, weather)
                if problem is None:
                    parsed = cand
                    break
                last_reject = problem
                previous_error = calm.NEWS_PROBLEM_TR[problem]
                continue

            if calm.news_contradicts_weather(cand["headline"], cand["body"], weather):
                last_reject = "weather_mismatch"
                previous_error = (
                    "Önceki haber takvimdeki havayla çelişti. "
                    f"Bugünün havası: {weather.get('label') or weather.get('condition')}. "
                    "Havayı tersine çevirmeden başka bir mahalle haberi yaz."
                )
                continue
            if calm.news_repeats_story(cand["headline"], cand["body"], recent):
                last_reject = "repeated_headline"
                previous_error = (
                    f"Önceki başlık ({cand['headline']!r}) son haberlerden birini tekrarladı. "
                    "recent_headlines içindeki konularla tamamen ilgisiz, yepyeni bir olay yaz."
                )
                continue
            if tier == "daily" and calm.news_contradicts_open_weekly(
                cand["headline"], cand["body"], open_weekly
            ):
                last_reject = "contradicts_weekly"
                previous_error = (
                    "Önceki günlük bülten açık haftalık büyük olayla çelişti; çelişmeyen başka bir günlük konu yaz."
                )
                continue
            if calm.news_repeats_topic(cand["headline"], cand["body"], recent):
                last_reject = "repeated_topic"
                previous_error = (
                    "Önceki haber son günlerin konusunu yeni cümleyle tekrarladı. "
                    f"Yasak konular: {', '.join(banned) or 'son gündem'}. "
                    "Bu konulardan tamamen ayrı, yepyeni bir mahalle haberi yaz."
                )
                continue
            if tier == "daily" and calm.daily_echoes_weekly(
                cand["headline"], cand["body"], open_weekly
            ):
                last_reject = "echoes_weekly"
                previous_error = (
                    "Önceki günlük bülten haftalık olayın konusunu yeniden anlattı. "
                    "Haftalık kart o olayı taşır; günlük gazete başka bir konu yazmalı."
                )
                continue
            parsed = cand
            break

        if parsed is None:
            if last_reject == "invalid_response":
                return {"status": "invalid_response"}
            return {"status": "pending", "reason": last_reject}
        effects = calm.clamp_axes(tier, parsed.get("axes"))
        if relaxed:
            effects = {k: v for k, v in effects.items() if not k.endswith("_bias")}
        slot["news_pending"] = False
        slot["headline"] = parsed["headline"]
        slot["body"] = parsed["body"]
        slot["axes"] = parsed.get("axes") or {}
        slot["effects"] = effects
        if tier == "weekly":
            self._apply_effects_to_economy(day, effects)

        news_row = {
            "day": day,
            "tier": tier,
            "headline": parsed["headline"],
            "body": parsed["body"],
            "chips": calm.real_chips(calm.touch_chips(effects)) if relaxed else calm.touch_chips(effects),
        }
        cal.setdefault("news", []).append(news_row)
        cal["news"] = cal["news"][-40:]
        self.data["calendar"] = cal
        return {"status": "published", "news": news_row, "slot": slot}

    def generate_world_news(self, day: str, client, budget: bg.DailyBudget | None = None) -> dict:
        """Pending weekly (önce) + daily slotları doldur. K10: fail → pending."""
        self.ensure_world_day(day)
        cal = self._calendar()
        published: list[dict] = []
        last_status = "no_event"

        weekly = cal.get("weekly_event")
        weekly_same_week = False
        if isinstance(weekly, dict) and weekly.get("day"):
            try:
                weekly_same_week = calm.iso_week_key(str(weekly["day"])) == calm.iso_week_key(day)
            except Exception:
                weekly_same_week = weekly.get("day") == day
        if isinstance(weekly, dict) and weekly.get("news_pending") and weekly_same_week:
            res = self._fill_world_slot(weekly, day, client, budget)
            last_status = res.get("status", last_status)
            if res.get("status") == "published":
                published.append(res["news"])
            elif res.get("status") in ("pending", "skipped_budget", "invalid_response"):
                if published:
                    return {
                        "status": "published",
                        "news": published[-1],
                        "all": published,
                        "partial": True,
                        "reason": res.get("reason") or res.get("status"),
                    }
                return res

        cal = self._calendar()
        daily = cal.get("daily_bulletin")
        if isinstance(daily, dict) and daily.get("day") == day and daily.get("news_pending"):
            res = self._fill_world_slot(daily, day, client, budget)
            last_status = res.get("status", last_status)
            if res.get("status") == "published":
                published.append(res["news"])
            elif res.get("status") in ("pending", "skipped_budget", "invalid_response"):
                if published:
                    return {
                        "status": "published",
                        "news": published[-1],
                        "all": published,
                        "partial": True,
                        "reason": res.get("reason") or res.get("status"),
                    }
                return res

        cal = self._calendar()
        cal["active_event"] = cal.get("weekly_event")
        self.data["calendar"] = cal
        if published:
            return {"status": "published", "news": published[-1], "all": published}
        if last_status == "no_event":
            d = cal.get("daily_bulletin") if isinstance(cal.get("daily_bulletin"), dict) else {}
            if d.get("day") == day and not d.get("news_pending"):
                return {
                    "status": "ok",
                    "news": {
                        "headline": d.get("headline"),
                        "body": d.get("body"),
                        "tier": "daily",
                    },
                }
            return {"status": "no_event"}
        return {"status": last_status}

    MEMORIAL_SYSTEM = """Vefat eden bir kişi için kısa, saygılı bir anıt metni yaz.

Kurallar:
- Gerçek kişi/olay kopyalama; metinde asla "kurgusal", "hayali", "simülasyon", "oyun" kelimeleri geçmesin.
- 1–2 cümle, Türkçe, ≤160 karakter.
- Verilen ölüm nedeni ve bağlama uygun, duygusal ama abartısız.
- Yalnızca JSON: {"epitaph":str}
"""

    def generate_memorial_note(
        self,
        agent_id: str,
        client,
        budget: bg.DailyBudget | None = None,
    ) -> dict:
        """Ölüm anıtı LLM metni. Fail → death_note boş kalır (web Bekliyor)."""
        ag = self.get_agent(agent_id)
        if ag.get("alive"):
            return {"status": "alive"}
        if ag.get("death_note") and not ag.get("memorial_pending"):
            return {"status": "ok", "epitaph": ag["death_note"]}
        if client is None:
            return {"status": "pending", "reason": "no_llm_config"}
        if budget is not None and budget.remaining() <= 0:
            return {"status": "skipped_budget"}
        prompt = json.dumps({
            "name": ag.get("name"),
            "archetype": ag.get("archetype"),
            "age": ag.get("age"),
            "death_cause": ag.get("death_cause"),
            "death_room": ag.get("death_room"),
            "death_day": ag.get("death_day"),
            "context": ag.get("death_context_note") or "",
        }, ensure_ascii=False, indent=2)
        try:
            obj = rd.parse_json_object(rd.llm_complete(client, self.MEMORIAL_SYSTEM, prompt, "memorial"))
        except bg.BudgetExhaustedError:
            return {"status": "skipped_budget"}
        except Exception as exc:
            return {"status": "pending", "reason": f"llm_failed:{type(exc).__name__}"}
        epitaph = str((obj or {}).get("epitaph") or "").strip()[:160]
        if not epitaph:
            return {"status": "invalid_response"}
        ag["death_note"] = epitaph
        ag["memorial_pending"] = False
        for m in self.data.get("memorials") or []:
            if m.get("agent_id") == agent_id:
                m["death_note"] = epitaph
                m["memorial_pending"] = False
                break
        self.save()
        return {"status": "published", "epitaph": epitaph}

    def needs_life_goal(self, agent_id: str) -> bool:
        ag = self.get_agent(agent_id)
        if not ag["alive"]:
            return False
        g = glm.normalize_goal(ag.get("life_goal"))
        if lch.is_on(ag) and lch.goal_rest(ag, str(ag.get("last_sim_day") or "")):
            return False
        title = str(g.get("title") or "").casefold()
        if (g.get("status") == glm.STATUS_ACTIVE and "stajyer" in title
                and int((ag.get("career") or {}).get("tier") or 1) > 1):
            ag["life_goal_regen_pending"] = True
        if ag.get("life_goal_regen_pending"):
            return True
        if g["status"] in (glm.STATUS_NONE, glm.STATUS_PENDING, glm.STATUS_COMPLETED, glm.STATUS_LOST, glm.STATUS_ABANDONED):
            return True
        return False

    def generate_life_goal(
        self,
        agent_id: str,
        day: str,
        character: dict,
        client,
        budget: bg.DailyBudget | None = None,
        peers: list[dict] | None = None,
    ) -> dict:
        """Doğum / evre / bitiş / kayıp sonrası yaşam amacı üretir (K10)."""
        ag = self.get_agent(agent_id, character.get("name", ""), character.get("archetype", ""))
        if not ag["alive"]:
            return {"status": "skipped"}
        goal = glm.normalize_goal(ag.get("life_goal"))

        if client is None:
            goal["status"] = glm.STATUS_PENDING
            goal["pending_reason"] = "no_llm_config"
            ag["life_goal"] = goal
            return {"status": "pending", "reason": "no_llm_config"}
        if budget is not None and budget.remaining() <= 0:
            goal["status"] = glm.STATUS_PENDING
            goal["pending_reason"] = "budget"
            ag["life_goal"] = goal
            return {"status": "skipped_budget"}

        t = pers.life_axes(character.get("axes") or character.get("traits"))
        surplus = glm.estimate_daily_surplus(ag["money"], float(t.get("work_drive", 0.5)), ag.get("rent_amount", DEFAULT_RENT_AMOUNT))
        avoid_items = [
            str((g.get("target") or {}).get("item") or "")
            for other in self.data.get("agents", {}).values()
            for g in [glm.normalize_goal(other.get("life_goal"))]
            if glm.is_money_goal(g) and (g.get("target") or {}).get("item")
        ]
        avoid_items += lch.owned_items(ag)
        avoid_items += [
            str(x.get("item") or "")
            for uid, owner in (self.data.get("unique_items") or {}).items()
            for x in [{"item": uid}]
        ]
        peer_rows = [
            {"agent_id": p.get("agent_id"), "name": p.get("name", p.get("agent_id")),
             **(p.get("goal_context") or {})}
            for p in (peers or [])
            if p.get("agent_id") and p.get("agent_id") != agent_id
        ]
        previous_error: str | None = None
        parsed: dict | None = None
        last_reason = "invalid_response"
        extra = lch.goal_prompt(ag, day) if lch.is_on(ag) else {}
        for attempt in range(2):
            if attempt > 0 and budget is not None and budget.remaining() <= 0:
                goal["status"] = glm.STATUS_PENDING
                goal["pending_reason"] = "budget"
                ag["life_goal"] = goal
                return {"status": "skipped_budget"}
            payload = {
                "day": day,
                "me": {
                    "name": character.get("name", ""),
                    "personality": pers.llm_personality_of(character),
                    "age": ag.get("age"),
                    "life_stage": ag.get("life_stage"),
                    "retired": bool(ag.get("retired")),
                    "career": crm.summary_for_prompt(ag.get("career")),
                    "money": ag.get("money"),
                    "debt": ag.get("debt"),
                    "health": ag.get("health"),
                },
                "previous_goal": glm.summary_for_prompt(goal) if goal.get("title") else None,
                "completed_goals": (ag.get("completed_goals") or [])[-3:],
                "peers": peer_rows[:8],
                "active_goals": [other["life_goal"]["title"] for other in self.data["agents"].values()
                                 if other is not ag and (other.get("life_goal") or {}).get("title")
                                 and other["life_goal"].get("status") == glm.STATUS_ACTIVE][:20],
                "avoid_items": [x for x in avoid_items if x][:20],
                "catalog_atoms": glm.GOAL_ATOMS,
                "price_band_hint": {"item_price": "Eşyanın makul piyasa fiyatını kullan. Birikim süresi fiyatı belirlemez."} if ag.get("career_v2") else {
                    "daily_surplus": int(surplus),
                    "min_days": glm.PURCHASE_MIN_DAYS,
                    "max_days": glm.PURCHASE_MAX_DAYS,
                },
                **extra,
            }
            if previous_error:
                payload["previous_error"] = previous_error
            prompt = json.dumps(payload, ensure_ascii=False, indent=2)
            try:
                obj = rd.parse_json_object(rd.llm_complete(
                    client, glm.GOAL_SYSTEM + (glm.CHOICE_NOTE if extra else ""), prompt, "goal"))
            except bg.BudgetExhaustedError:
                goal["status"] = glm.STATUS_PENDING
                goal["pending_reason"] = "budget"
                ag["life_goal"] = goal
                return {"status": "skipped_budget"}
            except Exception as exc:
                goal["status"] = glm.STATUS_PENDING
                goal["pending_reason"] = f"llm_failed:{type(exc).__name__}"
                ag["life_goal"] = goal
                ag["life_goal_attempt_day"] = day
                return {"status": "pending", "reason": goal["pending_reason"]}

            if extra and lch.goal_declined(ag, day, obj):
                return {"status": "resting", "why": lch.goal_rest(ag, day)["why"]}

            cand = glm.parse_llm_goal(
                obj,
                peers=peer_rows,
                avoid_items=avoid_items,
                daily_surplus=surplus,
                life_stage=str(ag.get("life_stage") or ""),
                health=ag.get("health"),
                debt=ag.get("debt"),
                catalog=glm.GOAL_ATOMS,
                market_price=bool(ag.get("career_v2")),
            )
            if cand is None:
                last_reason = "invalid_response"
                previous_error = (
                    "Önceki yanıt geçersizdi: measure (tier|money|bond|catalog_minutes|health|debt), "
                    "title, why, en az 3 kısa adım içeren milestones listesi ve uygun target alanları zorunlu."
                )
                continue

            item = (cand.get("target") or {}).get("item") or ""
            if item and any(glm.similar_purchase(item, prev) for prev in avoid_items):
                previous_error = "Bu ürün başka bir hedefe çok benziyor. Farklı bir ilgi ya da mesleki amaç seç."
                last_reason = "similar_purchase"
                continue

            # grand_purchase tekil çakışma: başka sahibi varsa reddet (K10 sahte yok → pending)
            if glm.is_money_goal(cand) and (cand.get("target") or {}).get("unique_id"):
                uid = str((cand.get("target") or {}).get("unique_id") or "")
                owner = (self.data.get("unique_items") or {}).get(uid)
                if owner and owner != agent_id:
                    last_reason = "unique_taken"
                    previous_error = "Önceki para amacı ürünü başka karakterde var; farklı bir ürün veya ölçüt seç."
                    continue
            parsed = cand
            break

        if parsed is None:
            goal["status"] = glm.STATUS_PENDING
            goal["pending_reason"] = last_reason
            ag["life_goal"] = goal
            ag["life_goal_attempt_day"] = day
            out_err = {"status": "invalid_response"}
            if last_reason == "unique_taken":
                out_err["reason"] = "unique_taken"
            return out_err

        parsed["set_day"] = day
        ag["life_goal"] = parsed
        if extra:
            lch.goal_set(ag, day)
        ag["life_goal_regen_pending"] = False
        ag["life_goal_attempt_day"] = day
        self.add_thought(ag, "new_life_goal", f"yeni amaç: {parsed['title']}", +8, days=3)
        ag.setdefault("_goal_events", []).append({
            "day": day, "kind": "set", "title": parsed["title"], "kind_goal": parsed["kind"],
        })
        return {"status": "active", "life_goal": glm.summary_for_prompt(parsed)}

    def ensure_life_goal(
        self,
        agent_id: str,
        day: str,
        character: dict,
        client,
        budget: bg.DailyBudget | None = None,
        peers: list[dict] | None = None,
    ) -> dict:
        if not self.needs_life_goal(agent_id):
            return {"status": "ok"}
        ag = self.get_agent(agent_id)
        if ag.get("life_goal_attempt_day") == day and not ag.get("life_goal_regen_pending"):
            return {"status": "pending", "reason": "already_attempted_today"}
        return self.generate_life_goal(agent_id, day, character, client, budget, peers=peers)

    def generate_ai_order(self, agent_id: str, day: str, character: dict, digest: str,
                          client, budget: bg.DailyBudget | None = None, *, defer: bool = False) -> dict:
        """LLM'den kurgusal mağaza siparişi veya birikim hedefi ister (K10: fail/bütçe → yok)."""
        ag = self.get_agent(agent_id, character.get("name", ""), character.get("archetype", ""))
        if not ag["alive"]:
            return {"status": "skipped_dead"}
        if client is None:
            return {"status": "pending", "reason": "no_llm_config"}
        if budget is not None and budget.remaining() <= 0:
            return {"status": "skipped_budget"}
        # Yoksulluk: kira rezervi / borç / gecikme varken LLM sipariş çağrısı yok
        rent_floor = int(ag.get("rent_amount") or DEFAULT_RENT_AMOUNT) + 2500
        if int(ag.get("debt") or 0) > 0 or int(ag.get("rent_overdue_days") or 0) > 0 or ag["money"] < rent_floor:
            return {"status": "skipped_broke"}
        # Idempotency: aynı gün ikinci sipariş/hedef denemesi yok (restart / tekrar start_day).
        if ag.get("ai_order_day") == day:
            return {"status": "already_done_today"}

        raw_traits = character.get("axes") or character.get("traits")
        t = pers.life_axes(raw_traits)
        # L6: mevsim etiketi sipariş ilhamına girer
        cal_today = self._calendar().get("today") or calm.day_context(day)
        season_tag = str(cal_today.get("catalog_tag") or "")
        village_recent: list[str] = []
        for other_ag in self.data.get("agents", {}).values():
            for o in other_ag.get("orders", [])[-4:]:
                if o.get("item"):
                    village_recent.append(o["item"])
        prompt = json.dumps({
            "day": day,
            "season_catalog_tag": season_tag,
            "me": {
                "name": character.get("name", ""),
                "personality": pers.llm_personality_of(character),
            },
            "money": ag["money"],
            "debt": ag["debt"],
            "rent_due_in_days": ag["rent_due_in_days"],
            "rent_amount": ag["rent_amount"],
            "savings_goal": ag["savings_goal"],
            "digest": digest[:500],
            "recent_orders": [o["item"] for o in ag["orders"][-5:]],
            "avoid_items": village_recent[-15:],
        }, ensure_ascii=False, indent=2)
        try:
            obj = rd.parse_json_object(rd.llm_complete(client, ORDER_SYSTEM, prompt, "order"))
        except bg.BudgetExhaustedError:
            return {"status": "skipped_budget"}
        except Exception as exc:
            return {"status": "pending", "reason": f"llm_failed:{type(exc).__name__}"}
        ag["ai_order_day"] = day

        ord_data = obj.get("order")
        if not ord_data or not isinstance(ord_data, dict):
            return {"status": "no_order"}

        shop = str(ord_data.get("shop", "")).strip()
        item = str(ord_data.get("item", "")).strip()
        reason = str(ord_data.get("reason", "")).strip()
        try:
            price = int(ord_data.get("price", 0))
        except Exception:
            return {"status": "rejected_invalid_price"}
        if price <= 0 or not shop or not item:
            return {"status": "rejected_invalid_order"}

        # Düzenli karakter kira güvencesini koruyarak harcar; yetmiyorsa birikim hedefi koyar
        rent_reserve = ag["rent_amount"] if (t["orderliness"] >= 0.45 and ag["rent_due_in_days"] <= 5) else 0
        if price <= ag["money"] - rent_reserve:
            if defer:
                ag["_pending_shop"] = {
                    "day": day, "shop": ct.truncate_natural(shop, 80), "item": ct.truncate_natural(item, 80),
                    "price": price, "reason": ct.truncate_natural(reason, 120),
                }
                return {"status": "queued", "order": dict(ag["_pending_shop"])}
            return self.place_order(agent_id, day, shop, item, price, ct.truncate_natural(reason, 120))
        if price <= MAX_GOAL_PRICE:
            ag["savings_goal"] = {
                "shop": ct.truncate_natural(shop, 80),
                "item": ct.truncate_natural(item, 80),
                "target_price": price,
                "saved": max(0, ag["money"] - rent_reserve),
                "reason": ct.truncate_natural(reason, 120),
                "set_day": day,
            }
            return {"status": "goal_set", "savings_goal": ag["savings_goal"]}
        return {"status": "rejected_insufficient_funds", "price": price, "money": ag["money"]}

    # ---- Sosyal Keşif (§10.3) ----

    def daily_discovery(self, agent_id: str, day: str, all_agent_ids: list[str], count: int = 3) -> list[str]:
        """Günde 1–3 profil önerisi (deterministik, kendisi hariç)."""
        others = [x for x in sorted(all_agent_ids) if x != agent_id]
        if not others:
            return []
        ranked = sorted(
            others,
            key=lambda x: hashlib.sha256(f"{day}|{agent_id}|{x}".encode()).hexdigest(),
        )
        picks = ranked[: max(1, min(3, count))]
        ag = self.get_agent(agent_id)
        ag["discovery"] = [d for d in ag.get("discovery", []) if d.get("day") != day]
        ag["discovery"].append({"day": day, "suggestions": picks})
        ag["discovery"] = ag["discovery"][-14:]
        return picks
