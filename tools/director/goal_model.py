#!/usr/bin/env python3
"""L4 — Yaşam amacı (§13.6).

Ürün kararları (28 Aralık 2026):
- Amaç türü kapalı liste değildir. Ölçüt yalnız dünya niceliğidir.
- İlerleme yalnız host'ta; LLM bildiremez.
- Para ölçütünde fiyat sıkışır; ürün adı varsa dünyada tekil.
- Aktif hedef depresyon birikimini yumuşatır; kayıp mood/kriz baskısı üretir.
"""
from __future__ import annotations

from econ_model import WEEKLY_RENT

from typing import Any

GOAL_MEASURES = frozenset({
    "tier",
    "money",
    "bond",
    "catalog_minutes",
    "health",
    "debt",
})

STATUS_NONE = "none"
STATUS_PENDING = "pending"
STATUS_ACTIVE = "active"
STATUS_COMPLETED = "completed"
STATUS_LOST = "lost"
STATUS_ABANDONED = "abandoned"

PURPOSE_THOUGHT_DELTA = 4
MILESTONE_THOUGHT_DELTA = 10
MILESTONE_THOUGHT_DAYS = 5
STALL_DAYS = 30
STALL_THOUGHT_DELTA = -6
COMPLETE_THOUGHT_DELTA = 20
COMPLETE_THOUGHT_DAYS = 7
LOST_THOUGHT_DELTA = -15
LOST_THOUGHT_DAYS = 5
LOST_DEPRESSION_ADD = 12
DEPRESSION_SHIELD = 0.65

PURCHASE_MIN_DAYS = 60
PURCHASE_MAX_DAYS = 400
PURCHASE_PRICE_FLOOR = 800
PURCHASE_PRICE_CEIL = 80000

DEFAULT_CATALOG_ATOMS = ("ders", "pc_surf", "mail", "egzersiz")
GOAL_ATOMS = {
    "kitap": "kitap okuma", "ders": "ders çalışma", "egzersiz": "egzersiz", "yoga": "yoga",
    "dans": "dans", "enstruman": "enstrüman çalma", "cizim": "çizim", "hikaye_yaz": "hikâye yazma",
    "gunluk": "günlük tutma", "nefes": "nefes egzersizi", "sudoku": "sudoku", "bilmece": "bilmece",
    "disari": "dışarı çıkma", "foto_arsiv": "fotoğraf arşivi", "turnuva": "turnuva",
    "pc_surf": "bilgisayarda çalışma", "mail": "yazışma", "muzik": "müzik dinleme",
    "dinlen": "dinlenme", "ortak_oyku": "ortak öykü yazma", "cilt_bakim": "cilt bakımı",
    "gardrop_ayikla": "dolap düzenleme", "tel_chat": "arkadaşlarla yazışma", "dizi": "dizi izleme",
}
DEFAULT_BOND_MIN = 70
DEFAULT_HEALTH = 70
DEFAULT_TIER = 4

