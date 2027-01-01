#!/usr/bin/env python3
"""Yazışma kararı: karakter telefona bakar, kime ne yazacağını ve ne hissettiğini kendisi seçer.

Hub davranış yönlendirmez. Yalnız bilgi verir, çıktıyı okur ve sert sınırları korur.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date

import content_tone as ct
import life_mind as lm
import financial_memory
import personality as pers
import pet_model as petm
import sleep_model as slm
import social_state as ss

MAX_PEOPLE_PER_LOOK = 3
MAX_TEXTS_PER_PERSON = 3
TEXT_MAX = 400
IMAGE_QUERY_MAX = 120
HISTORY_LEN = 14
MAX_WAIT_MIN = 720
MOOD_MAX = 10
SESSION_GAP_MIN = 90

CLOSENESS_SCALE = (
    "-100 nefret, -40 ciddi kırgınlık, -15 hoşlanmamak, 0 hiç tanımamak, 10 yeni tanışıp birkaç mesajlaşmak, "
    "25 birkaç gündür ara ara konuşulan tanıdık, 50 haftalar içinde güven oluşmuş arkadaş, "
    "75 uzun süredir her şeyi paylaşılan yakın arkadaş, 100 hayatındaki en yakın insan."
)

SYSTEM_PROMPT = """Sen paketteki kişisin. Şu an telefonunu açtın ve mesajlarına bakıyorsun.
Kim olduğunu, nasıl biri olduğunu, bugün ne yaşadığını, şu anki halini ve bu insanlarla aranda geçenleri oku. Onun yerine geç ve onun gibi düşün.
Kişiler listesindekiler seninle aynı mesajlaşma uygulamasında. Burada tanımadığın birine yazmak olağandır.
Kime yazacağına, ne yazacağına, ne zaman yazacağına ve yazıp yazmayacağına sen karar verirsin. Gelen bir mesaja hemen dönebilir, sonra dönebilir ya da hiç dönmeyebilirsin.
Yazarken kendi huyunu, o anki halini ve bu kişiyle arandaki rahatlığı hisset. Sohbeti sürdürmek, övmek, ortak zevk bulmak, her söze yorum veya soru eklemek zorunda değilsin. Profil bir sohbet gündemi değil. Kısa bir tepki, yarım cümle, şaka, argo, itiraz, konuyu kapatma veya uzun bir anlatı sana ne zaman uyuyorsa o zaman kullan. Yazışma biçimin aranızdaki geçmişe ve bugünkü haline göre değişebilir.
Karşındakinin niyetini bilemezsin. Sözlerini kendi beklentinle yorumla. Gecikmenin sebebini uydurma. Yakın olduğun birine kırılabilir, fikrini değiştirebilir veya hiç takılmayabilirsin. Sırf hareket olsun diye sorun çıkarma. Özel düşüncelerini herkese açıklamak zorunda değilsin.
Özel notların ve maddi kaygıların sana ait. Başkasının parasını ya da niyetini bildiğini varsayma. Aranızdaki bir gerilim sürüyorsa nedenini hatırla, yeni bir şey olduysa fikrini değiştirebilirsin. Söylenen bir söz para aktarmaz.
Kendi çıkarın, çekincelerin, maddi durumun ve aranızdaki geçmiş ne kadarını söyleyeceğini etkileyebilir. Kendini açıklamak veya karşı tarafı rahatlatmak zorunda değilsin. Yetişkinler arasında karşılıklı ilgi, flört, kıskançlık, öfke, mesafe ve kara mizah da mümkün. Bunları özellikle arama. Her gerginliği aynı konuşmada çözmen gerekmez.
Bu kişi gerçekte nasıl yazışırsa öyle yaz. Kendi hayatından söz ederken paketteki gerçeklere dayan.
""" + ct.CHAT_LIMITS + """

Yalnızca JSON döndür:
{"actions":[{"to":"id","text":["mesaj"],"wait":0,"image_query":null,"closeness":0,"label":"","feeling":"","memory":"","topics":[],"tension":false,"mood":0}]}

