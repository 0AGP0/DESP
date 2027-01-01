#!/usr/bin/env python3
"""K8 ortak Akış motoru: post (LLM) + like (kural) + yorum (batch LLM).

Altın kural: feed LLM ≤14/gün; kalan bütçe < FEED_RESERVE → skip; Director/DM bozulmaz.
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

import budget as bg
import feed_store as fs
import llm_resilience as lr
import media_resolve as mr
import personality as pers
import pet_model as petm
import repetition_model as rpm
import run_director as rd
import social_state as ss
import world_sim as ws

LOG = logging.getLogger("desp.feed")

FEED_RESERVE = 80
MAX_POST_LLM_DAY = 7
MAX_COMMENT_BATCH_DAY = 7
MAX_POST_PER_AGENT = 2
import content_tone as ct  # noqa: E402

POST_SYSTEM = (
    "Sen bir Desp karakterisin; telefonundan sosyal medyaya hayatından kısa, gerçek bir paylaşım yazıyorsun.\n"
    + ct.TONE
    + """
Kurallar:
- Yalnızca JSON: {"caption": str, "image_query": str, "share": true|false}
- share=false ise caption/image_query boş olabilir (bugün paylaşmak istemiyorsun).
- caption en fazla 160 karakter, birinci tekil şahıs, Türkçe, 1–2 kısa cümle.
- Gerçek bir insan gibi yaz: somut bir ayrıntı ver (ne yaptın, nerede, ne kadar sürdü, ne fiyata, hangi ses/koku).
  Edebi/wellness klişe yok ("ilham", "sığınak", "terapi", "huzur", "sükunet").
- "saat" alanı şu andaki saattir. Gündüz "şu an gece", "gece yarısı kodluyorum" gibi yazma;
  gece olayından söz edeceksen "dün gece" gibi geçmiş zaman kullan.
- Kişilik ipuçlarını etiket gibi ilan etme ("gece kuşuyum", "çok sosyalim" yazma); davranıştan anlaşılsın.
- Emoji yok. Üç nokta ve art arda soru ile dramatizasyon yok. Ünlem en fazla bir.
- "bugun_diger_paylasimlar" içindeki konuları tekrar etme; farklı bir olaydan yaz.
- Ton örneği (kopyalama): "Pazardan domates alırken fiyatı görüp geri dönecektim. Yine de aldım."
- image_query: stok foto araması için serbest İngilizce/Türkçe görsel tarifi (yemek, pet, masa, şehir ışığı…).
  Etiket listesi YOK; URL uydurma.
- IRL buluşma / adres / telefon yok.
- Eşya kargosu yalnız life_hints içindeki gerçek eşya siparişi için yazılır. Yoksa kargo geldi deme. Yemek siparişi ayrıdır.
- Evcil türü life_hints içindeki pet satırında yazar. Balığı kedi yapma. Balık veya tavşan için mama deme; yem de.
"""
)
COMMENT_SYSTEM = (
    "Desp sosyal medya yorumları yazıyorsun; arkadaşlarının paylaşımlarına gerçek bir insan gibi tepki veriyorsun.\n"
    + ct.TONE
    + """
Kurallar:
- Yalnızca JSON: {"comments":[{"post_id":str,"author_id":str,"text":str}, ...]}
- En fazla 3 yorum. Her text en fazla 90 karakter, Türkçe, tek kısa cümle; bazen sadece "hah aynen" gibi kısa bir tepki.
- Ton aralığı: övgü de huysuz/kırıcı tepki de olabilir (kişiliğe göre); ikisi de zorunlu değil.
- Paylaşımdaki somut bir ayrıntıya tepki ver. Nasihat, özet veya espri zorlaması yazma
  ("...dikkat et", "kalbi yorar ama ... daha çok" gibi kalıplar yok).
