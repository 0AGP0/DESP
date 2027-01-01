"""Karakter başına etkinleşen meslek sözleşmeleri ve kararları."""
from datetime import date
import calendar_model
import career_model as crm
import work_schedule as ws
import work_ledger as ledger

BASIS = {"hourly": "Saatlik ücret", "salary": "Haftalık ödenen vardiya ücreti",
         "project": "Teslim başına", "business": "İşletme geliri"}
PLACES = {"home": "Ev", "workplace": "İş yeri", "field": "Saha", "hybrid": "Hibrit"}
SYSTEM = crm.CAREER_SYSTEM.replace("Evden çalışan bir", "Bir").replace(
    "Karakter evden çıkmaz; işi internet/ev bilgisayarı/telefon üzerinden yapılır.",
    "Kişiye uygun iş, koşullar ve birbirinden farklı beş kademe seç.").replace(
    '"fit_reason":str}', '''"fit_reason":str, "education":str, "experience_years":int,
 "basis":"hourly|salary|project|business", "location":"home|workplace|field|hybrid",
 "task":str, "life":"working|student|seeking|paused",
 "starting_tier":int}
task somut bir iş çıktısı olsun. Deneyim yalnız bu alanda geçen yıllardır.
starting_tier 1-5: işe başlarken kademe. Kod herkesi stajyer yapmaz; kademeyi sen seç.
Yaş tek başına kıdem vermez. 1 yalnızca bu alanda gerçekten yeni başlayan içindir.
İş ilişkisini meslekten türet. Bağımsız teslimler project, düzenli kadro salary, kendi satış ve giderleri business, saat bazlı işler hourly olabilir.
conditions diğer çalışanların yer ve ödeme biçimleridir. Kademeyi somut deneyime göre seç.
İlan üretirken mevcut biyografiyi değiştirme. Benzer uygunlukta az görülen koşulları seç.''')
STANDING_SYSTEM = """Karakterin mevcut işini değiştirme. Unvan, kurum, vardiya ve hobiler aynı kalır.
Yaşına, eğitimine ve bu alandaki deneyimine göre kademeyi sen seç. Kod stajyer dayatmaz.
starting_tier 1-5. 1 yalnızca bu alanda gerçekten yeni başlayan içindir. Yaş tek başına kıdem vermez.
Yalnızca JSON döndür.
{"education":str,"experience_years":int,"starting_tier":int,"why":str}
"""
KINDS = ("search_job", "apply_job", "accept_job", "decline_job", "change_shift",
         "request_leave", "skip_shift")
START_TIER_CAP = crm.MAX_TIER


def new_profile():
    return dict(version=2, skills={}, history=[], payments=[], serial=0, life="working")


def event(ag, day, kind, text):
    p = ag["career_v2"]
    row = dict(day=day, kind=kind, title=text)
    p["history"] = (p["history"] + [row])[-40:]
    if kind in ("hired", "promotion", "fired"):
        ag.setdefault("_career_events", []).append(row.copy())


def standing_ok(obj):
    return (isinstance(obj, dict) and type(obj.get("experience_years")) is int
            and type(obj.get("starting_tier")) is int and 1 <= obj["starting_tier"] <= 5)


def valid(role, obj):
    names = role["tier_names"]
    return (all(names) and len({x.casefold() for x in names}) == 5
            and obj.get("basis", "hourly") in tuple(BASIS)
            and obj.get("location", "home") in tuple(PLACES)
            and isinstance(obj.get("task", ""), str)
            and standing_ok(obj))


def clamp_years(ag, years):
    return min(max(0, years), max(0, int(ag.get("age") or 18) - 16))


