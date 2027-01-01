"""Private decision context. No balance, payment or mood mutations."""
from datetime import date, timedelta

import content_tone as ct


def _line(value, size):
    if not isinstance(value, str):
        return ""
    text = " ".join(value.split())
    if text.casefold() in ("", "null", "none", "-", "yok") or ct.refuses_chat_content(text):
        return ""
    return ct.truncate_natural(text, size)


def read(raw):
    """Optional fields on an already validated life decision."""
    update = {}
    observation = _line(raw.get("self_note"), 180)
    if observation:
        update["observation"] = observation
    proposal = raw.get("money_plan")
    if not isinstance(proposal, dict):
        return update
    why = _line(proposal.get("why"), 140)
    action = proposal.get("action")
    if not why:
        return update
    if action == "drop":
        update["drop"] = why
    elif action == "set":
        aim = _line(proposal.get("aim"), 140)
        days = proposal.get("review_days", 1)
        if aim and type(days) is int and 1 <= days <= 30:
            update["plan"] = dict(aim=aim, why=why, days=days)
    return update


def commit(ag, day, update):
    if not update:
        return
    state = ag.setdefault("private_decisions", {})
    if update.get("observation"):
        state["observation"] = update["observation"]
    old = state.get("plan")
    new = update.get("plan")
    if new:
        review = (date.fromisoformat(day) + timedelta(days=new["days"])).isoformat()
        if old and old["aim"] == new["aim"]:
            if day >= old["review"]:
                old.update(review=review, why=new["why"])
            return
        state["plan"] = dict(aim=new["aim"], why=new["why"], since=day, review=review,
                             start_cash=int(ag.get("money") or 0))
    elif update.get("drop"):
        state.pop("plan", None)
    else:
        return
    if old:
        ended = dict(old, ended=day, reason=update.get("drop", "Yeni bir niyet seçtim."))
        state["history"] = (state.get("history", []) + [ended])[-3:]


def context(ag, day, *, chat=False):
    """Only the owner's perspective. Cash change includes expenses, not just wages."""
    state = ag.get("private_decisions") or {}
    result = {}
    if state.get("observation"):
        result["kendinle_ilgili_gözlemin"] = state["observation"]
    plan = state.get("plan")
    if plan:
        result["mali_niyetin"] = plan["aim"]
        if not chat:
            result["niyet_detayı"] = dict(neden=plan["why"], başlangıç=plan["since"],
                gözden_geçir=day >= plan["review"], tarih=plan["review"],
                net_nakit_değişimi=int(ag.get("money") or 0) - plan["start_cash"])
    if not chat and state.get("history"):
        last = state["history"][-1]
        result["önceki_niyet"] = dict(amaç=last["aim"], son=last["ended"], neden=last["reason"])
    latest = (ag.get("gambling_stats") or {}).get("last_session")
    if latest:
        result["son_kumar"] = dict(gün=latest["day"], el=latest["rounds"], net=latest["net"])
    if not chat:
        payments = [p for p in (ag.get("career_v2") or {}).get("payments", []) if p.get("day") == day]
        if payments:
            result["bugün_iş"] = dict(net_ödeme=sum(max(0, p["net"]) for p in payments),
                                    gider=sum(max(0, -p["net"]) for p in payments))
    return result
