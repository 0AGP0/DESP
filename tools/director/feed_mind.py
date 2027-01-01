#!/usr/bin/env python3
"""Sosyal akış kararı: telefona bakan karakter ne paylaşacağını, neyi beğenip yorumlayacağını seçer.

Ayrı istek harcamaz; yazışma kararıyla (chat_mind) aynı çağrıda gelir.
"""
from __future__ import annotations

import chat_mind as cm
import content_tone as ct
import feed_store as fs
import pet_model as petm
import world_sim as ws

MAX_POSTS_PER_DAY = 2
POST_GAP_MIN = 240
MAX_COMMENTS_PER_DAY = 6
MAX_COMMENTS_PER_LOOK = 2
MAX_COMMENTS_PER_POST = 2
SHOWN_POSTS = 6
SHOWN_OWN = 2
MAX_AGE_DAYS = 3

SYSTEM_PROMPT = cm.SYSTEM_PROMPT.replace(
    '"tension":false,"mood":0}]}',
    '"tension":false,"mood":0}],"feed":{"post":null,"like":[],"comment":[],"mood":0}}',
) + """
Sosyal akış:
Aynı telefonda herkese açık bir sosyal medya akışı da var. Paketteki "akış" bölümünde son paylaşımları ve kendi paylaşımlarına gelenleri görürsün. Burada yazdığını herkes okur.
Paylaşım yapıp yapmayacağına, neyi beğenip neye yorum yazacağına sen karar verirsin. Çoğu bakışta insanlar yalnız göz gezdirip geçer; Bir şey yapmayacaksan ilgili alanı boş bırak. Beğendiğin paylaşımı beğenebilir, söyleyecek sözün varsa yorum yazabilirsin.
- feed.post: yeni bir paylaşım, {"text":"","image_query":null} biçiminde; yoksa null. text en fazla 200 karakter, Türkçe. İnsanlar telefona her baktığında paylaşım yapmaz; ancak bugün gerçekten yaşadığın ve başkalarına anlatmaya değer bulduğun somut bir şey varsa paylaş. Hava durumu ve kahve gibi genel laflar, başkalarının paylaştığı konular ve önceki paylaşımlarının benzerleri olmasın. "paylaşabilirsin" false ise şu an paylaşım yapamazsın. image_query: fotoğraf ekliyorsan fotoğrafın kısa İngilizce tarifi, yoksa null.
- feed.like: beğendiğin paylaşımların numaraları, örneğin ["1"].
- feed.comment: en fazla 2 yorum, [{"post":"1","text":""}] biçiminde. post paylaşımın numarası, text en fazla 120 karakter. Kendi paylaşımına gelen bir yoruma da böyle cevap verebilirsin.
- feed.mood: akışta gördüklerinin ruh halini ne kadar değiştirdiği, -10 ile 10 arası.
Kişiler listesi boşsa yazışacağın kimse yok; actions boş liste olsun.
"""


def _today(feed, aid: str, day: str) -> tuple[int, int]:
    posts = feed.data.get("posts") or []
    mine = sum(1 for p in posts if p.get("author_id") == aid and p.get("day") == day)
    comments = sum(1 for p in posts[-60:] for c in p.get("comments") or []
                   if c.get("author_id") == aid and c.get("day") == day)
    return mine, comments


def can_post(feed, aid: str, day: str, minute: int) -> bool:
    if _today(feed, aid, day)[0] >= MAX_POSTS_PER_DAY:
        return False
    last = feed.posts_for_agent(aid, limit=1)
    if not last:
        return True
    gap = cm._days_between(last[0].get("day"), day)
    return gap is None or gap * 1440 + int(minute) - int(last[0].get("minute") or 0) >= POST_GAP_MIN


