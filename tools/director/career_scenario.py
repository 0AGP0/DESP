"""Yedi sentetik karakterle tekrar edilebilir 30 günlük bütçe deneyi."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import career_model as crm
import career_v2 as cv
import work_ledger
import work_schedule as ws
from world_sim import WorldState, DEFAULT_RENT_AMOUNT, MEAL_COST_NORMAL


def scenario(equal=False):
    first = "2027-01-04"
    with TemporaryDirectory() as root:
        world = WorldState(Path(root) / "world.json")
        report = []
        for i, basis in enumerate(("hourly", "hourly", "salary", "project", "business", "salary", "hourly")):
            ag = world.get_agent(f"example-{i}")
            ag.update(money=10000, mood=60, sleep_debt_min=0, career_v2=cv.new_profile())
            p = ag["career_v2"]
            site = "home" if equal else list(cv.PLACES)[i % 4]
            role = crm.parse_llm_career(dict(title=f"İş {i}", employer="Ada", field="Yayın",
                                             tier_names=list("ABCDE"), shift="gündüz"))
            cv.propose(ag, first, role, dict(basis=basis, location=site, life="seeking" if i == 6 and not equal else "working"))
            attended = expected = idle = lost_sleep = missed_rent = repeated = 0
            last = None
            for j in range(30):
                day = ws.plus(first, j)
                cv.open_day(world, ag, day)
                c = p.get("contract")
                blocks = []
                if not c:
                    idle += 1
                    for action in ("apply_job", "accept_job"):
                        cv.choose(world, None, None, ag, day, {"do": action})
                elif ws.windows(c, day) and (not equal or j % 7 < 5):
                    expected += 1
                    if equal or (i+j) % 13:
                        attended += 1
                        start = 540 + (i*30 + j*15) % 45
                        pattern = (start, 180 if equal else 180 + (i+j) % 3 * 30)
                        repeated += int(last == pattern)
                        last = pattern
                        for offset in (0, 270):
                            blocks.append(dict(start_min=start+offset, dur_min=pattern[1],
                                               atoms=["mail"], intent="work", note="Dizgi"))
                        lost_sleep += max(0, start + 270 + pattern[1] - 1320)
                plan = dict(day=day, agent_id=ag["agent_id"], blocks=blocks)
                ws.prepare(plan, cv.plan_context(ag, day))
                work_ledger.settle(world, ag, day, 1439, plan)
                ag["money"] -= 3 * MEAL_COST_NORMAL
                if (j+1) % 7 == 0:
                    missed_rent += int(ag["money"] < DEFAULT_RENT_AMOUNT)
                    ag["money"] -= DEFAULT_RENT_AMOUNT
            report.append(dict(basis=basis, location=site, attended=attended, expected=expected,
                               idle_days=idle, missed_rent=missed_rent, sleep_overlap=lost_sleep,
                               repeats=repeated, balance=ag["money"], calls=0,
                               gross=sum(x["gross"] for x in p["payments"]), pending=c["pending"] // work_ledger.UNIT,
                               net=ag["money"]-10000+90*MEAL_COST_NORMAL+4*DEFAULT_RENT_AMOUNT))
        return report


if __name__ == "__main__":
    for equal in (False, True):
        for row in scenario(equal):
            print(json.dumps(dict(equal=equal, **row)))