GOAL_SYSTEM = """Evde yaşayan bir karakter için özgün bir yaşam amacı oluştur.

Kurallar:
- Önce kişinin hayatındaki eksikliği düşün. Ürün almak yerine beceri, eser, arkadaşlık veya mesleki gelişim hedeflerine de yer ver.
- Bir uğraş ya da eser için catalog_minutes ile gerçek çalışma süresini, arkadaşlık için bond kullan. Bugünkü kademeden ileri bir terfi isteyebilirsin.
- active_goals alışveriş ağırlıklıysa kişiye uyan farklı bir yönü önceliklendir. Satın alma ancak kişinin asıl isteği o eşyanın kendisiyse anlamlı.
- measure yalnızca: tier | money | bond | catalog_minutes | health | debt
- title ve why Türkçe; gerçek marka/ürün kopyalama. why alanında bu amacın tam ne anlama geldiğini ve karakterin bunu neden istediğini sade, anlaşılır 1–2 cümleyle açıkla.
- Yazdığın metinlerin içinde ASLA "kurgusal", "hayali", "simülasyon", "oyun", "yapay" gibi dışarıdan bakan ifadeler kullanma; bu dünyanın gerçek bir parçasıymış gibi doğal anlat.
- milestones 3–5 kısa metin basamağı; her basamak seçtiğin ölçütte ilerlemeyi anlatsın.
- title somut olsun: neye ulaşılacağı ilk bakışta anlaşılsın. "Denge", "sükunet", "huzur" gibi soyut başlıklardan kaçın.
- Amaç, target.value değerine ulaşıldığı gün biter. Metinde ölçütün saymadığı şartlar (örneğin "yirmi gün boyunca") uydurma.
- completed_goals doluysa son tamamlanan amaçtan farklı bir measure ve farklı bir konu seç.
- target.measure değerine göre:
  tier: {"value":3..5}
  money: {"value":int} veya {"value":int,"item":str,"price":int}  (fiyat host sıkıştırır)
  bond: {"value":50..95,"peer_id":str}  (yalnız peers listesinden)
  catalog_minutes: {"value":600..12000,"atoms":[yalnız catalog_atoms içindeki anahtarlar]}
  health: {"value":60..95}
  debt: {"value":0..}  (borç bu değere insin)
- peers boşsa bond seçme.
- bond, karşı tarafın bu karaktere ne kadar yakın hissettiğini ölçer: 0 hiç tanımamak, 25 birkaç gündür konuşulan tanıdık, 50 haftalar içinde güven oluşmuş arkadaş, 75 uzun süredir her şeyi paylaşılan yakın arkadaş. peers içindeki bilgiler gerçek geçmişi gösterir; orada olmayan bir geçmiş ya da ortak ilgi uydurma. Bu insanlar birbiriyle yalnız internetten yazışır.
- avoid_items ve active_goals içindeki ürünlerin benzerlerini, aynı hobiye yönelik başka ekipmanları veya aynı amacı farklı sözcüklerle seçme. Kendi başka bir ilginden yola çık.
- Yalnızca JSON döndür.

Çıktı:
{"title":str,"why":str,"milestones":[str,...],"measure":str,"target":{...}}
"""


CHOICE_NOTE = """
- instruction alanına uy. memory karakterin anıları ve çıkardığı derslerdir. dropped_goals içindeki amaçları aynı biçimde yeniden önerme.
"""


def similar_purchase(item: str, previous: str) -> bool:
    """Ürün adları değişse bile aynı ekipman ailesini tanı."""
    def terms(text):
        text = text.casefold().replace("ı", "i").replace("\u0307", "")
        return {word for word in text.split() if len(word) >= 4 and word not in
                {"yeni", "için", "seti", "almak", "profesyonel", "bakim", "taşinabilir"}}
    left, right = terms(item), terms(previous)
    if not left or not right:
        return False
    for stems in (("fotoğraf", "objektif", "lens", "kamera"), ("plak", "pikap"), ("bisiklet", "pedal")):
        if all(any(w.startswith(stems) for w in side) for side in (left, right)):
            return True
    return len(left & right) >= max(1, min(len(left), len(right)) * 0.65)


def empty_goal() -> dict[str, Any]:
    return {
        "status": STATUS_NONE,
        "kind": "",
        "measure": "",
        "title": "",
        "why": "",
        "milestones": [],
        "milestone_done": [],
        "target": {},
        "progress": 0.0,
        "days_active": 0,
        "days_since_progress": 0,
        "last_progress": 0.0,
        "set_day": "",
        "pending_reason": "",
        "lost_day": "",
        "completed_day": "",
    }


def _measure_of(raw: dict | None) -> str:
    if not isinstance(raw, dict):
        return ""
    m = str(raw.get("measure") or raw.get("kind") or "").strip()
    legacy = {
        "career_peak": "tier",
        "grand_purchase": "money",
        "bond_goal": "bond",
        "mastery_project": "catalog_minutes",
        "stability": "health",
    }
    return legacy.get(m, m)


def normalize_goal(raw: dict | None) -> dict[str, Any]:
    g = empty_goal()
    if not isinstance(raw, dict):
        return g
    g.update({k: raw[k] for k in g.keys() if k in raw})
    if g["status"] not in (
        STATUS_NONE, STATUS_PENDING, STATUS_ACTIVE,
        STATUS_COMPLETED, STATUS_LOST, STATUS_ABANDONED,
    ):
        g["status"] = STATUS_NONE
    measure = _measure_of(raw)
    if measure and measure not in GOAL_MEASURES:
        measure = ""
    g["measure"] = measure
    g["kind"] = measure
    ms = g.get("milestones") or []
    if not isinstance(ms, list):
        ms = []
    g["milestones"] = [str(x).strip()[:80] for x in ms[:5] if str(x).strip()]
    done = g.get("milestone_done") or []
    if not isinstance(done, list):
        done = []
    while len(done) < len(g["milestones"]):
        done.append(False)
    g["milestone_done"] = [bool(x) for x in done[: len(g["milestones"])]]
    if not isinstance(g.get("target"), dict):
        g["target"] = {}
    g["progress"] = float(max(0.0, min(1.0, g.get("progress") or 0.0)))
    return g