def apply_standing(ag, obj, skill_name=None):
    """Kademe ve alan deneyimini işi değiştirmeden yazar."""
    p = ag["career_v2"]
    role = ag["career"]
    years = clamp_years(ag, obj["experience_years"]) if type(obj.get("experience_years")) is int else int(p.get("years") or 0)
    name = skill_name or role.get("skill_name") or ""
    skill = min(180, years * 30)
    if name:
        p["skills"][name] = max(int(p["skills"].get(name, 0) or 0), skill)
        skill = p["skills"][name]
    raw = obj.get("starting_tier")
    tier = max(1, min(START_TIER_CAP, raw)) if type(raw) is int else min(START_TIER_CAP, crm.tier_from_xp(skill))
    p.update(education=str(obj.get("education", p.get("education") or ""))[:120], years=years, standing_seeded=True)
    role["tier"] = tier
    role["xp"] = max(float(role.get("xp") or 0), float(skill), float(crm.XP_THRESHOLDS[tier - 1]))
    goal = ag.get("life_goal") or {}
    title = str(goal.get("title") or "").casefold()
    if goal.get("status") == "active" and goal.get("measure") == "tier":
        need = int((goal.get("target") or {}).get("value") or (goal.get("target") or {}).get("tier") or 0)
        if (need and tier >= need) or ("stajyer" in title and tier > 1):
            ag["life_goal_regen_pending"] = True
    return tier


def needs_standing(ag):
    p = ag.get("career_v2") or {}
    role = ag.get("career") or {}
    return bool(p.get("initialized") and role.get("status") == "employed" and not p.get("standing_seeded"))


def hire(ag, day, offer, preserve=False):
    p = ag["career_v2"]
    role = offer["role"]
    p["serial"] += 1
    if not preserve:
        ag["career"] = role
        apply_standing(ag, offer, skill_name=role.get("skill_name"))
        event(ag, day, "hired", crm.title_for_tier(role))
    p["contract"] = dict(id=f'{ag["agent_id"]}-{p["serial"]}', revision=1, start=day,
                         employer=role["employer"], basis=offer["basis"], location=offer["location"],
                         travel_min=15, days=[1, 2, 3, 4, 5], off=[], minutes=0,
                         pending=0, due=ws.plus(day, 7), leave=2, strikes=0,
                         task=dict(title=offer["task"], target=60 * ledger.PROJECT_HOURS, progress=0, completed=0))
    c = p["contract"]
    c["holidays_off"] = offer["basis"] in ("salary", "hourly")
    if not c["holidays_off"]:
        c["days"] = list(range(1, 8))
    timing(c, role["shift"])
    if c["holidays_off"] and calendar_model.holiday_name(date.fromisoformat(day)):
        c["off"].append(day)
    p["search"] = False
    if p["life"] != "student":
        p["life"] = "working"
    p.pop("offer", None)


def timing(c, shift):
    c["start_min"], c["window"] = {"gece": (1320, 480), "esnek": (0, 1440),
                                    "gündüz": (540, 540)}[shift]


def propose(ag, day, role, obj):
    p = ag["career_v2"]
    offer = dict(role=role, basis=obj.get("basis", "hourly"), location=obj.get("location", "home"),
                 task=obj.get("task", "")[:100] or role["description"], expires=ws.plus(day, 5),
                 state="listed", education=obj.get("education", ""),
                 experience_years=obj.get("experience_years"), starting_tier=obj.get("starting_tier"))
    if not p.get("initialized"):
        p["initialized"] = True
        years = obj.get("experience_years")
        years = clamp_years(ag, years) if type(years) is int else 0
        p.update(education=str(obj.get("education", ""))[:120], years=years)
        p["skills"][role["skill_name"]] = min(180, years * 30)
        from world_sim import DEFAULT_RENT_AMOUNT, MEAL_COST_NORMAL, RENT_CYCLE_DAYS
        reserve = (ag.get("rent_amount") or DEFAULT_RENT_AMOUNT) + RENT_CYCLE_DAYS * 3 * MEAL_COST_NORMAL
        if obj.get("life") in ("student", "seeking", "paused") and ag["money"] >= reserve:
            p.update(life=obj["life"], search=True, standing_seeded=True)
            ag["career"] = {**crm.empty_career(), "status": "unemployed"}
        else:
            hire(ag, day, offer)
            return {"status": "employed", "career": crm.summary_for_prompt(ag["career"])}
    p["offer"] = offer
    return {"status": "listed"}


