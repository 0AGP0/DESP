"""Gerçekleşmiş süreler ve hakedişler. Para ve kayıt aynı dünya kaydında kalır."""
import career_model as crm
import sleep_model as slm
import work_schedule as ws

# Birim kuruş × dakika × yüzde puanı, tam liraya geçerken kalanı taşı.
UNIT = 100 * 60 * 100
SHIFT_HOURS = 6
PROJECT_HOURS = 4
PAY_FACTORS = {"salary": SHIFT_HOURS, "project": PROJECT_HOURS, "hourly": 1, "business": 0}


def ranges(minutes):
    result = []
    for m in sorted(minutes):
        if result and result[-1][1] == m:
            result[-1][1] += 1
        else:
            result.append([m, m + 1])
    return result


def pay(world, ag, day, minute, key, units, note):
    p = ag["career_v2"]
    gross, p["carry"] = divmod(units + p.get("carry", 0), UNIT)
    if not gross:
        return 0
    previous = ag.get("_lived_minute")
    ag["_lived_minute"] = minute
    try:
        if gross > 0:
            net = world._credit_income(ag, day, gross, "work", note)
            world._repay_debt_if_possible(ag, day)
        else:
            net = gross
            paid = min(max(0, ag["money"]), -net)
            ag["money"] -= paid
            ag["debt"] += -net - paid
            world._log_econ(ag, day, "work_cost", net, note)
        p["payments"] = (p["payments"] + [dict(day=day, minute=minute, ref=key,
                                              gross=gross, net=net, note=note)])[-90:]
        world._push_rich(ag, "career", note, lines=[f"{net:+} ₺"], ref=key)
        return net
    finally:
        if previous is None:
            ag.pop("_lived_minute", None)
        else:
            ag["_lived_minute"] = previous


def payroll(world, ag, day, closing=False):
    p = ag["career_v2"]
    c = p["contract"]
    if c["basis"] != "salary" or (not closing and day < c["due"]):
        return
    if c["pending"]:
        pay(world, ag, day, 0, c["id"] + "/salary/" + c["due"], c["pending"], "Maaş ödemesi")
        c["pending"] = 0
    while c["due"] <= day:
        c["due"] = ws.plus(c["due"], 7)


def close_piece(world, ag, day, minute):
    p = ag.get("career_v2") or {}
    led = p.get("ledger") or {}
    c = p.get("contract") or {}
    if led.get("day") != day or not led.get("accrued") or c.get("basis") == "business":
        return
    key = f'{c["id"]}/{day}/break/{minute}'
    led["net"] += pay(world, ag, day, minute, key, led["accrued"], led["title"])
    led["accrued"] = 0
    if (ag.get("last_work_summary") or {}).get("day") == day:
        ag["last_work_summary"]["earned_net"] = led["net"]