def estimate_daily_surplus(money: int, work_drive: float, rent_amount: int = WEEKLY_RENT) -> float:
    work = max(0.2, min(1.0, work_drive)) * 520.0 * 5.0
    burn = (rent_amount / 7.0) + 400.0
    surplus = max(40.0, work - burn + max(0, money) * 0.002)
    return surplus


def clamp_purchase_price(raw_price: int | float, daily_surplus: float) -> int:
    lo = int(round(daily_surplus * PURCHASE_MIN_DAYS))
    hi = int(round(daily_surplus * PURCHASE_MAX_DAYS))
    lo = max(PURCHASE_PRICE_FLOOR, lo)
    hi = min(PURCHASE_PRICE_CEIL, max(lo + 500, hi))
    try:
        p = int(raw_price)
    except Exception:
        p = (lo + hi) // 2
    return int(max(lo, min(hi, p)))


def atom_minutes_from_agenda(agenda: dict | None) -> dict[str, float]:
    out: dict[str, float] = {}
    if not agenda:
        return out
    for b in agenda.get("blocks") or []:
        atoms = [a for a in (b.get("atoms") or []) if a]
        if not atoms:
            continue
        share = float(b.get("dur_min") or 0) / len(atoms)
        for a in atoms:
            out[a] = out.get(a, 0.0) + share
    return out


def _num(raw: Any, default: float) -> float:
    try:
        return float(raw)
    except (TypeError, ValueError):
        return float(default)


def parse_llm_goal(
    obj: dict,
    *,
    peers: list[dict] | None = None,
    avoid_items: list[str] | None = None,
    daily_surplus: float = 200.0,
    life_stage: str = "",
    health: int | float | None = None,
    debt: int | float | None = None,
    catalog: dict | None = None,
    market_price: bool = False,
) -> dict[str, Any] | None:
    """LLM çıktısını doğrular; geçersizse None (K10)."""
    del life_stage
    if not isinstance(obj, dict):
        return None
    measure = _measure_of(obj)
    if measure not in GOAL_MEASURES:
        return None
    import content_tone as ct
    title = ct.truncate_natural(str(obj.get("title", "")), 80)
    why = ct.truncate_natural(str(obj.get("why", "")), 160)
    if not title or not why:
        return None
    ms = obj.get("milestones")
    if not isinstance(ms, list) or len(ms) < 3:
        return None
    milestones = [str(x).strip()[:80] for x in ms[:5] if str(x).strip()]
    if len(milestones) < 3:
        return None
    raw_target = obj.get("target") if isinstance(obj.get("target"), dict) else {}
    peer_ids = {str(p.get("agent_id")) for p in (peers or []) if p.get("agent_id")}
    target: dict[str, Any] = {}

    if measure == "tier":
        tier = int(_num(raw_target.get("value", raw_target.get("tier", DEFAULT_TIER)), DEFAULT_TIER))
        target["value"] = max(3, min(5, tier))
        target["tier"] = target["value"]
    elif measure == "money":
        item = str(raw_target.get("item", "")).strip()[:80]
        raw_price = raw_target.get("price", raw_target.get("value", 5000))
        if item and market_price:
            try:
                quoted = int(raw_price)
            except (TypeError, OverflowError, ValueError):
                return None
            if quoted <= 0:
                return None
            price = max(PURCHASE_PRICE_FLOOR, min(PURCHASE_PRICE_CEIL, quoted))
        else:
            price = clamp_purchase_price(raw_price, daily_surplus)
        target = {"value": price, "price": price}
        if item:
            for a in avoid_items or []:
                if item.lower() == str(a).lower():
                    return None
            unique_id = "uniq-" + "".join(ch.lower() if ch.isalnum() else "-" for ch in item)[:48].strip("-")
            target["item"] = item
            target["unique_id"] = unique_id
    elif measure == "bond":
        if not peer_ids:
            return None
        peer = str(raw_target.get("peer_id", "")).strip()
        if peer not in peer_ids:
            peer = sorted(peer_ids)[0]
        need = int(_num(raw_target.get("value", raw_target.get("bond_min", DEFAULT_BOND_MIN)), DEFAULT_BOND_MIN))
        target = {"peer_id": peer, "value": max(50, min(95, need)), "bond_min": max(50, min(95, need))}
    elif measure == "catalog_minutes":
        atoms = raw_target.get("atoms")
        if not isinstance(atoms, list) or not atoms:
            return None
        atoms = [str(a).strip() for a in atoms[:6] if str(a).strip()]
        if not atoms:
            return None
        if catalog:
            atoms = [a for a in atoms if a in catalog]
            if not atoms:
                return None
        if raw_target.get("value") is None and raw_target.get("hours_needed") is None:
            return None
        minutes = _num(raw_target.get("value"), 0)
        if minutes <= 0 and raw_target.get("hours_needed") is not None:
            minutes = _num(raw_target.get("hours_needed"), 0) * 60.0
        if minutes <= 0:
            return None
        target = {
            "atoms": atoms,
            "value": max(60.0, min(12000.0, minutes)),
            "minutes_done": 0.0,
        }
    elif measure == "health":
        need = int(_num(raw_target.get("value", raw_target.get("health_min", DEFAULT_HEALTH)), DEFAULT_HEALTH))
        need = max(55, min(95, need))
        if health is not None and int(health) >= need:
            return None
        target = {"value": need, "start": None}
    elif measure == "debt":
        need_debt = int(_num(raw_target.get("value", 0), 0))
        need_debt = max(0, need_debt)
        if debt is not None and int(debt) <= need_debt:
            return None
        target = {"value": need_debt, "start": None}
    else:
        return None

    g = empty_goal()
    g.update({
        "status": STATUS_ACTIVE,
        "kind": measure,
        "measure": measure,
        "title": title,
        "why": why,
        "milestones": milestones,
        "milestone_done": [False] * len(milestones),
        "target": target,
        "progress": 0.0,
        "days_active": 0,
        "days_since_progress": 0,
        "last_progress": 0.0,
        "pending_reason": "",
    })
    return g


