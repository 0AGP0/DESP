#!/usr/bin/env python3
"""L1 — Uyku muhasebesi (§13.3). AI yatış ve uyanış saatini seçer; host sonucu hesaplar.

Kurallar:
- Yatış saati: gece uykusunun ilk parçasının başlangıcı.
  Mutlak güvenlik 18:00–23:59; asıl kapı kişilik `sleep_pref_min` ± 90 dk.
- Uyanış: ajandadaki en erken bloğun başlangıcı; `wake_pref_min` ± 90 dk.
- Yatakta geçen süre: (1440 − dünkü_yatış) + bugünkü_uyanış, [0, 960] ile sınırlı.
- Uyku verimi: 0,95 taban; ekran (yatıştan önce 60 dk) −0,05; 16:00 sonrası kahve −0,08;
  depresyon ≥ 50 −0,10; hastalık ≥ 40 −0,05; [0,70, 0,95] aralığında.
- Uyku ihtiyacı karaktere özgü (390–480 dk, doğum LLM; host sıkıştırır). Gece borcu = ihtiyaç − uyku.
- Borç kademeleri: normal < 120; yorgun 120–299; uykusuz 300–599; bitkin 600–1199.
- Borç ≥ 1200: çöküş. Host zorunlu dinlenme uygular (borçtan 600 düşer, o gün iş geliri 0).
- Enerji hedefi borçtan türer (tavan); çubuğu dakika `integrate_needs` yazar.

Saf fonksiyonlar: Yan etki yok; world_sim ve messaging bunları çağırır.
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

DAY_MIN = 1440
BEDTIME_MIN = 1080            # 18:00 mutlak güvenlik alt sınırı
BEDTIME_MAX = 1439            # 23:59
RHYTHM_SLACK_MIN = 90         # kişilik tercih penceresi ± dk
TIB_CAP = 960                 # yatakta en fazla 16 saat
# agenda_model: nap / kestir; legacy sekerleme
NAP_INTENTS = ("nap", "sekerleme", "kestir")
NAP_CAP_PER_BLOCK = 90
NAP_MAX_COUNT = 2
SLEEP_NEED_RANGE = (390, 480)
DEBT_FLOOR = -120             # fazla uyku en fazla bu kadar kredi
DEBT_CEIL = 1440
COLLAPSE_DEBT = 1200
COLLAPSE_CREDIT = 600

EFF_BASE = 0.95
EFF_MIN = 0.70
EFF_MAX = 0.95
SCREEN_ATOMS = frozenset({"pc_surf", "scroll", "tel_chat", "dizi"})
CAFFEINE_ATOM = "kahve"
CAFFEINE_AFTER_MIN = 960      # 16:00
SCREEN_WINDOW_MIN = 60        # yatıştan önceki 60 dk

ENERGY_UP = 25
ENERGY_DOWN = 20
AWAKE_LIMIT_MIN = 1020        # 17 saat
AWAKE_PENALTY = 10


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def clamp_sleep_need(need: int | float | None) -> int:
    try:
        n = int(round(float(need)))
    except (TypeError, ValueError):
        n = 435
    return max(SLEEP_NEED_RANGE[0], min(SLEEP_NEED_RANGE[1], n))


def sleep_need_for(agent_id: str) -> int:
    """Eski imza: slot hash yok; doğum ihtiyacı yoksa host varsayılanı."""
    del agent_id
    return clamp_sleep_need(None)


def clock_hhmm(minute: int | float | None) -> str | None:
    """Dakikayı 06:51 gibi saate çevirir. Plan ipucu içindir."""
    if minute is None:
        return None
    try:
        m = int(minute) % DAY_MIN
    except (TypeError, ValueError):
        return None
    return f"{m // 60:02d}:{m % 60:02d}"


def is_sleep_block(block: dict | None) -> bool:
    """Uyku: kanonik intent=sleep veya katalog atomu uyu. Intent'i host yeniden yazmaz."""
    if not isinstance(block, dict):
        return False
    if str(block.get("intent") or "") == "sleep":
        return True
    atoms = block.get("atoms") or []
    return "uyu" in {str(a) for a in atoms}


def _block_start_min(block: dict) -> int | None:
    try:
        return int(block["start_min"])
    except (KeyError, TypeError, ValueError):
        return None