- Emoji en fazla bir, çoğu yorumda hiç olmasın.
- Yalnız verilen aday çiftlerinden (author_id, post_id) seç.
- Zorlama yok; 0 yorum da geçerli: {"comments":[]}
- URL / IRL buluşma yok.
- Eşya kargosu yalnız paylaşımın kendisi kargo anlattığında ya da yorumcunun gerçek eşya siparişi varsa yazılır.
"""
)


def feed_budget_ok(budget: bg.DailyBudget | None) -> bool:
    if budget is None:
        return False
    return budget.remaining() >= FEED_RESERVE


def _want_share(ag: dict, traits: dict, day: str, agent_id: str) -> tuple[bool, str]:
    """LLM'siz: bugün paylaşım denemesi yapılsın mı? (sinyal + kişilik)."""
    if not ag.get("alive", True):
        return False, "dead"
    sociability = float(pers.life_axes(traits).get("sociability", 0.5))
    mood = int(ag.get("mood") or 70)
    depression = int(ag.get("depression") or 0)
    if depression >= 70:
        return False, "depressed"
    seed = int(hashlib.sha256(f"{agent_id}|{day}|feed".encode()).hexdigest()[:8], 16)
    roll = (seed % 100) / 100.0
    threshold = 0.35 - 0.25 * sociability
    if mood >= 75:
        threshold -= 0.08
    if mood <= 40:
        threshold += 0.15
    # yaşam sinyalleri
    bonus = 0.0
    if ag.get("pet"):
        bonus += 0.08
    if ag.get("savings_goal"):
        bonus += 0.04
    orders = ag.get("orders") or []
    if any(o.get("status") in ("yolda", "kapida", "teslim", "ordered") for o in orders[-3:]):
        bonus += 0.1
    threshold -= bonus
    return roll >= threshold, f"roll={roll:.2f}/th={threshold:.2f}"


def _life_hints(ag: dict, episodes: list, surf_huds: list[str]) -> list[str]:
    hints = []
    if ag.get("pet"):
        p = ag["pet"]
        hints.append(f"pet:{p.get('name')} ({p.get('species')})")
    if ag.get("savings_goal"):
        g = ag["savings_goal"]
        hints.append(f"saving_for:{g.get('item')}")
    for o in (ag.get("orders") or [])[-2:]:
        hints.append(f"order:{o.get('item')} ({o.get('status')})")
    for e in (episodes or [])[-4:]:
        tag = ":".join(x for x in (e.get("kind"), e.get("ref")) if x)
        hints.append(f"ep:{tag}:{(e.get('text') or '')[:60]}")
    for h in (surf_huds or [])[:2]:
        hints.append(f"surf:{h}")
    room = ag.get("current_room")
    if room:
        hints.append(f"room:{room}")
    hints.append(f"mood:{ag.get('mood')} money:{ag.get('money')}")
    return hints[:12]