def choices(ag, day):
    p = ag["career_v2"]
    c, offer = p.get("contract"), p.get("offer")
    result = {}
    if ag.get("retired") or p.get("decision"):
        return result
    if not p.get("search"):
        result["search_job"] = "Yeni iş fırsatlarını araştır."
    if offer:
        label = (f'{offer["role"]["title"]} · {offer["role"]["employer"]} · {offer["role"]["shift"]} · '
                 f'{PLACES[offer["location"]]} · {BASIS[offer["basis"]]}')
        if offer["state"] == "listed":
            result["apply_job"] = "Başvur. " + label
        if offer["state"] == "approved":
            result["accept_job"] = "İşe geç. " + label
        result["decline_job"] = "İlanı geri çevir. " + label
    if c:
        result["quit_job"] = "İşinden ayrıl."
        if day >= c.get("next_shift_change", day):
            result["change_shift"] = "Gündüz ve gece arasında vardiya değiştir."
        if c["basis"] in ("hourly", "salary") and any(
                w["origin"] > day for w in ws.windows(c, ws.plus(day, 1))) and not (
                c["holidays_off"] and calendar_model.holiday_name(date.fromisoformat(ws.plus(day, 1)))):
            result["skip_shift"] = "Sonraki vardiyaya gitme. Üç devamsızlık iş kaybı getirir."
            if c["leave"]:
                result["request_leave"] = "Sonraki vardiya için izin al."
    return result


def choose(world, social, char, ag, day, r):
    action = r["do"]
    if action not in choices(ag, day):
        return False
    ag["career_v2"]["decision"] = action
    return True


def open_day(world, ag, day):
    p = ag["career_v2"]
    if day <= p.get("opened", "") or not ag["alive"]:
        return
    p["opened"] = day
    p.pop("existing_work", None)
    c, offer = p.get("contract"), p.get("offer")
    role = ag["career"]
    # Gece vardiyasının ikinci parçası bitmeden sözleşmeyi değiştirme.
    overnight = c and any(w["origin"] < day for w in ws.windows(c, day))
    deferred = overnight and p.get("decision") in ("quit_job", "accept_job", "change_shift")
    action = "" if deferred else p.pop("decision", "")
    if c:
        ledger.payroll(world, ag, day)
        if overnight and p.get("decision") in ("quit_job", "accept_job", "change_shift"):
            c["off"].append(day)
    if ag.get("retired"):
        if c:
            ledger.payroll(world, ag, day, closing=True)
            p.pop("contract")
            event(ag, day, "retired", "Emekli oldu")
        p.pop("offer", None)
        return
    if action == "search_job":
        p["search"] = True
    if offer:
        if action == "apply_job":
            offer.update(state="review", review=ws.plus(day, 1), expires=ws.plus(day, 5))
            event(ag, day, "applied", "Başvurdu · " + offer["role"]["title"])
        elif action == "decline_job" or (day > offer["expires"] and action != "accept_job"):
            p.pop("offer")
        elif offer["state"] == "review" and day >= offer["review"]:
            offer["state"] = "approved"
            event(ag, day, "offer", "Teklif aldı · " + offer["role"]["title"])
    if c and action in ("request_leave", "skip_shift"):
        c["off"].append(day)
        if action == "request_leave":
            c["leave"] -= 1
            if c["basis"] == "salary":
                c["pending"] += crm.TIER_PAY[role["tier"]-1] * ledger.SHIFT_HOURS * ledger.UNIT
            event(ag, day, "leave", "İzin aldı")
        else:
            c["strikes"] += 1
            event(ag, day, "absence", "Vardiyaya gitmedi")
    if action == "accept_job" and (not offer or offer["state"] != "approved"):
        action = ""
    if c and (action in ("accept_job", "quit_job") or c["strikes"] >= 3):
        ledger.payroll(world, ag, day, closing=True)
        event(ag, day, "fired" if c["strikes"] >= 3 else "quit", role["title"] + " işi sona erdi")
        role.update(status="unemployed", unemployed_days=0)
        p.update(search=True, life="seeking")
        p.pop("contract")
        p["previous"] = dict(id=c["id"], end=day, minutes=c["minutes"], basis=c["basis"])
    if action == "accept_job" and offer and offer["state"] == "approved":
        hire(ag, day, offer)
    c = p.get("contract")
    if not c:
        if role["status"] == "unemployed":
            role["unemployed_days"] += 1
        return
    if action == "change_shift":
        role["shift"] = "gündüz" if role["shift"] == "gece" else "gece"
        timing(c, role["shift"])
        c["schedule_start"] = day
        c["next_shift_change"] = ws.plus(day, 7)
        c["revision"] += 1
        event(ag, day, "shift", "Yeni vardiya · " + role["shift"])
    if (c["holidays_off"] and calendar_model.holiday_name(date.fromisoformat(day))) or ag["illness"] >= 80:
        c["off"].append(day)
    c["off"] = sorted(set(c["off"]))[-14:]
    if not overnight and not remaining(ag) and role["tier"] < 5:
        role["tier"] += 1
        c["revision"] += 1
        event(ag, day, "promotion", crm.title_for_tier(role))


