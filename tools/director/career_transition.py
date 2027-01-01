"""Yerinde tek seferlik profil geçişi. Eski ödeme ve ajanda dosyalarına dokunmaz."""
from datetime import date
import json
from pathlib import Path
import tempfile
import zipfile

import agenda_model
import career_v2 as cv
import work_schedule as ws


def backup(root, world_path):
    root = Path(root)
    if not world_path.exists():
        return
    agents = json.loads(world_path.read_text())["agents"]
    snapshot = root / ".career-backups" / "life-balance-1.zip"
    if snapshot.exists() and not any(a.get("alive") and not a.get("career_v2") for a in agents.values()):
        return
    # Sunucu başlamadan, disk üzerinde ve web kökünün dışında.
    folder = root / ".career-backups"
    folder.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".tmp", delete=False) as tmp:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in root.rglob("*"):
                if folder not in path.parents and path.is_file() and not path.is_symlink():
                    archive.write(path, path.relative_to(root))
    path = Path(tmp.name)
    with zipfile.ZipFile(path) as archive:
        if archive.testzip() or archive.read(world_path.name) != world_path.read_bytes():
            raise RuntimeError("Kariyer geçişi yedek doğrulaması başarısız")
    path.rename(path.with_suffix(".zip") if snapshot.exists() else snapshot)


def enroll(ag, day, plan=None):
    if not ag.get("alive") or ag.get("career_v2"):
        return
    role = ag["career"]
    p = ag["career_v2"] = cv.new_profile()
    if ag.get("retired"):
        p.update(initialized=True, life="retired")
        return
    if role["status"] != "employed":
        if role["status"] == "unemployed":
            p.update(initialized=True, life="seeking", search=True)
        return
    day = day or ag.get("last_sim_day") or date.today().isoformat()
    p.update(initialized=True, skills={role["skill_name"]: role["xp"]}, opened=day)
    cv.hire(ag, day, dict(role=role, basis="hourly", location="home",
                          task=role["description"] or role["title"]), preserve=True)
    c = p["contract"]
    c["transition_day"] = day
    prior = ag.get("_work_ledger") or {}
    if prior.get("day") != day:
        prior = {}
    paid = set(prior.get("paid", []))
    credited = int(prior.get("mins", 0))
    whole_day = prior.get("legacy") or (not prior and ag.get("income_applied_day") == day)
    intervals = []
    p["existing_work"] = []
    for b in (plan or {}).get("blocks", []):
        if not agenda_model.is_work_block(b, plan):
            continue
        start = b["start_min"]
        if start in paid or whole_day:
            intervals.append([start, start + b["dur_min"]])
        else:
            p["existing_work"].append([start, b["dur_min"], b.get("atoms")])
    summary = ag.get("last_work_summary") or {}
    p["ledger"] = dict(day=day, contract_id=c["id"], title=role["title"], minutes=credited,
                       intervals=intervals, net=summary.get("earned_net", 0) if summary.get("day") == day else 0,
                       cursor=1440 if whole_day else max([end for _, end in intervals], default=0))
    goal = ag.get("life_goal") or {}
    if goal.get("measure") == "tier" and goal.get("status") == "active":
        goal.setdefault("target", {}).setdefault("contract_id", c["id"])