def first_awake_min(agenda: dict | None) -> int | None:
    """Bugünün uyanışı: ilk uyanık bloğun başlangıcı. Sabah uyku artığı sayılmaz."""
    if not agenda:
        return None
    starts = []
    for b in agenda.get("blocks") or []:
        if not isinstance(b, dict) or is_sleep_block(b):
            continue
        start = _block_start_min(b)
        if start is not None:
            starts.append(start)
    return min(starts) if starts else None


SLEEP_JOIN_GAP = 30           # arada uyanık blok yoksa bu kadar boşluk aynı uykudur
MAIN_SLEEP_MIN = 150          # gece yarısından sonra başlayan uyku en az bu kadar sürerse ana uykudur
NIGHT_BREAK_MAX = 60          # gece kısa kalkıp yeniden yatmak aynı gecedir
MAIN_SLEEP_DEADLINE = 1200    # 20:00'ye kadar ana uyku yoksa gece yine de kapanır


def is_life_agenda(agenda: dict | None) -> bool:
    """Gün içinde parça parça yazılan yaşam planı."""
    return isinstance(agenda, dict) and bool(agenda.get("life"))


def _spans(agenda: dict | None) -> list[tuple[int, int, dict]]:
    out = []
    for b in (agenda or {}).get("blocks") or []:
        if not isinstance(b, dict):
            continue
        start = _block_start_min(b)
        if start is None:
            continue
        try:
            dur = int(b.get("dur_min") or 0)
        except (TypeError, ValueError):
            dur = 0
        out.append((start, start + max(0, dur), b))
    out.sort(key=lambda x: x[0])
    return out


def sleep_runs(agenda: dict | None) -> list[dict]:
    """Arka arkaya uyku parçalarını tek uykuda toplar: [{start, end, first, last, closed}].

    closed: uykudan sonra uyanık bir blok var.
    """
    runs: list[dict] = []
    cur: dict | None = None
    for start, end, b in _spans(agenda):
        if is_sleep_block(b):
            if cur is not None and start - cur["end"] <= SLEEP_JOIN_GAP:
                cur["end"] = max(cur["end"], end)
                cur["last"] = b
                continue
            cur = {"start": start, "end": end, "first": b, "last": b, "closed": False}
            runs.append(cur)
        elif cur is not None:
            cur["closed"] = True
            cur = None
    return runs


def trailing_sleep(agenda: dict | None) -> dict | None:
    """Gün uykuyla bitiyorsa o uyku."""
    runs = sleep_runs(agenda)
    if runs and not runs[-1]["closed"]:
        return runs[-1]
    return None


def sleep_carry(agenda: dict | None) -> int:
    """Dünden süren uykunun gece yarısından önceki dakikası."""
    carry = (agenda or {}).get("sleep_carry")
    if not isinstance(carry, dict):
        return 0
    try:
        return max(0, int(carry.get("min") or 0))
    except (TypeError, ValueError):
        return 0


def life_asleep(agenda: dict | None, minute: int) -> bool:
    """Yaşam planında uyku. Blok dışı dakika yalnız süren uykunun devamıysa uykudur."""
    prev = None
    for start, end, b in _spans(agenda):
        if start <= minute < end:
            return is_sleep_block(b)
        if end <= minute:
            prev = (end, b)
        elif start > minute:
            if prev is None:
                return bool(sleep_carry(agenda)) and is_sleep_block(b)
            return is_sleep_block(prev[1]) and is_sleep_block(b) and start - prev[0] <= SLEEP_JOIN_GAP
    return bool(prev and is_sleep_block(prev[1]))


def life_run_at(agenda: dict | None, minute: int) -> dict | None:
    """O dakikada süren uyku."""
    if not life_asleep(agenda, minute):
        return None
    runs = sleep_runs(agenda)
    cur = None
    for r in runs:
        if r["start"] <= minute:
            cur = r
    return cur or (runs[0] if runs else None)


def run_start(agenda: dict | None, run: dict) -> int:
    """Uykunun gerçek başı; dünden sürüyorsa eksi dakika."""
    carry = sleep_carry(agenda)
    if carry and run["start"] <= SLEEP_JOIN_GAP:
        return -carry
    return int(run["start"])