def remaining(ag):
    role, p = ag["career"], ag["career_v2"]
    tier = role["tier"]
    if tier >= 5:
        return []
    need = crm.XP_THRESHOLDS[tier]
    examples = tier * 2 - p["contract"]["task"]["completed"]
    reasons = []
    if role["xp"] < need:
        reasons.append(f'{need} deneyim')
    if p["skills"].get(role["skill_name"], 0) < need / 2:
        reasons.append(f'{need//2} alan deneyimi')
    if examples > 0:
        reasons.append(f'{examples} yeni iş örneği')
    return reasons


def public(ag):
    p = ag["career_v2"]
    c = p.get("contract")
    result = dict(history=p["history"][-6:], life=p["life"], education=p.get("education", ""))
    if c:
        role = ag["career"]
        factor = ledger.PAY_FACTORS[c["basis"]]
        result.update(pending=c["pending"] // ledger.UNIT, due=c["due"],
                      last_payment=p["payments"][-1]["net"] if p["payments"] else None,
                      place=PLACES[c["location"]], basis=BASIS[c["basis"]],
                      task={k: c["task"].get(k) for k in ("title", "progress", "completed", "result")},
                      remaining=remaining(ag), ladder=[
                          dict(name=name, pay=rate*factor, xp=xp)
                          for name, rate, xp in zip(role["tier_names"], crm.TIER_PAY, crm.XP_THRESHOLDS)])
    return result


def plan_context(ag, day, minute=0):
    c = ag["career_v2"].get("contract")
    brief = dict(mesai=ws.describe(c, day))
    if c:
        task = c["task"]
        brief.update(görev={k: v for k, v in task.items() if k != "quality"},
                     aşama=("hazırlık", "uygulama", "kontrol")[task["progress"] * 3 // task["target"]],
                     ödeme=BASIS[c["basis"]], ücret=crm.TIER_PAY[ag["career"]["tier"]-1] * ledger.PAY_FACTORS[c["basis"]])
        if c["basis"] == "salary":
            brief["koşul"] = "Vardiyada en az iki saat çalış. Haftalık ödeme, izin ücretli."
        if c["basis"] == "business":
            brief["koşul"] = "Günlük 300 gider, satışlar talebe bağlı."
        today = ag["career_v2"].get("ledger") or {}
        worked = int(today.get("minutes", 0)) if today.get("day") == day else 0
        brief["gerçekleşen_iş_dk"] = worked
        remaining = sum(max(0, w["end"] - max(minute, w["start"])) for w in ws.windows(c, day))
        brief["bugün_kalan_azami_iş_dk"] = max(0, min(ws.MAX_MINUTES - worked, remaining))
        for offset in range(1, 8):
            next_day = ws.plus(day, offset)
            shifts = [dict(saat=f"{ws.clock(w['start'])}–{ws.clock(w['end'])}", yer=w["location"])
                      for w in ws.windows(c, next_day)
                      if not (c.get("holidays_off") and calendar_model.holiday_name(date.fromisoformat(w["origin"])))]
            if shifts:
                brief["sonraki_olası_mesai"] = dict(gün=next_day, aralıklar=shifts)
                break
        if c["basis"] == "hourly":
            gap = int(ag.get("rent_amount") or 0) - int(ag.get("money") or 0)
            rate = brief["ücret"]
            if gap > 0 and ag.get("money") is not None and rate > 0:
                brief["kira_açığı_için_taban_brüt_dk"] = (gap * 60 + rate - 1) // rate
                brief["tahmin"] = "Yalnız nakit ve taban ücret. Vergi, gece primi ve masraflar hariç."
        elif c["basis"] == "project":
            brief["teslime_kalan_iş_dk"] = max(0, task["target"] - task["progress"])
        elif c["basis"] == "salary":
            brief["ödeme_günü"] = c.get("due")
            brief["bekleyen_brüt"] = int(c.get("pending") or 0) // ledger.UNIT
    return dict(contract=c, brief=brief)