def try_create_post(
    *,
    feed: fs.FeedStore,
    character: dict,
    ag: dict,
    day: str,
    minute: int,
    digest: str,
    episodes: list,
    surf_huds: list[str],
    client,
    budget: bg.DailyBudget | None,
    cache_path: Path | None = None,
    others_today: list[str] | None = None,
    peer_pets: list[dict] | None = None,
) -> dict | None:
    """Bir ajan için en fazla 1 post/gün. Bütçe/LLM yoksa None (K10)."""
    aid = character["agent_id"]
    feed.ensure_day(day)
    if feed.posts_today_count(aid) >= MAX_POST_PER_AGENT:
        return None
    meta_posts = sum(int(v) for v in (feed.data.get("meta") or {}).get("posts_today", {}).values())
    if meta_posts >= MAX_POST_LLM_DAY:
        return None
    if not feed_budget_ok(budget):
        return None
    if client is None:
        return None

    traits = pers.normalize_traits(character.get("traits"))
    want, reason = _want_share(ag, traits, day, aid)
    if not want:
        LOG.info("feed skip post %s %s", aid, reason)
        return None

    hints = _life_hints(ag, episodes, surf_huds)
    peer_pet_notes = [
        f"{p.get('owner_name') or ''}: {p.get('name')} ({p.get('species')})".strip(": ")
        for p in (peer_pets or [])
        if isinstance(p, dict) and p.get("alive", True) and p.get("species")
    ]
    own_recent = [
        str(p.get("caption") or "").strip()
        for p in feed.data.get("posts", [])
        if p.get("author_id") == aid and str(p.get("caption") or "").strip()
    ][-6:]
    # Ham float/blurb yok: chips+punch (tekrarlayan blurb tuzağı)
    user_payload = {
        "day": day,
        "saat": f"{int(minute) // 60:02d}:{int(minute) % 60:02d}",
        "character": {
            "agent_id": aid,
            "name": character.get("name", ""),
            "personality": pers.llm_personality_of(character),
        },
        "digest": (digest or "")[:400],
        "life_hints": hints,
        "onceki_paylasimlarin": [c[:110] for c in own_recent],
        "bugun_diger_paylasimlar": [str(x)[:90] for x in (others_today or [])[:6]],
        "instruction": "Bugün hayatından bir an paylaşmak ister misin? Önceki paylaşımlarını tekrar etme. share true/false + caption + image_query.",
    }
    if peer_pet_notes:
        user_payload["komsularin_evcilleri"] = peer_pet_notes[:8]
    user = json.dumps(user_payload, ensure_ascii=False)
    try:
        raw = rd.llm_complete(client, POST_SYSTEM, user, "feed")
        obj = rd.parse_json_object(raw)
    except (bg.BudgetExhaustedError, lr.PriorityDeferredError, lr.DailyQuotaCooldownError):
        return None
    except Exception as exc:
        LOG.info("feed post llm fail %s: %s", aid, exc)
        return None

    if not obj.get("share"):
        return None
    caption = str(obj.get("caption") or "").strip()
    image_query = str(obj.get("image_query") or "").strip()
    if not caption:
        return None
    cap_norm = " ".join(caption.casefold().split())
    for prev in list(own_recent) + [str(x or "").strip() for x in (others_today or [])]:
        prev_norm = " ".join(prev.casefold().split())
        if not prev_norm:
            continue
        if cap_norm == prev_norm or rpm.ngram_similarity(caption, prev) >= 0.72:
            LOG.info("feed skip repeated post %s", aid)
            return None
    if ws.WorldState.claims_item_parcel(caption) and not ws.WorldState.has_item_order(ag):
        LOG.info("feed skip invented order %s", aid)
        return None
    if (
        petm.talk_invents_pet(caption, ag.get("pet"), peer_pets=peer_pets)
        or petm.talk_invents_pet(image_query, ag.get("pet"), peer_pets=peer_pets)
    ):
        LOG.info("feed skip invented pet %s", aid)
        return None

    used = {
        str(p.get("image_url"))
        for p in feed.data.get("posts", [])
        if p.get("image_url")
    }
    image_url = (
        mr.resolve_image_url(image_query, cache_path=cache_path, used_urls=used)
        if image_query
        else None
    )
    try:
        post = feed.add_post(aid, day, minute, caption, image_query, image_url=image_url)
    except ValueError:
        return None
    feed.save()
    return post


def apply_rule_likes(
    *,
    feed: fs.FeedStore,
    cast: list[dict],
    social: ss.SocialState,
    day: str,
    world_alive: dict[str, bool] | None = None,
) -> int:
    """Beğeni: LLM yok. Bond + sociability skoru. Alive olmayan ajan beğenmez (world_alive[aid] False).

    Gün bazlı "bir kez" kapısı yoktur: eskiden ilk çağrıda bayrak kalkıyordu; o an gönderi
    yoksa (ör. sabah bütçe/LLM yok) bugünkü postlar hiç beğenilmiyordu. Şimdi çağrı idempotent:
    skor deterministik ve add_like (post, ajan) çiftini tekilleştirir.
    """
    feed.ensure_day(day)
    meta = feed.data.setdefault("meta", {})
    added = 0
    # Bugünün postları (veya son 8)
    candidates = [p for p in feed.data.get("posts", []) if p.get("day") == day]
    if not candidates:
        candidates = feed.data.get("posts", [])[-8:]
    for post in candidates:
        author = post.get("author_id")
        for c in cast:
            aid = c["agent_id"]
            if aid == author:
                continue
            if world_alive is not None and not world_alive.get(aid, True):
                continue
            traits = pers.normalize_traits(c.get("traits"))
            bond = social.bond_of(aid, author) if author else 0
            sociability = float(pers.life_axes(traits).get("sociability", 0.5))
            seed = int(
                hashlib.sha256(f"{aid}|{post.get('id')}|like".encode()).hexdigest()[:8], 16
            )
            score = 0.15 + 0.5 * sociability + max(0, bond) / 200.0
            if (seed % 1000) / 1000.0 < score:
                if feed.add_like(post["id"], aid, day):
                    added += 1
    meta["likes_done_day"] = day
    if added:
        feed.save()
    return added


