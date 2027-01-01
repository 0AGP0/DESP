"""Yaşanmış dilimlerden kısa karar bağlamı ve ikinci uyku muhasebesi."""
from collections import Counter
import agenda_model as am
import sleep_model as sleep


def history(agenda, minute):
    totals = Counter()
    run = 0
    end = None
    for start, stop, b in sleep._spans(agenda or {}):
        if start >= minute:
            break
        n = min(minute, stop) - start
        if am.is_work_block(b, agenda):
            run = n + (run if end == start else 0)
            end = stop
        elif am.activity_of(b) == "leisure":
            for atom in set(b.get("atoms", [])):
                totals[atom] += n
    return dict(aynı_etkinlik_dakika=dict(totals.most_common(8)),
                kesintisiz_iş=run if end and end >= minute else 0)


def reconsider(ag, agenda, minute):
    if not ag.get("career_v2") or not agenda:
        return ""
    b = am.block_at_minute(agenda, minute)
    if not b or b.get("intent") == "out" or minute - b["start_min"] < 5:
        return ""
    working = am.is_work_block(b, agenda)
    if not working and am.activity_of(b) != "leisure":
        return ""
    atoms = set(b.get("atoms", []))
    if atoms & {"dinlen", "goz_molasi", "kestir", "uyu", "tuvalet"}:
        return ""
    needs = ag["needs"]
    if needs["bladder"] <= 35:
        return "tuvalet"
    if needs["hunger"] <= 30:
        return "yemek"
    if needs["energy"] <= 33:
        return "dinlenme"
    if "cam" in atoms and "vitray" in str(b.get("note") or "").casefold():
        return "vitray için çizim hareketi veya farklı bir etkinlik"
    past = history(agenda, minute)
    if working and past["kesintisiz_iş"] >= 120:
        return "iş molası"
    if not working and any(past["aynı_etkinlik_dakika"].get(x, 0) >= 180 for x in atoms):
        return "farklı uğraş"
    return ""


def adapt(agenda, brief, catalog):
    """Ekran hareketi ile etkinlik anlamını eşleştir. Geçmişe dokunma."""
    for b in agenda["blocks"]:
        text = (b.get("note") or "").casefold()
        if ("cam" in b["atoms"] and "cizim" in catalog and
                any(k in text for k in ("vitray", "boyama", "desen", "renk dene"))):
            b["atoms"] = ["cizim" if a == "cam" else a for a in b["atoms"]]
            if b.get("primary_atom") == "cam":
                b["primary_atom"] = "cizim"
        b["block_id"] = am.block_id_for(agenda["day"], agenda["agent_id"], b["start_min"])


def extra_sleep(ag, agenda, day, main, minute):
    record = ag.get("last_sleep") or {}
    if not main or record.get("day") != day:
        return
    for r in sleep.sleep_runs(agenda):
        length = r["end"] - r["start"]
        if (not r["closed"] or r["start"] < main["end"] or length < sleep.MAIN_SLEEP_MIN
                or r["end"] > minute or r["end"] <= record.get("wake_min", 0)):
            continue
        gain = int(round(length * record["efficiency"]))
        record["time_in_bed"] += length
        record["asleep"] += gain
        record["wake_min"] = r["end"]
        ag["sleep_debt_min"] = sleep.apply_night(ag["sleep_debt_min"], 0, gain)
        record["debt_after"] = ag["sleep_debt_min"]
        main.setdefault("credited_runs", []).append(r["start"])
        ag["sleep_history"] = sleep.push_history(ag.get("sleep_history"), record)


def guidance(ag, agenda, minute, reason):
    past = history(agenda, minute)
    past["öncelik"] = reason
    past["ihtiyaçlar"] = ag["needs"].copy()
    past["tekrarlanan"] = [k for k, v in past["aynı_etkinlik_dakika"].items() if v >= 180]
    return past


def check_choice(plan, ctx):
    if not ctx or not plan["blocks"]:
        return
    first = plan["blocks"][0]
    atoms = set(first["atoms"])
    reason = ctx["öncelik"]
    if reason == "tuvalet" and "tuvalet" not in atoms:
        raise ValueError("Önce tuvalet ihtiyacını karşıla.")
    if reason == "yemek" and not am.is_meal_block(first):
        raise ValueError("Önce bir öğün planla.")
    if reason == "dinlenme" and not (atoms & {"uyu", "kestir", "dinlen", "tuvalet"} or am.is_meal_block(first)):
        raise ValueError("Yorgunsun. Önce dinlen, uyu veya temel ihtiyacını karşıla.")
    if reason == "iş molası" and first.get("intent") == "work":
        raise ValueError("Önce işten biraz uzaklaş.")
    if reason == "farklı uğraş" and atoms.intersection(ctx["tekrarlanan"]):
        raise ValueError("Aynı uğraşa saatler ayırdın. Başka bir şey seç.")
