#!/usr/bin/env python3
"""Hayat kararları: karakter ne istediğini seçer, dünyada ne olacağına kod karar verir.

Kararlar ayrı istek harcamaz; gün kararının (life_mind) içinde gelir.
Kod yalnız seçenekleri, sınırları ve sonucu tutar.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

import birth_model as birthm
import career_v2 as cv
import career_model as crm
import content_tone as ct
import econ_model as ecom
import goal_model as glm
import financial_memory
import media_model as medm
import pet_model as petm

MAX_PER_DECISION = 3
MAX_BUYS_PER_DAY = 2
MIN_PRICE = 50
MIN_SAVINGS = 500
MIN_INVEST = 500
PET_BUFFER = 1000          # sahiplenmeden sonra bakım için kalması gereken para
MAX_GAMBLE_ROUNDS = 3
QUIT_COOLDOWN = 21
GOAL_COOLDOWN = 7
MEDIA_COOLDOWN = 3
INTEREST_COOLDOWN = 7
INTEREST_NEGLECT_BELOW = 30.0
REST_DEFAULT = 7
REST_RANGE = (2, 30)
OWNED_KEEP = 30

EVERYDAY = ("buy", "save", "buy_saved", "drop_savings", "drop_book", "drop_series")
INTERESTS = ("new_interest", "pause_interest", "resume_interest")
BIG = cv.KINDS + ("adopt_pet", "quit_job", "gamble", "invest", "withdraw", "drop_goal", "new_goal")
KINDS = EVERYDAY + BIG + INTERESTS

_BRANDS = re.compile(
    r"\b(?:amazon|trendyol|hepsiburada|n11|aliexpress|temu|ebay|ikea|apple|iphone|ipad|macbook|samsung|"
    r"sony|playstation|xbox|nintendo|nike|adidas|gucci|rolex|starbucks|google|netflix|spotify|lego|"
    r"dyson|xiaomi|yemeksepeti|migros|a101|zara|lc ?waikiki|teknosa|mediamarkt|ciceksepeti)\b"
)

_PETS = (("balık", "balık"), ("kuş, hamster, tavşan", "kuş"), ("kedi ve diğerleri", "kedi"), ("köpek", "köpek"))


# ---- Durum ----

def _st(ag: dict) -> dict:
    st = ag.get("choices")
    if not isinstance(st, dict):
        st = {}
        ag["choices"] = st
    return st


def _gap(a: object, b: object) -> int | None:
    try:
        return (date.fromisoformat(str(b)[:10]) - date.fromisoformat(str(a)[:10])).days
    except (TypeError, ValueError):
        return None


def _plus(day: str, n: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def _cooled(st: dict, key: str, day: str, days: int) -> bool:
    g = _gap((st.get("last") or {}).get(key), day)
    return g is None or g >= days


def _mark(st: dict, key: str, day: str) -> None:
    st.setdefault("last", {})[key] = day


def _count(st: dict, key: str, day: str) -> int:
    return int((st.get("today") or {}).get(key) or 0) if st.get("day") == day else 0


def _bump(st: dict, key: str, day: str) -> None:
    if st.get("day") != day:
        st["day"], st["today"] = day, {}
    st.setdefault("today", {})[key] = _count(st, key, day) + 1


def is_on(ag: dict | None) -> bool:
    return bool(isinstance(ag, dict) and ag.get("self_directed"))


def enable(world, aid: str | None = None) -> None:
    """Bu dünyada ve bu karakterde kararları karakter verir."""
    world.data["self_directed"] = True
    if aid is None:
        return
    ag = world.get_agent(aid)
    ag["self_directed"] = True
    _st(ag)
    ag["values"] = {}
    ag["thoughts"] = [t for t in ag.get("thoughts") or [] if not str(t.get("id") or "").startswith("val_")]
    ag["career_review_pending"] = False
    for k in ("pet_offer_pending", "_pending_pet_offer", "_invest_deposit_pending", "_savings_buy_pending"):
        ag.pop(k, None)
    if glm.normalize_goal(ag.get("life_goal"))["status"] == glm.STATUS_ACTIVE:
        ag["life_goal_regen_pending"] = False


# ---- Para ve eşya ----

def reserve(ag: dict) -> int:
    """Yemek, yaklaşan kira ve bugün ödenecekler için ayrılan para."""
    import world_sim as ws
    rent = int(ag.get("rent_amount") or ws.DEFAULT_RENT_AMOUNT)
    due = int(ag.get("rent_due_in_days") or 0)
    if isinstance(ag.get("_rent_pay_pending"), dict) or due <= 1:
        keep = rent
    else:
        keep = int(rent * max(0, ws.RENT_CYCLE_DAYS - due) / ws.RENT_CYCLE_DAYS)
    if ag.get("career_v2"):
        keep = max(keep, rent)
    keep += 3 * ws.MEAL_COST_NORMAL
    today = ag.get("last_sim_day")
    for key, field in (("_medicine_pending", "cost"), ("_counseling_pending", "cost"),
                       ("_life_goal_buy_pending", "price"), ("_pending_shop", "price")):
        p = ag.get(key)
        if isinstance(p, dict) and p.get("day") == today:
            keep += int(p.get(field) or 0)
    return keep


def spendable(ag: dict) -> int:
    if int(ag.get("debt") or 0) > 0 or int(ag.get("rent_overdue_days") or 0) > 0:
        return 0
    return max(0, int(ag.get("money") or 0) - reserve(ag))


def _is_item(o: object) -> bool:
    return (isinstance(o, dict) and bool(o.get("item")) and o.get("kind") != "food"
            and not str(o.get("id") or "").startswith("food-"))


def remember_item(ag: dict, o: dict) -> None:
    """Sipariş kaydı silinse de eşya evde kalır."""
    if not _is_item(o) or o.get("sold_day") or o.get("status") == "satıldı":
        return
    st = _st(ag)
    rows = [r for r in st.get("owned") or [] if r != o["item"]]
    st["owned"] = (rows + [str(o["item"])])[-OWNED_KEEP:]


def owned_items(ag: dict) -> list[str]:
    rows = list((ag.get("choices") or {}).get("owned") or [])
    for o in ag.get("orders") or []:
        if _is_item(o) and not o.get("sold_day") and o.get("status") in ("teslim", "kullanıldı", "arsiv"):
            if o["item"] not in rows:
                rows.append(str(o["item"]))
    return rows[-OWNED_KEEP:]


def _savings(ag: dict) -> dict | None:
    g = ag.get("savings_goal")
    return g if isinstance(g, dict) and int(g.get("target_price") or 0) > 0 else None


def sync_savings(ag: dict) -> None:
    g = _savings(ag)
    if g:
        g["saved"] = max(0, min(int(g["target_price"]), spendable(ag)))


def _note(ag: dict, day: str, text: str) -> None:
    st = _st(ag)
    st["notes"] = ([n for n in st.get("notes") or [] if n.get("text") != text] + [{"day": day, "text": text}])[-4:]


# ---- Amaç ----

def goal_rest(ag: dict, day: str) -> dict | None:
    r = (ag.get("choices") or {}).get("goal_rest")
    if isinstance(r, dict) and str(day) < str(r.get("until") or ""):
        return r
    return None


def rest_from_goals(ag: dict, day: str, why: str, days: object = None) -> dict:
    n = _num(days)
    n = REST_DEFAULT if n is None else max(REST_RANGE[0], min(REST_RANGE[1], n))
    st = _st(ag)
    st.pop("goal_wish", None)
    st["goal_rest"] = {"day": day, "until": _plus(day, n), "why": why}
    ag["life_goal_regen_pending"] = False
    return st["goal_rest"]


def goal_wanted(ag: dict, day: str) -> bool:
    w = (ag.get("choices") or {}).get("goal_wish")
    return isinstance(w, dict) and w.get("day") == day and not w.get("tried")


def goal_prompt(ag: dict, day: str) -> dict:
    """Amaç sorusuna eklenen bağlam."""
    st = _st(ag)
    out: dict = {"mood": ag.get("mood"), "passions": list(ag.get("passions") or [])}
    if st.get("recall"):
        out["memory"] = st["recall"]
    if st.get("dropped_goals"):
        out["dropped_goals"] = st["dropped_goals"][-3:]
    w = st.get("goal_wish")
    if isinstance(w, dict):
        w["tried"] = True
        out["instruction"] = ("Karakter kendine yeni bir amaç seçmek istedi."
                              + (f" Aklındaki şu: {w['wish']}. Amacı buna göre kur." if w.get("wish") else ""))
    else:
        out["instruction"] = (
            "Amacı karakterin yerine geçerek, onun gerçekten isteyeceği şey olarak seç. "
            "Bu kişi şu an kendine bir amaç koymak istemeyecekse amaç uydurma ve yalnız şunu döndür: "
            '{"no_goal":true,"why":"birinci tekil şahısla kısa neden","rest_days":2..30}. '
            "rest_days sonra yeniden sorulur."
        )
    return out


def goal_declined(ag: dict, day: str, obj: object) -> bool:
    if not isinstance(obj, dict) or isinstance(_st(ag).get("goal_wish"), dict):
        return False
    if obj.get("no_goal") not in (True, "true", "True"):
        return False
    why = _text(obj.get("why"), 160)
    rest_from_goals(ag, day, why, obj.get("rest_days"))
    ag["life_goal_attempt_day"] = day
    return True


def goal_set(ag: dict, day: str) -> None:
    st = _st(ag)
    for k in ("goal_wish", "goal_rest", "stage_changed"):
        st.pop(k, None)
    _mark(st, "goal", day)


def career_prompt(ag: dict) -> dict:
    st = _st(ag)
    out: dict = {}
    if st.get("recall"):
        out["memory"] = st["recall"]
    q = st.get("quit")
    if isinstance(q, dict):
        out["instruction"] = (
            "Karakter önceki işinden kendi isteğiyle ayrıldı."
            + (f" Nedeni: {q['why']}." if q.get("why") else "")
            + (f" Şimdi yapmak istediği iş: {q['next']}. Yeni mesleği buna göre kur." if q.get("next") else "")
        )
    return out


def career_set(ag: dict, career: dict) -> None:
    q = _st(ag).pop("quit", None)
    if isinstance(q, dict):
        career["tier"] = max(1, min(crm.MAX_TIER, int(q.get("tier") or 1)))
        career["xp"] = float(crm.XP_THRESHOLDS[career["tier"] - 1])


# ---- Bilgi ----

def _ago(d: object, day: str) -> str:
    g = _gap(d, day)
    if g is None:
        return ""
    return "bugün" if g <= 0 else "dün" if g == 1 else f"{g} gün önce"


def _market(world) -> str:
    regime = ((world.data.get("economy") or {}).get("market") or {}).get("regime")
    return {"bull": "yükselişte", "bear": "düşüşte"}.get(regime, "")


def brief(world, aid: str, day: str) -> dict:
    """Gün kararına eklenen hayat bilgisi."""
    import world_sim as ws
    ag = world.get_agent(aid)
    st = _st(ag)
    sync_savings(ag)
    out: dict = {}
    money: dict = {"harcayabileceğin": spendable(ag)}
    inv = int(ag.get("invested") or 0)
    if inv > 0:
        money["yatırım"] = inv
        gain = inv - int(ag.get("invest_basis") or inv)
        if gain:
            money["yatırım_kârı"] = gain
        money["piyasa"] = _market(world)
    g = _savings(ag)
    if g:
        money["biriktirdiğin"] = {k: v for k, v in {
            "ne": g.get("item"), "fiyat": int(g["target_price"]), "biriken": int(g.get("saved") or 0),
            "neden": g.get("reason"), "başladığın": _ago(g.get("set_day"), day),
        }.items() if v not in (None, "")}
    if int(ag.get("rent_overdue_days") or 0) > 0:
        money["kira_gecikmesi_gün"] = int(ag["rent_overdue_days"])
    gam = ag.get("gambling_stats") or {}
    if int(gam.get("sessions") or 0) > 0:
        money["kumar_geçmişin"] = f"{gam['sessions']} kez oynadın, toplam sonuç {int(gam.get('net') or 0):+d}"
    bought = [str(o.get("day")) for o in ag.get("orders") or [] if _is_item(o) and o.get("day")]
    last_buy = max(bought + [str((st.get("last") or {}).get("buy") or "")])
    if last_buy:
        money["son_alışverişin"] = _ago(last_buy, day)
    elif (_gap(ag.get("life_start_day"), day) or 0) >= 3:
        money["son_alışverişin"] = "uzun zamandır kendine bir şey almadın"
    private = financial_memory.context(ag, day)
    if private:
        out["özel_notların"] = private
    out["cüzdan"] = {k: v for k, v in money.items() if v != ""}

    out["eşyaların"] = owned_items(ag)[-12:]
    out["siparişlerin"] = [r["event"] for r in ws.WorldState.orders_for_prompt(ag, day)
                           if r.get("status") in ("yolda", "kapida", "satıldı")][-3:]

    media = medm.normalize_media(ag.get("media"))
    m: dict = {}
    b, s = media.get("book"), media.get("series")
    if isinstance(b, dict) and b.get("title"):
        m["kitap"] = ", ".join(x for x in (b["title"], b.get("genre") or "",
                                           f"sayfa {b.get('page') or 0}/{b.get('total_pages') or '?'}",
                                           f"{_ago(b.get('started_day'), day)} başladın" if b.get("started_day") else "") if x)
    if isinstance(s, dict) and s.get("title"):
        m["dizi"] = ", ".join(x for x in (s["title"], s.get("genre") or "",
                                          f"bölüm {s.get('episode') or 0}/{s.get('total_episodes') or '?'}") if x)
    out["medya"] = m

    cal = world._calendar()
    news = []
    for key, label, span in (("daily_bulletin", "bugün", 1), ("weekly_event", "bu hafta", 7)):
        ev = cal.get(key)
        if isinstance(ev, dict) and ev.get("headline") and 0 <= (_gap(ev.get("day"), day) or 0) < span:
            news.append(f"{label}: {ev['headline']}. {ev.get('body') or ''}".strip())
    if cal.get("inflation_shock"):
        news.append("Fiyatlar bu aralar yüksek.")
    out["haberler"] = news

    life: list[str] = []
    if ag.get("birthday_today"):
        life.append(f"Bugün doğum günün, {ag.get('age')} yaşına girdin.")
    sc = st.get("stage_changed")
    if isinstance(sc, dict) and (_gap(sc.get("day"), day) or 0) <= 7:
        life.append(f"Yakın zamanda yeni bir hayat evresine girdin: {str(ag.get('life_stage')).replace('_', ' ')}.")
    if petm.mourning_active(ag, day):
        past = (ag.get("past_pets") or [{}])[-1]
        life.append(f"Kaybettiğin {past.get('name') or 'evcil hayvanın'} için yas tutuyorsun.")
    c = crm.normalize_career(ag.get("career"))
    if c["status"] == "employed" and not ag.get("career_v2"):
        life.append(f"İşinde {c['tier']}. kademedesin (en çok {crm.MAX_TIER}), saatlik kazancın yaklaşık {round(crm.hourly_rate(c))}.")
        if int(c.get("low_perf_days") or 0) >= 5:
            life.append(f"{c['low_perf_days']} gündür işinde verimin düşük; sürerse işten çıkarılabilirsin.")
    elif c["status"] == "unemployed":
        life.append("Şu an işsizsin ve iş arıyorsun; çalışmak sana para kazandırmaz.")
    goal = glm.normalize_goal(ag.get("life_goal"))
    if goal["status"] == glm.STATUS_ACTIVE and int(goal.get("days_active") or 0) > 0:
        row = f"Amacın için {goal['days_active']} gündür uğraşıyorsun."
        if int(goal.get("days_since_progress") or 0) >= 5:
            row += f" {goal['days_since_progress']} gündür ilerleme yok."
        life.append(row)
    rest = goal_rest(ag, day)
    if rest:
        life.append("Şu sıralar kendine bir hayat amacı koymadın." + (f" Nedenin: {rest['why']}" if rest.get("why") else ""))
    out["hayatından"] = life
    if st.get("big_day") != day and ag.get("life_start_day") != day:
        out["bugün_bir_düşün"] = ("Paranla ya da hayatınla ilgili yapmak istediğin bir şey var mı? "
                                  "İhtiyacın olan veya canının çektiği bir eşya, birikim, yatırım ya da bir değişiklik.")
    out["gerçekleşmeyen_kararların"] = [n["text"] for n in st.get("notes") or [] if (_gap(n.get("day"), day) or 0) <= 1]
    return {k: v for k, v in out.items() if v not in (None, "", [], {})}


# ---- Seçenekler ----

def _pet_price(world, species: str, day: str) -> int:
    return world._inflated(int(petm.care_stats(species)["price"]), day)


def offer(world, aid: str, day: str) -> dict[str, str]:
    """Şu an verilebilecek kararlar ve biçimleri."""
    import world_sim as ws
    ag = world.get_agent(aid)
    if not ag.get("alive") or ag.get("life_start_day") == day:
        return {}
    st = _st(ag)
    cash = spendable(ag)
    broke = int(ag.get("debt") or 0) > 0 or int(ag.get("rent_overdue_days") or 0) > 0
    o: dict[str, str] = {}
    shop = '{"item":"ürün","shop":"mağaza","price":int,"why":str}'
    if cash >= MIN_PRICE and _count(st, "buy", day) < MAX_BUYS_PER_DAY:
        o["buy"] = f"İnternetten bir eşya sipariş et, en fazla {cash}. {shop}"
    g = _savings(ag)
    if g:
        price = int(g["target_price"])
        if cash >= price:
            o["buy_saved"] = f"Para biriktirdiğin {g.get('item')} artık alınabilir ({price}). {{}}"
        o["drop_savings"] = f'{g.get("item")} için biriktirmekten vazgeç. {{"why":str}}'
    elif not broke and _count(st, "save", day) < 1:
        o["save"] = f"Şimdi alamadığın bir eşya için para biriktirmeye başla, en fazla {ws.MAX_GOAL_PRICE}. {shop}"
    media = medm.normalize_media(ag.get("media"))
    for key, kind, word in (("book", "drop_book", "kitabı"), ("series", "drop_series", "diziyi")):
        row = media.get(key)
        if isinstance(row, dict) and row.get("title") and row.get("started_day") != day \
                and _cooled(st, kind, day, MEDIA_COOLDOWN):
            o[kind] = f'"{row["title"]}" adlı {word} yarıda bırak. {{"why":str}}'

    if ag.get("career_v2"):
        o.update(interest_options(ag, day))
    if st.get("big_day") == day:
        return o
    if ag.get("career_v2"):
        o.update(cv.choices(ag, day))
    if ag.get("pet") is None and not petm.mourning_active(ag, day) and int(ag.get("depression") or 0) < 75:
        pets = [f"{label} {_pet_price(world, sp, day)}" for label, sp in _PETS
                if cash >= _pet_price(world, sp, day) + PET_BUFFER]
        if pets:
            o["adopt_pet"] = ('Evcil hayvan sahiplen. Ücret: ' + ", ".join(pets)
                              + '. Her gün yem masrafı olur. {"species":"tür","name":"ad","why":str}')
    c = crm.normalize_career(ag.get("career"))
    if not ag.get("career_v2") and c["status"] == "employed" and not ag.get("retired") and _cooled(st, "quit_job", day, QUIT_COOLDOWN):
        o["quit_job"] = (f'İşinden ayrıl. {crm.UNEMPLOYED_REHIRE_DAYS} gün gelirin olmaz, yeni işe bir kademe aşağıdan '
                         'başlarsın. {"why":str,"next":"evden yapılabilecek, yapmak istediğin iş"}')
    if cash >= ws.GAMBLE_MIN_STAKE and _gamble_available(ag, day):
        o["gamble"] = (f'İnternette kumar oyna. El başına {ws.GAMBLE_MIN_STAKE}-{min(cash, ws.GAMBLE_MAX_STAKE)}, '
                       f'1-{MAX_GAMBLE_ROUNDS} el. Kazanma şansın yarıdan az. {{"stake":int,"rounds":int,"why":str}}')
    inv = int(ag.get("invested") or 0)
    room = min(cash, ecom.PORTFOLIO_DEPOSIT_STOP - inv)
    if room >= MIN_INVEST:
        o["invest"] = (f'Yatırım hesabına para koy ({MIN_INVEST}-{room}). Piyasa {_market(world) or "belirsiz"}; '
                       f'kazandırabilir de kaybettirebilir de. {{"amount":int,"why":str}}')
    if inv > 0:
        o["withdraw"] = f'Yatırımdan para çek (en fazla {inv}). {{"amount":int,"why":str}}'
    goal = glm.normalize_goal(ag.get("life_goal"))
    if goal["status"] == glm.STATUS_ACTIVE:
        if _cooled(st, "goal", day, GOAL_COOLDOWN) and (_gap(goal.get("set_day"), day) or 99) >= GOAL_COOLDOWN:
            o["drop_goal"] = ('Hayat amacından vazgeç. {"why":str,"next":"hemen yeni bir amaç istiyorsan ne olduğu",'
                              '"rest_days":"bir süre amaçsız kalacaksan gün sayısı"}')
    elif goal_rest(ag, day):
        o["new_goal"] = 'Kendine yeni bir hayat amacı seç. {"next":"ne istediğin","why":str}'
    return o


# ---- Okuma ----

def _num(v: object) -> int | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, str):
        s = re.sub(r"[^\d.,-]", "", v)
        if re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
            s = s.replace(".", "")
        v = s.replace(",", ".")
    try:
        return int(round(float(v)))
    except (TypeError, ValueError, OverflowError):
        return None


def _text(v: object, n: int) -> str:
    if not isinstance(v, str):
        return ""
    s = " ".join(v.split())
    if s.lower() in ("null", "none", "-", "yok") or ct.refuses_chat_content(s):
        return ""
    return ct.truncate_natural(s, n)


def read(raw: object) -> list[dict]:
    rows = raw.get("choices") if isinstance(raw, dict) else None
    if isinstance(rows, dict):
        rows = [rows] if "do" in rows else [{**(v if isinstance(v, dict) else {}), "do": k} for k, v in rows.items() if v]
    out: list[dict] = []
    seen: set[str] = set()
    for r in rows if isinstance(rows, list) else []:
        if isinstance(r, str):
            r = {"do": r}
        if not isinstance(r, dict):
            continue
        kind = str(r.get("do") or r.get("type") or "").strip().lower()
        if kind not in KINDS or kind in seen:
            continue
        if ct.refuses_chat_content(" ".join(v for v in r.values() if isinstance(v, str))):
            continue
        row: dict = {"do": kind}
        for k, n in (("item", 80), ("shop", 60), ("why", 140), ("species", 40), ("name", 80 if kind in INTERESTS else 32), ("next", 120)):
            t = _text(r.get(k), n)
            if t:
                row[k] = t
        for k in ("price", "amount", "stake", "rounds", "rest_days"):
            v = _num(r.get(k))
            if v is not None:
                row[k] = v
        seen.add(kind)
        out.append(row)
        if len(out) >= MAX_PER_DECISION:
            break
    return out


# ---- Uygulama ----

def queue(ag: dict, day: str, at: int, rows: list[dict], offered: dict) -> None:
    """Karar, planın ilk uyanık dakikasında uygulanır."""
    st = _st(ag)
    if any(k in BIG for k in offered):
        st["big_day"] = day
    st.pop("notes", None)
    rows = [r for r in rows if r["do"] in offered]
    if rows:
        old = st.get("queue") if isinstance(st.get("queue"), dict) and st["queue"].get("day") == day else None
        st["queue"] = {"day": day, "at": int(at), "rows": ((old or {}).get("rows") or []) + rows}


def awake_minute(stretch: dict, minute: int) -> int | None:
    """Kararın uygulanacağı an: planın ilk uyanık dakikası."""
    import sleep_model as slm
    for s, e, b in slm._spans(stretch):
        if not slm.is_sleep_block(b) and e > int(minute):
            return max(int(s), int(minute))
    return None


def take_due(ag: dict, day: str, minute: int) -> tuple[int, list[dict]] | None:
    st = ag.get("choices")
    q = st.get("queue") if isinstance(st, dict) else None
    if not isinstance(q, dict):
        return None
    if q.get("day") != day:
        st.pop("queue", None)
        return None
    if int(q.get("at") or 0) > int(minute):
        return None
    st.pop("queue", None)
    return int(q["at"]), list(q.get("rows") or [])


def apply(world, social, char: dict, day: str, minute: int, rows: list[dict], offered=None) -> list[str]:
    """Kararları uygular. Dönüş: gerçekleşen karar türleri."""
    aid = char["agent_id"]
    ag = world.get_agent(aid)
    if offered is not None:
        queue(ag, day, minute, rows, offered)
        due = take_due(ag, day, minute)
        rows = due[1] if due else []
    done: list[str] = []
    if not ag.get("alive"):
        return done
    prev = ag.get("_lived_minute")
    ag["_lived_minute"] = int(minute)
    try:
        # Önce para girişi ve vazgeçişler, sonra harcamalar.
        order = ("withdraw", "drop_savings", "drop_goal", "drop_book", "drop_series")
        for r in sorted(rows, key=lambda r: r["do"] not in order):
            if _APPLY[r["do"]](world, social, char, ag, day, r):
                done.append(r["do"])
                _mark(_st(ag), r["do"], day)
                _bump(_st(ag), r["do"], day)
        sync_savings(ag)
    finally:
        if prev is None:
            ag.pop("_lived_minute", None)
        else:
            ag["_lived_minute"] = prev
    return done


def _why(r: dict) -> list[str]:
    return [r["why"]] if r.get("why") else []


def _add_line(ag: dict, r: dict) -> None:
    evs = ag.get("_day_rich_events") or []
    if evs and r.get("why"):
        evs[-1]["lines"] = (list(evs[-1].get("lines") or []) + [r["why"]])[:8]


def _short(ag: dict, day: str, what: str, price: int) -> bool:
    _note(ag, day, f"{what} için {price} gerekiyordu, harcayabileceğin para {spendable(ag)} idi.")
    return False


def same_item(a, b):
    def key(value):
        return " ".join(ct.fold_tr(str(value or "")).split())
    return bool(key(a)) and key(a) == key(b)


def _item(ag: dict, day: str, r: dict) -> tuple[str, str, int] | None:
    item, shop, price = r.get("item", ""), r.get("shop", ""), r.get("price")
    if not item or not price or price <= 0:
        return None
    goal = ag.get("life_goal") or {}
    target = goal.get("target") or {}
    if any(same_item(item, name) for name in owned_items(ag)):
        return None
    if goal.get("status") == glm.STATUS_ACTIVE and same_item(item, target.get("item")):
        _note(ag, day, f"{item} zaten yaşam hedefin. Bunun için ayrıca sipariş vermene gerek yok.")
        return None
    if _BRANDS.search(ct.fold_tr(f"{item} {shop}")):
        _note(ag, day, f"{item} alınamadı: gerçek marka ve mağaza adları kullanılamaz.")
        return None
    return item, shop or "Çevrimiçi mağaza", max(MIN_PRICE, price)


def _order(world, social, ag: dict, day: str, item: str, shop: str, price: int, why: str) -> bool:
    goal = ag.get("life_goal") or {}
    if goal.get("status") == glm.STATUS_ACTIVE and same_item(item, (goal.get("target") or {}).get("item")):
        return False
    res = world.place_order(ag["agent_id"], day, shop, item, price, why)
    if res.get("status") != "ordered":
        return False
    o = res["order"]
    world._push_rich(ag, "order", o["item"], lines=[f"Mağaza: {o['shop']} · Tutar: {o['price']} ₺", why],
                     ref=f"order_placed:{o['id']}")
    if social is not None:
        social.add_wall_post(ag["agent_id"], day, "order", o["item"])
    return True


def _buy(world, social, char, ag, day, r) -> bool:
    it = _item(ag, day, r)
    if not it or _count(_st(ag), "buy", day) >= MAX_BUYS_PER_DAY:
        return False
    item, shop, price = it
    if price > spendable(ag):
        return _short(ag, day, item, price)
    return _order(world, social, ag, day, item, shop, price, r.get("why", ""))


def _save(world, social, char, ag, day, r) -> bool:
    import world_sim as ws
    it = _item(ag, day, r)
    if not it or _savings(ag):
        return False
    item, shop, price = it
    if price > ws.MAX_GOAL_PRICE:
        _note(ag, day, f"{item} çok pahalıydı; en fazla {ws.MAX_GOAL_PRICE} tutarında bir şey için biriktirebilirsin.")
        return False
    price = max(MIN_SAVINGS, price)
    ag["savings_goal"] = {"shop": shop, "item": item, "target_price": price, "saved": min(price, spendable(ag)),
                          "reason": r.get("why", ""), "set_day": day}
    world._push_rich(ag, "goal", item, lines=_why(r), ref=f"savings_goal_set:{price}")
    return True


def _buy_saved(world, social, char, ag, day, r) -> bool:
    g = _savings(ag)
    if not g:
        return False
    price, item = int(g["target_price"]), str(g.get("item") or "")
    if price > spendable(ag):
        return _short(ag, day, item, price)
    if not _order(world, social, ag, day, item, str(g.get("shop") or "Çevrimiçi mağaza"), price,
                  r.get("why") or str(g.get("reason") or "")):
        return False
    ag["savings_goal"] = None
    world.add_thought(ag, "goal_bought", f"biriktirip {item} aldı", +15, days=3)
    return True


def _drop_savings(world, social, char, ag, day, r) -> bool:
    g = _savings(ag)
    if not g:
        return False
    ag["savings_goal"] = None
    world._push_rich(ag, "goal", f"{g.get('item')} için biriktirmekten vazgeçti", lines=_why(r),
                     ref=f"savings_goal_drop:{day}")
    return True


def _drop_media(key: str, word: str):
    def run(world, social, char, ag, day, r) -> bool:
        media = medm.normalize_media(ag.get("media"))
        row = media.get(key)
        if not isinstance(row, dict) or not row.get("title"):
            return False
        media[key] = None
        ag["media"] = media
        st = _st(ag)
        st[f"dropped_{key}"] = (list(st.get(f"dropped_{key}") or [])
                                + [{"title": row["title"], "genre": row.get("genre") or "", "why": r.get("why", "")}])[-5:]
        world._push_rich(ag, "fun", f'"{row["title"]}" adlı {word} yarıda bıraktı', lines=_why(r),
                         ref=f"drop_{key}:{day}")
        return True
    return run


def _adopt(world, social, char, ag, day, r) -> bool:
    species, name = r.get("species", ""), r.get("name", "")
    if not species or not name or ag.get("pet") is not None:
        return False
    price = _pet_price(world, species, day)
    if price + PET_BUFFER > spendable(ag):
        return _short(ag, day, f"Bir {species} sahiplenmek ve bakımına para ayırmak", price + PET_BUFFER)
    res = world.adopt_pet(ag["agent_id"], day, species, name=name, traits=char.get("axes") or char.get("traits"))
    if res.get("status") != "adopted":
        return False
    _add_line(ag, r)
    return True


def _quit(world, social, char, ag, day, r) -> bool:
    if ag.get("career_v2"):
        return cv.choose(world, social, char, ag, day, r)
    c = crm.normalize_career(ag.get("career"))
    if c["status"] != "employed" or ag.get("retired"):
        return False
    crm.demote_for_field_change(c)
    c["unemployed_days"] = 0
    c["pending_reason"] = "field_change"
    ag["career"] = c
    _st(ag)["quit"] = {"day": day, "tier": c["tier"], "why": r.get("why", ""), "next": r.get("next", "")}
    world.add_thought(ag, "career_change", "işinden ayrıldı", -4, days=3)
    lines = _why(r) + ([f"Yapmak istediği iş: {r['next']}"] if r.get("next") else [])
    world._push_rich(ag, "career", " · ".join(x for x in (c["title"], c["employer"]) if x), lines=lines,
                     ref="career_quit")
    return True


def _gamble_available(ag, day):
    last = (ag.get("gambling_stats") or {}).get("last_session") or {}
    return (ag.get("life_start_day") != day and last.get("day") != day
            and not _count(ag.get("choices") or {}, "gamble", day)
            and not any(row.get("day") == day and row.get("kind") == "gamble"
                        for row in ag.get("economy_log", [])))


def _gamble(world, social, char, ag, day, r) -> bool:
    import world_sim as ws
    if not _gamble_available(ag, day):
        return False
    cash = spendable(ag)
    if cash < ws.GAMBLE_MIN_STAKE:
        return _short(ag, day, "Kumar", ws.GAMBLE_MIN_STAKE)
    stake = max(ws.GAMBLE_MIN_STAKE, min(ws.GAMBLE_MAX_STAKE, r.get("stake") or r.get("amount") or 200))
    rounds = max(1, min(MAX_GAMBLE_ROUNDS, r.get("rounds") or 1))
    res = world.play_gamble(ag, day, stake, rounds, floor=int(ag["money"]) - cash)
    if res.get("played"):
        _add_line(ag, r)
    return bool(res.get("played"))


def _invest(world, social, char, ag, day, r) -> bool:
    room = min(spendable(ag), ecom.PORTFOLIO_DEPOSIT_STOP - int(ag.get("invested") or 0))
    want = r.get("amount") or 0
    if want <= 0:
        return False
    amt = min(max(MIN_INVEST, want), room)
    if amt < MIN_INVEST:
        return _short(ag, day, "Yatırım", MIN_INVEST)
    ag["_invest_deposit_pending"] = {"day": day, "amount": amt}
    if not world._apply_invest_deposit(ag, day):
        return False
    _add_line(ag, r)
    return True


def _withdraw(world, social, char, ag, day, r) -> bool:
    inv = int(ag.get("invested") or 0)
    want = r.get("amount") or 0
    if inv <= 0 or want <= 0:
        return False
    w = ecom.withdraw_with_gain_tax(inv, int(ag.get("invest_basis") or 0), min(inv, want))
    ag["invested"], ag["invest_basis"] = w["new_invested"], w["new_basis"]
    ag["money"] += w["to_money"]
    world._log_econ(ag, day, "invest_withdraw", w["to_money"], "kendi isteğiyle yatırımdan çekim",
                    detail=f"Kalan yatırım: {ag['invested']} ₺")
    if w["tax"]:
        world._log_econ(ag, day, "invest_gain_tax", -w["tax"], "çekim kâr vergisi")
    world._push_rich(ag, "invest", f"Yatırım hesabından {w['to_money']} ₺ çekti",
                     lines=[f"Kalan yatırım: {ag['invested']} ₺ · nakit: {ag['money']} ₺", *_why(r)],
                     ref=f"invest_out:{day}")
    return True


def _wish(ag: dict, day: str, wish: str) -> None:
    st = _st(ag)
    st.pop("goal_rest", None)
    st["goal_wish"] = {"day": day, "wish": wish}
    ag["life_goal_attempt_day"] = None


def _drop_goal(world, social, char, ag, day, r) -> bool:
    g = glm.normalize_goal(ag.get("life_goal"))
    if g["status"] != glm.STATUS_ACTIVE:
        return False
    g["status"] = glm.STATUS_ABANDONED
    g["lost_day"] = day
    ag["life_goal"] = g
    st = _st(ag)
    st["dropped_goals"] = (list(st.get("dropped_goals") or [])
                           + [{"title": g["title"], "why": r.get("why", ""), "day": day}])[-5:]
    world.clear_thought(ag, "life_purpose")
    world.clear_thought(ag, "aimlessness")
    world._push_rich(ag, "life_goal", g["title"], lines=_why(r), ref="life_goal_dropped")
    _mark(st, "goal", day)
    if r.get("next"):
        _wish(ag, day, r["next"])
    else:
        rest_from_goals(ag, day, r.get("why", ""), r.get("rest_days"))
    return True


def _new_goal(world, social, char, ag, day, r) -> bool:
    if glm.normalize_goal(ag.get("life_goal"))["status"] == glm.STATUS_ACTIVE:
        return False
    _wish(ag, day, r.get("next") or r.get("why") or "")
    return True


def note_interest_life(ag, day):
    """Sohbet veya birlikte denenen bir şey hobi kararını o gün ve ertesi gün açabilir."""
    ag["interest_cue_day"] = day


def _recent_interest_cue(ag, day):
    cue = ag.get("interest_cue_day")
    gap = _gap(cue, day)
    return gap is not None and 0 <= gap <= 1


def _interest_cooled(ag, day):
    history = ag.get("interest_history") or []
    if not history:
        return True
    last = history[-1].get("day")
    if last == day:
        return False
    gap = _gap(last, day)
    return gap is None or gap >= INTEREST_COOLDOWN


def _neglected(ag):
    sat = ag.get("passion_sat") if isinstance(ag.get("passion_sat"), dict) else {}
    return [name for name in _movable(ag) if float(sat.get(name, 60.0)) < INTEREST_NEGLECT_BELOW]


def _movable(ag):
    active = ag.get("passions", [])
    goal = ag.get("life_goal") or {}
    context = str(goal).casefold() if goal.get("status") == "active" else ""
    return [x for x in active
            if not any(w in context for w in x.casefold().split() if len(w) >= 4)]


def interest_options(ag, day):
    history = ag.get("interest_history", [])
    if history and history[-1]["day"] == day:
        return {}
    if not _interest_cooled(ag, day):
        return {}
    active = ag.get("passions", [])
    paused = ag.get("paused_interests", [])
    neglected = _neglected(ag)
    lived = _recent_interest_cue(ag, day)
    result = {}
    if lived:
        result["new_interest"] = "Yaşadığın bir olay veya sohbet kalıcı merak uyandırdıysa name ile ilgini, why ile sebebini yaz. Zorunlu değil."
    if len(active) > 1 and neglected:
        result["pause_interest"] = "Uzun süredir soğuduğun bir ilgiye ara verebilirsin. name ve why yaz. " + ", ".join(neglected)
    if paused and lived:
        result["resume_interest"] = "Özlediğin bir ilgiye geri dön. name ve why yaz. " + ", ".join(paused)
    return result


def _interest_capped(world, ag, name: str) -> bool:
    key = birthm.interest_key(name)
    holders = peers = 0
    agents = (getattr(world, "data", None) or {}).get("agents") or {}
    self_id = ag.get("agent_id")
    for other in agents.values():
        if not isinstance(other, dict) or not other.get("alive", True):
            continue
        if other.get("agent_id") == self_id:
            continue
        peers += 1
        if any(birthm.interest_key(str(p)) == key for p in (other.get("passions") or [])):
            holders += 1
    return holders >= birthm.interest_limit(peers)


def _interest(world, social, char, ag, day, row):
    kind = row["do"]
    name = _text(row.get("name"), 80)
    why = _text(row.get("why"), 140)
    if not name or not why or kind not in interest_options(ag, day):
        return False
    active = ag.setdefault("passions", [])
    paused = ag.setdefault("paused_interests", [])
    if kind == "new_interest":
        if any(x.casefold() == name.casefold() for x in active + paused):
            return False
        if _interest_capped(world, ag, name):
            return False
        ag.setdefault("passion_sat", {})[name] = 60.0
        active.append(name)
        title = "Yeni bir merak"
    elif kind == "pause_interest":
        if name not in _movable(ag):
            return False
        active.remove(name)
        paused.append(name)
        title = "Bir süre ara verdi"
    else:
        if name not in paused:
            return False
        if _interest_capped(world, ag, name):
            return False
        paused.remove(name)
        active.append(name)
        title = "Yeniden başladı"
    ag["interest_history"] = (ag.get("interest_history", []) + [dict(day=day, kind=kind, name=name, why=why)])[-24:]
    world._push_rich(ag, "life", title + " · " + name, lines=[why], ref=f"interest/{day}")
    return True


_APPLY = {
    **dict.fromkeys(INTERESTS, _interest),
    **dict.fromkeys(cv.KINDS, cv.choose),
    "buy": _buy, "save": _save, "buy_saved": _buy_saved, "drop_savings": _drop_savings,
    "drop_book": _drop_media("book", "kitabı"), "drop_series": _drop_media("series", "diziyi"),
    "adopt_pet": _adopt, "quit_job": _quit, "gamble": _gamble, "invest": _invest, "withdraw": _withdraw,
    "drop_goal": _drop_goal, "new_goal": _new_goal,
}