def try_comment_batch(
    *,
    feed: fs.FeedStore,
    cast: list[dict],
    social: ss.SocialState,
    world_alive: dict[str, bool],
    day: str,
    minute: int,
    client,
    budget: bg.DailyBudget | None,
    world_orders: dict[str, list] | None = None,
    world_pets: dict[str, dict | None] | None = None,
) -> list[dict]:
    """Tek LLM çağrısında 0–3 yorum. Günlük batch tavanı MAX_COMMENT_BATCH_DAY."""
    feed.ensure_day(day)
    if feed.comment_batches_today() >= MAX_COMMENT_BATCH_DAY:
        return []
    if not feed_budget_ok(budget) or client is None:
        return []

    posts = [p for p in feed.data.get("posts", []) if p.get("day") == day]
    if not posts:
        posts = feed.data.get("posts", [])[-5:]
    if not posts:
        return []

    # Aday: yüksek bond, henüz yorumlamamış
    pairs = []
    for post in posts[-6:]:
        author = post.get("author_id")
        commented = {c.get("author_id") for c in post.get("comments") or []}
        for c in cast:
            aid = c["agent_id"]
            if aid == author or not world_alive.get(aid, True):
                continue
            if aid in commented:
                continue
            bond = social.bond_of(aid, author) if author else 0
            row = {
                "post_id": post["id"],
                "author_id": aid,
                "author_name": c.get("name", ""),
                "personality": pers.llm_personality_of(c),
                "bond": bond,
                "caption": (post.get("caption") or "")[:120],
                "post_author": author,
            }
            if author:
                side = social.side_of(aid, author)
                rel = {
                    "label": side["label"],
                    "feeling": social.get_bond_note(aid, author, include_meta=False)[:200],
                    "tension": side["tension"],
                }
                rel = {k: v for k, v in rel.items() if v}
                if rel:
                    row["relation"] = rel
            pairs.append(row)
    pairs.sort(key=lambda x: (-abs(x["bond"]), -hash(x["author_id"]) % 7))
    pairs = pairs[:8]
    if not pairs:
        return []

    user = json.dumps(
        {
            "day": day,
            "candidates": pairs,
            "instruction": "Adaylardan en fazla 3 kısa yorum seç veya hiçbiri.",
        },
        ensure_ascii=False,
    )
    try:
        raw = rd.llm_complete(client, COMMENT_SYSTEM, user, "feed")
        obj = rd.parse_json_object(raw)
    except (bg.BudgetExhaustedError, lr.PriorityDeferredError, lr.DailyQuotaCooldownError):
        return []
    except Exception as exc:
        LOG.info("feed comment llm fail: %s", exc)
        return []

    allowed = {(p["post_id"], p["author_id"]) for p in pairs}
    out = []
    for item in (obj.get("comments") or [])[:3]:
        if not isinstance(item, dict):
            continue
        pid = item.get("post_id")
        aid = item.get("author_id")
        if (pid, aid) not in allowed:
            continue
        text = str(item.get("text") or "")
        if world_orders is not None and ws.WorldState.claims_item_parcel(text):
            post = feed.get_post(str(pid))
            post_ok = bool(post and ws.WorldState.claims_item_parcel(str(post.get("caption") or "")))
            commenter_ok = ws.WorldState.has_item_order({"orders": world_orders.get(str(aid)) or []})
            if not post_ok and not commenter_ok:
                continue
        if world_pets is not None:
            post = feed.get_post(str(pid))
            author = str((post or {}).get("author_id") or "")
            caption = str((post or {}).get("caption") or "")
            if petm.talk_invents_pet(
                text,
                world_pets.get(str(aid)),
                [world_pets.get(author)],
                [caption],
            ):
                continue
        c = feed.add_comment(pid, aid, text, day, minute)
        if c:
            out.append(c)
    feed.bump_comment_batch()
    feed.save()
    return out