def _milestone_index(progress: float, n: int) -> int:
    if n <= 0:
        return 0
    return min(n, int(progress * n + 1e-9))


def evaluate_day(goal: dict, ctx: dict[str, Any]) -> dict[str, Any]:
    """Bir gün ilerleme hesabı. goal yerinde güncellenir."""
    out: dict[str, Any] = {
        "advanced": False,
        "purpose_day": False,
        "milestone_hit": None,
        "completed": False,
        "lost": False,
        "progress": float(goal.get("progress") or 0.0),
        "stalled": False,
    }
    if goal.get("status") != STATUS_ACTIVE:
        return out

    measure = _measure_of(goal)
    goal["measure"] = measure
    goal["kind"] = measure
    target = goal.setdefault("target", {})
    old = float(goal.get("progress") or 0.0)
    new = old
    lost = False

    if measure == "tier":
        need = max(1, int(target.get("value", target.get("tier", DEFAULT_TIER))))
        have = int(ctx.get("career_tier") or 1)
        new = min(1.0, have / need)
        if have >= need:
            new = 1.0
    elif measure == "money":
        uid = str(target.get("unique_id", ""))
        owners = ctx.get("unique_owners") or {}
        owner = owners.get(uid) if uid else None
        if owner and owner != ctx.get("agent_id"):
            lost = True
        else:
            price = max(1, int(target.get("price", target.get("value", 1)) or 1))
            money = int(ctx.get("money") or 0)
            new = min(1.0, money / price)
            if money >= price:
                new = 1.0
    elif measure == "bond":
        bond = int(ctx.get("bond_to_peer") or 0)
        need = int(target.get("value", target.get("bond_min", DEFAULT_BOND_MIN)))
        new = min(1.0, bond / max(1, need))
        if bond >= need:
            new = 1.0
    elif measure == "catalog_minutes":
        atoms = target.get("atoms") or list(DEFAULT_CATALOG_ATOMS)
        am = ctx.get("atom_minutes") or {}
        gained = sum(float(am.get(a, 0.0)) for a in atoms)
        target["minutes_done"] = float(target.get("minutes_done", 0.0)) + gained
        if "hours_done" in target:
            target["hours_done"] = target["minutes_done"] / 60.0
        need = float(target.get("value") or (float(target.get("hours_needed") or 80) * 60.0))
        new = min(1.0, target["minutes_done"] / max(1.0, need))
    elif measure == "health":
        health_now = int(ctx.get("health") or 0)
        need = int(target.get("value", target.get("health_min", DEFAULT_HEALTH)))
        if target.get("start") is None:
            target["start"] = health_now
        start = int(target.get("start") or 0)
        if health_now >= need and start < need:
            new = 1.0
        elif start >= need:
            new = 0.0
        else:
            new = min(0.99, health_now / max(1, need))
    elif measure == "debt":
        debt = int(ctx.get("debt") or 0)
        need = int(target.get("value", 0))
        if target.get("start") is None:
            target["start"] = debt
        start = int(target.get("start") or 0)
        if debt <= need and start > need:
            new = 1.0
        elif start <= need:
            new = 0.0
        else:
            new = min(0.99, max(0.0, (start - debt) / max(1, start - need)))
    else:
        return out

    if lost:
        goal["status"] = STATUS_LOST
        goal["progress"] = new
        out["lost"] = True
        out["progress"] = new
        return out

    goal["days_active"] = int(goal.get("days_active", 0)) + 1
    advanced = new > old + 0.001
    if advanced:
        goal["days_since_progress"] = 0
        out["advanced"] = True
        out["purpose_day"] = True
    else:
        goal["days_since_progress"] = int(goal.get("days_since_progress", 0)) + 1
        if new >= old and new > 0:
            out["purpose_day"] = True

    n = len(goal.get("milestones") or [])
    done = goal.get("milestone_done") or [False] * n
    while len(done) < n:
        done.append(False)
    reached = _milestone_index(new, n)
    for i in range(reached):
        if i < len(done) and not done[i]:
            done[i] = True
            out["milestone_hit"] = goal["milestones"][i]
            out["purpose_day"] = True
            break
    goal["milestone_done"] = done

    if goal["days_since_progress"] >= STALL_DAYS:
        out["stalled"] = True

    goal["last_progress"] = old
    goal["progress"] = new
    out["progress"] = new

    if new >= 1.0 - 1e-9:
        goal["status"] = STATUS_COMPLETED
        out["completed"] = True
    return out