def settle(world, ag, day, minute, agenda):
    p = ag["career_v2"]
    c = p.get("contract")
    if not c or not ag["alive"] or ag.get("retired") or agenda.get("day") != day:
        return 0
    if agenda.get("agent_id") != ag["agent_id"] or day < p.get("opened", day):
        return 0
    led = p.get("ledger", {})
    if led.get("day", day) > day:
        return 0
    if led.get("day") != day:
        if led.get("accrued"):
            pay(world, ag, led["day"], 1439, led["contract_id"] + "/" + led["day"],
                led["accrued"], led["title"])
        led = p["ledger"] = dict(day=day, intervals=[], minutes=0, net=0, cursor=0,
                                  contract_id=c["id"], title=ag["career"]["title"])
    if minute < led["cursor"]:
        return 0
    floor = max(led["cursor"], int(agenda.get("adopted_min") or 0))
    led["cursor"] = min(1440, minute + 1)
    role = ag["career"]
    perf = crm.performance(ag["illness"], ag["depression"], ag["mood"],
                           slm.tier_for(ag["sleep_debt_min"]).work_mult)
    if c.get("transition_day") == day and p.get("existing_work"):
        blocks = []
        for b in agenda["blocks"]:
            signature = [b["start_min"], b["dur_min"], b.get("atoms")]
            if not b.get("contract_id") and signature in p["existing_work"] and b.get("activity") == "work":
                b = dict(b, contract_id=c["id"], commitment_id=c["id"] + "/" + day,
                         revision=c["revision"], action="perform", location="home", intent="work")
            blocks.append(b)
        agenda = dict(agenda, blocks=blocks)
    blocked = set()
    if ag.get("collapse_day") or ag["illness"] >= 80:
        blocked.update(range(floor, minute + 1))
    for b in agenda["blocks"]:
        if not ws.eligible(c, day, b):
            blocked.update(range(b["start_min"], b["start_min"] + b["dur_min"]))
    total = 0
    for b in sorted(agenda["blocks"], key=lambda x: x["start_min"]):
        if not ws.eligible(c, day, b):
            continue
        s = b["start_min"]
        e = s + b["dur_min"]
        elapsed = sorted(set(range(max(s, floor), min(e, minute + 1))) - blocked)
        if not elapsed:
            continue
        blocked.update(elapsed)
        key = f'{day}/{b["commitment_id"]}/{c["revision"]}/{b["action"]}/{s}'
        if b["action"] != "perform":
            if b["action"] == "to_work" and s in elapsed:
                total += pay(world, ag, day, s, key, -40 * UNIT, "İş yolculuğu")
            continue
        elapsed = elapsed[:ws.MAX_MINUTES - led["minutes"]]
        if not elapsed:
            continue
        n = len(elapsed)
        led["worked_new"] = True
        led["minutes"] += n
        led["intervals"] = ranges(elapsed + [m for a, z in led["intervals"] for m in range(a, z)])
        c["minutes"] += n
        gain = n * perf / 60
        role["xp"] = round(role["xp"] + gain, 10)
        role["last_perf"] = perf
        skill = role["skill_name"]
        p["skills"][skill] = round(p["skills"].get(skill, 0) + gain, 10)
        task = c["task"]
        if elapsed[-1] == e - 1 and b.get("note"):
            task["sessions"] = (task.get("sessions", []) + [b["note"][:100]])[-3:]
        task["progress"] += n
        task["quality"] = task.get("quality", 0) + perf * n
        units = 0
        rate = crm.TIER_PAY[role["tier"] - 1]
        if c["basis"] == "hourly":
            night = sum(m < 360 or m >= 1320 for m in elapsed)
            units = rate * 100 * (n * 100 + night * 15)
        elif c["basis"] == "salary":
            if b["commitment_id"] != c.get("credited"):
                c.update(credited=b["commitment_id"], attendance=0)
            c["attendance"] += n
            if c["attendance"] - n < 120 <= c["attendance"]:
                c["pending"] += rate * SHIFT_HOURS * UNIT
        elif c["basis"] == "business":
            if "demand" not in led:
                trend = world.data.get("economy", {}).get("market", {}).get("last_pct", 0)
                led["demand"] = max(0, min(200, 100 + round(float(trend) * 10)))
                units -= 300 * UNIT
            units += rate * 100 * n * led["demand"]
        while task["progress"] >= task["target"]:
            task["progress"] -= task["target"]
            quality = (task["quality"] - task["progress"] * perf) / task["target"]
            task["quality"] = task["progress"] * perf
            if quality < 0.55:
                task["result"] = "Düzeltme istendi"
                task["progress"] += 120
                task["quality"] += 120 * quality
                continue
            task["completed"] += 1
            task["result"] = b.get("note", "")[:120]
            task["last_quality"] = round(quality * 100)
            world._push_rich(ag, "career", "İşini tamamladı", lines=[task["title"]],
                             minute=elapsed[-1], ref=f'{c["id"]}/task/{task["completed"]}')
            if c["basis"] == "project":
                units += rate * PROJECT_HOURS * UNIT
        # Topla ve parça kapanınca öde. Plan kesilirse gün kapanışında kalanı kapat.
        led["accrued"] = led.get("accrued", 0) + units
        if c["basis"] != "business" and minute >= e - 1 and led["accrued"]:
            total += pay(world, ag, day, e-1, key + f"/{e}", led["accrued"], role["title"])
            led["accrued"] = 0
    if minute >= 1439 and led.get("accrued"):
        total += pay(world, ag, day, 1439, c["id"] + "/" + day, led["accrued"], role["title"])
        led["accrued"] = 0
    led["net"] += total
    if led["minutes"] and (total or led.get("accrued") or c.get("transition_day") != day or led.get("worked_new")):
        ag["last_work_summary"] = dict(day=day, hours=round(led["minutes"]/60, 2),
                                       perf_pct=round(perf*100), earned_net=led["net"],
                                       tier_title=crm.title_for_tier(role))
    return total