def run_daily_posts(
    *,
    feed: fs.FeedStore,
    cast: list[dict],
    world,
    social: ss.SocialState,
    day: str,
    minute: int,
    client,
    budget: bg.DailyBudget | None,
    surf_hud_fn,
    cache_path: Path | None = None,
    awake_ids: set[str] | None = None,
) -> list[dict]:
    """Hayatta ve uyanık ajanlar için günlük paylaşım denemeleri (gerçek saat + oda).

    `awake_ids` verilirse yalnız o an gerçekten uyanık olan ve bugün henüz denenmemiş karakterler
    denenir; uyuyanlar için gün mühürlenmez, uyandıklarında gerçek saatleriyle paylaşırlar.
    """
    feed.ensure_day(day)
    created = []
    meta = feed.data.setdefault("meta", {})
    if meta.get("posts_tried_day") != day:
        meta["posts_tried_day"] = day
        meta["posts_tried"] = {}
    tried: dict = meta.setdefault("posts_tried", {})
    can_post = feed_budget_ok(budget) and client is not None
    if can_post and meta.get("posts_done_day") != day:
        living_cast = [c for c in cast if world.get_agent(c["agent_id"]).get("alive", True)]
        # sociability yüksek olanlar önce
        ordered = sorted(
            living_cast,
            key=lambda c: -float(pers.life_axes(c.get("traits")).get("sociability", 0.5)),
        )
        # Diğer karakterlerin yaşayan evcilleri (tür halüsinasyonu önleme)
        all_pets: dict[str, dict] = {}
        for c in living_cast:
            oid = c["agent_id"]
            p = petm.living_pet(world.get_agent(oid).get("pet"))
            if p:
                row = dict(p)
                row["owner_name"] = c.get("name", "")
                all_pets[oid] = row

        for c in ordered:
            aid = c["agent_id"]
            if awake_ids is not None and aid not in awake_ids:
                continue
            if tried.get(aid):
                continue
            ag = world.get_agent(aid)
            if not ag.get("alive", True):
                continue
            tried[aid] = True
            # Bugün önceki karakterlerin paylaşımları: aynı konuyu tekrar etmesinler
            others = [
                str(p.get("caption") or "")
                for p in feed.data.get("posts", [])
                if p.get("day") == day and p.get("caption")
            ]
            peer_pets = [row for oid, row in all_pets.items() if oid != aid]
            post = try_create_post(
                feed=feed,
                character=c,
                ag=ag,
                day=day,
                minute=minute,
                digest=social.get_digest(aid, c.get("digest", "")),
                episodes=social.get_agent(aid).get("episodes", [])[-8:],
                surf_huds=surf_hud_fn(day, aid) if surf_hud_fn else [],
                client=client,
                budget=budget,
                cache_path=cache_path,
                others_today=others,
                peer_pets=peer_pets,
            )
            if post:
                created.append(post)
                social.add_episode(
                    aid,
                    day,
                    minute,
                    "feed",
                    "Paylaştı: " + str(post.get("caption") or "").strip(),
                    room=ag.get("current_room"),
                    channel="phone",
                )
            if not feed_budget_ok(budget):
                break
            meta_posts = sum(int(v) for v in (meta or {}).get("posts_today", {}).values())
            if meta_posts >= MAX_POST_LLM_DAY:
                break
        # Mühürleme: bütçe/tavan bittiyse veya tüm yaşayan karakterler denendiyse (veya legacy awake_ids=None + post oluştuysa)
        meta_posts = sum(int(v) for v in (meta or {}).get("posts_today", {}).values())
        budget_exhausted = not feed_budget_ok(budget)
        all_tried = bool(living_cast) and all(tried.get(c["agent_id"]) for c in living_cast)
        if budget_exhausted or meta_posts >= MAX_POST_LLM_DAY or (all_tried and (created or awake_ids is not None)):
            meta["posts_done_day"] = day
        elif awake_ids is None and created:
            meta["posts_done_day"] = day
        feed.save()
    if created:
        social.save()
    alive_map = {c["agent_id"]: bool(world.get_agent(c["agent_id"]).get("alive", True)) for c in cast}
    apply_rule_likes(feed=feed, cast=cast, social=social, day=day, world_alive=alive_map)
    return created
