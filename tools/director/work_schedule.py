"""İş sözleşmesini yerel gün dilimlerine ve cihazın gösterebildiği hareketlere çevirir."""
from datetime import date, timedelta
import out_places

MAX_MINUTES = 600
DESK = {"mail", "pc_surf", "ders", "cizim", "tel_chat", "foto_arsiv", "hikaye_yaz", "enstruman"}


def plus(day, n):
    return (date.fromisoformat(day) + timedelta(days=n)).isoformat()


def clock(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def windows(contract, day):
    """Gece yarısından sonraki parça, başladığı günün tatil/izin kuralını taşır."""
    if not contract:
        return []
    if day == contract.get("transition_day"):
        return [dict(start=0, end=1440, origin=day, location="home",
                     commitment_id=f"{contract['id']}/{day}")]
    spans = []
    for offset in (-1, 0):
        origin = plus(day, offset)
        weekday = date.fromisoformat(origin).isoweekday()
        if origin < contract.get("schedule_start", contract["start"]) or weekday not in contract["days"]:
            continue
        if origin in contract.get("off", []):
            continue
        start = contract["start_min"] + 1440 * offset
        end = min(1440, start + contract["window"])
        if end <= 0:
            continue
        site = contract["location"]
        if site == "hybrid":
            site = "workplace" if weekday in (2, 4) else "home"
        spans.append(dict(start=max(0, start), end=end, origin=origin, location=site,
                          commitment_id=f"{contract['id']}/{origin}"))
    return spans


def describe(contract, day):
    return [dict(saat=f"{clock(w['start'])}–{clock(w['end'])}", yer=w["location"])
            for w in windows(contract, day)]


def prepare(agenda, ctx):
    """Normalizasyon sonrası. Karar metninden ücret ya da görev kimliği alınmaz."""
    c = ctx.get("contract")
    windows_today = windows(c, agenda["day"])
    blocks = []
    for b in agenda["blocks"]:
        for key in ("contract_id", "commitment_id", "revision", "action", "location"):
            b.pop(key, None)
        if b["intent"] != "work":
            if b.get("activity") == "work":
                b["activity"] = "leisure"
            blocks.append(b)
            continue
        start = b["start_min"]
        end = start + b["dur_min"]
        window = next((w for w in windows_today if w["start"] <= start < end <= w["end"]), None)
        if not window or not b["atoms"] or not set(b["atoms"]) <= DESK:
            raise ValueError("Çalışmayı uygun mesai aralığına yaz. İş yoksa kişisel etkinlik seç.")
        common = dict(contract_id=c["id"], revision=c["revision"], commitment_id=window["commitment_id"],
                      location=window["location"], action="perform", activity="work")
        if window["location"] == "home":
            blocks.append({**b, **common})
            continue
        # İşyerine ayrılan sürenin içinden gidiş ve dönüş çıkar. Tek gidiş-dönüşte
        # aynı gün aralıksız önerilen komşu iş parçalarını önce birleştir.
        if blocks and blocks[-1].get("commitment_id") == common["commitment_id"] and (
                blocks[-1]["start_min"] + blocks[-1]["dur_min"] == start):
            blocks[-1]["dur_min"] += b["dur_min"]
            continue
        blocks.append({**b, **common, "intent": "out", "atoms": ["disari"], "ai": "none",
                       "primary_atom": "disari", "accent_atoms": [],
                       "place": out_places.clip_place(c["employer"])})
    result = []
    for b in blocks:
        if b.get("action") != "perform" or b["location"] == "home":
            result.append(b)
            continue
        trip = c["travel_min"]
        if b["dur_min"] < 2 * trip + 5:
            raise ValueError(f"İşyerine gidiş dönüş dahil en az {2*trip+5} dakika ayır.")
        start, end = b["start_min"], b["start_min"] + b["dur_min"]
        for action, minute, length, note in (
            ("to_work", start, trip, "İşe gidiyor"),
            ("perform", start + trip, end - start - 2 * trip, b.get("note", "")),
            ("to_home", end - trip, trip, "İşten eve dönüyor"),
        ):
            result.append({**b, "action": action, "activity": "work" if action == "perform" else "out",
                           "start_min": minute, "dur_min": length, "note": note,
                           "block_id": f"{agenda['day']}:{agenda['agent_id']}:{minute}"})
    agenda["blocks"] = result


def device_block(b):
    if "interest" in b:
        b = {k: v for k, v in b.items() if k != "interest"}
    if not b.get("contract_id"):
        return b
    public = {k: v for k, v in b.items() if k not in ("contract_id", "commitment_id", "revision", "action", "location")}
    if b["intent"] == "out":
        public["activity"] = "out"
    return public


def eligible(c, day, b):
    if not c or (b.get("contract_id"), b.get("revision")) != (c["id"], c["revision"]):
        return False
    s = b["start_min"]
    e = s + b["dur_min"]
    if b.get("action") not in ("to_work", "to_home", "perform"):
        return False
    if b.get("location") == "home":
        if b.get("action") != "perform" or b.get("intent") != "work" or not b.get("atoms") or not set(b["atoms"]) <= DESK:
            return False
    elif b.get("intent") != "out" or b.get("atoms") != ["disari"]:
        return False
    return any(w["commitment_id"] == b.get("commitment_id") and w["location"] == b.get("location")
               and w["start"] <= s < e <= w["end"] for w in windows(c, day))