def main_sleep(agenda: dict | None, carry: int, minute: int | None = None) -> dict | None:
    """Bugün biten ana uyku: {bedtime, wake, tib}. Henüz bitmediyse None.

    carry: dünden gece yarısına kadar uyunan dakika. minute None ise gün kapanmıştır.
    """
    spans = _spans(agenda)
    if not spans:
        return None
    runs = sleep_runs(agenda)
    groups: list[dict] = []
    if carry > 0:
        groups.append({"start": -carry, "end": 0, "tib": carry, "closed": True})
    for r in runs:
        length = r["end"] - r["start"]
        if groups and r["start"] - groups[-1]["end"] <= NIGHT_BREAK_MAX:
            g = groups[-1]
            if g["start"] < 0 and g["end"] == 0 and r["start"] <= SLEEP_JOIN_GAP:
                length += r["start"]
            g["end"] = r["end"]
            g["tib"] += length
            g["closed"] = r["closed"]
            continue
        groups.append({"start": r["start"], "end": r["end"], "tib": length, "closed": r["closed"]})

    now = DAY_MIN if minute is None else int(minute)

    def settled(g: dict) -> bool:
        if not g["closed"] or g["end"] > now:
            return False
        # Kısa kalkış olabilir: yeterince uyunmadıysa yeniden yatmasını bekle.
        if g["tib"] < MAIN_SLEEP_MIN and minute is not None and now - g["end"] <= NIGHT_BREAK_MAX:
            return False
        return True

    def out(g: dict) -> dict:
        wake = int(g["end"])
        if g["start"] < 0 and wake == 0:
            wake = int(spans[0][0])
        return {"bedtime": int(g["start"]) % DAY_MIN, "wake": wake, "tib": int(_clamp(g["tib"], 0, TIB_CAP)),
                "start": int(g["start"]), "end": int(g["end"])}

    if groups and groups[0]["start"] < 0:
        g = groups[0]
        if settled(g):
            return out(g)
        if minute is not None:
            return None
        return out(g)
    if minute is None:
        groups = [g for g in groups if g["closed"] or g["start"] < BEDTIME_MIN]
    for g in groups:
        if g["tib"] >= MAIN_SLEEP_MIN:
            if settled(g) or minute is None:
                return out(g)
            return None
    if minute is not None and now < MAIN_SLEEP_DEADLINE:
        return None
    if any(not g["closed"] for g in groups) and minute is not None:
        return None
    done = [g for g in groups if g["closed"]]
    if done:
        return out(max(done, key=lambda g: g["tib"]))
    return {"bedtime": None, "wake": int(spans[0][0]), "tib": 0, "start": 0, "end": 0}


def life_naps(agenda: dict | None, main: dict | None = None) -> int:
    """Ana uyku ve bu geceki uyku dışındaki kısa uykular."""
    total = naps_minutes(agenda)
    extra = 0
    for r in sleep_runs(agenda):
        if not r["closed"] or extra >= NAP_MAX_COUNT or r["start"] in (main or {}).get("credited_runs", []):
            continue
        if main and main.get("tib") and r["start"] < main["end"] and r["end"] > main["start"]:
            continue
        total += min(NAP_CAP_PER_BLOCK * 2, r["end"] - r["start"])
        extra += 1
    return total


def duration_text(minutes: int | float) -> str:
    h, m = divmod(max(0, int(round(float(minutes or 0)))), 60)
    if h and m:
        return f"{h} saat {m} dakika"
    return f"{h} saat" if h else f"{m} dakika"


def sleep_window(agenda: dict | None) -> dict | None:
    """Ajandadan yatış/uyanış saatlerini çıkarır. Bu gece yatışı yoksa None."""
    if not agenda:
        return None
    if is_life_agenda(agenda):
        wake = first_awake_min(agenda)
        run = trailing_sleep(agenda)
        if wake is None or run is None or run["start"] < int(wake):
            return None
        bedtime = int(run["start"])
        return {"bedtime": bedtime, "wake": int(wake), "awake_min": max(0, bedtime - int(wake))}
    blocks = agenda.get("blocks") or []
    sleep_starts = []
    for b in blocks:
        if not isinstance(b, dict) or not is_sleep_block(b):
            continue
        start = _block_start_min(b)
        if start is not None:
            sleep_starts.append(start)
    wake = first_awake_min(agenda)
    if not blocks or wake is None:
        return None
    night_sleeps = [s for s in sleep_starts if s >= int(wake)]
    if not night_sleeps:
        return None
    bedtime = max(night_sleeps)
    # Arka arkaya parçalar tek uykudur: yatış ilk parçanın başı.
    for run in sleep_runs(agenda):
        if run["start"] <= bedtime <= run["end"] and run["start"] >= int(wake):
            bedtime = int(run["start"])
            break
    return {"bedtime": bedtime, "wake": int(wake), "awake_min": max(0, bedtime - int(wake))}