def view(feed, aid: str, day: str, minute: int, name_of, known: set[str]) -> tuple[dict, dict]:
    """(paketteki akış, kısa numara → paylaşım)."""
    posts = [p for p in feed.list_posts(limit=60, now=(day, minute))
             if 0 <= (cm._days_between(p.get("day"), day) or 0) <= MAX_AGE_DAYS]
    posts.sort(key=lambda p: (str(p.get("day")), int(p.get("minute") or 0)), reverse=True)
    others = [p for p in posts if p.get("author_id") != aid and p.get("author_id") in known][:SHOWN_POSTS]
    own = [p for p in posts if p.get("author_id") == aid][:SHOWN_OWN]
    index: dict[str, dict] = {}

    def row(p: dict) -> dict:
        key = str(len(index) + 1)
        index[key] = p
        likes = [x.get("agent_id") for x in p.get("likes") or []]
        mine = p.get("author_id") == aid
        return cm._clean({
            "no": key,
            "kim": None if mine else name_of(p.get("author_id")),
            "ne_zaman": cm._when(p.get("day"), p.get("minute"), day),
            "metin": p.get("caption"),
            "fotoğraf": p.get("image_query") if p.get("image_url") else None,
            "beğenenler": [name_of(x) for x in likes if x != aid][:5],
            "beğendin": True if aid in likes else None,
            "yorumlar": [f"{'sen' if c.get('author_id') == aid else name_of(c.get('author_id'))}: {c.get('text')}"
                         for c in (p.get("comments") or [])[-4:]],
        })

    n_posts, n_comments = _today(feed, aid, day)
    out = {"paylaşabilirsin": can_post(feed, aid, day, minute)}
    if n_comments >= MAX_COMMENTS_PER_DAY:
        out["bugün_daha_fazla_yorum_yazamazsın"] = True
    out["paylaşımlar"] = [row(p) for p in others]
    out["senin_paylaşımların"] = [row(p) for p in own]
    shown = {p.get("id") for p in own}
    out["eski_paylaşımların"] = [str(p.get("caption"))[:110] for p in feed.posts_for_agent(aid, limit=6, now=(day, minute))
                                 if p.get("id") not in shown][:4]
    return {k: v for k, v in out.items() if v != []}, index


def _problem(text: str) -> str:
    if ct.proposes_meeting(text):
        return "irl_denied"
    if ct.refuses_chat_content(text):
        return "unsafe"
    return ""


def _invents(text: str, ag: dict | None, peer_pets: list, context: list[str]) -> bool:
    if ag is None or not text:
        return False
    if ws.WorldState.claims_item_parcel(text) and not ws.WorldState.has_item_order(ag) \
            and not any(ws.WorldState.claims_item_parcel(c) for c in context):
        return True
    return bool(petm.talk_invents_pet(text, ag.get("pet"), peer_pets, context))


def read(obj: dict, index: dict, feed, aid: str, day: str, *, ag: dict | None = None,
         peer_pets: list | None = None, last_try: bool = False, minute: int | None = None) -> tuple[dict, list[str]]:
    out: dict = {"post": None, "like": [], "comment": [], "mood": 0}
    errs: list[str] = []
    f = obj.get("feed")
    if not isinstance(f, dict):
        return out, errs
    peer_pets = peer_pets or []
    n_posts, n_comments = _today(feed, aid, day)

    def check(where: str, text: str, context: list[str]) -> bool:
        bad = _problem(text)
        if not bad and _invents(text, ag, peer_pets, context):
            bad = "Hayatında olmayan bir evcil hayvandan ya da kargodan söz ediyordun."
        if bad:
            if not last_try:
                errs.append(f"feed.{where}:{bad}" if bad in ("irl_denied", "unsafe") else bad)
            return False
        return True

    post = f.get("post")
    if isinstance(post, str):
        post = {"text": post}
    if isinstance(post, dict) and n_posts < MAX_POSTS_PER_DAY and (minute is None or can_post(feed, aid, day, minute)):
        text = cm._text(post.get("text") or post.get("caption"), fs.MAX_CAPTION)
        old = {cm._same(str(p.get("caption") or "")) for p in feed.posts_for_agent(aid, limit=10)}
        if text and cm._same(text) not in old and check("post", text, []):
            image = cm._private(post.get("image_query"), fs.MAX_QUERY)
            if image and _invents(image, ag, peer_pets, []):
                image = ""
            out["post"] = {"text": text, "image_query": image}

    likes = f.get("like") or f.get("likes") or []
    for k in likes if isinstance(likes, list) else [likes]:
        p = index.get(str(k).strip())
        if p and p.get("author_id") != aid and p["id"] not in out["like"]:
            out["like"].append(p["id"])

    comments = f.get("comment") or f.get("comments") or []
    room = min(MAX_COMMENTS_PER_LOOK, MAX_COMMENTS_PER_DAY - n_comments)
    for c in comments if isinstance(comments, list) else [comments]:
        if len(out["comment"]) >= room:
            break
        if not isinstance(c, dict):
            continue
        p = index.get(str(c.get("post") or c.get("no") or "").strip())
        text = cm._text(c.get("text"), fs.MAX_COMMENT)
        if not p or not text or any(x["post"] == p["id"] for x in out["comment"]):
            continue
        thread = p.get("comments") or []
        if sum(1 for x in thread if x.get("author_id") == aid) >= MAX_COMMENTS_PER_POST:
            continue
        if thread and thread[-1].get("author_id") == aid:
            continue
        if p.get("author_id") == aid and not thread:
            continue
        if check("comment", text, [str(p.get("caption") or "")] + [str(x.get("text") or "") for x in thread]):
            out["comment"].append({"post": p["id"], "text": text})
    out["mood"] = cm._mood(f.get("mood"))
    return out, errs


def has_any(res: dict | None) -> bool:
    return bool(res and (res["post"] or res["like"] or res["comment"]))