def weight_bias(goal: dict | None) -> dict[str, float]:
    g = normalize_goal(goal)
    bias = {"work": 0.0, "social": 0.0, "rest": 0.0, "save": 0.0}
    if g["status"] != STATUS_ACTIVE:
        return bias
    measure = g["measure"]
    if measure == "tier":
        bias["work"] = 0.18
    elif measure == "money":
        bias["work"] = 0.12
        bias["save"] = 0.25
    elif measure == "bond":
        bias["social"] = 0.22
    elif measure == "catalog_minutes":
        bias["work"] = 0.10
        bias["rest"] = -0.05
    elif measure == "health":
        bias["rest"] = 0.15
        bias["work"] = -0.05
        bias["social"] = 0.05
    elif measure == "debt":
        bias["work"] = 0.12
        bias["save"] = 0.20
    return bias


def summary_for_prompt(goal: dict | None) -> dict[str, Any] | None:
    g = normalize_goal(goal)
    if g["status"] in (STATUS_NONE, STATUS_PENDING) and not g["title"]:
        return {"status": g["status"]}
    return {
        "status": g["status"],
        "kind": g["measure"],
        "measure": g["measure"],
        "title": g["title"],
        "why": g["why"],
        "progress": round(float(g["progress"]), 3),
        "milestones_done": sum(1 for x in g.get("milestone_done") or [] if x),
        "milestones_total": len(g.get("milestones") or []),
        "target": g.get("target") or {},
    }


def target_text(goal: dict | None) -> str:
    """Amacın ne zaman biteceğini söyleyen kısa ifade."""
    g = normalize_goal(goal)
    t = g.get("target") or {}
    v = int(_num(t.get("value"), 0))
    m = g.get("measure")
    if m == "tier":
        return f"işinde {v}. kademeye yükselmek"
    if m == "money":
        return f"{v} ₺ biriktirip {t['item']} almak" if t.get("item") else f"{v} ₺ biriktirmek"
    if m == "bond":
        return f"bir arkadaşıyla yakınlığı {v}/100 yapmak"
    if m == "catalog_minutes":
        names = ", ".join(GOAL_ATOMS.get(a, a) for a in (t.get("atoms") or []))
        return f"toplam {round(v / 60)} saat ayırmak: {names}"
    if m == "health":
        return f"sağlığını {v}/100 yapmak"
    if m == "debt":
        return "borcunu kapatmak" if v <= 0 else f"borcunu {v} ₺ altına indirmek"
    return ""


def depression_gain_mult(goal: dict | None) -> float:
    g = normalize_goal(goal)
    if g["status"] == STATUS_ACTIVE and g.get("title"):
        return DEPRESSION_SHIELD
    return 1.0


def is_money_goal(goal: dict | None) -> bool:
    g = normalize_goal(goal)
    return g.get("measure") == "money"
