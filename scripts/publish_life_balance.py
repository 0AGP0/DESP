"""Yaşam düzeltmeleri için paket denetimi. Yalnız --publish ile Railway'e gönderir."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

import desp_dunya_sifirla as live

ROOT = Path(__file__).resolve().parents[1]
FILES = ["hub/live_scheduler.py"] + [
    f"tools/director/{name}.py" for name in (
        "econ_model", "media_model", "run_director",
        "financial_memory", "birth_model", "personality", "chat_mind", "messaging", "social_state",
        "career_transition", "career_v2", "goal_model", "life_balance", "life_choices",
        "life_mind", "sleep_model", "work_ledger", "world_sim",
    )
]


def pack(pkg):
    shutil.copytree(live.BUNDLE, pkg, ignore=shutil.ignore_patterns("seed-state", "__pycache__", "refresh_plans.json"))
    if (pkg / "reset_request.json").exists() or (pkg / "seed-state").exists():
        raise RuntimeError("Paket dünya verisi içeriyor")
    for rel in FILES:
        shutil.copy2(ROOT / rel, pkg / rel)
        compile((pkg / rel).read_text(), rel, "exec")
    subprocess.run([sys.executable, "-B", "hub/server.py", "--help"], cwd=pkg,
                   check=True, stdout=subprocess.DEVNULL)


def identities(overview):
    return {s["agent_id"]: tuple(s.get(k) for k in (
        "name", "claimed_at", "viewer_token", "device_id", "portal_pin"
    )) for s in live.active_slots(overview) if s["life_started"]}


def publish(pkg):
    state = live.load_state()
    live.check_live_code(state, live.deployments())
    token = live.hub_token()
    before = live.overview(token)
    label = "life-balance-" + uuid.uuid4().hex[:10]
    print(label, before["summary"], flush=True)
    code, _, error = live.railway("up", "--ci", "--no-gitignore", "--message", label,
                                  timeout=600, cwd=str(pkg))
    if code and "paused temporarily" in error:
        raise SystemExit(error.strip())
    deadline = time.monotonic() + (300 if not code else 45)
    while time.monotonic() < deadline:
        dep = next((r for r in live.deployments() if live.message(r) == label), {})
        if dep.get("status") == "SUCCESS":
            break
        if dep.get("status") in ("CRASHED", "FAILED", "REMOVED"):
            raise RuntimeError(dep["status"])
        time.sleep(5)
    else:
        raise RuntimeError("Yayın doğrulanamadı. Yerel sürüm kaydı korunuyor.")
    previous = live.BUNDLE.parent / ("before-" + label)
    previous.mkdir(mode=0o700)
    for rel in FILES:
        if (live.BUNDLE / rel).exists():
            (previous / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(live.BUNDLE / rel, previous / rel)
        shutil.copy2(pkg / rel, live.BUNDLE / rel)
    state.update(deployment_id=dep["id"], image_digest=dep["meta"].get("imageDigest"))
    live.save_state(state)
    for _ in range(20):
        try:
            after = live.overview(token)
        except live.Fail:
            time.sleep(3)
            continue
        health = after["health"]
        if health.get("last_tick_iso") and health.get("background_alive") and not health.get("last_tick_error"):
            current = identities(after)
            if not all(current.get(k) == v for k, v in identities(before).items()):
                raise RuntimeError("Karakter ve cihaz bağları kontrol edilmeli")
            print("Yayın sağlıklı", after["summary"], health["last_tick_iso"])
            return
        time.sleep(3)
    raise RuntimeError("Yayın tamamlandı ancak sağlık denetimi sonuçlanmadı")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        package = Path(folder) / "pkg"
        if args.publish:
            with live.lock():
                pack(package)
                publish(package)
        else:
            pack(package)
            print("Paket doğrulandı. Yayın yapılmadı.")
