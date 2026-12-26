#!/usr/bin/env python3
"""L4 — Yaşam amacı (§13.6).

Ürün kararları (3 Ara 2026):
- Tür enum host'ta sabit (5); unvan/hikâye LLM kurgusu (K10: fail → pending, sahte hedef yok).
- İlerleme yalnız host'ta; LLM bildiremez.
- grand_purchase fiyatı ~60–400 günlük birikim bandına sıkıştırılır; ürün dünyada tekil.
- Aktif hedef depresyon birikimini yumuşatır; kayıp mood/kriz baskısı üretir.
"""
from __future__ import annotations

from typing import Any

GOAL_KINDS = frozenset({
    "career_peak",
    "grand_purchase",
    "bond_goal",
    "mastery_project",
    "stability",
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
DEPRESSION_SHIELD = 0.65  # aktif hedef varken depresyon birikim çarpanı

PURCHASE_MIN_DAYS = 60
PURCHASE_MAX_DAYS = 400
PURCHASE_PRICE_FLOOR = 800
PURCHASE_PRICE_CEIL = 80000

DEFAULT_MASTERY_ATOMS = ("ders", "pc_surf", "mail", "egzersiz")
DEFAULT_BOND_MIN = 70
DEFAULT_BOND_SUSTAIN = 14
DEFAULT_STABILITY_HEALTH = 70
DEFAULT_STABILITY_DAYS = 14
DEFAULT_CAREER_TIER = 4

GOAL_SYSTEM = """Evde yaşayan bir karakter için özgün bir yaşam amacı oluştur.

Kurallar:
- kind yalnızca: career_peak | grand_purchase | bond_goal | mastery_project | stability
- title ve why Türkçe; gerçek marka/ürün kopyalama. why alanında bu amacın tam ne anlama geldiğini ve karakterin bunu neden istediğini sade, anlaşılır 1–2 cümleyle açıkla.
- Yazdığın metinlerin içinde ASLA "kurgusal", "hayali", "simülasyon", "oyun", "yapay" gibi dışarıdan bakan ifadeler kullanma; bu dünyanın gerçek bir parçasıymış gibi doğal anlat.
- kind serbest: sükunet/denge/huzur da kariyer/ustalık/bağ/büyük alım da doğal. stability = sağlık/düzen/güvenlik sürdürmek veya sakin yaşam olabilir.
- milestones 3–5 kısa metin basamağı.
- target alanları kind'e göre:
  career_peak: {"tier":3..5}
  grand_purchase: {"item":str,"price":int}  (fiyat host sıkıştırır)
  bond_goal: {"peer_id":str}  (yalnız peers listesinden)
  mastery_project: {"atoms":[str,..],"hours_needed":40..200}
  stability: {"health_min":60..85,"sustain_days":10..30}
- peers boşsa bond_goal seçme.
- avoid_items içindeki ürün adlarını tekrarlama.
- Yalnızca JSON döndür.

Çıktı:
{"kind":str,"title":str,"why":str,"milestones":[str,...],"target":{...}}
"""


def empty_goal() -> dict[str, Any]:
    return {
        "status": STATUS_NONE,
        "kind": "",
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
    if g["kind"] and g["kind"] not in GOAL_KINDS:
        g["kind"] = ""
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


def estimate_daily_surplus(money: int, work_drive: float, rent_amount: int = 5000) -> float:
    """Kabaca günlük net birikim hızı (fiyat bandı için)."""
    work = max(0.2, min(1.0, work_drive)) * 520.0 * 5.0  # ~orta kademe × 5 sa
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


def parse_llm_goal(
    obj: dict,
    *,
    peers: list[dict] | None = None,
    avoid_items: list[str] | None = None,
    daily_surplus: float = 200.0,
    life_stage: str = "",
) -> dict[str, Any] | None:
    """LLM çıktısını doğrular; geçersizse None (K10)."""
    if not isinstance(obj, dict):
        return None
    kind = str(obj.get("kind", "")).strip()
    if kind not in GOAL_KINDS:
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

    if kind == "career_peak":
        try:
            tier = int(raw_target.get("tier", DEFAULT_CAREER_TIER))
        except Exception:
            return None
        target["tier"] = max(3, min(5, tier))
    elif kind == "grand_purchase":
        item = str(raw_target.get("item", "")).strip()[:80] or title
        for a in avoid_items or []:
            if item.lower() == str(a).lower():
                return None
        price = clamp_purchase_price(raw_target.get("price", 5000), daily_surplus)
        unique_id = "uniq-" + "".join(ch.lower() if ch.isalnum() else "-" for ch in item)[:48].strip("-")
        target = {"item": item, "price": price, "unique_id": unique_id}
    elif kind == "bond_goal":
        if not peer_ids:
            return None
        peer = str(raw_target.get("peer_id", "")).strip()
        if peer not in peer_ids:
            # host: listedeki ilk peer'a bağla
            peer = sorted(peer_ids)[0]
        target = {
            "peer_id": peer,
            "bond_min": int(raw_target.get("bond_min", DEFAULT_BOND_MIN)),
            "sustain_days": int(raw_target.get("sustain_days", DEFAULT_BOND_SUSTAIN)),
            "streak": 0,
        }
        target["bond_min"] = max(50, min(95, target["bond_min"]))
        target["sustain_days"] = max(7, min(40, target["sustain_days"]))
    elif kind == "mastery_project":
        atoms = raw_target.get("atoms")
        if not isinstance(atoms, list) or not atoms:
            atoms = list(DEFAULT_MASTERY_ATOMS)
        atoms = [str(a).strip() for a in atoms[:6] if str(a).strip()]
        try:
            hours = float(raw_target.get("hours_needed", 80))
        except Exception:
            hours = 80.0
        target = {
            "atoms": atoms or list(DEFAULT_MASTERY_ATOMS),
            "hours_needed": max(40.0, min(200.0, hours)),
            "hours_done": 0.0,
        }
    elif kind == "stability":
        # yaşlı evrede doğal tercih; diğer evrelerde de geçerli
        try:
            health_min = int(raw_target.get("health_min", DEFAULT_STABILITY_HEALTH))
        except Exception:
            health_min = DEFAULT_STABILITY_HEALTH
        try:
            sustain = int(raw_target.get("sustain_days", DEFAULT_STABILITY_DAYS))
        except Exception:
            sustain = DEFAULT_STABILITY_DAYS
        target = {
            "health_min": max(55, min(90, health_min)),
            "sustain_days": max(7, min(40, sustain)),
            "streak": 0,
            "prefer_stage": life_stage,
        }
    else:
        return None

    g = empty_goal()
    g.update({
        "status": STATUS_ACTIVE,
        "kind": kind,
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
    """Kaç kilometre taşı geçildi (0..n)."""
    if n <= 0:
        return 0
    return min(n, int(progress * n + 1e-9))


def evaluate_day(goal: dict, ctx: dict[str, Any]) -> dict[str, Any]:
    """Bir gün ilerleme hesabı. goal yerinde güncellenir.

    ctx: career_tier, career_xp, money, debt, health, bond_to_peer,
         atom_minutes, unique_owners, agent_id, owns_unique (bool)
    """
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

    kind = goal.get("kind")
    target = goal.setdefault("target", {})
    old = float(goal.get("progress") or 0.0)
    new = old
    lost = False

    if kind == "career_peak":
        need = max(1, int(target.get("tier", DEFAULT_CAREER_TIER)))
        have = int(ctx.get("career_tier") or 1)
        new = min(1.0, have / need)
        if have >= need:
            new = 1.0
    elif kind == "grand_purchase":
        uid = str(target.get("unique_id", ""))
        owners = ctx.get("unique_owners") or {}
        owner = owners.get(uid)
        if owner and owner != ctx.get("agent_id"):
            lost = True
        else:
            price = max(1, int(target.get("price") or 1))
            money = int(ctx.get("money") or 0)
            new = min(1.0, money / price)
            if money >= price:
                new = 1.0
    elif kind == "bond_goal":
        bond = int(ctx.get("bond_to_peer") or 0)
        need = int(target.get("bond_min", DEFAULT_BOND_MIN))
        sustain = int(target.get("sustain_days", DEFAULT_BOND_SUSTAIN))
        if bond >= need:
            target["streak"] = int(target.get("streak", 0)) + 1
        else:
            target["streak"] = 0
        # Tamamlanma yalnız sustain + eşik ile; ara ilerleme 0.99'da tavanlanır
        new = min(
            0.99,
            min(1.0, bond / max(1, need)) * 0.55
            + min(1.0, target["streak"] / max(1, sustain)) * 0.44,
        )
        if target["streak"] >= sustain and bond >= need:
            new = 1.0
    elif kind == "mastery_project":
        atoms = target.get("atoms") or list(DEFAULT_MASTERY_ATOMS)
        am = ctx.get("atom_minutes") or {}
        gained_h = sum(float(am.get(a, 0.0)) for a in atoms) / 60.0
        target["hours_done"] = float(target.get("hours_done", 0.0)) + gained_h
        need_h = float(target.get("hours_needed", 80.0))
        new = min(1.0, target["hours_done"] / max(1.0, need_h))
    elif kind == "stability":
        debt = int(ctx.get("debt") or 0)
        health = int(ctx.get("health") or 0)
        need_h = int(target.get("health_min", DEFAULT_STABILITY_HEALTH))
        sustain = int(target.get("sustain_days", DEFAULT_STABILITY_DAYS))
        ok = debt == 0 and health >= need_h
        if ok:
            target["streak"] = int(target.get("streak", 0)) + 1
        else:
            target["streak"] = 0
        new = min(1.0, target["streak"] / max(1, sustain))
        if target["streak"] >= sustain:
            new = 1.0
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
        # küçük ilerleme olmasa bile aktif gün "amaç" sayılır (kısmi)
        if new >= old and new > 0:
            out["purpose_day"] = True

    # Kilometre taşları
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
            break  # günde en fazla bir kilometre taşı olayı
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
    """Director ağırlık kayması (work/social/rest + save ipucu)."""
    g = normalize_goal(goal)
    bias = {"work": 0.0, "social": 0.0, "rest": 0.0, "save": 0.0}
    if g["status"] != STATUS_ACTIVE:
        return bias
    kind = g["kind"]
    if kind == "career_peak":
        bias["work"] = 0.18
    elif kind == "grand_purchase":
        bias["work"] = 0.12
        bias["save"] = 0.25
    elif kind == "bond_goal":
        bias["social"] = 0.22
    elif kind == "mastery_project":
        bias["work"] = 0.10
        bias["rest"] = -0.05
    elif kind == "stability":
        bias["rest"] = 0.15
        bias["work"] = -0.05
        bias["social"] = 0.05
    return bias


def summary_for_prompt(goal: dict | None) -> dict[str, Any] | None:
    g = normalize_goal(goal)
    if g["status"] in (STATUS_NONE, STATUS_PENDING) and not g["title"]:
        return {"status": g["status"]}
    return {
        "status": g["status"],
        "kind": g["kind"],
        "title": g["title"],
        "why": g["why"],
        "progress": round(float(g["progress"]), 3),
        "milestones_done": sum(1 for x in g.get("milestone_done") or [] if x),
        "milestones_total": len(g.get("milestones") or []),
        "target": g.get("target") or {},
    }


def depression_gain_mult(goal: dict | None) -> float:
    g = normalize_goal(goal)
    if g["status"] == STATUS_ACTIVE and g.get("title"):
        return DEPRESSION_SHIELD
    return 1.0
