"""Salt okunur prova. Dosya yazmaz, model çağırmaz. İzole yedek üzerinde kullanılır."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

import career_v2 as cv
import work_schedule as ws
import work_ledger
from world_sim import WorldState


def preview_agent(source, day):
    """Yalnız yeni gün açılmadan önceki kopya üzerinde saatlik uyum görünümü."""
    ag = deepcopy(source)
    if ag.get("career_v2"):
        return ag
    previous = ag.get("_work_ledger") or {}
    if ((ag.get("last_sim_day") or "") >= day or (previous.get("day") or "") >= day
            or (ag.get("income_applied_day") or "") >= day):
        raise ValueError("Gün açılmış veya ödeme işlenmiş")
    role = ag.get("career") or {}
    if not ag.get("alive") or ag.get("retired") or role.get("status") != "employed":
        raise ValueError("Etkin meslek yok")
    p = ag["career_v2"] = cv.new_profile()
    p.update(initialized=True, skills={role["skill_name"]: role["xp"]})
    cv.hire(ag, day, dict(role=role, basis="hourly", location="home", task=role["description"]), preserve=True)
    return ag


def compare(source, plan):
    """Aynı varsayımsal yeni gün planı iki bağımsız bellekte çalışır."""
    day, aid = plan["day"], plan["agent_id"]
    if source["agent_id"] != aid:
        raise ValueError("Plan başka karaktere ait")
    result = {}
    for key, ag in (("legacy", deepcopy(source)), ("v2", preview_agent(source, day))):
        world = WorldState.__new__(WorldState)
        world.data = {"agents": {aid: ag}}
        money = ag["money"]
        agenda = deepcopy(plan)
        if key == "legacy":
            world._pay_life_work(ag, day, 1439, agenda, {}, None)
        else:
            cv.open_day(world, ag, day)
            ws.prepare(agenda, cv.plan_context(ag, day))
            work_ledger.settle(world, ag, day, 1439, agenda)
        result[key] = dict(balance_change=ag["money"]-money, xp=ag["career"]["xp"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("agenda", type=Path)
    args = parser.parse_args()
    plan = json.loads(args.agenda.read_text())
    print(json.dumps(compare(json.loads(args.backup.read_text())["agents"][plan["agent_id"]], plan)))
