#!/usr/bin/env python3
"""Blok gerçekleşmesi: yan etkiler (yemek/medya) + journal projeksiyonu.

Idempotent anahtar: (agent, day, block_id). Journal side-effect üretmez;
executor world mutasyonunu yapar, ardından episode yazar.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import agenda_model as agm
import media_model as medm
import out_places as outp
import sleep_model as slm
import world_sim as ws

_EAT_CLAIM_RE = re.compile(r"yiyor|yedi|içiyor|içti|afiyet", re.IGNORECASE)
_FOOD_TOKEN_RE = re.compile(r"[a-zçğıöşü0-9]+", re.IGNORECASE)


def _meal_note_claims_eating(note: str) -> bool:
    return bool(_EAT_CLAIM_RE.search(note or ""))


def _stock_note_matches_food(note: str, item: str) -> bool:
    note_l = (note or "").casefold()
    item_l = (item or "").casefold().strip()
    if not note_l or not item_l:
        return False
    if item_l in note_l:
        return True
    tokens = [tok for tok in _FOOD_TOKEN_RE.findall(item_l) if len(tok) >= 4]
    if not tokens:
        return False
    return all(tok in note_l or tok[:4] in note_l for tok in tokens)


INTENT_TR = {
    "uyanma": "Uyandı", "kahvalti": "Kahvaltı yaptı", "meal": "Yemek yedi",
    "is": "Çalışmaya oturdu", "work": "Çalışmaya oturdu", "calisma": "Çalışmaya oturdu",
    "ders": "Ders çalıştı", "sosyal": "Sosyal zaman ayırdı", "social": "Sosyal zaman ayırdı",
    "oglen_yemegi": "Öğle yemeği yedi", "aksam_yemegi": "Akşam yemeği yedi",
    "dinlenme": "Dinlendi", "rest": "Dinlendi", "eglence": "Eğlence molası verdi",
    "fun": "Eğlence molası verdi", "hobi": "Hobisiyle ilgilendi", "hobby": "Hobisiyle ilgilendi",
    "gece_sohbeti": "Gece sohbetine oturdu", "sleep": "Uykuya geçti",
    "uyku": "Uykuya geçti", "uyku_hazirlik": "Uykuya hazırlandı", "uyku_hazırlık": "Uykuya hazırlandı",
    "dus": "Duş aldı", "banyo": "Banyoya uğradı", "bakim": "Bakım yaptı", "temizlik": "Toparlandı",
    "out": "Dışarı çıktı", "spor": "Spor yaptı", "egzersiz": "Egzersiz yaptı",
    "nap": "Şekerleme yaptı", "kestir": "Şekerleme yaptı", "sekerleme": "Şekerleme yaptı",
}

# Atom → kısa Türkçe (parantez/özet için; ham id asla sızmaz)
ATOM_TR = {
    "komodin": "komodin", "lamba": "lamba", "kahve": "kahve",
    "ye_masa": "masada yemek", "atistir": "atıştırmalık", "pc_surf": "bilgisayarda gezinme",
    "pc_is": "bilgisayarda iş", "mail": "e-posta", "tel_chat": "telefonda yazışma",
    "scroll": "telefonda gezinme", "sehpa": "sehpa",
    "muzik": "müzik", "dinlen": "dinlenme", "ders": "ders",
    "kitap": "kitap", "dizi": "dizi", "uyu": "uyku", "kestir": "şekerleme",
    "yatakta_tel": "yatakta telefon", "yatakta_oku": "yatakta okuma", "yatakta_muzik": "yatakta müzik",
    "dus": "duş", "yika": "el-yüz yıkama", "tuvalet": "tuvalet",
    "cizim": "çizim", "hikaye_yaz": "hikaye", "turnuva": "turnuva",
    "bilmece": "bilmece", "urun_incele": "ürün bakma", "masa_topla": "masa toplama",
    "goz_molasi": "göz molası", "sehpa_sil": "sehpa silme", "yatak_topla": "yatak toplama",
    "gardrop_ayikla": "dolap ayıklama", "sudoku": "sudoku", "gunluk": "günlük",
    "foto_arsiv": "foto arşiv", "ortak_oyku": "ortak öykü", "nefes": "nefes",
    "dis_fircala": "diş fırçalama", "cilt_bakim": "cilt bakımı",
    "tirnak_kes": "tırnak", "lavabo_temizle": "lavabo silme",
    "disari": "dışarı",
    "dans": "dans", "egzersiz": "egzersiz", "yoga": "yoga", "enstruman": "enstrüman",
}

ACTIVITY_KIND = {
    "work": "is", "meal": "yemek", "bath": "bakim", "social": "sosyal",
    "out": "out", "sleep": "sleep", "nap": "sleep", "leisure": "fun",
}

# Günlük yazmak eğlence değil; ev toparlamak da öyle.
_THOUGHT_ATOMS = frozenset({"gunluk", "hikaye_yaz"})
_TIDY_ATOMS = frozenset({
    "sehpa_sil", "sehpa", "yatak_topla", "masa_topla", "lavabo_temizle",
    "gardrop_ayikla", "komodin", "dolap",
})


def episode_kind_for(activity: str, atoms: list[str]) -> str:
    atom_set = {str(a) for a in atoms if a}
    if atom_set & _THOUGHT_ATOMS:
        return "thought"
    if atom_set and atom_set <= _TIDY_ATOMS:
        return "bakim"
    return ACTIVITY_KIND.get(activity, "agenda")


def _bid(day: str, aid: str, block: dict) -> str:
    if block.get("block_id"):
        return str(block["block_id"])
    return agm.block_id_for(day, aid, int(block.get("start_min") or 0))


def surf_step_lines(pack: dict | None) -> list[str]:
    """Gezinme paketindeki adımlar; günlük satırı olarak yazılır."""
    out: list[str] = []
    if not isinstance(pack, dict):
        return out
    for line in (pack.get("surf_lines") or []):
        t = str(line or "").strip()
        if t:
            out.append(t)
    return out


def load_surf_step_lines(out_root: Path, day: str, aid: str, start_min: int) -> list[str]:
    sp = Path(out_root) / day / aid / f"session_{int(start_min):04d}.json"
    if not sp.is_file():
        return []
    try:
        pack = json.loads(sp.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return surf_step_lines(pack if isinstance(pack, dict) else None)


def _episode_ref(block_id: str) -> str:
    # Geriye dönük: blk_{start} ile uyum — block_id son segmenti start
    parts = block_id.rsplit(":", 1)
    if len(parts) == 2 and parts[1].isdigit():
        return f"blk_{parts[1]}"
    return f"blk_{block_id}"


def meal_choice(ag_w: dict, day: str, b: dict) -> tuple[str, str, str]:
    """(öğün, yemek adı, lokanta). Intent SSOT; saat yalnız serbest "meal"/yemek için."""
    intent = str(b.get("intent") or "").lower()
    s = int(b.get("start_min") or 0)
    if intent in ("kahvalti",):
        slot = "kahvalti"
    elif intent in ("oglen_yemegi", "oglen"):
        slot = "oglen_yemegi"
    elif intent in ("aksam_yemegi", "aksam"):
        slot = "aksam_yemegi"
    elif s < 660:
        slot = "kahvalti"
    elif s < 960:
        slot = "oglen_yemegi"
    else:
        slot = "aksam_yemegi"
    daily = (ag_w.get("media") or {}).get("daily_details") or {}
    m_name = ""
    rest_name = ""
    if daily.get("day") == day:
        m_name = daily.get(
            "breakfast" if slot == "kahvalti"
            else ("lunch" if slot == "oglen_yemegi" else "dinner")
        ) or ""
        rest_name = daily.get("restaurant") or ""
    return slot, m_name, rest_name


def life_surf_lines(out_root: Path, day: str, aid: str, start_min: int) -> list[str]:
    """Gezinme içeriği tek kartta: başlık + adımlar."""
    sp = Path(out_root) / day / aid / f"session_{int(start_min):04d}.json"
    try:
        pack = json.loads(sp.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(pack, dict):
        return []
    hud = str(pack.get("hud_line") or "").strip()
    steps = surf_step_lines(pack)
    return ([hud] if hud and hud not in steps else []) + steps


def _log_wake(social: Any, aid: str, day: str, agenda: dict, run: dict, seen: set) -> bool:
    ref = f"wake_{int(run['end'])}"
    if ref in seen:
        return False
    slept = int(run["end"]) - slm.run_start(agenda, run)
    social.add_episode(
        aid, day, min(1439, int(run["end"])), "sleep", "Uyandı",
        room="Yatak", ref=ref, lines=[f"{slm.duration_text(slept)} uyudu"],
    )
    seen.add(ref)
    return True


def log_due_wakes(social: Any, aid: str, day: str, agenda: dict | None, minute: int) -> bool:
    """Uyanış, aynı dakikadaki diğer olaylardan önce yazılır."""
    if not slm.is_life_agenda(agenda):
        return False
    due = [r for r in slm.sleep_runs(agenda) if r["closed"] and r["end"] <= minute
           and (agenda.get("adopted_min") is None or r["end"] >= int(agenda["adopted_min"]))]
    if not due:
        return False
    seen = {e.get("ref") for e in (social.get_agent(aid).get("episodes") or []) if e.get("day") == day}
    changed = False
    for r in due:
        changed = _log_wake(social, aid, day, agenda, r, seen) or changed
    return changed


def execute_due_blocks(
    *,
    day: str,
    minute: int,
    agendas: dict[str, dict],
    by_id: dict[str, dict],
    world: Any,
    social: Any,
    catalog: dict[str, dict],
    out_root: Path,
    arrived_min: dict[str, int] | None = None,
) -> bool:
    """Gerçekleşen bloklar için mutasyon + episode. True = bir şey yazıldı."""
    changed = False
    for aid, agenda in agendas.items():
        if aid not in by_id or not world.get_agent(aid).get("alive"):
            continue
        ag_soc = social.get_agent(aid)
        seen = {
            e.get("ref")
            for e in (ag_soc.get("episodes") or [])
            if e.get("day") == day and e.get("ref")
        }
        # Ayrıca block_id ile görülmüş mü
        seen_bids = {
            e.get("block_id")
            for e in (ag_soc.get("episodes") or [])
            if e.get("day") == day and e.get("block_id")
        }
        blocks = (agenda or {}).get("blocks") or []
        work_bids = [
            _bid(day, aid, b)
            for b in blocks
            if agm.activity_of(b, catalog) == "work"
        ]
        first_work_bid = work_bids[0] if work_bids else None
        life = slm.is_life_agenda(agenda)
        floor = (arrived_min or {}).get(aid)
        runs: list[dict] = []
        if life:
            floor = agenda.get("adopted_min")
            runs = slm.sleep_runs(agenda)

        for b in blocks:
            try:
                s = int(b.get("start_min", -1))
            except (TypeError, ValueError):
                continue
            if s < 0 or s > minute:
                continue
            if life:
                for r in runs:
                    if r["closed"] and r["end"] <= s and (floor is None or r["end"] >= int(floor)):
                        if _log_wake(social, aid, day, agenda, r, seen):
                            changed = True
            if floor is not None:
                dur = int(b.get("dur_min", 30) or 30)
                if s + dur <= int(floor):
                    continue
            bid = _bid(day, aid, b)
            ref = _episode_ref(bid)
            if life and slm.is_sleep_block(b):
                run = next((r for r in runs if r["start"] <= s < max(r["end"], r["start"] + 1)), None)
                # Günlükte yalnız uykuya dalış ve uyanış.
                if run is not None and (run["start"] != s or slm.run_start(agenda, run) < 0):
                    continue
            if life and (ref in seen or bid in seen_bids):
                if agm.surf_allowed(b) and f"surf:{bid}" not in seen:
                    steps = life_surf_lines(out_root, day, aid, s)
                    for ep in ag_soc.get("episodes") or []:
                        if steps and ep.get("day") == day and ep.get("ref") == ref:
                            have = list(ep.get("lines") or [])
                            if not ep.get("channel") and steps[0] not in have:
                                ep["lines"] = have + steps
                                ep["channel"] = agm.surf_channel(b)
                                changed = True
                            break
                continue
            if ref in seen or bid in seen_bids:
                # Sabah yazılmış gezinme satırı adımları boş kalmış olabilir.
                if b.get("ai") == "surf":
                    steps = load_surf_step_lines(out_root, day, aid, s)
                    if steps and hasattr(social, "fill_episode_lines"):
                        if social.fill_episode_lines(aid, day, bid, steps):
                            changed = True
                continue

            activity = agm.activity_of(b, catalog)
            intent = str(b.get("intent") or "").lower()
            raw_atoms = [str(a).lower() for a in (b.get("atoms") or []) if a]
            # Bilinen atomlar; sözlükte yoksa id'yi hiç gösterme
            atoms_tr = [ATOM_TR[a] for a in raw_atoms if a in ATOM_TR]
            dur_min = int(b.get("dur_min", 30) or 30)
            ag_w = world.get_agent(aid)

            # --- mutasyonlar (executor) ---
            m_res = medm.advance_for_block(ag_w, day, raw_atoms, dur_min)
            ep_lines: list[str] = []
            blk_note = str(b.get("note") or "").strip()[:140]
            daily = (ag_w.get("media") or {}).get("daily_details") or {}
            meal_changed = False
            meal_mode = ""
            meal_res: dict[str, Any] = {}
            if activity == "meal":
                slot, m_name, rest_name = meal_choice(ag_w, day, b)
                # Sipariş damgası: blok hâlâ sürüyorsa plan saati; kaçırılmışsa şimdi
                try:
                    dur = int(b.get("dur_min") or 0)
                except (TypeError, ValueError):
                    dur = 0
                order_min = int(s) if int(s) <= int(minute) else int(minute)
                if life:
                    meal_res = world.start_life_meal(
                        aid, day, int(minute), s, s + dur, slot, m_name, rest_name,
                        traits=by_id[aid].get("traits"),
                    )
                else:
                    ag_w["_meal_order_minute"] = order_min
                    meal_res = world.consume_or_order_meal(
                        aid, day, slot, meal_name=m_name, restaurant=rest_name,
                        traits=by_id[aid].get("traits"),
                    )
                    ag_w.pop("_meal_order_minute", None)
                ep_lines.extend(meal_res.get("lines") or [])
                meal_changed = True
                meal_mode = str(meal_res.get("mode") or "")

            if daily.get("day") == day and activity == "work" and bid == first_work_bid and daily.get("work_focus"):
                focus = medm._collapse_repeat_words(str(daily["work_focus"]))
                if focus:
                    ep_lines.append(f"Odak: {focus}")

            # Surf child: work+surf → satırlar iş episode'una; ayrı surf episode yok
            surf_child = False
            channel = None
            steps: list[str] = []
            if life:
                if agm.surf_allowed(b):
                    steps = life_surf_lines(out_root, day, aid, s)
                    if steps:
                        ep_lines.extend(steps)
                        channel = agm.surf_channel(b)
            elif b.get("ai") == "surf" and activity == "work":
                surf_child = True
                sp = out_root / day / aid / f"session_{s:04d}.json"
                if sp.is_file():
                    try:
                        pack = json.loads(sp.read_text(encoding="utf-8"))
                        for line in (pack.get("surf_lines") or []):
                            t = str(line or "").strip()
                            if t:
                                ep_lines.append(t)
                    except (OSError, json.JSONDecodeError):
                        pass
            elif b.get("ai") == "surf" and activity == "leisure":
                # Ayrı gezinme episode içeriği
                ep_lines.extend(load_surf_step_lines(out_root, day, aid, s))

            if activity == "out":
                place = str(b.get("place") or "").strip()
                place_tr = {
                    "market": "market", "yuruyus": "yürüyüş", "kafe": "kafe",
                    "park": "park", "eczane": "eczane",
                }.get(place, place or "dışarı")
                base = f"Dışarı çıktı ({place_tr})"
            else:
                base = INTENT_TR.get(intent) or ""

            detail = (m_res.get("detail") or "").strip()
            if detail:
                ep_lines.append(detail)

            # Başlık: varsa ajanda notu (insan cümlesi); yoksa niyet + medya/atom
            if blk_note:
                text = blk_note
            elif detail and base:
                text = f"{base}: {detail}"
                # detail zaten satırda; başlıkta tekrar etmesin diye satırdan çıkar
                if ep_lines and ep_lines[-1] == detail:
                    ep_lines.pop()
            elif detail:
                text = detail
                if ep_lines and ep_lines[-1] == detail:
                    ep_lines.pop()
            elif base and atoms_tr:
                text = f"{base} ({', '.join(atoms_tr)})"
            elif base:
                text = base
            elif atoms_tr:
                text = ", ".join(atoms_tr)
            else:
                text = "Etkinlik"

            if life and activity == "sleep":
                text = "Uykuya daldı"
                if blk_note:
                    ep_lines.append(blk_note)
            if meal_mode == "order_delivery":
                said = next((ln for ln in ep_lines if str(ln).startswith("Dışardan söyledi")), "")
                if life or not blk_note or _meal_note_claims_eating(blk_note):
                    text = said or "Dışarıdan yemek söyledi"
            elif meal_mode == "waiting":
                text = "Yemeğini bekliyor"
            elif meal_mode == "eaten":
                text = "Yemek molası"
            elif meal_mode == "delivered":
                text = "Yemeğini yedi"
            elif meal_mode == "stock":
                ate = next((ln for ln in ep_lines if str(ln).startswith("Stoktan yedi")), "")
                eaten = str(meal_res.get("item") or "")
                if ate and (not blk_note or not _stock_note_matches_food(blk_note, eaten)):
                    text = ate

            # Tekrarlayan / başlıkla aynı satırları at
            cleaned: list[str] = []
            title_l = text.casefold()
            for ln in ep_lines:
                s_ln = str(ln or "").strip()
                if not s_ln:
                    continue
                if s_ln in steps:
                    cleaned.append(s_ln)  # gezinme metni yazıldığı gibi kalır
                    continue
                if s_ln.casefold() == title_l:
                    continue
                if s_ln.casefold() in title_l or title_l in s_ln.casefold():
                    # Başlık zaten aynı bilgiyi taşıyorsa kısa host özetini düşür
                    if len(s_ln) <= len(text) and "(" in s_ln:
                        continue
                cleaned.append(s_ln)
            ep_lines = cleaned

            room = ws.room_for_block(b, catalog) or ws.room_for_minute(agenda, s, catalog)
            kind = episode_kind_for(activity, raw_atoms)
            # Yaşanan saat: blok kendi dakikasında yazılır; hub geriden gelse de yığılmaz.
            stamp = int(s) if int(s) <= int(minute) else int(minute)
            social.add_episode(
                aid, day, stamp, kind, text, room=room, ref=ref, lines=ep_lines or None,
                block_id=bid,
                parent_block_id=bid if surf_child else None,
                **({"channel": channel, "whole_lines": True} if channel else {}),
            )
            for fin in m_res.get("finished") or []:
                if fin.get("kind") == "book":
                    world.add_thought(ag_w, "book_done", f"{fin['title']} kitabını bitirdi", +6, days=3)
                    # Host şablon duvar yok — episode yeterli (Faz 5 wall temizliği)
                elif fin.get("kind") == "series":
                    world.add_thought(ag_w, "series_done", f"{fin['title']} dizisini bitirdi", +5, days=2)
            if m_res.get("detail") or m_res.get("finished") or meal_changed:
                world.save()
            seen.add(ref)
            seen_bids.add(bid)
            changed = True
    return changed
