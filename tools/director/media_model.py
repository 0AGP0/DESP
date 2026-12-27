#!/usr/bin/env python3
"""Kültür & Hobi takip modeli: aktif kitap, dizi ve müzik (LLM üretimi + ilerleme).

Kurallar:
- K10: şablon / sahte içerik fallback YOK. LLM yoksa veya hata verirse alan None kalır.
- Kitap ve dizi ilerleme kaydeder; bitince bitenler listesine geçer, sonraki oturumda yenisi seçilir.
- Müzik günlük/oturum bazlı yenilenir, son dinlenenler listesinde saklanır.
- Günde karakter başına en fazla 1 birleşik LLM çağrısı yapılır.
"""
from __future__ import annotations

import json
from typing import Any

import budget as bg
import personality as pers
import run_director as rd

BOOK_ATOMS = frozenset({"kitap", "yatakta_oku"})
SERIES_ATOMS = frozenset({"dizi"})
MUSIC_ATOMS = frozenset({"muzik", "yatakta_muzik"})


def _collapse_repeat_words(text: str) -> str:
    """'akış akışını' gibi ardışık kök tekrarlarını tekilleştirir (uzun biçimi tutar)."""
    parts = str(text or "").split()
    if not parts:
        return ""

    def stem(w: str) -> str:
        s = w.casefold()
        for _ in range(4):
            if len(s) <= 3:
                break
            if s[-1] in "ıiuün":
                s = s[:-1]
                continue
            if s.endswith(("ını", "ini", "unu", "ünü", "nın", "nin", "nun", "nün")):
                s = s[:-3]
                continue
            break
        return s

    out: list[str] = [parts[0]]
    for w in parts[1:]:
        prev = out[-1]
        if prev.casefold() == w.casefold() or (stem(prev) and stem(prev) == stem(w)):
            # Aynı kök: daha uzun/çekimli olanı bırak
            if len(w) > len(prev):
                out[-1] = w
            continue
        out.append(w)
    return " ".join(out)


MEDIA_SYSTEM = """Evde yaşayan bir karakter için özgün kültür/hobi öğeleri ve o günkü günlük yaşam detaylarını üret.
Soft sansür yok (karanlık dizi, sert müzik, ağır kitap, junk food). Açık cinsel isim/betim yok. Hep "sakin/huzur" olmasın.

Kurallar:
- Gerçek yazar, sanatçı, kitap, dizi, marka veya şarkı adı KOPYALAMA; bu dünyaya ait özgün, doğal Türkçe isimler uydur.
- Karakterin kişiliğine, mesleğine, ruh haline ve anı özetine uysun.
- Yalnızca istenen alanları (requested içinde true olanları) doldur; diğerlerini null bırak.
- `avoid` listesindeki isimleri tekrar etme.
- `daily` alanı istenmişse: evde mutfak olmadığı için yemekler dışardan söylenen paket/kurye yemekleridir! `restaurant` özgün bir mahalle lokantası/kafe adı, kahvaltı/öğle/akşam dışardan söylenen kısa paket yemek adları (3–6 kelime), iş odağı karakterin mesleğine uygun 1 kısa cümle (aynı sözcüğü ardışık tekrar etme; örn. 'akış akışını' YASAK), küçük harcama/abonelik 2–5 kelime olsun.
- Yalnızca JSON döndür. Açıklama yazma.

Çıktı şeması:
{
  "book": {"title": str, "author": str, "genre": str, "total_pages": int} | null,
  "series": {"title": str, "genre": str, "total_episodes": int} | null,
  "music": {"title": str, "artist": str, "genre": str} | null,
  "daily": {"restaurant": str, "breakfast": str, "lunch": str, "dinner": str, "work_focus": str, "luxury_item": str} | null
}
"""


def empty_media() -> dict[str, Any]:
    return {
        "book": None,
        "finished_books": [],
        "series": None,
        "finished_series": [],
        "music": None,
        "recent_music": [],
        "daily_details": None,
        "recent_daily": [],
        "media_gen_day": None,
    }


def normalize_media(raw: dict | None) -> dict[str, Any]:
    base = empty_media()
    if not isinstance(raw, dict):
        return base
    for k in ("book", "series", "music", "daily_details", "media_gen_day"):
        if k in raw:
            base[k] = raw[k]
    for k in ("finished_books", "finished_series", "recent_music", "recent_daily"):
        v = raw.get(k)
        if isinstance(v, list):
            base[k] = list(v)
    return base


def _agenda_atoms(agenda: dict | None) -> set[str]:
    out: set[str] = set()
    for b in (agenda or {}).get("blocks") or []:
        for a in b.get("atoms") or []:
            if a:
                out.add(str(a).lower())
    return out