def in_night_window(minute: int, win: dict) -> bool:
    """Dakika yatış ile uyanış arasındaysa True (gece dilimi, gün sınırını da kapsar)."""
    return minute >= win["bedtime"] or minute < win["wake"]


def naps_minutes(agenda: dict | None) -> int:
    """Gündüz şekerlemeleri: en fazla NAP_MAX_COUNT blok, her biri NAP_CAP_PER_BLOCK dakika."""
    if not agenda:
        return 0
    naps = [b for b in agenda.get("blocks", []) if b.get("intent") in NAP_INTENTS]
    naps.sort(key=lambda b: int(b["start_min"]))
    total = 0
    for b in naps[:NAP_MAX_COUNT]:
        total += min(NAP_CAP_PER_BLOCK, int(b.get("dur_min", 0) or 0))
    return total


def pre_sleep_flags(agenda: dict | None, bedtime: int) -> dict:
    """Bu gecenin uyku verimini bozan davranışlar: yatıştan önce ekran ve geç kahve."""
    screen = False
    caffeine = False
    if agenda:
        for b in agenda.get("blocks", []):
            start = int(b["start_min"])
            end = start + int(b.get("dur_min", 0) or 0)
            atoms = set(b.get("atoms", []))
            if atoms & SCREEN_ATOMS and end > bedtime - SCREEN_WINDOW_MIN and start < bedtime:
                screen = True
            if CAFFEINE_ATOM in atoms and start >= CAFFEINE_AFTER_MIN:
                caffeine = True
    return {"screen": screen, "caffeine": caffeine}


def time_in_bed(prev_bedtime: int, wake: int) -> int:
    return int(_clamp((DAY_MIN - prev_bedtime) + wake, 0, TIB_CAP))


def efficiency(screen: bool, caffeine: bool, depression: float, illness: float) -> float:
    eff = EFF_BASE
    if screen:
        eff -= 0.05
    if caffeine:
        eff -= 0.08
    if depression >= 50:
        eff -= 0.10
    if illness >= 40:
        eff -= 0.05
    return round(_clamp(eff, EFF_MIN, EFF_MAX), 3)


def asleep_minutes(tib: int, eff: float, naps: int) -> int:
    return int(round(tib * eff)) + int(naps)


@dataclass(frozen=True)
class Tier:
    name: str
    work_mult: float
    social_mult: float
    immunity_penalty: int
    illness_per_day: int
    thought_label: str | None
    thought_delta: int


TIERS = (
    Tier("normal", 1.00, 1.00, 0, 0, None, 0),
    Tier("yorgun", 0.90, 0.90, 0, 0, "yorgun", -5),
    Tier("uykusuz", 0.75, 0.70, 4, 0, "uykusuz, dikkati dağınık", -8),
    Tier("bitkin", 0.55, 0.50, 4, 5, "bitkin, uyku borcu birikmiş", -12),
)


def tier_for(debt: float) -> Tier:
    if debt < 120:
        return TIERS[0]
    if debt < 300:
        return TIERS[1]
    if debt < 600:
        return TIERS[2]
    return TIERS[3]