Alanlar:
- actions: en fazla 3 kişi. Kimseyle ilgilenmiyorsan boş liste.
- to: kişiler listesindeki id.
- text: göndereceğin 1-3 Türkçe mesaj. Yazmayacaksan ama bu kişi hakkında hissettiğin değiştiyse boş liste.
- wait: mesajı kaç dakika sonra göndereceğin. 0 hemen demek. Sonra göndereceksen metni o saate göre yaz.
- image_query: mesajla birlikte fotoğraf gönderiyorsan fotoğrafın kısa İngilizce tarifi, yoksa null. Fotoğraf yalnız böyle gider.
- closeness: bu kişiyle ilişkinin bütününe bakınca ona ne kadar yakın olduğun, -100 ile 100 arası değer. """ + CLOSENESS_SCALE + """ Bu sayı tek bir mesajın keyfini değil, aranızdaki geçmişin tamamını ölçer. Pakette bugünün başındaki değer var; bugün olanların hepsini birlikte düşünüp şu anki değeri yaz.
- label: bu kişi senin için kim, kendi sözlerinle 1-4 kelime.
- feeling: bu kişi hakkında şu an içinden geçenler, birinci tekil şahısla 1-2 cümle.
- impression: gerekirse yalnız senin yorumun veya aklında kalan beklentin. Bir söz, şaka ya da belirsizlik sende ne bıraktı? Varsayımı gerçek gibi yazma. Değişmediyse alanı atla, geçtiyse boş metin gönder.
- memory: gerçekten yaşananları yorumundan ayır. Bu kişi hakkında bildiklerin ve aranızda geçen önemli şeyler. Eski hafızayı koruyarak kendi ağzından güncelle, en fazla 500 karakter.
- topics: onunla daha sonra konuşmak istediğin en fazla 3 kısa konu.
- tension: şu an aranızda küslük ya da gerginlik varsa true.
- mood: bu konuşmanın ruh halini ne kadar değiştirdiği. Mevcut ruh halin değil, değişim: -10 çok kötüleşti, 0 değişmedi, 10 çok iyileşti.
Değişmeyen alanı yazmayabilirsin.
"""

_WEEKDAYS = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
_DEP_TR = {"mild": "hafif keyifsizlik", "moderate": "belirgin çökkünlük", "severe": "ağır çökkünlük"}
_WALL_TR = {
    "life_goal_done": "amacına ulaştı", "life_goal_lost": "amacından vazgeçti",
    "life_goal_new": "yeni bir amaç edindi", "career_promotion": "terfi aldı",
    "career_hired": "işe başladı", "order": "sipariş verdi", "yearly": "yeni yaşına girdi",
}


def _clean(d: dict) -> dict:
    return {k: v for k, v in d.items() if v not in (None, "", [], {})}


def _days_between(a: object, b: object) -> int | None:
    try:
        return (date.fromisoformat(str(b)[:10]) - date.fromisoformat(str(a)[:10])).days
    except (TypeError, ValueError):
        return None


def _when(msg_day: object, msg_min: object, day: str) -> str:
    gap = _days_between(msg_day, day)
    clock = slm.clock_hhmm(msg_min) or ""
    if gap is None or gap == 0:
        return f"bugün {clock}".strip()
    if gap == 1:
        return f"dün {clock}".strip()
    return f"{gap} gün önce {clock}".strip()


def _ago(msg: dict, day: str, minute: int) -> str:
    gap = _days_between(msg.get("day"), day) or 0
    total = gap * 1440 + int(minute) - int(msg.get("minute") or 0)
    if total >= 2880:
        return f"{total // 1440} gün önce"
    return f"{slm.duration_text(max(0, total))} önce"


def thread_of(messages: list[dict], a: str, b: str) -> list[dict]:
    pair = {a, b}
    rows = [m for m in messages if {m.get("author"), m.get("to")} == pair]
    return sorted(rows, key=lambda m: (str(m.get("day") or ""), int(m.get("minute") or 0)))


def _self_brief(me: dict, world: dict | None) -> dict:
    w = world or {}
    char = dict(me)
    if not char.get("passions") and w.get("passions"):
        char["passions"] = list(w["passions"])
    if not char.get("portrait") and w.get("portrait"):
        char["portrait"] = w["portrait"]
    bag = pers.llm_personality_of(char)
    out = {"ad": me.get("name") or "", "yaş": w.get("age") or me.get("age")}
    if bag.get("portrait"):
        out["kimsin"] = bag["portrait"]
    else:
        out["kimsin"] = " ".join(pers.identity_for_api(char.get("axes") or char.get("traits")).get("identity_paragraphs") or [])
        out["huyların"] = bag.get("descriptors")
    out["insanlarla_aran"] = bag.get("manner")
    out["eğilimlerin"] = pers.decision_traits(char)
    out["değerlerin"] = bag.get("value_chips")
    out["tutkuların"] = bag.get("passions")
    if w.get("retired"):
        out["emekli"] = True
    return _clean(out)


def _doing_now(agenda: dict | None, minute: int) -> str:
    for s, e, b in slm._spans(agenda):
        if s <= minute < e:
            if lm.agm.activity_of(b) == "bath":
                return "evde"
            note = str(b.get("note") or "").strip()
            label = lm._activity_label(b)
            return f"{label}: {note}" if note else label
    return ""


def _life_brief(me: dict, world: dict | None, day: str, minute: int, agenda: dict | None,
                social: ss.SocialState, names: dict[str, str]) -> dict:
    w = world or {}
    out: dict = {}
    if w:
        career = lm._career_brief(w.get("career"))
        if career and career.get("durum") not in (None, "none"):
            career.pop("uyum", None)
            out["iş"] = career
        goal = w.get("life_goal") if isinstance(w.get("life_goal"), dict) else None
        g = lm._goal_brief(goal)
        if g and goal and goal.get("status") == "active":
            g.pop("ilerleten_eylemler", None)
            g.pop("durum", None)
            peer = str((goal.get("target") or {}).get("peer_id") or "")
            if peer in names:
                g["kimle"] = names[peer]
                g["hedef"] = f"{names[peer]} ile daha yakın olmak"
                g.pop("ilerleme", None)
            out["amaç"] = g
        out["his"] = {k: v for k, v in lm._body_words(w.get("needs") or {}).items() if k != "mesane"}
        if int(w.get("days_without_social") or 0) >= 1:
            out["kimseyle_konuşmadığı_gün"] = int(w["days_without_social"])
        out["ruh_hali_0_100"] = w.get("mood")
        out["çökkünlük"] = _DEP_TR.get(str(w.get("depression_stage") or ""))
        out["aklındakiler"] = [str(t).strip() for t in (w.get("active_thoughts") or [])[-5:] if t] or [str(t.get("label")) for t in (w.get("thoughts") or [])
                               if t.get("label") and not str(t.get("id") or "").startswith("dm_")][-6:]
        if int(w.get("illness") or 0) > 0:
            out["hastalık_0_100"] = int(w["illness"])
        if int(w.get("sleep_debt_min") or 0) >= 60:
            out["uyku_borcu"] = slm.duration_text(int(w["sleep_debt_min"]))
        out["özel_notların"] = financial_memory.context(w, day, chat=True)
        out["para"] = w.get("money")
        if lm.cash_gap(w):
            out["kira_için_nakit_açığı"] = lm.cash_gap(w)
        if w.get("debt"):
            out["borç"] = w.get("debt")
        if w.get("rent_overdue_days"):
            out["kira_gecikmesi_gün"] = w.get("rent_overdue_days")
        elif w.get("rent_due_in_days") is not None and int(w["rent_due_in_days"]) <= 5:
            out["kiraya_kalan_gün"] = w.get("rent_due_in_days")
        out["biriktirdiği_şey"] = (w.get("savings_goal") or {}).get("item")
        out["evcil"] = petm.prompt_label(w.get("pet")) or "yok"
        if petm.mourning_active(w, day):
            out["evcil_yası"] = True
        import world_sim as ws
        out["siparişler"] = [r.get("event") for r in ws.WorldState.orders_for_prompt(w, day) if r.get("event")] or "yok"
        media = w.get("media") if isinstance(w.get("media"), dict) else {}
        for key, name in (("book", "okuduğu_kitap"), ("series", "izlediği_dizi")):
            row = media.get(key)
            if isinstance(row, dict) and row.get("title"):
                out[name] = row["title"]
        if w.get("birthday_today"):
            out["bugün_doğum_günün"] = True
        out["dışarısı"] = lm._weather_brief(w)
    out["şu_an"] = _doing_now(agenda, minute)
    rows = [r for r in lm.day_activities(agenda, minute) if r["act"] not in ("sleep", "bath")]
    out["bugün"] = [
        f"{slm.clock_hhmm(r['start'])} {r['label']}" + (f": {r['note']}" if r["note"] else "") for r in rows[-8:]
    ]
    out["niyetin"] = str((agenda or {}).get("intention") or "")
    out["dün"] = social.get_digest(me["agent_id"], me.get("digest", ""))
    mem = social.memory_of(me["agent_id"])
    out["çıkardığın_dersler"] = [str(r.get("text")) for r in (mem.get("reflections") or [])[-2:] if r.get("text")]
    if w.get("self_directed"):
        import life_choices as lch
        import memory_model as memm
        out["unutmadıkların"] = memm.recall(mem, day).get("anılar", [])[-3:]
        out["eşyaların"] = lch.owned_items(w)[-5:]
    return _clean(out)


def _posts(peer: str, social: ss.SocialState, feed, day: str, minute: int) -> list[str]:
    out: list[str] = []
    if feed is not None:
        try:
            for p in feed.posts_for_agent(peer, limit=2):
                gap = _days_between(p.get("day"), day)
                if p.get("caption") and (gap is None or 0 <= gap <= 3):
                    out.append(f"{_when(p.get('day'), p.get('minute'), day)}: {p['caption']}")
        except Exception:
            pass
    for p in reversed(social.recent_wall_posts(peer, limit=4)):
        if len(out) >= 2:
            break
        gap = _days_between(p.get("day"), day)
        if p.get("kind") == "world_news" or not p.get("text") or (gap is not None and gap > 3):
            continue
        prefix = _WALL_TR.get(str(p.get("kind")))
        out.append(f"{prefix}: {p['text']}" if prefix else str(p["text"]))
    return out


def _profile(c: dict, w: dict | None) -> dict:
    w = w or {}
    career = w.get("career") if isinstance(w.get("career"), dict) else {}
    job = career.get("display_title") or career.get("title") if career.get("status") == "employed" else ""
    intro = str(c.get("blurb") or "").strip()
    if not intro and c.get("portrait"):
        intro = str(c["portrait"]).split(".")[0]
    return _clean({
        "yaş": w.get("age") or c.get("age"),
        "iş": job,
        "tanıtım": intro[:160],
        "ilgi": list(w.get("passions") or c.get("passions") or []),
        "bugün_doğum_günü": True if w.get("birthday_today") else None,
    })


def _line(m: dict, my_id: str, day: str) -> str:
    who = "sen" if m.get("author") == my_id else "o"
    new = " (yeni)" if m.get("to") == my_id and not m.get("read") else ""
    img = f" [fotoğraf: {m.get('image_query') or 'var'}]" if m.get("image_url") else ""
    return f"{_when(m.get('day'), m.get('minute'), day)} {who}{new}: {m.get('text')}{img}"


def _person(me_id: str, c: dict, messages: list[dict], social: ss.SocialState, day: str, minute: int,
            feed, w: dict | None, held: list[dict]) -> dict:
    cid = c["agent_id"]
    thread = thread_of(messages, me_id, cid)
    side = social.side_of(me_id, cid)
    row: dict = {"id": cid, "ad": c.get("name") or "", "profil": _profile(c, w)}
    row["son_paylaşımları"] = _posts(cid, social, feed, day, minute)
    if not thread:
        row["geçmiş"] = "Hiç yazışmadınız."
        if side["bond"]:
            row["bugünün_başında_yakınlık"] = social.bond_at_day_start(me_id, cid, day)
        row["hissin"] = social.get_bond_note(me_id, cid, include_meta=False)
        return _clean(row)
    known = _days_between(thread[0].get("day"), day) or 0
    days = len({m.get("day") for m in thread})
    row["geçmiş"] = ("İlk kez bugün yazıştınız." if known == 0 else
                     f"İlk mesaj {known} gün önce. {days} farklı günde yazıştınız.") + f" Toplam {len(thread)} mesaj."
    # Gün içindeki ara değer gösterilmez; her mesajda üst üste eklenmesin.
    row["bugünün_başında_yakınlık"] = social.bond_at_day_start(me_id, cid, day)
    today = [m for m in thread if m.get("day") == day]
    if today:
        run = [today[-1]]
        for m in reversed(today[:-1]):
            if int(run[0].get("minute") or 0) - int(m.get("minute") or 0) > SESSION_GAP_MIN:
                break
            run.insert(0, m)
        span = int(minute) - int(run[0].get("minute") or 0)
        if len(run) >= 4 and int(minute) - int(run[-1].get("minute") or 0) <= SESSION_GAP_MIN:
            row["süren_sohbet"] = f"{slm.duration_text(max(1, span))} içinde {len(run)} mesaj"
    row["senin_için"] = side["label"]
    row["hissin"] = social.get_bond_note(me_id, cid, include_meta=False)
    row["hafızan"] = side["memory"]
    row["senin_yorumun"] = side.get("impression")
    if not side["memory"]:
        row["eski_konuşmalar"] = [s.get("text", "") for s in social.get_pair(me_id, cid).get("summaries", [])[-4:]]
    row["konuşmak_istediklerin"] = side["topics"]
    if side["tension"]:
        row["aranız_gergin"] = True
    unread = [m for m in thread if m.get("to") == me_id and not m.get("read")]
    if unread:
        row["yeni_mesaj"] = len(unread)
    elif thread[-1].get("author") == me_id:
        row["son_yazan_sensin"] = f"{_ago(thread[-1], day, minute)}, cevap gelmedi"
    row["bekleyen_mesajın"] = [h.get("text") for h in held if h.get("to") == cid]
    row["mesajlar"] = [_line(m, me_id, day) for m in thread[-HISTORY_LEN:]]
    return _clean(row)


def order_people(me_id: str, people: list[dict], messages: list[dict], social: ss.SocialState, day: str) -> list[dict]:
    """Yeni mesajı olanlar önde; kalanların sırası her gün döner."""
    unread = {m.get("author") for m in messages if m.get("to") == me_id and not m.get("read")}

    def key(c: dict):
        cid = c["agent_id"]
        return (cid not in unread, hashlib.sha256(f"{day}|{me_id}|{cid}".encode()).hexdigest())
    return sorted(people, key=key)


def build_prompt(day: str, minute: int, me: dict, people: list[dict], messages: list[dict],
                 agenda: dict | None, social: ss.SocialState, errors: list[str] | None = None,
                 world_state: dict | None = None, feed=None, peer_worlds: dict | None = None,
                 trigger: str = "", held: list[dict] | None = None, stream: dict | None = None) -> str:
    my_id = me["agent_id"]
    names = {c["agent_id"]: c.get("name") or "" for c in people}
    try:
        weekday = _WEEKDAYS[date.fromisoformat(day).weekday()]
    except ValueError:
        weekday = ""
    payload = {
        "saat": f"{weekday} {slm.clock_hhmm(minute)}".strip(),
        "neden_baktın": "Yeni mesaj bildirimi geldi." if trigger == "reply" else "Telefona kendin baktın.",
        "sen": _self_brief(me, world_state),
        "hayatın": _life_brief(me, world_state, day, minute, agenda, social, names),
        "kişiler": [
            _person(my_id, c, messages, social, day, minute, feed, (peer_worlds or {}).get(c["agent_id"]), held or [])
            for c in order_people(my_id, people, messages, social, day)
        ],
    }
    if stream is not None:
        payload["akış"] = stream
    if errors:
        payload["önceki_deneme_hatası"] = [_explain(e) for e in errors[:6]]
    return json.dumps(payload, ensure_ascii=False)


def _explain(err: str) -> str:
    if "irl_denied" in err:
        return "Yüz yüze buluşma teklifi vardı. Bu insanlarla yalnız internetten yazışabilirsin."
    if "unsafe" in err:
        return "Metin sert sınırlardan birini aşıyordu."
    if "duplicate" in err:
        return "Bu mesajı aynı kişiye zaten birebir göndermiştin."
    if "to_not_candidate" in err:
        return "to alanı kişiler listesindeki bir id olmalı."
    return err


def life_contacts(me_id: str, people: list[dict], messages: list[dict], social: ss.SocialState,
                  day: str, minute: int) -> list[dict]:
    """Gün kararı için kısa kişi listesi."""
    rows = []
    for c in order_people(me_id, people, messages, social, day):
        cid = c["agent_id"]
        if cid == me_id:
            continue
        thread = thread_of(messages, me_id, cid)
        row: dict = {"kim": c.get("name") or ""}
        side = social.side_of(me_id, cid)
        row["senin_için"] = side["label"]
        row["not"] = social.get_bond_note(me_id, cid, include_meta=False)[:140]
        if not thread:
            if not row["not"]:
                row["durum"] = "hiç yazışmadın"
                row["ilgi"] = list(c.get("passions") or [])
            rows.append(_clean(row))
            continue
        row["senin_yorumun"] = side.get("impression")
        row["anı"] = side["memory"][:160]
        if side["tension"]:
            row["gergin"] = True
        last = thread[-1]
        unread = sum(1 for m in thread if m.get("to") == me_id and not m.get("read"))
        if unread:
            row["yeni_mesaj"] = unread
        row["son"] = f"{_ago(last, day, minute)}, {'sen yazdın' if last.get('author') == me_id else 'o yazdı'}"
        rows.append(_clean(row))
    return rows[:8]


def goal_peers(me_id: str, people: list[dict], messages: list[dict], social: ss.SocialState,
               day: str, worlds: dict | None = None) -> list[dict]:
    """Amaç üretimi için kişiler: gerçek geçmiş ve herkese açık profil."""
    out = []
    for c in order_people(me_id, people, messages, social, day):
        cid = c["agent_id"]
        if cid == me_id:
            continue
        prof = _profile(c, (worlds or {}).get(cid))
        thread = thread_of(messages, me_id, cid)
        ctx = {"iş": prof.get("iş"), "ilgi": prof.get("ilgi")}
        if thread:
            side = social.side_of(me_id, cid)
            ctx.update({
                "karşı_tarafın_yakınlığı": social.bond_of(cid, me_id),
                "senin_için": side["label"],
                "hafıza": (side["memory"] or social.get_bond_note(me_id, cid, include_meta=False))[:200],
            })
        else:
            ctx["geçmiş"] = "Hiç yazışmadılar, birbirlerini tanımıyorlar."
        out.append({"agent_id": cid, "name": c.get("name") or cid, "goal_context": _clean(ctx)})
    return out


# ---- Çıktı ----

def _int(v: object, lo: int, hi: int) -> int | None:
    if isinstance(v, bool) or v is None or v == "":
        return None
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError, OverflowError):
        return None
    return max(lo, min(hi, n))


def _mood(v: object) -> int:
    n = _int(v, -1000, 1000) or 0
    # Çok uzak değer: model değişim yerine mevcut ruh halini yazmış.
    return 0 if abs(n) > 3 * MOOD_MAX else max(-MOOD_MAX, min(MOOD_MAX, n))


def _text(v: object, n: int) -> str:
    if not isinstance(v, str):
        return ""
    s = " ".join(v.split())
    if s.lower() in ("null", "none", "-"):
        return ""
    return ct.truncate_natural(s, n) if len(s) > n else s


def _private(v: object, n: int) -> str:
    s = _text(v, n)
    return "" if ct.refuses_chat_content(s) else s


def _bool(v: object) -> bool | None:
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.strip().lower() in ("true", "false"):
        return v.strip().lower() == "true"
    return None


def parse_output(raw: str) -> dict:
    t = str(raw or "").strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", t, re.S)
    obj = json.loads(fence.group(1) if fence else t)
    if isinstance(obj, list):
        if len(obj) == 1 and isinstance(obj[0], dict) and ("actions" in obj[0] or "feed" in obj[0]):
            obj = obj[0]
        else:
            obj = {"actions": obj}
    if not isinstance(obj, dict):
        raise ValueError("json is not an object")
    return obj


def _same(t: str) -> str:
    return " ".join(re.findall(r"\w+", ct.fold_tr(t)))


def read_actions(obj: dict, people: dict[str, str], *, room_for=None, sent_left: int = 99,
                 sent_before=None, drop_duplicates: bool = False) -> tuple[list[dict], list[str]]:
    """Çıktıyı okur. people: id → ad. room_for(id) → o kişiye bugün kalan mesaj hakkı.
    sent_before(id) → o kişiye yakın zamanda gönderilenler; uzun bir mesajın birebir kopyası model hatasıdır."""
    acts = obj.get("actions", [])
    if acts is None:
        acts = []
    if not isinstance(acts, list):
        return [], ["actions:shape"]
    by_name = {str(n).casefold(): i for i, n in people.items() if n}
    out: list[dict] = []
    errs: list[str] = []
    seen: set[str] = set()
    for i, a in enumerate(acts):
        if len(out) >= MAX_PEOPLE_PER_LOOK:
            break
        if not isinstance(a, dict):
            errs.append(f"actions[{i}]:shape")
            continue
        to = str(a.get("to") or "").strip()
        if to not in people:
            to = by_name.get(to.casefold(), to)
        if to not in people:
            errs.append(f"actions[{i}]:to_not_candidate:{to[:40]}")
            continue
        if to in seen:
            continue
        raw = a.get("text")
        items = raw if isinstance(raw, list) else [raw]
        texts = [t for t in (_text(x, TEXT_MAX) for x in items) if t][:MAX_TEXTS_PER_PERSON]
        if sent_before is not None:
            old = {_same(t) for t in sent_before(to)}
            fresh = [t for t in texts if not (len(_same(t)) >= 25 and _same(t) in old)]
            if len(fresh) < len(texts):
                if not drop_duplicates:
                    errs.append(f"actions[{i}]:duplicate")
                    continue
                texts = fresh
        joined = " ".join(texts)
        if any(ct.proposes_meeting(t) for t in texts):
            errs.append(f"actions[{i}]:irl_denied")
            continue
        if ct.refuses_chat_content(joined):
            errs.append(f"actions[{i}]:unsafe")
            continue
        image = _private(a.get("image_query"), IMAGE_QUERY_MAX) or None
        limit = sent_left if room_for is None else min(sent_left, room_for(to))
        if texts and limit <= 0:
            errs.append(f"actions[{i}]:cap")
            continue
        if len(texts) > limit:
            texts = texts[: max(1, limit) - 1] + [_text(" ".join(texts[max(1, limit) - 1:]), TEXT_MAX)]
        sent_left -= len(texts)
        topics = a.get("topics")
        if isinstance(topics, str):
            topics = [topics]
        if isinstance(topics, list):
            topics = [t for t in (_private(x, 80) for x in topics) if t][: ss.MAX_OPEN_LOOPS]
        else:
            topics = None
        seen.add(to)
        out.append({
            "to": to,
            "texts": texts,
            "wait": _int(a.get("wait"), 0, MAX_WAIT_MIN) or 0,
            "image_query": image if texts else None,
            "closeness": _int(a.get("closeness"), ss.BOND_MIN, ss.BOND_MAX),
            "label": _private(a.get("label"), ss.MAX_SIDE_LABEL),
            "feeling": _private(a.get("feeling"), 320),
            "memory": _private(a.get("memory"), ss.MAX_SIDE_MEMORY),
            "impression": ("" if a.get("impression") == "" else _private(a.get("impression"), 180) or None),
            "topics": topics,
            "tension": _bool(a.get("tension")),
            "mood": _mood(a.get("mood")),
        })
    return out, errs