def ensure_media_for_agenda(
    ag: dict[str, Any],
    day: str,
    agenda: dict | None,
    character: dict[str, Any],
    digest: str,
    client: Any,
    budget: bg.DailyBudget | None = None,
) -> dict[str, Any]:
    """Ajandada kitap/dizi/müzik varsa eksik olanları tek LLM çağrısıyla doldurur."""
    media = normalize_media(ag.get("media"))
    ag["media"] = media

    atoms = _agenda_atoms(agenda)
    need_book = bool(atoms & BOOK_ATOMS) and not media.get("book")
    need_series = bool(atoms & SERIES_ATOMS) and not media.get("series")
    need_music = bool(atoms & MUSIC_ATOMS) and (media.get("music") or {}).get("day") != day
    need_daily = (media.get("daily_details") or {}).get("day") != day

    if not (need_book or need_series or need_music or need_daily):
        return {"status": "noop"}
    if client is None:
        return {"status": "pending", "reason": "no_llm_config"}
    if budget is not None and budget.remaining() <= 0:
        return {"status": "skipped_budget"}
    if media.get("media_gen_day") == day and not (need_book or need_series or need_daily):
        return {"status": "already_done_today"}

    recent_daily = [d for d in (media.get("recent_daily") or [])[-7:] if isinstance(d, dict)]
    if not recent_daily and isinstance(media.get("daily_details"), dict):
        recent_daily = [media["daily_details"]]
    avoid_restaurants = list(dict.fromkeys(
        str(d.get("restaurant") or "").strip() for d in recent_daily if str(d.get("restaurant") or "").strip()
    ))[-7:]
    avoid_meals = list(dict.fromkeys(
        str(d.get(mk) or "").strip()
        for d in recent_daily[-5:]
        for mk in ("breakfast", "lunch", "dinner")
        if str(d.get(mk) or "").strip()
    ))[-18:]
    avoid_work = list(dict.fromkeys(
        str(d.get("work_focus") or "").strip() for d in recent_daily if str(d.get("work_focus") or "").strip()
    ))[-7:]

    avoid = {
        "books": [b.get("title", "") for b in media["finished_books"][-10:]],
        "series": [s.get("title", "") for s in media["finished_series"][-10:]],
        "music": [m.get("title", "") for m in media["recent_music"][-10:]],
        "restaurants": avoid_restaurants,
        "meals": avoid_meals,
        "work_focus": avoid_work,
    }
    payload = {
        "day": day,
        "character": {
            "name": character.get("name", ag.get("name", "")),
            "personality": pers.llm_personality(character.get("traits"), character.get("values")),
            "passions": ag.get("passions") or [],
            "mood": ag.get("mood", 60),
            "career": (ag.get("career") or {}).get("title"),
        },
        "memory_digest": (digest or "")[:600],
        "requested": {
            "book": need_book,
            "series": need_series,
            "music": need_music,
            "daily": need_daily,
        },
        "avoid": avoid,
    }
    try:
        raw = rd.llm_complete(client, MEDIA_SYSTEM, json.dumps(payload, ensure_ascii=False), "media")
        obj = rd.parse_json_object(raw)
    except Exception as exc:
        return {"status": "failed", "reason": f"{type(exc).__name__}:{exc}"}

    media["media_gen_day"] = day
    updated: list[str] = []

    if need_book and isinstance(obj.get("book"), dict):
        b = obj["book"]
        title = str(b.get("title") or "").strip()[:80]
        author = str(b.get("author") or "").strip()[:60]
        genre = str(b.get("genre") or "").strip()[:40]
        try:
            total = max(120, min(520, int(b.get("total_pages") or 240)))
        except (TypeError, ValueError):
            total = 240
        if title:
            media["book"] = {
                "title": title,
                "author": author or None,  # K10: sahte yazar yok
                "genre": genre or None,
                "total_pages": total if b.get("total_pages") is not None else None,
                "page": 0,
                "started_day": day,
            }
            if media["book"]["total_pages"] is None:
                media["book"]["total_pages"] = total  # LLM sayı vermezse şema için alt sınır
            updated.append("book")

    if need_series and isinstance(obj.get("series"), dict):
        s = obj["series"]
        title = str(s.get("title") or "").strip()[:80]
        genre = str(s.get("genre") or "").strip()[:40]
        try:
            total_ep = max(6, min(20, int(s.get("total_episodes") or 8)))
        except (TypeError, ValueError):
            total_ep = 8
        if title:
            media["series"] = {
                "title": title,
                "genre": genre or None,
                "total_episodes": total_ep,
                "episode": 0,
                "started_day": day,
            }
            updated.append("series")

    if need_music and isinstance(obj.get("music"), dict):
        m = obj["music"]
        title = str(m.get("title") or "").strip()[:80]
        artist = str(m.get("artist") or "").strip()[:60]
        genre = str(m.get("genre") or "").strip()[:40]
        recent_titles = {
            " ".join(str(t or "").lower().split())
            for t in (avoid.get("music") or [])
        }
        title_key = " ".join(title.lower().split())
        if title and title_key in recent_titles:
            media["media_gen_day"] = None
            return {"status": "failed", "reason": "repeated_music"}
        if title:
            entry = {
                "title": title,
                "artist": artist or None,
                "genre": genre or None,
                "day": day,
            }
            media["music"] = entry
            media["recent_music"] = (media["recent_music"] + [entry])[-15:]
            updated.append("music")

    if need_daily and isinstance(obj.get("daily"), dict):
        d = obj["daily"]
        daily = {
            "day": day,
            "restaurant": str(d.get("restaurant") or "").strip()[:60],
            "breakfast": str(d.get("breakfast") or "").strip()[:80],
            "lunch": str(d.get("lunch") or "").strip()[:80],
            "dinner": str(d.get("dinner") or "").strip()[:80],
            "work_focus": _collapse_repeat_words(str(d.get("work_focus") or "").strip())[:140],
            "luxury_item": str(d.get("luxury_item") or "").strip()[:80],
        }
        norm = lambda s: " ".join(str(s or "").casefold().split())
        prev_work = {norm(x) for x in avoid_work if norm(x)}
        prev_meals = {norm(x) for x in avoid_meals if norm(x)}
        meal_hits = sum(
            1 for mk in ("breakfast", "lunch", "dinner")
            if norm(daily[mk]) and norm(daily[mk]) in prev_meals
        )
        if (norm(daily["work_focus"]) and norm(daily["work_focus"]) in prev_work) or meal_hits >= 2:
            media["media_gen_day"] = None
            return {"status": "failed", "reason": "repeated_daily"}
        if any(daily[k] for k in ("breakfast", "lunch", "dinner", "work_focus", "luxury_item")):
            media["daily_details"] = daily
            media["recent_daily"] = (
                [x for x in media["recent_daily"] if isinstance(x, dict) and x.get("day") != day] + [daily]
            )[-7:]
            updated.append("daily")

    ag["media"] = media
    return {"status": "ok" if updated else "empty", "updated": updated}


