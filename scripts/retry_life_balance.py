"""Tek bir doğrulanmış sürüm için Railway geçici yayın engelini bekle."""
import json
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from publish_life_balance import live, pack, publish


def verify():
    token = live.hub_token()
    overview = live.overview(token)
    count = 0
    for slot in live.active_slots(overview):
        if not slot["life_started"]:
            continue
        aid = slot["agent_id"]
        request = urllib.request.Request(live.HUB + "/api/home?agent=" + aid,
                                         headers={"Authorization": "Bearer " + token})
        with urllib.request.urlopen(request, timeout=25) as response:
            data = json.load(response)
        if data["agent"]["agent_id"] != aid:
            raise RuntimeError("Kimlik uyuşmazlığı")
        if data["agent"]["alive"] and data.get("employment") is None:
            raise RuntimeError("Kariyer kaydı eksik")
        count += 1
    print("Doğrulanan profil sayısı", count)


def run(first):
    with tempfile.TemporaryDirectory() as root:
        pkg = Path(root) / "package"
        with live.lock():
            state = live.load_state()
            live.check_live_code(state, live.deployments())
            pack(pkg)
        print("Paket sabitlendi. İlk deneme", time.strftime("%F %T", time.localtime(first)))
        delay = max(0, first - time.time())
        while True:
            time.sleep(delay)
            started = time.monotonic()
            with live.lock():
                if state != live.load_state():
                    raise SystemExit("Canlı sürüm değişti. İşlem durduruldu.")
                try:
                    publish(pkg)
                except SystemExit as exc:
                    if "Deploys on free and trial plans are paused temporarily" not in str(exc):
                        raise
                    print("Railway geçici duraklatması sürüyor.")
                else:
                    verify()
                    return
            delay = max(0, 900 - (time.monotonic() - started))


if __name__ == "__main__":
    run(int(sys.argv[1]))