def energy_target(debt: float, awake_min: int, relief_energy: int) -> int:
    target = 100 - min(100.0, max(0.0, debt) / 10.0)
    if awake_min > AWAKE_LIMIT_MIN:
        target -= AWAKE_PENALTY
    target += min(10, relief_energy // 20)
    return int(_clamp(round(target), 0, 100))


def energy_step(current: int, target: int) -> int:
    delta = _clamp(target - current, -ENERGY_DOWN, ENERGY_UP)
    return int(_clamp(current + delta, 0, 100))


def apply_night(debt: int, need: int, asleep: int) -> int:
    return int(_clamp(debt + need - asleep, DEBT_FLOOR, DEBT_CEIL))


HISTORY_KEEP = 7
PROMPT_NIGHTS = 3


def push_history(history: list | None, night: dict) -> list[dict]:
    """Gece kaydını geçmişe ekler; aynı gün tekrar yazılırsa eskisini değiştirir."""
    hist = [h for h in (history or []) if isinstance(h, dict) and h.get("day") != night.get("day")]
    hist.append(dict(night))
    return hist[-HISTORY_KEEP:]


def rhythm_prefs(
    *,
    chronotype: float,
    orderliness: float,
    day: str = "",
    age: int = 0,
    shift: str = "",
) -> dict[str, int]:
    """Kişilik + yaş + vardiya → uyanış/yatış tercihi. Guidance ve validator aynı sayıyı okur."""
    chrono = max(0.0, min(1.0, float(chronotype)))
    order = max(0.0, min(1.0, float(orderliness)))
    jitter_seed = hashlib.sha256(f"{day}|{chrono}|{order}".encode()).hexdigest()[:8]
    rng = random.Random(int(jitter_seed, 16))
    jitter_min = int(rng.uniform(-1, 1) * (1.0 - order) * 75)
    wake_min = max(330, min(720, int(390 + chrono * 240 + jitter_min)))
    sleep_min = max(1230, min(1410, int(1290 + chrono * 105 + jitter_min // 2)))
    age_i = int(age or 0)
    if age_i:
        try:
            import age_model as agem
            bias = agem.chronotype_age_bias(age_i)
            wake_min = max(330, min(720, int(wake_min + bias * 180)))
            sleep_min = max(1230, min(1410, int(sleep_min + bias * 90)))
        except Exception:
            pass
    if str(shift or "") == "gece":
        wake_min = max(wake_min, 600)
        sleep_min = min(1410, max(sleep_min, 1380))
    return {"wake_pref_min": int(wake_min), "sleep_pref_min": int(sleep_min)}


def character_rhythm_window(prefs: dict | None) -> dict[str, int] | None:
    """Tercih ± slack; yatış mutlak 18:00–23:59 içinde kalır."""
    if not isinstance(prefs, dict):
        return None
    try:
        wake = int(prefs["wake_pref_min"])
        sleep = int(prefs["sleep_pref_min"])
    except (KeyError, TypeError, ValueError):
        return None
    slack = RHYTHM_SLACK_MIN
    return {
        "wake_pref_min": wake,
        "sleep_pref_min": sleep,
        "wake_lo": max(0, wake - slack),
        "wake_hi": min(DAY_MIN - 1, wake + slack),
        "bed_lo": max(BEDTIME_MIN, sleep - slack),
        "bed_hi": min(BEDTIME_MAX, sleep + slack),
    }


def recent_summary(history: list | None, n: int = PROMPT_NIGHTS) -> dict | None:
    """Director için son n gecenin sayısal özeti (karar LLM'de; host yalnız ölçer)."""
    nights = [h for h in (history or []) if isinstance(h, dict)][-n:]
    if not nights:
        return None
    asleep = [int(h.get("asleep") or 0) for h in nights]
    need = [int(h.get("need") or 0) for h in nights]
    eff = [float(h.get("efficiency") or 0) for h in nights]
    beds = [int(h["bedtime_min"]) for h in nights if h.get("bedtime_min") is not None]
    return {
        "nights": len(nights),
        "avg_asleep_min": int(round(sum(asleep) / len(asleep))),
        "avg_need_min": int(round(sum(need) / len(need))),
        "avg_efficiency": round(sum(eff) / len(eff), 3),
        "short_nights": sum(1 for a, nd in zip(asleep, need) if a < nd - 60),
        "debt_trend_min": int(nights[-1].get("debt_after") or 0) - int(nights[0].get("debt_after") or 0),
        "avg_bedtime_min": int(round(sum(beds) / len(beds))) if beds else None,
        "nights_detail": [
            {
                "day": h.get("day"),
                "asleep": int(h.get("asleep") or 0),
                "efficiency": float(h.get("efficiency") or 0),
                "debt_after": int(h.get("debt_after") or 0),
            }
            for h in nights
        ],
    }