def advance_for_block(
    ag: dict[str, Any],
    day: str,
    atoms: list[str],
    dur_min: int,
) -> dict[str, Any]:
    """Bir ajanda bloğu tamamlandığında kitap/dizi ilerlemesini kaydeder ve açıklama döner.

    Döner: {"detail": str | None, "finished": list[dict]}
    """
    media = normalize_media(ag.get("media"))
    ag["media"] = media
    atom_set = {str(a).lower() for a in (atoms or []) if a}
    finished: list[dict[str, Any]] = []
    details: list[str] = []

    if (atom_set & BOOK_ATOMS) and isinstance(media.get("book"), dict):
        b = media["book"]
        gain = max(8, min(60, int(round(max(10, dur_min) * 0.45))))
        total = max(1, int(b.get("total_pages") or 240))
        b["page"] = min(total, int(b.get("page") or 0) + gain)
        if b["page"] >= total:
            done = {
                "title": b["title"],
                "author": b.get("author", ""),
                "total_pages": total,
                "finished_day": day,
            }
            media["finished_books"] = (media["finished_books"] + [done])[-30:]
            media["book"] = None
            finished.append({"kind": "book", **done})
            details.append(f"{done['title']} ({done['author']}) — kitabı bitirdi")
        else:
            details.append(f"{b['title']} (s. {b['page']}/{total})")

    if (atom_set & SERIES_ATOMS) and isinstance(media.get("series"), dict):
        s = media["series"]
        total_ep = max(1, int(s.get("total_episodes") or 8))
        if dur_min < 20:
            details.append(f"{s['title']} (kısa izledi · {s.get('episode', 0)}/{total_ep}. bölüm)")
        else:
            ep_gain = max(1, min(3, int(round(dur_min / 45.0))))
            s["episode"] = min(total_ep, int(s.get("episode") or 0) + ep_gain)
            if s["episode"] >= total_ep:
                done = {
                    "title": s["title"],
                    "total_episodes": total_ep,
                    "finished_day": day,
                }
                media["finished_series"] = (media["finished_series"] + [done])[-30:]
                media["series"] = None
                finished.append({"kind": "series", **done})
                details.append(f"{done['title']} — diziyi bitirdi")
            else:
                details.append(f"{s['title']} ({s['episode']}/{total_ep}. bölüm)")

    if (atom_set & MUSIC_ATOMS) and isinstance(media.get("music"), dict):
        m = media["music"]
        details.append(f"{m.get('artist', '')} — {m.get('title', '')}".strip(" —"))

    return {"detail": " · ".join(d for d in details if d) or None, "finished": finished}
